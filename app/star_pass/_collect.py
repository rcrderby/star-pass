#!/usr/bin/env python3
""" Collect a date range's League Calendar events into a run.

    Reads the calendar, matches each event to a category, and creates
    its roles. Each event has a role for each need ID.

    Also stores the events that were not collected, and the reason for
    each. Reads the calendar with the search terms, and again without
    them.

    **A collection stops if an event cannot create a correct shift.**
    This includes a shift that ends after midnight, because shift times
    do not include a date, and a category whose need IDs have different
    offsets.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import replace
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

# Imports - Local
from . import _defaults
from ._database import transaction
from ._exceptions import ValidationError
from ._gcal_time import gcal_timezone, resolve_window
from .gcal_data import (
    exclusion_reason,
    GCALData,
    item_times,
    WindowRead
)
from ._building import event_from, opportunity_read
from ._calendar_note import as_text
from ._helpers import CategoryMatch, Helpers
from ._logging import get_logger
from ._wording import counted
from ._shift_timing import role_timings
from ._records import (
    Event,
    Opportunity,
    Run,
    RUN_STATUS_FAILED,
    RUN_STATUS_UNSENT,
    UncollectedEvent,
    UNCOLLECTED_SEARCH
)
from ._reporting import (
    Reporter,
    STEP_MATCH_EVENTS,
    STEP_READ_OPPORTUNITIES,
    STEP_STORE_EVENTS
)
from ._derived import blocks_the_run
from ._repository import (
    EventRepository,
    RevisionRepository,
    RunRepository,
    UncollectedRepository,
    UnmatchedTitleRepository
)

# Constants
ISO_DATE_FORMAT = _defaults.ISO_DATE_FORMAT
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT

# Module logger
logger = get_logger(__name__)


def _read_moment(
        value: Any,
        timezone: ZoneInfo
) -> Optional[datetime]:
    """ Return a time in the league's time zone, or None.

        Args:
            value (Any):
                The calendar's value, which should be an ISO 8601
                datetime.

            timezone (ZoneInfo):
                The time zone to use.

        Returns:
            moment (datetime | None):
                The time in the league's time zone, or None when the
                value is invalid.
    """

    try:
        return datetime.fromisoformat(value).astimezone(timezone)

    except (TypeError, ValueError):
        return None


def _local_moment(
        value: str,
        timezone: ZoneInfo
) -> datetime:
    """ Return a League Calendar time, or raise an error.

        Raises an error for an invalid time. Use '_read_moment' for an
        event that is not collected.

        Args:
            value (str):
                An ISO 8601 date and time from the League Calendar.

            timezone (ZoneInfo):
                The time zone to use.

        Raises:
            ValidationError:
                If the value is not a datetime.

        Returns:
            moment (datetime):
                The same time, in the league's time zone.
    """

    moment = _read_moment(
        value=value,
        timezone=timezone
    )

    if moment is None:
        message = (
            f'The League Calendar returned "{value}". A shift requires '
            'a date and time.'
        )
        logger.error(message)
        raise ValidationError(message)

    return moment


def carries_notes(
        calendar: str
) -> bool:
    """ Return whether a calendar's events have notes.

        Uses the calendar's settings, and not its name.

        Args:
            calendar (str):
                The run's calendar.

        Returns:
            carries (bool):
                Whether to store notes for the calendar's events.
    """

    return bool(
        _defaults.GCAL_CALENDARS.get(calendar, {}).get('notes')
    )


def _note_of(
        item: Dict[str, Any],
        carries: bool
) -> Optional[str]:
    """ Return the League Calendar note to store for an event.

        Args:
            item (Dict[str, Any]):
                A calendar item. Its description may be text, HTML, or
                missing.

            carries (bool):
                Whether the calendar's events have notes.

        Returns:
            note (str | None):
                The note, or None when there is no note.
    """

    if not carries:
        return None

    return as_text(description=item.get('description'))


def _event_from(
        item: Dict[str, Any],
        matched: CategoryMatch,
        timezone: ZoneInfo,
        note: Optional[str]
) -> Event:
    """ Convert a calendar item to an event.

        Uses the same function as adding an event.

        Args:
            item (Dict[str, Any]):
                A filtered calendar item, with a title, a start time,
                and an end time.

            matched (CategoryMatch):
                The category that matches the title.

            timezone (ZoneInfo):
                The time zone of the event's times.

            note (str | None):
                The note, or None when there is no note.

        Raises:
            ValidationError:
                If the item cannot become a correct shift.

        Returns:
            event (Event):
                The event, with a role for each need ID.
    """

    # Add the note here, because 'event_from' calculates only the
    # event's shifts.
    return replace(
        event_from(
            identifier=item['id'],
            title=item['summary'],
            start=_local_moment(
                value=item['start']['dateTime'],
                timezone=timezone
            ),
            end=_local_moment(
                value=item['end']['dateTime'],
                timezone=timezone
            ),
            matched=matched
        ),
        calendar_note=note
    )


def _uncollected_from(
        item: Dict[str, Any],
        reason: str,
        timezone: ZoneInfo,
        note: Optional[str]
) -> UncollectedEvent:
    """ Convert a calendar item to an uncollected event.

        Only the ID and the reason are required. Missing or invalid
        values are None.

        Args:
            item (Dict[str, Any]):
                A League Calendar event that cannot become an event in
                the run.

            reason (str):
                One of '_records.UNCOLLECTED_REASONS'.

            timezone (ZoneInfo):
                The time zone of the event's times.

            note (str | None):
                The note, or None when there is no note. Adding the
                event later uses this note.

        Returns:
            uncollected (UncollectedEvent):
                The uncollected event to store.
    """

    times = item_times(gcal_item=item)
    start = (
        _read_moment(value=times[0], timezone=timezone)
        if times is not None
        else None
    )
    end = (
        _read_moment(value=times[1], timezone=timezone)
        if times is not None
        else None
    )

    return UncollectedEvent(
        id=item['id'],
        reason=reason,
        calendar_note=note,
        title=item.get('summary'),
        # An all-day event has a date and no times.
        date=(
            start.strftime(ISO_DATE_FORMAT)
            if start is not None
            else (item.get('start') or {}).get('date')
        ),
        calendar_start=(
            start.strftime(SIMPLE_TIME_FORMAT)
            if start is not None
            else None
        ),
        calendar_end=(
            end.strftime(SIMPLE_TIME_FORMAT)
            if end is not None
            else None
        )
    )


def _uncollected(
        read: WindowRead,
        timezone: ZoneInfo,
        carries: bool
) -> List[UncollectedEvent]:
    """ Return the events in a date range that the run does not collect.

        An event that is only in the results without search terms has
        the 'search' reason.

        Args:
            read (WindowRead):
                The results of the calendar searches and of reading all
                events.

            timezone (ZoneInfo):
                The time zone of the League Calendar's times.

        Returns:
            uncollected (List[UncollectedEvent]):
                The uncollected events, without duplicates.
    """

    searched = {item['id'] for item in read.searched}
    left_out: Dict[str, UncollectedEvent] = {}

    # 'read.everything' includes the search results, so compare the
    # event IDs.
    for item in read.everything:
        identifier = item['id']

        if identifier in left_out:
            continue

        reason = exclusion_reason(gcal_item=item)

        if reason is None and identifier in searched:
            continue

        left_out[identifier] = _uncollected_from(
            item=item,
            reason=reason if reason is not None else UNCOLLECTED_SEARCH,
            timezone=timezone,
            note=_note_of(item=item, carries=carries)
        )

    return list(left_out.values())


def _window_contents(
        run: Run,
        timezone: ZoneInfo,
        reporter: Reporter
) -> Tuple[List[Dict[str, Any]], List[UncollectedEvent]]:
    """ Return a date range's collected and uncollected events.

        Searches the calendar for each search term, and removes
        duplicate events.

        Uses the same results for the uncollected events.

        Args:
            run (Run):
                The run, which has the calendar and the dates.

            timezone (ZoneInfo):
                The time zone of the League Calendar's times.

            reporter (Reporter):
                Reports the progress.

        Raises:
            ConfigurationError:
                If the calendar is not one the deployment configured.

            UpstreamError:
                If the calendar cannot be read.

            ValueError:
                If the run's date range cannot be resolved.

        Returns:
            contents (Tuple[List[Dict[str, Any]], List[UncollectedEvent]]):
                The collected events and the uncollected events, without
                duplicates.
    """

    calendar = GCALData(
        gcal_name=run.calendar,
        reporter=reporter
    )
    window_start, window_end = resolve_window(
        start=run.window_start,
        end=run.window_end,
        start_name='The first day',
        end_name='the last day'
    )
    read = calendar.read_window(
        timeMin=window_start,
        timeMax=window_end
    )
    filtered = calendar.filter_gcal_items(gcal_shift_data=read.searched)
    seen: Dict[str, Dict[str, Any]] = {}

    for item in filtered:
        seen.setdefault(item['id'], item)

    return (
        list(seen.values()),
        _uncollected(
            read=read,
            timezone=timezone,
            carries=carries_notes(calendar=run.calendar)
        )
    )


def _collected(
        items: Sequence[Dict[str, Any]],
        run: Run,
        timezone: ZoneInfo,
        helpers: Helpers,
        reporter: Reporter
) -> Tuple[List[Event], List[Opportunity]]:
    """ Return a run's events and opportunities.

        Reads the opportunities' titles from Amplify.

        Args:
            items (Sequence[Dict[str, Any]]):
                The League Calendar events to convert.

            run (Run):
                The run, which has the calendar to use for matches.

            timezone (ZoneInfo):
                The time zone of the League Calendar's times.

            helpers (Helpers):
                Sends the requests to Amplify.

            reporter (Reporter):
                Reports the progress.

        Raises:
            ValidationError:
                If an event cannot become a correct shift.

            UpstreamError:
                If an opportunity cannot be read.

        Returns:
            collected (Tuple[List[Event], List[Opportunity]]):
                The events, and the opportunity for each of their need
                IDs.
    """

    reporter.step_started(step=STEP_MATCH_EVENTS)

    events = []
    need_ids = set()
    carries = carries_notes(calendar=run.calendar)

    for item in items:
        matched = helpers.match_shift_info(
            gcal_name=run.calendar,
            need_name=item['summary']
        )
        events.append(
            _event_from(
                item=item,
                matched=matched,
                timezone=timezone,
                note=_note_of(item=item, carries=carries)
            )
        )

        # Add only the need IDs, because each role has its own timing.
        need_ids.update(
            role.need_id
            for role in role_timings(
                matched=matched,
                title=item['summary']
            )
        )

    reporter.step_finished()
    reporter.step_started(step=STEP_READ_OPPORTUNITIES)

    opportunities = [
        opportunity_read(helpers=helpers, need_id=need_id)
        for need_id in sorted(need_ids)
    ]

    reporter.step_finished()

    return events, opportunities


def collect(
        connection: sqlite3.Connection,
        run_id: str,
        reporter: Reporter,
        principal_id: str
) -> Run:
    """ Collect events into a run from its calendar.

        Requires an existing run, so that a job can be created for the
        collection.

        Adds a revision with the calendar's current events. Earlier
        revisions do not change.

        Writes the results in one transaction.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The ID of the run to collect events into.

            reporter (Reporter):
                Reports the progress.

            principal_id (str):
                Who started the collection, to record with unmatched
                titles.

        Raises:
            ValidationError:
                If there is no such run, or an event cannot create a
                correct shift.

            ConfigurationError:
                If the run's calendar is not configured.

            UpstreamError:
                If the calendar or an opportunity cannot be read.

        Returns:
            run (Run):
                The run, with its new revision.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        message = f'There is no run with the ID "{run_id}".'
        logger.error(message)
        raise ValidationError(message)

    # Catch every exception, so that the run's status does not stay
    # 'collecting'. Then raise the exception again.
    try:
        return _into(
            connection=connection,
            run=run,
            reporter=reporter,
            principal_id=principal_id
        )
    except BaseException:  # pylint: disable=broad-except
        runs.set_status(run_id=run.id, status=_after_failing(run=run))
        raise


def _after_failing(
        run: Run
) -> str:
    """ Return the run's status after a failed collection.

        The run's status is already 'collecting', so use its current
        revision to select the new status.

        A run with no revisions becomes 'failed'. Any other run becomes
        'unsent', because a run that sent shifts cannot be collected
        again.

        Args:
            run (Run):
                The run before this collection started.

        Returns:
            status (str):
                'unsent' if the run has a revision, or 'failed' if it
                does not.
    """

    if run.current_revision == 0:
        return RUN_STATUS_FAILED

    return RUN_STATUS_UNSENT


def _into(
        connection: sqlite3.Connection,
        run: Run,
        reporter: Reporter,
        principal_id: str
) -> Run:
    """ Collect the run's events, and save the results.

        'collect' updates the status if this function raises an
        exception.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run (Run):
                The run to collect events into.

            reporter (Reporter):
                Reports the progress.

            principal_id (str):
                Who started the collection.

        Raises:
            ValidationError:
                If an event cannot become a correct shift.

            ConfigurationError:
                If the run's calendar is not configured.

            UpstreamError:
                If the calendar or an opportunity cannot be read.

        Returns:
            run (Run):
                The run.
    """

    runs = RunRepository(connection=connection)
    run_id = run.id
    timezone = gcal_timezone()
    items, uncollected = _window_contents(
        run=run,
        timezone=timezone,
        reporter=reporter
    )
    events, opportunities = _collected(
        items=items,
        run=run,
        timezone=timezone,
        helpers=Helpers(),
        reporter=reporter
    )

    reporter.step_started(step=STEP_STORE_EVENTS)

    with transaction(connection=connection):
        # Do not copy the previous events, because the calendar may no
        # longer have them.
        revision = RevisionRepository(connection=connection).create(
            run_id=run_id,
            replacing=True
        )
        EventRepository(connection=connection).add_all(
            run_id=run_id,
            revision=revision.number,
            events=events
        )
        runs.set_opportunities(
            run_id=run_id,
            opportunities=opportunities
        )
        UncollectedRepository(connection=connection).replace(
            run_id=run_id,
            uncollected=uncollected
        )
        _record_unmatched(
            connection=connection,
            run=run,
            events=events,
            principal_id=principal_id
        )
        runs.set_status(
            run_id=run_id,
            status=RUN_STATUS_UNSENT
        )

    reporter.step_finished()

    message = (
        f'Collected {counted(count=len(events), noun="event")} into '
        f'run ID {run_id} '
        f'from the "{run.calendar}" calendar'
    )
    logger.info(message)

    return runs.get(run_id=run_id)


def _record_unmatched(
        connection: sqlite3.Connection,
        run: Run,
        events: Sequence[Event],
        principal_id: str
) -> None:
    """ Record the date range's titles that do not match the data model.

        An unmatched event has no roles and blocks the run. The log
        keeps its title for use in updating the data model.

        Records each title once for a run.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run (Run):
                The run, which has the titles' calendar.

            events (Sequence[Event]):
                The collected events.

            principal_id (str):
                Who started the collection.

        Raises:
            UpstreamError:
                If a title cannot be recorded.

        Returns:
            None.
    """

    unmatched = UnmatchedTitleRepository(connection=connection)

    for title in sorted({
        event.title for event in events if blocks_the_run(event=event)
    }):
        unmatched.record(
            calendar=run.calendar,
            title=title,
            run_id=run.id,
            principal_id=principal_id
        )

    return None
