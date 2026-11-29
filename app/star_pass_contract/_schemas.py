#!/usr/bin/env python3
""" The API's response models.

    The request models are in '_requests', which imports its base model
    from this module.

    These models are separate from the core's records, so the API and
    the database can change separately.

    Field names are camel case in JSON and snake case in Python.  The
    alias generator converts them.
"""

# Imports - Python Standard Library
from typing import List, Optional

# Imports - Third-Party
from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

# Imports - Local
from star_pass._records import (
    JOB_KINDS,
    JOB_STATUSES,
    MATCH_KIND_FUZZY,
    MATCH_KIND_KEYWORD,
    REVISION_KINDS,
    RUN_STATUSES,
    UNCOLLECTED_REASONS
)


# The header for idempotency keys.  The API service and the command line
# client's local mode both use it.
IDEMPOTENCY_KEY_HEADER = 'Idempotency-Key'


class ApiModel(BaseModel):
    """ The base every shape the service publishes is built on. """

    model_config = ConfigDict(
        alias_generator=to_camel,
        # Accepts both names for a field.  Responses use the alias.
        populate_by_name=True
    )


class JobView(ApiModel):
    """ A job that collects or sends a run. """

    id: str = Field(
        description="The job's ID."
    )
    run_id: str = Field(
        description="The ID of the job's run."
    )
    kind: str = Field(
        description=f"The kind of job: {', '.join(JOB_KINDS)}."
    )
    status: str = Field(
        description=(
            f'Where it is: {", ".join(JOB_STATUSES)}. `interrupted` '
            'means the process running the job stopped before the job '
            'ended. You may resume an interrupted job with `POST '
            '/v1/jobs/{job_id}/resume`.'
        )
    )
    created_at: str = Field(
        description='When the job was created, as an ISO 8601 UTC time.'
    )
    started_at: str | None = Field(
        default=None,
        description='When the job started, or null while it is queued.'
    )
    finished_at: str | None = Field(
        default=None,
        description='When the job ended, or null if it has not ended.'
    )
    detail: str | None = Field(
        default=None,
        description=(
            'Why the job failed, when a user can correct the problem. For '
            'an unexpected failure, the reason is in the service log.'
        )
    )


class WindowView(ApiModel):
    """ A run's date range and time zone. """

    start: str = Field(
        description='The first day of the date range, as an ISO date.'
    )
    end: str = Field(
        description=(
            'The day after the last day of the date range, as an ISO '
            'date. A one-day date range is two consecutive dates. The '
            'service stores, sends, and compares this value. `lastDay` is '
            'the last day in the same date range.'
        )
    )
    last_day: str = Field(
        description=(
            'The last day of the date range, as an ISO date: the day '
            'before `end`. Clients display this value.'
        )
    )
    timezone: str = Field(
        description=(
            'The time zone of the two dates, which is the configured time '
            'zone. Clients display the dates in this time zone.'
        )
    )


class RunCountsView(ApiModel):
    """ The current revision's counts. """

    events: int = Field(
        description='Events in the current revision.'
    )
    shifts: int = Field(
        description=(
            'Shifts a send would create, one for each opportunity of each '
            'event. An event with skating and non-skating officials '
            'creates two shifts.'
        )
    )
    unmatched: int = Field(
        description=(
            'Events that would create no shift. These events block the '
            'send. An event has no opportunity when its title matches no '
            'category, or its category has no need ID.'
        )
    )
    uncollected: int = Field(
        description=(
            "Events in the run's date range that are not in the run. This "
            'count is for the run, not the current revision. Editing '
            'events does not change it.'
        )
    )


class RunView(ApiModel):
    """ A run: one collection of League Calendar events. """

    id: str = Field(
        description="The run's ID."
    )
    calendar: str = Field(
        description="The key of the run's calendar."
    )
    window: WindowView = Field(
        description="The run's date range."
    )
    status: str = Field(
        description=f'Where the run is: {", ".join(RUN_STATUSES)}.'
    )
    collected_at: str = Field(
        description='When the run was collected, as an ISO 8601 UTC time.'
    )
    sent_at: str | None = Field(
        default=None,
        description=(
            "When a send last updated the run's status, as an ISO 8601 "
            'UTC time, or null if no send has updated it. A run may be '
            'sent with no new shifts, when Amplify already has all of '
            'them.'
        )
    )
    revised_at: str = Field(
        description=(
            'When the run last changed, as an ISO 8601 UTC time. For a '
            'run with no changes, the time it was collected.'
        )
    )
    current_revision: int = Field(
        description=(
            'The number of the revision being edited, or 0 when the run '
            'has no revisions.'
        )
    )
    counts: RunCountsView = Field(
        description='The current revision\'s counts.'
    )
    active_job_id: str | None = Field(
        default=None,
        description=(
            "The ID of the run's active job, or null. To follow it, read "
            'the job or its event stream.'
        )
    )
    interrupted_job_id: str | None = Field(
        default=None,
        description=(
            "The ID of the run's most recent job when it was interrupted, "
            'or null. A job is interrupted when the process running it '
            'stops before the job ends. You may resume it with `POST '
            '/v1/jobs/{job_id}/resume`.'
        )
    )
    may_delete: bool = Field(
        description=(
            'Whether you may delete the run. False while the run is '
            'collecting events or sending shifts to Amplify, and after it '
            'sent shifts to Amplify.'
        )
    )
    may_change: bool = Field(
        description=(
            'Whether you may change the run: edit or add events, save a '
            'revision, or revert to one. False after any of its shifts '
            'were sent to Amplify.'
        )
    )
    may_send: bool = Field(
        description=(
            "Whether the run's status allows a send. False while the run "
            'has an active job or is collecting events, after its '
            'collection failed, and after it was fully sent. True for a '
            'partly sent run. The preview reports the events that block a '
            'send.'
        )
    )


class MatchView(ApiModel):
    """ How an event's title was matched to a category. """

    kind: str = Field(
        description=(
            f'How the title matched: "{MATCH_KIND_KEYWORD}" when it '
            'contains all of the words in an alias, or '
            f'"{MATCH_KIND_FUZZY}" when it is similar to one.'
        )
    )
    keyword: str | None = Field(
        default=None,
        description='The alias that matched, or null for a fuzzy match.'
    )
    score: int | None = Field(
        default=None,
        description=(
            'The similarity score from 0 to 100, or null for a keyword match.'
        )
    )


class EventRoleView(ApiModel):
    """ One opportunity an event creates a shift for, and the shift's
        timing. Two events may create shifts for the same opportunity
        with different offsets.
    """

    need_id: str = Field(
        description='The Amplify need ID for the shift.'
    )
    slots: int = Field(
        description='The volunteer count.'
    )
    edited: bool = Field(
        description=(
            'Whether a user changed the volunteer count from `defaultSlots`.'
        )
    )
    offset_start: int = Field(
        description=(
            "The number of minutes added to the event's start time to set "
            "the shift's start time."
        )
    )
    offset_end: int = Field(
        description=(
            "The number of minutes added to the event's end time to set "
            "the shift's end time."
        )
    )
    max_length: int | None = Field(
        default=None,
        description=(
            'The maximum length of a shift in minutes, or null when the '
            'opportunity has no maximum.'
        )
    )
    default_slots: int = Field(
        description=(
            "The category's volunteer count, before any edits."
        )
    )


class EventView(ApiModel):
    """ One event in the current revision. """

    id: str = Field(
        description="The event's ID, which is unique in the revision."
    )
    title: str = Field(
        description=(
            "The event's title, exactly as it is in the League Calendar."
        )
    )
    date: str = Field(
        description="The event's date, as an ISO date."
    )
    calendar_start: str = Field(
        description=(
            "The event's start time in the League Calendar, in the run's "
            'time zone.'
        )
    )
    calendar_end: str = Field(
        description=(
            "The event's end time in the League Calendar, in the run's "
            'time zone.'
        )
    )
    calendar_note: str | None = Field(
        default=None,
        description=(
            "The event's League Calendar description as text, or null "
            'when the calendar does not keep descriptions or the event '
            'has none. HTML is converted to text. The maximum length is '
            '1,000 characters. An event collected before schema version '
            '11 has no description until its run is collected again.'
        ),
        examples=['Doors at 6 PM, Game at 7 PM']
    )
    shift_start: str = Field(
        description=(
            "The shift's start time: the event's start time plus the "
            "opportunity's offset."
        )
    )
    shift_end: str = Field(
        description="The shift's end time."
    )
    length_minutes: int = Field(
        description=(
            'The shift\'s length in minutes, as sent to Amplify. A '
            'length of 0 or less means the shift ends before it '
            'starts, and blocks the send.'
        )
    )
    capped_at: int | None = Field(
        default=None,
        description=(
            'The opportunity\'s maximum length, when it shortened this '
            'shift, and null otherwise.'
        )
    )
    category: str | None = Field(
        default=None,
        description=(
            'The data model category the title matched, or null when it '
            'matched none.'
        )
    )
    match: MatchView | None = Field(
        default=None,
        description=(
            'How the title matched its category, or null for a '
            'manually added event or a title with no match. Stored at '
            'collection.'
        )
    )
    added_by_hand: bool = Field(
        description=(
            'Whether the event was manually added from the uncollected '
            'list.'
        )
    )
    edited: bool = Field(
        description=(
            'Whether an undo would change this event. True when its shift '
            'times differ from its League Calendar times plus the '
            "category's offsets, or when a user changed a volunteer "
            'count. False when the undo would be refused, such as when '
            "the data model does not have the event's category."
        )
    )
    roles: List[EventRoleView] = Field(
        description='The opportunities this event creates shifts for.'
    )
    duplicate_of: str | None = Field(
        default=None,
        description=(
            'The ID of an earlier event in this revision that would '
            'create the same shift, or null. The same shift has the same '
            'need ID, date, start time, and end time. Two events at the '
            'same time with different opportunities are two shifts.'
        )
    )
    blocking: bool = Field(
        description=(
            'Whether this event blocks the send. True when the event '
            'has no opportunity.'
        )
    )
    may_unassign: bool = Field(
        description=(
            "Whether you may remove the event's opportunity. True only "
            "when the event's title matched no category at collection. To "
            'create no shift for a matched event, remove it from the run.'
        )
    )


class OpportunityView(ApiModel):
    """ An Amplify opportunity a run creates shifts for, as Amplify
        describes it. Each event's role sets the shift's timing.
    """

    need_id: str = Field(
        description='The Amplify need ID.'
    )
    title: str = Field(
        description="The opportunity's title in Amplify."
    )
    url: str = Field(
        description="The opportunity's public URL."
    )


class LogEntryView(ApiModel):
    """ One line of a run's change log. """

    id: int = Field(
        description=(
            "The entry's ID. Later entries have higher IDs."
        )
    )
    revision: int = Field(
        description='The current revision when the change was made.'
    )
    logged_at: str = Field(
        description='When the change was made, as an ISO 8601 UTC time.'
    )
    principal_id: str = Field(
        description=(
            'The ID of the user who made the change. All API users have '
            'the same ID.'
        )
    )
    action: str = Field(
        description=(
            'The action: one of the edit operations, or `added` for an '
            'event added from the uncollected list. Each client has its '
            'own text for the action.'
        ),
        examples=['set_category']
    )
    subject: str | None = Field(
        default=None,
        description=(
            'The title of the changed event, or null when the action '
            'changed more than one event. Use this with `subjectCount`.'
        ),
        examples=['Adult Scrimmages']
    )
    subject_count: int = Field(
        description='The number of events the action changed.',
        examples=[1]
    )
    category: str | None = Field(
        default=None,
        description=(
            'The category key that `set_category` set, or null for other '
            "actions. `GET /v1/config` lists each category's label."
        ),
        examples=['junior_scrimmage']
    )
    shift_time: str | None = Field(
        default=None,
        description=(
            'The time that `set_start` or `set_end` set, as `HH:MM` in '
            "the league's time zone, or null for other actions."
        ),
        examples=['18:15']
    )
    minutes: int | None = Field(
        default=None,
        description=(
            'The number of minutes that `nudge` moved the shifts, or null '
            'for other actions. A negative number moved them earlier.'
        ),
        examples=[-15]
    )
    slots: int | None = Field(
        default=None,
        description=(
            'The volunteer count that `set_slots` set, or null for other '
            'actions.'
        ),
        examples=[4]
    )
    need_id: str | None = Field(
        default=None,
        description=(
            'The need ID that `set_slots` changed, or null for other actions.'
        ),
        examples=['905196']
    )


class RunDetailView(RunView):
    """ A run with its events, opportunities, and change log, read
        together.
    """

    events: List[EventView] = Field(
        description=(
            'The current revision\'s events, by date and start time.'
        )
    )
    opportunities: List[OpportunityView] = Field(
        description=(
            'Amplify titles for every need ID in the run, read when '
            'the run was collected.'
        )
    )
    log: List[LogEntryView] = Field(
        description='Every change made to the run, oldest to newest.'
    )


class SentShiftView(ApiModel):
    """ One shift a run created in Amplify. """

    date: str = Field(
        description="The shift's date, as an ISO date."
    )
    shift_start: str = Field(
        description="The shift's start time, as sent to Amplify."
    )
    shift_end: str = Field(
        description="The shift's end time, as sent to Amplify."
    )
    length_minutes: int = Field(
        description='The shift\'s length in minutes, as sent to Amplify.'
    )
    slots: int | None = Field(
        default=None,
        description=(
            'The volunteer count sent with the shift, or null when it was '
            'not recorded.'
        )
    )
    sent_at: str = Field(
        description=(
            'When the shift was created in Amplify, as an ISO 8601 UTC time.'
        )
    )
    sent_by: str = Field(
        description='The ID of the user who sent the shift.'
    )


class SentOpportunityView(ApiModel):
    """ The shifts a run created under one Amplify opportunity. """

    need_id: str = Field(
        description='The Amplify need ID for the shifts.'
    )
    title: str | None = Field(
        default=None,
        description=(
            'The opportunity\'s title, or null when the run does not '
            'have one.'
        )
    )
    shifts: List[SentShiftView] = Field(
        description='The shifts, earliest first.'
    )


class RevisionView(ApiModel):
    """ One numbered version of a run's events. """

    number: int = Field(
        description="The revision's number, which starts at 1."
    )
    created_at: str = Field(
        description='When the revision was created, as an ISO 8601 UTC time.'
    )
    kind: str = Field(
        description=(
            f"How the revision was created: {', '.join(REVISION_KINDS)}. "
            'Each client has its own text for the kind.'
        ),
        examples=['reverted']
    )
    source_revision: int | None = Field(
        default=None,
        description=(
            'The revision this one copies, after a save or a revert. Null '
            'for a revision that a collection created.'
        ),
        examples=[1]
    )
    changes: int = Field(
        description=(
            'The number of changes made while this revision was current.'
        )
    )
    current: bool = Field(
        description=(
            'Whether this is the revision being edited. A run has one '
            'current revision, the latest. Earlier revisions do not '
            'change.'
        )
    )


class UncollectedEventView(ApiModel):
    """ One event in the run's date range that is not in the run. """

    id: str = Field(
        description=(
            "The event's League Calendar ID. The event keeps this ID when "
            'it is added to the run.'
        )
    )
    title: str | None = Field(
        default=None,
        description="The event's title, or null when it has none."
    )
    date: str | None = Field(
        default=None,
        description=(
            "The event's date as an ISO date, in the run's time zone, or "
            "null when the League Calendar's value is not a valid date."
        )
    )
    calendar_start: str | None = Field(
        default=None,
        description=(
            "The event's start time in the League Calendar, or null for "
            'an all-day event.'
        )
    )
    calendar_end: str | None = Field(
        default=None,
        description=(
            "The event's end time in the League Calendar, or null for an "
            'all-day event.'
        )
    )
    calendar_note: str | None = Field(
        default=None,
        description=(
            "The event's League Calendar description as text, or null "
            'when the calendar does not keep descriptions or the event '
            'has none. The event keeps this description when it is added '
            'to the run.'
        ),
        examples=['Doors at 6 PM, Game at 7 PM']
    )
    addable: bool = Field(
        description=(
            'Whether you may add this event to the run. True for an event '
            'with the `search` reason until it is added.\n\n'
            'An added event remains in this list, but you may not add it '
            'again. Reverting to revision 1 removes added events, and you '
            'may then add them again.\n\n'
            'You may not add events to a run that sent shifts to Amplify.'
        )
    )


class UncollectedGroupView(ApiModel):
    """ The uncollected events in a run's date range, grouped by reason. """

    reason: str = Field(
        description=(
            'Why these events were not collected: '
            f'{", ".join(UNCOLLECTED_REASONS)}. `search` means no '
            'search term returned the event. Only events with this '
            'reason may be added to the run. The other reasons '
            'describe events that cannot become a correct shift.'
        )
    )
    events: List[UncollectedEventView] = Field(
        description='The events with this reason, earliest first.'
    )


class EditView(ApiModel):
    """ The revision after an edit, and the change log entries the edit
        added.
    """

    events: List[EventView] = Field(
        description=(
            'Every event in the revision, in stored order, including '
            'events that did not change.'
        )
    )
    log: List[LogEntryView] = Field(
        description=(
            'The new change log entries, one for each operation.'
        )
    )


# Models for the service's configuration.
class CategoryView(ApiModel):
    """ One data model category a calendar offers.

        A reviewer chooses from these to assign an event's opportunity.
        An edit sends the category's key. The label is the data model's
        name for the category. Clients display the Amplify titles for
        its need IDs.
    """

    key: str = Field(
        description=(
            "The category's key, which `set_category` uses."
        ),
        examples=['adult_game']
    )
    label: str = Field(
        description=(
            'The category\'s name in the data model. This is not an '
            'Amplify opportunity title. One category may create shifts '
            'for more than one opportunity.'
        ),
        examples=['Adult Games']
    )
    need_ids: List[str] = Field(
        description=(
            "The category's Amplify need IDs. Each event creates one "
            'shift for each need ID. An event with skating and '
            'non-skating officials creates two shifts. More than one '
            'category may have the same need ID.'
        ),
        examples=[['879609', '879610']]
    )


class CalendarView(ApiModel):
    """ One calendar a run may be collected from. """

    key: str = Field(
        description=(
            "The calendar's key, which collection requests use."
        ),
        examples=['practices']
    )
    search_terms: List[str] = Field(
        description=(
            'The search terms for this calendar. Each one is a separate '
            'League Calendar request. A calendar with no search terms has '
            'one empty term, `""`, which collects all events in the date '
            'range. In a calendar with search terms, events that do not '
            'match a search term are uncollected, with the `search` '
            'reason.'
        ),
        examples=[['officials', 'scrimmage']]
    )
    notes: bool = Field(
        description=(
            "Whether this calendar's event descriptions are kept. When "
            'true, each event has a `calendarNote`, which is null for an '
            'event with no description. When false, `calendarNote` is '
            'null for every event.'
        ),
        examples=[True]
    )
    categories: List[CategoryView] = Field(
        description=(
            'The categories that `set_category` may use for this '
            'calendar. The category for events with no match is not '
            'included.'
        )
    )


class UnmatchedTitleView(ApiModel):
    """ A title the data model did not match, and how often it was seen. """

    calendar: str = Field(
        description='The key of the calendar that has this title.',
        examples=['events']
    )
    title: str = Field(
        description='The title, exactly as it is in the League Calendar.',
        examples=['Jet City vs Cherry City']
    )
    times_seen: int = Field(
        description=(
            'The number of runs the title appeared in, plus manually '
            'recorded sightings. A run counts each title once, no matter '
            'how many events have the title or how many times the run is '
            'collected again.'
        ),
        examples=[3]
    )
    first_seen: str = Field(
        description='When the title was first seen, as an ISO 8601 UTC time.',
        examples=['2026-08-01T17:04:11Z']
    )
    last_seen: str = Field(
        description='When the title was last seen, as an ISO 8601 UTC time.',
        examples=['2026-09-01T16:58:02Z']
    )


class RetentionView(ApiModel):
    """ How long the service retains each type of run data. """

    job_log_days: int = Field(
        description=(
            "How long a job's event log is retained after the job "
            'finishes. The job itself remains.'
        ),
        examples=[90]
    )
    revision_days: int = Field(
        description=(
            'How long revisions are retained after a run was last '
            'changed. The first revision and the current revision remain.'
        ),
        examples=[90]
    )
    unmatched_title_days: int = Field(
        description=(
            'How long an unmatched title is retained after it was last '
            'seen. A title is also removed after the data model '
            'matches it.'
        ),
        examples=[365]
    )


class CredentialTestLimitView(ApiModel):
    """ How often each credential may be tested. """

    attempts: int = Field(
        description=(
            'The number of tests each caller may run in `windowSeconds`.'
        ),
        examples=[5]
    )
    window_seconds: int = Field(
        description='The length of the rate limit period, in seconds.',
        examples=[60]
    )


class ConfigView(ApiModel):
    """ The settings the service read from its environment at startup. """

    timezone: str = Field(
        description=(
            'The IANA time zone for dates with no UTC offset. Clients '
            'display dates in this time zone.'
        ),
        examples=['America/Los_Angeles']
    )
    match_threshold: int = Field(
        description=(
            'The lowest similarity score, from 0 to 100, for a match. '
            'When a title contains no alias, the alias with the '
            'highest score matches if its score is at least this '
            'value. A title with no match has no opportunity, and '
            'blocks the send.'
        ),
        examples=[80]
    )
    excluded_title_terms: List[str] = Field(
        description=(
            'Filtered terms. An event whose title contains a filtered '
            'term is not collected. It is uncollected with the '
            '`excluded` reason, and may not be added to a run.'
        ),
        examples=[['canceled', 'cancelled']]
    )
    calendars: List[CalendarView] = Field(
        description=(
            'The calendars you may collect a run from, by key. Their IDs '
            'are not included.'
        )
    )
    retention: RetentionView = Field(
        description=(
            'How long the service retains each type of run data. Shifts '
            'sent to Amplify are not included, because they are retained '
            'indefinitely to prevent duplicate shifts.'
        )
    )
    credential_test_limit: Optional[CredentialTestLimitView] = Field(
        default=None,
        description=(
            'The rate limit for each credential test, or null when there '
            'is none.'
        )
    )
