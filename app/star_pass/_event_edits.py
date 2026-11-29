#!/usr/bin/env python3
""" Changes one event.

    '_editing' applies operations and creates change log entries. This
    module changes an event's shift times, roles, and volunteer slots.

    **Never change the calendar times.** An undo uses them with the
    offsets of the collected category, which is stored in the event.
"""

# Imports - Python Standard Library
from dataclasses import dataclass, replace
from datetime import datetime
from typing import List, Optional

# Imports - Local
from . import _defaults
from ._exceptions import ValidationError
from ._helpers import Helpers
from ._logging import get_logger
from ._records import Event, EventRole
from ._shift_timing import (
    MINUTES_PER_DAY,
    role_timings,
    shift_times
)

# Constants
ISO_DATE_FORMAT = _defaults.ISO_DATE_FORMAT
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class EditContext:
    """ The values that every operation uses.

        Attributes:
            calendar (str):
                The run's calendar.

            helpers (Helpers):
                The helper methods that read the shift data model.
    """

    calendar: str
    helpers: Helpers


def _minutes_of(
        time: str,
        label: str
) -> int:
    """ Convert a time to minutes since midnight.

        Uses times without dates, so that Daylight Saving Time does not
        change them.

        Args:
            time (str):
                A time, as 'HH:MM'.

            label (str):
                The value's description for the error message.

        Raises:
            ValidationError:
                If the value is not a time of day.

        Returns:
            minutes (int):
                The number of minutes since midnight.
    """

    try:
        parsed = datetime.strptime(time, SIMPLE_TIME_FORMAT)

    except (TypeError, ValueError) as error:
        message = (
            f'The {label} "{time}" is not a valid time. Use HH:MM, such as '
            '18:15.'
        )
        logger.error(message)
        raise ValidationError(message) from error

    return parsed.hour * 60 + parsed.minute


def _as_time(
        minutes: int
) -> str:
    """ Convert minutes since midnight to a time.

        Args:
            minutes (int):
                The number of minutes since midnight, in one day.

        Returns:
            time (str):
                The time, as 'HH:MM'.
    """

    return f'{minutes // 60:02d}:{minutes % 60:02d}'


def timed(
        event: Event,
        shift_start: str,
        shift_end: str
) -> Event:
    """ Return an event with new shift times, after checking them.

        Does not apply the maximum length, because the user set the
        time.

        Args:
            event (Event):
                The event.

            shift_start (str):
                The new shift start time, as 'HH:MM'.

            shift_end (str):
                The new shift end time.

        Raises:
            ValidationError:
                If the shift does not end after it starts.

        Returns:
            event (Event):
                The event, with its new shift times.
    """

    started = _minutes_of(time=shift_start, label='start time')
    ended = _minutes_of(time=shift_end, label='end time')

    if ended <= started:
        message = (
            f'"{event.title}" would create a shift from {shift_start} '
            f'to {shift_end}. A shift must end after it starts.'
        )
        logger.error(message)
        raise ValidationError(message)

    return replace(
        event,
        shift_start=shift_start,
        shift_end=shift_end
    )


def timings_for(
        event: Event,
        calendar: str,
        helpers: Helpers
) -> List[EventRole]:
    """ Return the timing for an event's category.

        Reads the data model. An event with no category uses its
        calendar times.

        Args:
            event (Event):
                The event to read the category of.

            calendar (str):
                The run's calendar.

            helpers (Helpers):
                Reads the data model.

        Raises:
            ValidationError:
                If the category is not in the data model, or its need
                IDs have different offsets.

        Returns:
            timings (List[EventRole]):
                The timing for each need ID that can create a shift.
    """

    if event.category is None:
        return []

    return role_timings(
        matched=helpers.category_named(
            gcal_name=calendar,
            category=event.category
        ),
        title=event.title
    )


def under_category(
        event: Event,
        category: Optional[str],
        calendar: str,
        helpers: Helpers
) -> Event:
    """ Return an event with a new category.

        Gets the event's shift times and roles from the category.

        Calculates the shift times from the calendar times.

        Args:
            event (Event):
                The event.

            category (str, optional):
                The new category. None removes the event's roles.

            calendar (str):
                The run's calendar.

            helpers (Helpers):
                Reads the data model.

        Raises:
            ValidationError:
                If the calendar does not have the category, or the event
                cannot create a correct shift.

        Returns:
            event (Event):
                The event, with its new category.
    """

    placed = replace(event, category=category)

    timings = timings_for(
        event=placed,
        calendar=calendar,
        helpers=helpers
    )

    if not timings:
        return replace(
            placed,
            shift_start=placed.calendar_start,
            shift_end=placed.calendar_end,
            roles=()
        )

    start = datetime.strptime(
        f'{placed.date} {placed.calendar_start}',
        f'{ISO_DATE_FORMAT} {SIMPLE_TIME_FORMAT}'
    )
    end = datetime.strptime(
        f'{placed.date} {placed.calendar_end}',
        f'{ISO_DATE_FORMAT} {SIMPLE_TIME_FORMAT}'
    )
    shift_start, shift_end = shift_times(
        start=start,
        end=end,
        timings=timings,
        title=placed.title
    )

    return replace(
        placed,
        shift_start=shift_start,
        shift_end=shift_end,
        roles=tuple(timings)
    )


def as_collected(
        event: Event,
        calendar: str,
        helpers: Helpers
) -> Event:
    """ Return an event with its changes undone.

        Uses the calendar times and the collected category.

        If there was no match, the event has no category or roles, and
        uses its calendar times.

        Args:
            event (Event):
                The event.

            calendar (str):
                The run's calendar.

            helpers (Helpers):
                Reads the data model.

        Raises:
            ValidationError:
                If the event cannot become a correct shift.

        Returns:
            event (Event):
                The event, as a collection creates it.
    """

    return under_category(
        event=event,
        category=event.collected_category,
        calendar=calendar,
        helpers=helpers
    )


def required(
        value: Optional[object],
        name: str,
        op: str
) -> object:
    """ Return an operation's field, or raise an error if it is missing.

        Args:
            value (object, optional):
                The value to check.

            name (str):
                The field's name in the API request.

            op (str):
                The operation's name.

        Raises:
            ValidationError:
                If the field was not supplied.

        Returns:
            value (object):
                The value.
    """

    if value is None:
        message = f'A "{op}" operation requires a "{name}".'
        logger.error(message)
        raise ValidationError(message)

    return value


def nudged(
        event: Event,
        minutes: int
) -> Event:
    """ Return an event with both of its shift times moved.

        Args:
            event (Event):
                The event.

            minutes (int):
                The number of minutes. A negative number moves them
                earlier.

        Raises:
            ValidationError:
                If the shift would start or end on a different day.

        Returns:
            event (Event):
                The event, with its new shift times.
    """

    started = _minutes_of(time=event.shift_start, label='start time')
    ended = _minutes_of(time=event.shift_end, label='end time')

    if started + minutes < 0 or ended + minutes >= MINUTES_PER_DAY:
        moved = 'later' if minutes > 0 else 'earlier'
        message = (
            f'"{event.title}" would move to another day if moved '
            f'{abs(minutes)} minutes {moved}. A shift cannot span '
            'multiple days.'
        )
        logger.error(message)
        raise ValidationError(message)

    return timed(
        event=event,
        shift_start=_as_time(minutes=started + minutes),
        shift_end=_as_time(minutes=ended + minutes)
    )


def with_slots(
        event: Event,
        need_id: str,
        slots: int
) -> Event:
    """ Return an event with new volunteer slots for one role.

        Args:
            event (Event):
                The event.

            need_id (str):
                The role's need ID.

            slots (int):
                The number of volunteer slots.

        Raises:
            ValidationError:
                If the event does not have the role, or the number of
                volunteer slots is invalid.

        Returns:
            event (Event):
                The event, with the role marked as edited.
    """

    if slots < 0:
        message = (
            f'{slots} is not a valid number of volunteer slots for '
            f'"{event.title}". Use 0 or more.'
        )
        logger.error(message)
        raise ValidationError(message)

    if need_id not in {role.need_id for role in event.roles}:
        message = (
            f'"{event.title}" has no shift for opportunity {need_id}. You '
            'may not set volunteer slots without an opportunity.'
        )
        logger.error(message)
        raise ValidationError(message)

    return replace(
        event,
        roles=tuple(
            replace(role, slots=slots, edited=True)
            if role.need_id == need_id
            else role
            for role in event.roles
        )
    )


def slots_reset(
        event: Event
) -> Event:
    """ Reset the volunteer slots of an event's roles.

        Uses the default stored in each role, and not the data model.

        Args:
            event (Event):
                The event.

        Returns:
            event (Event):
                The event, with the default volunteer slots for each
                role.
    """

    return replace(
        event,
        roles=tuple(
            replace(role, slots=role.default_slots, edited=False)
            for role in event.roles
        )
    )


def _order_free(
        event: Event
) -> Event:
    """ Return an event with its roles in order.

        Ignores the roles' order, which can change when the data model
        does.

        Args:
            event (Event):
                The event to sort.

        Returns:
            event (Event):
                The event, with its roles in order of need ID.
    """

    return replace(
        event,
        roles=tuple(sorted(event.roles, key=lambda role: role.need_id))
    )


def was_edited(
        event: Event,
        calendar: str,
        helpers: Helpers
) -> bool:
    """ Return whether an event was edited.

        Checks whether an undo would change the event.

        Checks the shift times and the roles.

        Args:
            event (Event):
                The event.

            calendar (str):
                The run's calendar.

            helpers (Helpers):
                Reads the data model.

        Returns:
            edited (bool):
                Whether an undo would change the event. False if the
                undo would fail, because its category is not in the data
                model or the need IDs have different offsets.
    """

    try:
        collected = as_collected(
            event=event,
            calendar=calendar,
            helpers=helpers
        )

    except ValidationError:
        return False

    return _order_free(event=collected) != _order_free(event=event)
