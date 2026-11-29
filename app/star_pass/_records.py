#!/usr/bin/env python3
""" The records that the repositories store and return.

    The records that the repositories read and write.

    Records are read-only. To change stored data, use a repository.

    Some fields are calculated when a record is read, and are not
    stored.
"""
# Records do not have methods, so the attribute limit does not apply.
# pylint: disable=too-many-instance-attributes

# Imports - Python Standard Library
from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

# The fields that identify a shift: need ID, date, start time, and end
# time. Used to prevent duplicate shifts.
#
# The sent shift records and '_derived' both use this type.
ShiftIdentity = Tuple[str, str, str, str]

# A run's statuses. A new run is 'collecting', and then 'unsent',
# 'partly_sent', and 'sent'. A run is 'partly_sent' when a send stops
# before it finishes.
#
# A run is 'failed' if its **first** collection fails. It cannot be
# sent, but it can be collected again. If a later collection fails, the
# run is 'unsent'.
RUN_STATUS_COLLECTING = 'collecting'
RUN_STATUS_UNSENT = 'unsent'
RUN_STATUS_PARTLY_SENT = 'partly_sent'
RUN_STATUS_SENT = 'sent'
RUN_STATUS_FAILED = 'failed'
RUN_STATUSES = (
    RUN_STATUS_COLLECTING,
    RUN_STATUS_UNSENT,
    RUN_STATUS_PARTLY_SENT,
    RUN_STATUS_SENT,
    RUN_STATUS_FAILED
)

# How a title matches: all of an alias's words are in the title, or a
# fuzzy match.
MATCH_KIND_KEYWORD = 'keyword'
MATCH_KIND_FUZZY = 'fuzzy'
# All kinds of match. Tests check that clients have text for each one.
MATCH_KINDS = (
    MATCH_KIND_KEYWORD,
    MATCH_KIND_FUZZY
)


@dataclass(frozen=True)
class Run:
    """ A run, which contains the events from one calendar and date
        range.

        Attributes:
            id (str):
                The run's ID, created by the service.

            calendar (str):
                The key of the run's calendar.

            window_start (str):
                The first day in the date range, as an ISO date in the
                league's time zone.

            window_end (str):
                The day after the date range's last day, as an ISO date
                in the league's time zone.

            status (str):
                One of 'RUN_STATUSES'.

            collected_at (str):
                When the run was created, as an ISO 8601 UTC time.

            sent_at (str, optional):
                The time of the latest update from a send, or None if
                the run has not sent shifts.

            current_revision (int):
                The current revision's number, or 0 if there are no
                revisions. Calculated from the run's revisions.

            revised_at (str):
                The time of the run's latest activity, as an ISO 8601
                UTC timestamp. Calculated from its collection,
                revisions, and change log.

            event_count (int):
                The number of events in the current revision.
                Calculated.

            shift_count (int):
                The number of roles in the current revision. Calculated.

            unmatched_count (int):
                The number of events in the current revision with no
                roles. Calculated. A run with any of these events
                cannot be sent.

            uncollected_count (int):
                The number of uncollected events. Calculated.

            active_job_id (str, optional):
                The active job's ID, or None. Calculated.

            interrupted_job_id (str, optional):
                The ID of the run's latest job if it was interrupted, or
                None. Calculated. Earlier jobs are not included.
    """

    id: str
    calendar: str
    window_start: str
    window_end: str
    status: str
    collected_at: str
    sent_at: Optional[str]
    current_revision: int
    revised_at: str
    event_count: int
    shift_count: int
    unmatched_count: int
    uncollected_count: int
    active_job_id: Optional[str]
    interrupted_job_id: Optional[str]


@dataclass(frozen=True)
class Revision:
    """ A numbered version of a run's events.

        Only the current revision can change. Reverting adds a copy of
        an earlier revision.

        Attributes:
            run_id (str):
                The run's ID.

            number (int):
                The revision's number, which starts at 1.

            created_at (str):
                The time it was created, as an ISO 8601 UTC timestamp.

            kind (str):
                The kind of revision, one of 'REVISION_KINDS'.

            source_revision (int, optional):
                The source revision's number, or None for a revision
                from a collection.

            change_count (int):
                The number of changes in the revision. Calculated from
                the change log.
    """

    run_id: str
    number: int
    created_at: str
    kind: str
    source_revision: Optional[int]
    change_count: int


@dataclass(frozen=True)
class Opportunity:
    """ An Amplify opportunity for a run's shifts.

        Stored with the run during a collection.

        Does not include shift timing, which is part of each role.

        Attributes:
            need_id (str):
                The Amplify need ID.

            title (str):
                The opportunity's title in Amplify.

            url (str):
                The opportunity's public URL.
    """

    need_id: str
    title: str
    url: str


@dataclass(frozen=True)
class Match:
    """ How an event's title matched a category.

        Stored with the event, because the data model can change.

        Attributes:
            kind (str):
                'MATCH_KIND_KEYWORD' or 'MATCH_KIND_FUZZY'.

            keyword (str, optional):
                The alias that matched, or None for a fuzzy match.

            score (int, optional):
                The fuzzy match score from 0 to 100, or None for a
                keyword match.
    """

    kind: str
    keyword: Optional[str] = None
    score: Optional[int] = None


@dataclass(frozen=True)
class EventRole:
    """ One of an event's opportunities, and the settings for its shift.

        Each role creates a shift.

        Each role has its own timing, because categories can use the
        same opportunity with different timing.

        Attributes:
            need_id (str):
                The Amplify need ID for the shift.

            slots (int):
                The number of volunteer slots.

            edited (bool):
                Whether a user changed 'slots'.

            offset_start (int):
                The minutes to add to the event's start time.

            offset_end (int):
                The minutes to add to the event's end time.

            max_length (int, optional):
                The maximum length of a shift, in minutes, or None if
                there is no maximum.

            default_slots (int):
                The number of volunteer slots from the collection, for
                use by a reset.
    """

    need_id: str
    slots: int
    edited: bool = False
    offset_start: int = 0
    offset_end: int = 0
    max_length: Optional[int] = None
    default_slots: int = 0


@dataclass(frozen=True)
class Event:
    """ An event in a revision.

        Times are in 24-hour 'HH:MM' format in the league's time zone,
        and the date is an ISO date. The calendar times do not change.
        The shift times are sent to Amplify.

        '_derived' calculates other values.

        Attributes:
            id (str):
                The event's ID, which is unique in the revision.

            title (str):
                The event's title, exactly as it is in the League
                Calendar.

            date (str):
                The event's date, as an ISO date.

            calendar_start (str):
                The event's start time in the League Calendar.

            calendar_end (str):
                The event's end time in the League Calendar.

            shift_start (str):
                The shift's start time.

            shift_end (str):
                The shift's end time.

            category (str, optional):
                The event's category, or None if there is no match. An
                event without a category blocks the run.

            collected_category (str, optional):
                The category from the collection, for use by an undo, or
                None if there was no match. Only an event with no match
                can be unassigned.

            match (Match, optional):
                How the title matched, or None if a user added the event
                or there was no match.

            added_by_hand (bool):
                Whether a user added the event. Reverting to revision 1
                removes these events.

            calendar_note (str, optional):
                The note from the calendar, or None. Edits do not
                change it, and an undo does not check it.

            roles (Tuple[EventRole, ...]):
                The opportunities for the event's shifts.
    """

    id: str
    title: str
    date: str
    calendar_start: str
    calendar_end: str
    shift_start: str
    shift_end: str
    category: Optional[str] = None
    collected_category: Optional[str] = None
    match: Optional[Match] = None
    added_by_hand: bool = False
    calendar_note: Optional[str] = None
    roles: Tuple[EventRole, ...] = field(default_factory=tuple)


# The kinds of revision. Clients have the text for each one.
REVISION_COLLECTED = 'collected'
REVISION_RECOLLECTED = 'recollected'
REVISION_CONTINUED = 'continued'
REVISION_REVERTED = 'reverted'
REVISION_KINDS = (
    REVISION_COLLECTED,
    REVISION_RECOLLECTED,
    REVISION_CONTINUED,
    REVISION_REVERTED
)

# The reasons an event was not collected. Only an event with the
# 'search' reason can be added to the run.
UNCOLLECTED_SEARCH = 'search'
UNCOLLECTED_EXCLUDED = 'excluded'
UNCOLLECTED_ALL_DAY = 'allday'
UNCOLLECTED_UNTITLED = 'untitled'
UNCOLLECTED_REASONS = (
    UNCOLLECTED_SEARCH,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_UNTITLED
)


@dataclass(frozen=True)
class UnmatchedTitle:
    """ A title the data model did not match, and its number of
        sightings.

        Each row is a **sighting** of a title. A run records each title
        once. Reading a title returns its number of sightings.

        Attributes:
            calendar (str):
                The title's calendar. Each calendar has its own
                categories, so a title may match in only one of them.

            title (str):
                The title, exactly as it is in the League Calendar.

            times_seen (int):
                The number of sightings. Each run counts once, and each
                sighting without a run also counts.

            first_seen (str):
                When the title was first seen, as an ISO 8601 UTC time.

            last_seen (str):
                When the title was last seen, as an ISO 8601 UTC time.
    """

    calendar: str
    title: str
    times_seen: int
    first_seen: str
    last_seen: str


@dataclass(frozen=True)
class UncollectedEvent:
    """ An event in a run's date range that the run did not collect.

        Stored with the run during a collection.

        Only the ID and the reason are required.

        Attributes:
            id (str):
                The event's calendar ID. An event keeps this ID when it
                is added to the run.

            reason (str):
                One of 'UNCOLLECTED_REASONS'.

            title (str, optional):
                The event's title, or None when it has none.

            date (str, optional):
                The event's date, as an ISO date in the league's time
                zone, or None if it is invalid.

            calendar_start (str, optional):
                The event's start time, or None for an all-day event.

            calendar_end (str, optional):
                The event's end time, or None for an all-day event.

            calendar_note (str, optional):
                The note from the calendar, for use if the event is
                added to the run.
    """

    id: str
    reason: str
    title: Optional[str] = None
    date: Optional[str] = None
    calendar_start: Optional[str] = None
    calendar_end: Optional[str] = None
    calendar_note: Optional[str] = None


@dataclass(frozen=True)
class LogEntry:
    """ An entry in a run's change log.

        Saved with each change.

        The repository sets the run, revision, user, and time.

        Attributes:
            action (str):
                The action, one of 'LOG_ACTIONS'. Clients have its
                text.

            subject (str, optional):
                The event's title, or None if there is more than one
                event.

            subject_count (int):
                The number of events the action changed.

            category (str, optional):
                The category's key in the data model, for
                'set_category'.

            shift_time (str, optional):
                The time that 'set_start' or 'set_end' set, as 'HH:MM'.

            minutes (int, optional):
                The minutes for 'nudge'. A negative number is earlier.

            slots (int, optional):
                The number of volunteer slots for 'set_slots'.

            need_id (str, optional):
                The need ID of the opportunity for 'set_slots'.

            id (int):
                The entry's ID. Later entries have higher IDs. Set by
                the repository.

            run_id (str):
                The run's ID. The repository sets this value.

            revision (int):
                The current revision at the time of the change. Set by
                the repository.

            logged_at (str):
                The time of the change, as an ISO 8601 UTC timestamp.
                Set by the repository.

            principal_id (str):
                Who made the change. Set by the repository.
    """

    action: str
    subject: Optional[str] = None
    subject_count: int = 1
    category: Optional[str] = None
    shift_time: Optional[str] = None
    minutes: Optional[int] = None
    slots: Optional[int] = None
    need_id: Optional[str] = None
    id: int = 0
    run_id: str = ''
    revision: int = 0
    logged_at: str = ''
    principal_id: str = ''


# The kinds of job. Use a job for an operation that takes a long time.
JOB_KIND_COLLECT = 'collect'
JOB_KIND_RECOLLECT = 'recollect'
JOB_KIND_SEND = 'send'
JOB_KINDS = (
    JOB_KIND_COLLECT,
    JOB_KIND_RECOLLECT,
    JOB_KIND_SEND
)

# The operations that use idempotency keys, including all kinds of job.
# Each operation has its own keys.
OPERATION_EDIT = 'edit'
OPERATION_REVERT = 'revert'
OPERATION_SEAL = 'seal'
IDEMPOTENT_OPERATIONS = JOB_KINDS + (
    OPERATION_EDIT,
    OPERATION_REVERT,
    OPERATION_SEAL
)

# The operations that can edit events. The API, '_editing', and the
# clients' change log text all use these.
OP_SET_CATEGORY = 'set_category'
OP_UNASSIGN = 'unassign'
OP_SET_START = 'set_start'
OP_SET_END = 'set_end'
OP_SET_SLOTS = 'set_slots'
OP_NUDGE = 'nudge'
OP_RESET_SLOTS = 'reset_slots'
OP_REMOVE = 'remove'
OP_UNDO = 'undo'

EDIT_OPERATIONS = (
    OP_SET_CATEGORY,
    OP_UNASSIGN,
    OP_SET_START,
    OP_SET_END,
    OP_SET_SLOTS,
    OP_NUDGE,
    OP_RESET_SLOTS,
    OP_REMOVE,
    OP_UNDO
)

# The actions in the change log: every edit operation, and adding an
# uncollected event.
LOG_ADDED = 'added'
LOG_ACTIONS = EDIT_OPERATIONS + (LOG_ADDED,)

# A job's statuses. An 'interrupted' job was not finished when its
# process stopped. Never resume it automatically.
JOB_STATUS_QUEUED = 'queued'
JOB_STATUS_RUNNING = 'running'
JOB_STATUS_SUCCEEDED = 'succeeded'
JOB_STATUS_FAILED = 'failed'
JOB_STATUS_INTERRUPTED = 'interrupted'
JOB_STATUSES = (
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    JOB_STATUS_FAILED,
    JOB_STATUS_INTERRUPTED
)

# The statuses of a finished job. An 'interrupted' job can be resumed.
JOB_STATUSES_FINISHED = (
    JOB_STATUS_SUCCEEDED,
    JOB_STATUS_FAILED,
    JOB_STATUS_INTERRUPTED
)

# The statuses of a run that sent shifts to Amplify. These runs cannot
# be collected again.
RUN_STATUSES_SENT = (
    RUN_STATUS_PARTLY_SENT,
    RUN_STATUS_SENT
)

# The statuses of an unfinished job. These jobs are interrupted when
# their process restarts.
JOB_STATUSES_UNFINISHED = (
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING
)


# The processes that can run a job. A process can end only its own
# unfinished jobs, because another process may be running the others.
#
# Each value is a type of process, and not one process.
JOB_HOLDER_SERVICE = 'service'
JOB_HOLDER_LOCAL = 'local-cli'
JOB_HOLDERS = (
    JOB_HOLDER_SERVICE,
    JOB_HOLDER_LOCAL
)


@dataclass(frozen=True)
class Job:
    """ A job and its progress.

        Attributes:
            id (str):
                The job's ID, created by the service.

            run_id (str):
                The ID of the job's run.

            kind (str):
                One of 'JOB_KINDS'.

            status (str):
                One of 'JOB_STATUSES'.

            principal_id (str):
                Who made the request.

            held_by (str):
                The job's holder, one of 'JOB_HOLDERS'. Only the holder
                can end an unfinished job. 'principal_id' is the user
                who requested the job.

            created_at (str):
                The time it was requested, as an ISO 8601 UTC timestamp.

            started_at (str, optional):
                When the job started, or None while it is queued.

            finished_at (str, optional):
                When the job ended, or None if it has not ended.

            detail (str, optional):
                The reason for a failure, or None. This must be safe to
                show to users.
    """

    id: str
    run_id: str
    kind: str
    status: str
    principal_id: str
    held_by: str
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    detail: Optional[str] = None


@dataclass(frozen=True)
class JobEvent:
    """ An event in a job's log.

        Stored, so that a client can read events that it missed. Later
        events have higher IDs.

        Attributes:
            id (int):
                The event's ID. Later events have higher IDs.

            job_id (str):
                The ID of the job that recorded the event.

            recorded_at (str):
                When the event was recorded, as an ISO 8601 UTC time.

            kind (str):
                The name of the 'Reporter' method that created the
                event.

            payload (Dict[str, Any]):
                The event's data, which depends on its kind.
    """

    id: int
    job_id: str
    recorded_at: str
    kind: str
    payload: Dict[str, Any]


@dataclass(frozen=True)
class SentShift:
    """ A shift that a run sent to Amplify.

        Never delete this record, because it prevents duplicate shifts.
        The need ID, date, start time, and end time are a
        'ShiftIdentity'.

        Also read existing shifts from Amplify. Other runs and users
        can create shifts that this run's records do not include.

        Attributes:
            run_id (str):
                The ID of the run that created the shift.

            need_id (str):
                The Amplify need ID for the shift.

            date (str):
                The shift's date, as an ISO date.

            shift_start (str):
                The shift's start time, in the league's time zone.

            shift_end (str):
                The shift's end time, in the league's time zone.

            sent_at (str):
                When the shift was created, as an ISO 8601 UTC time.

            principal_id (str):
                The ID of the user who sent the shift.

            idempotency_key (str):
                The send's idempotency key, which identifies the attempt
                that created the shift.

            slots (int, optional):
                The number of volunteer slots sent with the shift, or
                None when it was not recorded.
    """

    run_id: str
    need_id: str
    date: str
    shift_start: str
    shift_end: str
    sent_at: str
    principal_id: str
    idempotency_key: str
    slots: Optional[int] = None


@dataclass(frozen=True)
class IdempotencyRecord:
    """ A write and its response.

        The key is reserved before the write, and the response is
        recorded after it.

        Attributes:
            operation (str):
                The write, one of 'IDEMPOTENT_OPERATIONS'. Each
                operation has its own keys.

            key (str):
                The key from the request.

            run_id (str):
                The run's ID.

            fingerprint (str):
                The request's fingerprint. A request that reuses the
                key must have the same fingerprint.

            principal_id (str):
                Who made the request.

            created_at (str):
                The time of the request, as an ISO 8601 UTC timestamp.

            status_code (int, optional):
                The response's status code, or None if the write has not
                finished.

            response (Dict[str, Any], optional):
                The response's body, or None if the write has not
                finished. Returned if the request is repeated.
    """

    operation: str
    key: str
    run_id: str
    fingerprint: str
    principal_id: str
    created_at: str
    status_code: Optional[int] = None
    response: Optional[Dict[str, Any]] = None
