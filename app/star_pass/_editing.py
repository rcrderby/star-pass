#!/usr/bin/env python3
""" Editing the events in a run's current revision.

    Each call applies a list of operations.  An operation on many events
    adds one change log entry.

    The API and the command line use the same code to edit a run.

    Edits change an event's shift times, and never its calendar times.
    An undo uses the calendar times and the category's offsets.

    If any operation cannot create a correct shift, no changes are
    saved.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Imports - Local
from ._event_edits import (
    as_collected,
    EditContext,
    nudged,
    required,
    slots_reset,
    timed,
    under_category,
    with_slots
)
from ._database import transaction
from ._derived import may_unassign
from ._exceptions import ValidationError
from ._helpers import Helpers
from ._logging import get_logger
from ._records import (
    EDIT_OPERATIONS,
    Event,
    LogEntry,
    OP_NUDGE,
    OP_REMOVE,
    OP_RESET_SLOTS,
    OP_SET_CATEGORY,
    OP_SET_END,
    OP_SET_SLOTS,
    OP_SET_START,
    OP_UNASSIGN,
    OP_UNDO
)
from ._repository import (
    ChangeLogRepository,
    EventRepository,
    RunRepository
)

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class Operation:
    """ An operation on one or more events.

        Attributes:
            op (str):
                Which operation, from 'OPERATIONS'.

            event_ids (Tuple[str, ...]):
                The IDs of the events to change.

            category (str, optional):
                Category to set, for 'set_category'.

            time (str, optional):
                The time for 'set_start' and 'set_end', as 'HH:MM'.

            need_id (str, optional):
                The need ID of the role for 'set_slots'.  An event's
                roles can have different volunteer counts.

            slots (int, optional):
                Volunteers wanted, for 'set_slots'.

            minutes (int, optional):
                The number of minutes for 'nudge'.  A negative number
                makes the shift earlier.
    """

    op: str
    event_ids: Tuple[str, ...]
    category: Optional[str] = None
    time: Optional[str] = None
    need_id: Optional[str] = None
    slots: Optional[int] = None
    minutes: Optional[int] = None


@dataclass(frozen=True)
class Edit:
    """ What applying operations produced.

        Attributes:
            events (Tuple[Event, ...]):
                The revision's events, in order.

            removed (Tuple[str, ...]):
                Identifiers of the events the operations took out.

            entries (Tuple[LogEntry, ...]):
                An entry for each operation.  The caller saves these to
                the change log.
    """

    events: Tuple[Event, ...]
    removed: Tuple[str, ...]
    entries: Tuple[LogEntry, ...]


@dataclass(frozen=True)
class _Result:
    """ The result of an operation.

        Attributes:
            entry (LogEntry):
                The change log entry.

            changed (Dict[str, Event]):
                The changed events, by ID.  Empty for 'remove'.

            removed (Tuple[str, ...]):
                Identifiers it took out of the revision.
    """

    entry: LogEntry
    changed: Dict[str, Event] = field(default_factory=dict)
    removed: Tuple[str, ...] = ()


def _named(
        events: Sequence[Event]
) -> str:
    """ Return what to call a set of events in a refusal.

        Used in error messages.  '_recorded' creates change log entries.

        Args:
            events (Sequence[Event]):
                The events a refusal is about.

        Returns:
            name (str):
                The title in quotes, or a count.
    """

    if len(events) == 1:
        return f'"{events[0].title}"'

    return f'{len(events)} events'


def _recorded(
        action: str,
        events: Sequence[Event],
        **values: Any
) -> LogEntry:
    """ Return what an operation writes to the change log.

        Stores the title of one event, or the number of events.  Clients
        use this to create the entry's text.

        Args:
            action (str):
                The action, one of 'LOG_ACTIONS'.

            events (Sequence[Event]):
                The events it applied to.

            **values:
                The action's values, by 'LogEntry' field.

        Returns:
            entry (LogEntry):
                The entry, less the identity the repository stamps on.
    """

    return LogEntry(
        action=action,
        subject=events[0].title if len(events) == 1 else None,
        subject_count=len(events),
        **values
    )


def _remove(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Remove events from the revision. """

    del operation, context

    return _Result(
        removed=tuple(event.id for event in events),
        entry=_recorded(action=OP_REMOVE, events=events)
    )


def _set_category(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Set the category of events.

        Keeps the collected category, for use by an undo.
    """

    category = required(
        value=operation.category,
        name='category',
        op=operation.op
    )

    return _Result(
        changed={
            event.id: under_category(
                event=replace(event, match=None),
                category=category,
                calendar=context.calendar,
                helpers=context.helpers
            )
            for event in events
        },
        entry=_recorded(
            action=OP_SET_CATEGORY,
            events=events,
            category=category
        )
    )


def _unassign(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Put the named events back to having no opportunity.

        Allows only an event whose title did not match a category.  To
        prevent a matched event from creating a shift, remove it from
        the revision.
    """

    del operation

    matched = [event for event in events if not may_unassign(event=event)]

    if matched:
        message = (
            f'{_named(matched)} may not be unassigned because the '
            'collection matched an opportunity. To create no shift for '
            'this event, remove it from the run.'
        )
        logger.error(message)
        raise ValidationError(message)

    return _Result(
        changed={
            event.id: under_category(
                event=replace(event, match=None),
                category=None,
                calendar=context.calendar,
                helpers=context.helpers
            )
            for event in events
        },
        entry=_recorded(action=OP_UNASSIGN, events=events)
    )


def _set_start(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Set where the named events' shifts start. """

    del context
    time = required(value=operation.time, name='time', op=operation.op)

    return _Result(
        changed={
            event.id: timed(
                event=event,
                shift_start=time,
                shift_end=event.shift_end
            )
            for event in events
        },
        entry=_recorded(
            action=OP_SET_START,
            events=events,
            shift_time=time
        )
    )


def _set_end(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Set where the named events' shifts end. """

    del context
    time = required(value=operation.time, name='time', op=operation.op)

    return _Result(
        changed={
            event.id: timed(
                event=event,
                shift_start=event.shift_start,
                shift_end=time
            )
            for event in events
        },
        entry=_recorded(
            action=OP_SET_END,
            events=events,
            shift_time=time
        )
    )


def _nudge(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Move the named events' shifts by a number of minutes. """

    del context
    minutes = required(
        value=operation.minutes,
        name='minutes',
        op=operation.op
    )

    return _Result(
        changed={
            event.id: nudged(event=event, minutes=minutes)
            for event in events
        },
        entry=_recorded(
            action=OP_NUDGE,
            events=events,
            minutes=minutes
        )
    )


def _set_slots(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Set a role's volunteer count. """

    del context
    need_id = required(
        value=operation.need_id,
        name='needId',
        op=operation.op
    )
    slots = required(
        value=operation.slots,
        name='slots',
        op=operation.op
    )

    return _Result(
        changed={
            event.id: with_slots(
                event=event,
                need_id=need_id,
                slots=slots
            )
            for event in events
        },
        entry=_recorded(
            action=OP_SET_SLOTS,
            events=events,
            slots=slots,
            need_id=need_id
        )
    )


def _reset_slots(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Reset the volunteer count of each role to its default. """

    del operation, context

    return _Result(
        changed={
            event.id: slots_reset(event=event)
            for event in events
        },
        entry=_recorded(action=OP_RESET_SLOTS, events=events)
    )


def _undo(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Put the named events back as collection produced them. """

    del operation

    return _Result(
        changed={
            event.id: as_collected(
                event=event,
                calendar=context.calendar,
                helpers=context.helpers
            )
            for event in events
        },
        entry=_recorded(action=OP_UNDO, events=events)
    )


# The function for each operation.
HANDLERS = {
    OP_SET_CATEGORY: _set_category,
    OP_UNASSIGN: _unassign,
    OP_SET_START: _set_start,
    OP_SET_END: _set_end,
    OP_SET_SLOTS: _set_slots,
    OP_NUDGE: _nudge,
    OP_RESET_SLOTS: _reset_slots,
    OP_REMOVE: _remove,
    OP_UNDO: _undo
}


def _apply_one(
        operation: Operation,
        events: Sequence[Event],
        context: EditContext
) -> '_Result':
    """ Return what one operation does to the events it names.

        Args:
            operation (Operation):
                The operation.

            events (Sequence[Event]):
                The events it names, in the revision's order.

            context (EditContext):
                The calendar and the object that reads the data model.

        Raises:
            ValidationError:
                If the operation is invalid, or an event cannot create a
                correct shift.

        Returns:
            result (_Result):
                What changed, what was removed, and the line to log.
    """

    handler = HANDLERS.get(operation.op)

    if handler is None:
        known = ', '.join(EDIT_OPERATIONS)
        message = (
            f'"{operation.op}" is not something that can be done to an '
            f'event. The operations are: {known}.'
        )
        logger.error(message)
        raise ValidationError(message)

    return handler(
        operation=operation,
        events=events,
        context=context
    )


def apply(
        operations: Sequence[Operation],
        events: Sequence[Event],
        calendar: str,
        helpers: Optional[Helpers] = None
) -> Edit:
    """ Return what a call's operations do to a revision's events.

        Applies the operations in order.  Each operation uses the
        results of the previous operation.  Does not change the
        database.

        Args:
            operations (Sequence[Operation]):
                The operations, in order.

            events (Sequence[Event]):
                The revision's events, in the order they are read.

            calendar (str):
                The run's calendar.

            helpers (Helpers, optional):
                Reads the data model.  Defaults to None, which creates a
                new 'Helpers'.

        Raises:
            ValidationError:
                If an operation is invalid, the revision does not have
                one of the events, or an event cannot create a correct
                shift.

        Returns:
            edit (Edit):
                The changed events, the removed events' IDs, and the
                change log entries.
    """

    context = EditContext(
        calendar=calendar,
        helpers=helpers if helpers is not None else Helpers()
    )

    if not operations:
        message = (
            'An edit has to say what to do. Send at least one '
            'operation.'
        )
        logger.error(message)
        raise ValidationError(message)

    # Keep the events in their original order.
    order = [event.id for event in events]
    current = {event.id: event for event in events}
    removed: List[str] = []
    entries: List[str] = []

    for operation in operations:
        result = _apply_one(
            operation=operation,
            events=_selected(operation=operation, current=current),
            context=context
        )

        current.update(result.changed)

        for event_id in result.removed:
            del current[event_id]
            removed.append(event_id)

        entries.append(result.entry)

    return Edit(
        events=tuple(
            current[event_id]
            for event_id in order
            if event_id in current
        ),
        removed=tuple(removed),
        entries=tuple(entries)
    )


def _selected(
        operation: Operation,
        current: Dict[str, Event]
) -> List[Event]:
    """ Return the events an operation names, in the revision's order.

        Args:
            operation (Operation):
                The operation.

            current (Dict[str, Event]):
                The events as they stand, by ID.

        Raises:
            ValidationError:
                If there are no event IDs, or the revision does not have
                one of the events.

        Returns:
            events (List[Event]):
                The events it applies to.
    """

    if not operation.event_ids:
        message = (
            f'A "{operation.op}" operation has to name at least one '
            'event.'
        )
        logger.error(message)
        raise ValidationError(message)

    missing = [
        event_id
        for event_id in operation.event_ids
        if event_id not in current
    ]

    if missing:
        # This can happen if an earlier edit removed the event.
        message = (
            f'This revision no longer contains {", ".join(missing)}. '
            'Reload the run and try again.'
        )
        logger.error(message)
        raise ValidationError(message)

    return [current[event_id] for event_id in operation.event_ids]


def edit(
        connection: sqlite3.Connection,
        run_id: str,
        operations: Sequence[Operation],
        principal_id: str
) -> Optional[Tuple[List[Event], List[LogEntry]]]:
    """ Apply operations to a run's current revision and store them.

        The API and the command line both use this function.

        Saves all of the changes in one transaction.

        Args:
            connection (sqlite3.Connection):
                Connection to write on.

            run_id (str):
                Run whose current revision to edit.

            operations (Sequence[Operation]):
                The operations, in order.

            principal_id (str):
                Who did it.

        Raises:
            ValidationError:
                If an operation cannot be applied.

            UpstreamError:
                If the revision cannot be written.

        Returns:
            edited (Tuple[List[Event], List[LogEntry]] | None):
                The revision's events and the new change log entries, or
                None when there is no such run.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        return None

    events = EventRepository(connection=connection)
    revision = run.current_revision
    applied = apply(
        operations=operations,
        events=events.list_all(run_id=run_id, revision=revision),
        calendar=run.calendar
    )

    change_log = ChangeLogRepository(connection=connection)

    with transaction(connection=connection):
        for event_id in applied.removed:
            events.remove(
                run_id=run_id,
                revision=revision,
                event_id=event_id
            )

        for event in applied.events:
            events.replace(
                run_id=run_id,
                revision=revision,
                event=event
            )

        entries = [
            change_log.add(
                run_id=run_id,
                revision=revision,
                principal_id=principal_id,
                recorded=entry
            )
            for entry in applied.entries
        ]

    return list(applied.events), entries
