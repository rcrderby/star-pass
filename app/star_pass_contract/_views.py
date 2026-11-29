#!/usr/bin/env python3
""" Turning what is stored into what a caller is shown.

    Converts the core's records to API response models.  The API service
    and the command line client's local mode both use these functions,
    so their responses match.

    The repositories, '_derived', and '_preview' calculate the values.
"""

# Imports - Python Standard Library
from datetime import date, timedelta
from typing import AbstractSet, Dict, Iterable, List, Optional, Sequence

# Imports - Local
from star_pass._defaults import (
    FUZZY_MATCH_THRESHOLD,
    GCAL_CALENDARS,
    GCAL_PREFIX_FILTERS,
    GCAL_TIMEZONE,
    RETENTION_JOB_LOG_DAYS,
    RETENTION_REVISION_DAYS,
    RETENTION_UNMATCHED_TITLE_DAYS
)
from star_pass._editing import Operation
from star_pass._event_edits import was_edited
from star_pass._helpers import Helpers
from star_pass._models import get_shifts_info
from star_pass._derived import (
    blocks_the_run,
    capping_maximum,
    may_unassign,
    minutes_between,
    repeated,
    shift_length
)
from star_pass._credentials import CalendarCredentialCheck, CredentialCheck
from star_pass._preview import Preview, preview
from star_pass._reading import RunDetail
from star_pass._records import (
    Event,
    Job,
    LogEntry,
    Opportunity,
    Revision,
    Run,
    SentShift,
    ShiftIdentity,
    UncollectedEvent,
    UNCOLLECTED_REASONS,
    UNCOLLECTED_SEARCH,
    UnmatchedTitle
)
from ._messages import (
    why_not_change,
    why_not_delete,
    why_not_send_run
)
from ._requests import EditRequest
from ._preview_schemas import (
    BlockerView,
    PreviewRowView,
    PreviewTotalsView,
    PreviewView,
    SkippedShiftView
)
from ._credential_schemas import (
    CalendarAccessView,
    CalendarCredentialView,
    CredentialView
)
from ._schemas import (
    CalendarView,
    CategoryView,
    ConfigView,
    CredentialTestLimitView,
    EditView,
    EventRoleView,
    EventView,
    JobView,
    LogEntryView,
    MatchView,
    OpportunityView,
    RetentionView,
    RevisionView,
    RunCountsView,
    RunDetailView,
    RunView,
    SentOpportunityView,
    SentShiftView,
    UncollectedEventView,
    UncollectedGroupView,
    UnmatchedTitleView,
    WindowView
)


def _window_view(
        run: Run
) -> WindowView:
    """ Return a run's window, with its exclusive end and its last day.

        The stored end date is exclusive.  Clients display the last day.

        Args:
            run (Run):
                The run whose window is being shown.

        Returns:
            view (WindowView):
                The window, with its last day and its zone.
    """

    return WindowView(
        start=run.window_start,
        end=run.window_end,
        last_day=str(
            date.fromisoformat(run.window_end) - timedelta(days=1)
        ),
        timezone=GCAL_TIMEZONE
    )


def _categories_of(
        calendar: str
) -> List[CategoryView]:
    """ Return the categories a calendar's data model offers.

        Includes every category that can create a shift, and not only
        the categories in a run.

        Does not include the fallback category, or categories with no
        valid need ID, because their events cannot create shifts.

        Args:
            calendar (str):
                Which calendar's model to read.

        Returns:
            categories (List[CategoryView]):
                The categories, in the order the model names them.
    """

    model = get_shifts_info()['calendar'].get(calendar, {})
    categories = []

    for key, category in (model.get('categories') or {}).items():
        need_ids = [
            str(need['id'])
            for need in (category.get('need_ids') or [])
            if str(need.get('id', '')).strip()
        ]

        if not need_ids:
            continue

        categories.append(
            CategoryView(
                key=key,
                label=category.get('description') or key,
                need_ids=need_ids
            )
        )

    return categories


def _by_need_id(
        opportunities: Iterable[Opportunity]
) -> Dict[str, Opportunity]:
    """ Return a run's opportunities, keyed on the need they belong to.

        Args:
            opportunities (Iterable[Opportunity]):
                Every opportunity the run resolved.

        Returns:
            keyed (Dict[str, Opportunity]):
                The opportunities, by need ID.
    """

    return {
        opportunity.need_id: opportunity
        for opportunity in opportunities
    }


def to_job_view(
        job: Job
) -> JobView:
    """ Return a job as a caller sees it.

        Args:
            job (Job):
                The stored job.

        Returns:
            view (JobView):
                The job, shaped for the contract.
    """

    return JobView(
        id=job.id,
        run_id=job.run_id,
        kind=job.kind,
        status=job.status,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
        detail=job.detail
    )


def to_run_view(
        run: Run
) -> RunView:
    """ Return a run as a caller sees it.

        The window's time zone is the calendar's time zone, which can
        differ from the league's.

        Args:
            run (Run):
                The stored run.

        Returns:
            view (RunView):
                The run, shaped for the contract.
    """

    return RunView(
        id=run.id,
        calendar=run.calendar,
        window=_window_view(run=run),
        status=run.status,
        collected_at=run.collected_at,
        sent_at=run.sent_at,
        revised_at=run.revised_at,
        current_revision=run.current_revision,
        counts=RunCountsView(
            events=run.event_count,
            shifts=run.shift_count,
            unmatched=run.unmatched_count,
            uncollected=run.uncollected_count
        ),
        active_job_id=run.active_job_id,
        interrupted_job_id=run.interrupted_job_id,

        # Use the functions that refuse each operation, so that these
        # values match the refusals.
        may_delete=why_not_delete(run=run) is None,
        may_change=why_not_change(run=run) is None,
        may_send=why_not_send_run(run=run) is None
    )


def _to_event_view(
        event: Event,
        repeats: Dict[str, str],
        calendar: str,
        helpers: Helpers
) -> EventView:
    """ Return an event as a caller sees it.

        Args:
            event (Event):
                The stored event.

            repeats (Dict[str, str]):
                The events that repeat other events in the revision.

            calendar (str):
                The run's calendar, which selects the data model
                categories.

            helpers (Helpers):
                Reads the data model.  Create one for each response, and
                not one for each event.

        Returns:
            view (EventView):
                The event, shaped for the contract.
    """

    match = event.match

    return EventView(
        id=event.id,
        title=event.title,
        date=event.date,
        calendar_start=event.calendar_start,
        calendar_end=event.calendar_end,
        calendar_note=event.calendar_note,
        shift_start=event.shift_start,
        shift_end=event.shift_end,
        length_minutes=shift_length(event=event),
        capped_at=capping_maximum(event=event),
        category=event.category,
        match=(
            MatchView(
                kind=match.kind,
                keyword=match.keyword,
                score=match.score
            )
            if match is not None
            else None
        ),
        added_by_hand=event.added_by_hand,
        edited=was_edited(
            event=event,
            calendar=calendar,
            helpers=helpers
        ),
        roles=[
            EventRoleView(
                need_id=role.need_id,
                slots=role.slots,
                edited=role.edited,
                offset_start=role.offset_start,
                offset_end=role.offset_end,
                max_length=role.max_length,
                default_slots=role.default_slots
            )
            for role in event.roles
        ],
        duplicate_of=repeats.get(event.id),
        blocking=blocks_the_run(event=event),
        may_unassign=may_unassign(event=event)
    )


def _to_log_entry_view(
        entry: LogEntry
) -> LogEntryView:
    """ Return one change log entry as a caller sees it.

        Used for a run's full change log, and for an edit's new entries.

        Args:
            entry (LogEntry):
                The stored entry.

        Returns:
            view (LogEntryView):
                The entry, shaped for the contract.
    """

    return LogEntryView(
        id=entry.id,
        revision=entry.revision,
        logged_at=entry.logged_at,
        principal_id=entry.principal_id,
        action=entry.action,
        subject=entry.subject,
        subject_count=entry.subject_count,
        category=entry.category,
        shift_time=entry.shift_time,
        minutes=entry.minutes,
        slots=entry.slots,
        need_id=entry.need_id
    )


def to_detail_view(
        detail: RunDetail
) -> RunDetailView:
    """ Return a run with its events, opportunities, and change log.

        Args:
            detail (RunDetail):
                The run's stored details.

        Returns:
            view (RunDetailView):
                The run in full, shaped for the contract.
    """

    repeats = repeated(events=detail.events)
    helpers = Helpers()

    return RunDetailView(
        **to_run_view(run=detail.run).model_dump(),
        events=[
            _to_event_view(
                event=event,
                repeats=repeats,
                calendar=detail.run.calendar,
                helpers=helpers
            )
            for event in detail.events
        ],
        opportunities=[
            OpportunityView(
                need_id=opportunity.need_id,
                title=opportunity.title,
                url=opportunity.url
            )
            for opportunity in detail.opportunities
        ],
        log=[
            _to_log_entry_view(entry=entry)
            for entry in detail.log
        ]
    )


def to_revision_views(
        run: Run,
        revisions: Sequence[Revision]
) -> List[RevisionView]:
    """ Return a run's revisions as a caller sees them.

        Uses the run's current revision number to mark the current
        revision.

        Args:
            run (Run):
                The stored run.

            revisions (Sequence[Revision]):
                Its revisions, oldest first.

        Returns:
            views (List[RevisionView]):
                The revisions, shaped for the contract.
    """

    return [
        RevisionView(
            number=revision.number,
            created_at=revision.created_at,
            kind=revision.kind,
            source_revision=revision.source_revision,
            changes=revision.change_count,
            current=revision.number == run.current_revision
        )
        for revision in revisions
    ]


def to_sent_views(
        sent: Sequence[SentShift],
        opportunities: Sequence[Opportunity]
) -> List[SentOpportunityView]:
    """ Return what a run created in Amplify, by opportunity.

        Built from the sent record, not the revision.  Opportunities
        are in need ID order, with the earliest shifts first in each.

        Args:
            sent (Sequence[SentShift]):
                The run's sent record.

            opportunities (Sequence[Opportunity]):
                The opportunities the run resolved, for their titles.

        Raises:
            ValueError:
                If a recorded shift's times are not times.

        Returns:
            views (List[SentOpportunityView]):
                One group per opportunity the run created shifts under.
    """

    titles = {
        opportunity.need_id: opportunity.title
        for opportunity in opportunities
    }
    grouped: Dict[str, List[SentShift]] = {}

    for shift in sent:
        grouped.setdefault(shift.need_id, []).append(shift)

    return [
        SentOpportunityView(
            need_id=need_id,
            title=titles.get(need_id),
            shifts=[
                SentShiftView(
                    date=shift.date,
                    shift_start=shift.shift_start,
                    shift_end=shift.shift_end,
                    length_minutes=minutes_between(
                        start=shift.shift_start,
                        end=shift.shift_end
                    ),
                    slots=shift.slots,
                    sent_at=shift.sent_at,
                    sent_by=shift.principal_id
                )
                for shift in sorted(
                    grouped[need_id],
                    key=lambda shift: (
                        shift.date,
                        shift.shift_start,
                        shift.shift_end
                    )
                )
            ]
        )
        for need_id in sorted(grouped)
    ]


def to_uncollected_views(
        uncollected: Sequence[UncollectedEvent],
        in_revision: AbstractSet[str] = frozenset(),
        may_change: bool = True
) -> List[UncollectedGroupView]:
    """ Return the events in a run's window that the run did not
        collect.

        Grouped by reason, in the order of 'UNCOLLECTED_REASONS'.
        Reasons with no events are not included.

        Sets 'addable' to match the events that the API allows a client
        to add.

        An event in the revision is listed, but is not addable.  It
        becomes addable again after a revert to the first revision.

        Args:
            uncollected (Sequence[UncollectedEvent]):
                The events that were not collected, earliest first.

            in_revision (AbstractSet[str]):
                The event IDs in the run's current revision. Defaults to
                an empty set.

            may_change (bool):
                Whether the run may be changed.  Defaults to True.  No
                event is addable when False.

        Returns:
            views (List[UncollectedGroupView]):
                One group for each reason that has events.
    """

    groups = []

    for reason in UNCOLLECTED_REASONS:
        grouped = [
            event for event in uncollected
            if event.reason == reason
        ]

        if not grouped:
            continue

        groups.append(
            UncollectedGroupView(
                reason=reason,
                events=[
                    UncollectedEventView(
                        id=event.id,
                        title=event.title,
                        date=event.date,
                        calendar_start=event.calendar_start,
                        calendar_end=event.calendar_end,
                        calendar_note=event.calendar_note,
                        addable=(
                            may_change
                            and reason == UNCOLLECTED_SEARCH
                            and event.id not in in_revision
                        )
                    )
                    for event in grouped
                ]
            )
        )

    return groups


def previewed(
        events: Sequence[Event],
        opportunities: Sequence[Opportunity],
        existing: AbstractSet[ShiftIdentity]
) -> Preview:
    """ Return the core's preview of a send.

        Use this preview, and not the API response model, to decide
        whether to refuse a send.

        Args:
            events (Sequence[Event]):
                The current revision's events.

            opportunities (Sequence[Opportunity]):
                Every opportunity the run resolved.

            existing (AbstractSet[ShiftIdentity]):
                The shifts already in Amplify.

        Returns:
            preview (Preview):
                The core's preview.
    """

    return preview(
        events=events,
        opportunities=_by_need_id(opportunities=opportunities),
        existing=existing
    )


def to_preview_view(
        events: Sequence[Event],
        opportunities: Sequence[Opportunity],
        existing: AbstractSet[ShiftIdentity]
) -> PreviewView:
    """ Return the preview as an API response.

        'star_pass._preview' calculates the values.

        Args:
            events (Sequence[Event]):
                The current revision's events.

            opportunities (Sequence[Opportunity]):
                Every opportunity the run resolved.

            existing (AbstractSet[ShiftIdentity]):
                The shifts already in Amplify, from
                '_opportunities.shifts_in_amplify'.  Required, because a
                preview without them would count shifts that a send
                skips.

        Returns:
            view (PreviewView):
                The preview, as an API response.
    """

    result = previewed(
        events=events,
        opportunities=opportunities,
        existing=existing
    )

    return PreviewView(
        totals=PreviewTotalsView(
            will_create=result.will_create,
            already_in_amplify=result.already_in_amplify,
            repeated_rows=result.repeated_rows,
            blocking_events=result.blocking_events
        ),
        rows=[
            PreviewRowView(
                need_id=row.need_id,
                title=row.title,
                will_create=row.will_create,
                already_in_amplify=row.already_in_amplify,
                slots=row.slots,
                first_date=row.first_date,
                last_date=row.last_date
            )
            for row in result.rows
        ],
        skipped=[
            SkippedShiftView(
                need_id=shift.need_id,
                date=shift.date,
                shift_start=shift.shift_start,
                shift_end=shift.shift_end
            )
            for shift in result.skipped
        ],
        blockers=[
            BlockerView(
                event_id=blocker.event_id,
                reason=blocker.reason
            )
            for blocker in result.blockers
        ]
    )


def to_edit_view(
        events: Sequence[Event],
        entries: Sequence[LogEntry],
        calendar: str
) -> EditView:
    """ Return a revision after an edit, and what the edit logged.

        Returns every event in the revision, because an edit can change
        values for other events.

        Args:
            events (Sequence[Event]):
                The revision's events as they now are.

            entries (Sequence[LogEntry]):
                The new change log entries.

            calendar (str):
                The run's calendar, used to check whether each event was
                edited.

        Returns:
            view (EditView):
                The revision and the entries, shaped for the contract.
    """

    repeats = repeated(events=events)
    helpers = Helpers()

    return EditView(
        events=[
            _to_event_view(
                event=event,
                repeats=repeats,
                calendar=calendar,
                helpers=helpers
            )
            for event in events
        ],
        log=[_to_log_entry_view(entry=entry) for entry in entries]
    )


def to_operations(
        asked: EditRequest
) -> List[Operation]:
    """ Convert a request's operations to the core's records.

        Args:
            asked (EditRequest):
                The edit request.

        Returns:
            operations (List[Operation]):
                One 'Operation' for each operation in the request, in
                order.
    """

    return [
        Operation(
            op=operation.op,
            event_ids=tuple(operation.event_ids),
            category=operation.category,
            time=operation.time,
            need_id=operation.need_id,
            slots=operation.slots,
            minutes=operation.minutes
        )
        for operation in asked.operations
    ]


def to_config_view(
        credential_test_limit: Optional[CredentialTestLimitView] = None
) -> ConfigView:
    """ Return what the deployment was configured with.

        Uses the service's settings.

        Calendars are sorted by key.

        Args:
            credential_test_limit (CredentialTestLimitView | None,
                    optional):
                How often each credential may be tested, or None
                where testing is not rate-limited.  Defaults to None.

        Returns:
            view (ConfigView):
                The settings, in the API's format.
    """

    return ConfigView(
        timezone=GCAL_TIMEZONE,
        match_threshold=FUZZY_MATCH_THRESHOLD,
        excluded_title_terms=list(GCAL_PREFIX_FILTERS),
        calendars=[
            CalendarView(
                key=key,
                search_terms=list(GCAL_CALENDARS[key]['query_strings']),
                notes=bool(GCAL_CALENDARS[key].get('notes')),
                categories=_categories_of(calendar=key)
            )
            for key in sorted(GCAL_CALENDARS)
        ],
        retention=RetentionView(
            job_log_days=RETENTION_JOB_LOG_DAYS,
            revision_days=RETENTION_REVISION_DAYS,
            unmatched_title_days=RETENTION_UNMATCHED_TITLE_DAYS
        ),
        credential_test_limit=credential_test_limit
    )


def to_credential_view(
        checked: CredentialCheck
) -> CredentialView:
    """ Return the result of an Amplify credential test.

        Args:
            checked (CredentialCheck):
                The test's result.

        Returns:
            view (CredentialView):
                The result, in the API's format.
    """

    return CredentialView(
        working=checked.working,
        last_four=checked.last_four,
        reason=checked.reason
    )


def to_calendar_credential_view(
        checked: CalendarCredentialCheck
) -> CalendarCredentialView:
    """ Return the results of a League Calendar credential test.

        Args:
            checked (CalendarCredentialCheck):
                The result for each calendar.

        Returns:
            view (CalendarCredentialView):
                The results, in the API's format.
    """

    return CalendarCredentialView(
        working=checked.working,
        last_four=checked.last_four,
        reason=checked.reason,
        calendars=[
            CalendarAccessView(
                calendar=access.calendar,
                working=access.working,
                reason=access.reason
            )
            for access in checked.calendars
        ]
    )


def to_unmatched_view(
        unmatched: UnmatchedTitle
) -> UnmatchedTitleView:
    """ Return one title the data model did not match.

        Args:
            unmatched (UnmatchedTitle):
                The title and its sightings, as they are stored.

        Returns:
            view (UnmatchedTitleView):
                The entry a caller is shown, shaped for the contract.
    """

    return UnmatchedTitleView(
        calendar=unmatched.calendar,
        title=unmatched.title,
        times_seen=unmatched.times_seen,
        first_seen=unmatched.first_seen,
        last_seen=unmatched.last_seen
    )


def to_unmatched_title_views(
        unmatched: Sequence[UnmatchedTitle]
) -> List[UnmatchedTitleView]:
    """ Return every title the data model has not matched.

        Args:
            unmatched (Sequence[UnmatchedTitle]):
                The titles, in the order to publish them.

        Returns:
            views (List[UnmatchedTitleView]):
                One entry per title in a calendar.
    """

    return [to_unmatched_view(unmatched=entry) for entry in unmatched]
