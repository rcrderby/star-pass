#!/usr/bin/env python3
""" Calculates an event's values that are not stored.

    These values are the shift's length, the maximum that shortened it,
    the event that it repeats, and whether the event blocks the run.

    Do not store these values, because they can change when the event
    does not.
"""

# Imports - Python Standard Library
from datetime import datetime
from typing import Dict, Iterable, Optional

# Imports - Local
from ._defaults import SIMPLE_TIME_FORMAT
from ._records import Event, EventRole, ShiftIdentity

# The number of minutes in an hour.
MINUTES_PER_HOUR = 60


def shift_identity(
        event: Event,
        role: EventRole
) -> ShiftIdentity:
    """ Return the identity of a role's shift.

        Always use this function to check whether two shifts are the
        same.

        Args:
            event (Event):
                The shift's event.

            role (EventRole):
                The shift's opportunity.

        Returns:
            identity (ShiftIdentity):
                The need ID, date, start time, and end time.
    """

    return (
        role.need_id,
        event.date,
        event.shift_start,
        event.shift_end
    )


def _minutes_of_day(
        time_of_day: str
) -> int:
    """ Convert a time to minutes since midnight.

        Args:
            time_of_day (str):
                A 24-hour time.

        Raises:
            ValueError:
                If the value is not a time.

        Returns:
            minutes (int):
                The number of minutes since midnight.
    """

    parsed = datetime.strptime(time_of_day, SIMPLE_TIME_FORMAT)

    return parsed.hour * MINUTES_PER_HOUR + parsed.minute


def minutes_between(
        start: str,
        end: str
) -> int:
    """ Return the number of minutes between two times.

        Use this function for both the length shown to users and the
        duration sent to Amplify.

        Returns a negative number when the end is before the start.

        Args:
            start (str):
                A 24-hour time.

            end (str):
                The later time.

        Raises:
            ValueError:
                If either time is not valid.

        Returns:
            minutes (int):
                The number of minutes.
    """

    return (
        _minutes_of_day(time_of_day=end)
        - _minutes_of_day(time_of_day=start)
    )


def shift_length(
        event: Event
) -> int:
    """ Return the length of an event's shift, in minutes.

        Amplify uses a start time and a duration.

        Returns a negative number when the end is before the start.

        Args:
            event (Event):
                The event to check.

        Raises:
            ValueError:
                If the event's shift times are not times.

        Returns:
            minutes (int):
                The shift's length. The shift cannot be sent unless
                this is more than 0.
    """

    return minutes_between(
        start=event.shift_start,
        end=event.shift_end
    )


def capping_maximum(
        event: Event
) -> Optional[int]:
    """ Return the maximum length that shortened an event's shift, or
        None.

        Compares the shift with the length from the calendar times and
        the offsets.

        Uses the smallest maximum from the event's roles, which can have
        different opportunities.

        Uses the offsets and maximums in the roles.

        Args:
            event (Event):
                The event to check.

        Raises:
            ValueError:
                If the event's times are not times.

        Returns:
            maximum (int | None):
                The maximum that shortened the shift, or None.
    """

    calendar_length = (
        _minutes_of_day(time_of_day=event.calendar_end)
        - _minutes_of_day(time_of_day=event.calendar_start)
    )
    applied = []

    for role in event.roles:
        if role.max_length is None:
            continue

        uncapped = (
            calendar_length
            + role.offset_end
            - role.offset_start
        )

        if uncapped > role.max_length:
            applied.append(role.max_length)

    return min(applied) if applied else None


def repeated(
        events: Iterable[Event]
) -> Dict[str, str]:
    """ Return the events that repeat an earlier event's shift.

        Two shifts are the same if their need ID, date, start, and end
        all match.

        Uses the order of 'events' to find the earlier event.

        Args:
            events (Iterable[Event]):
                The revision's events, in order.

        Returns:
            repeats (Dict[str, str]):
                The ID of each event that repeats another, and the ID of
                the earlier event.
    """

    seen: Dict[ShiftIdentity, str] = {}
    repeats: Dict[str, str] = {}

    for event in events:
        for role in event.roles:
            identity = shift_identity(event=event, role=role)

            if identity in seen:
                # Use the first match for an event with more than one.
                repeats.setdefault(event.id, seen[identity])

            else:
                seen[identity] = event.id

    return repeats


def may_unassign(
        event: Event
) -> bool:
    """ Return whether an event's opportunity can be removed.

        Returns True only if the collection did not match the event to a
        category.

        To prevent a matched event from creating a shift, remove it from
        the revision.

        Args:
            event (Event):
                The event to check.

        Returns:
            allowed (bool):
                Whether the opportunity can be removed.
    """

    return event.collected_category is None


def blocks_the_run(
        event: Event
) -> bool:
    """ Return whether an event blocks the send.

        Returns True if the event has no roles. An event with an
        unmatched title, or a category with no need IDs, has no roles.

        Args:
            event (Event):
                The event to check.

        Returns:
            blocking (bool):
                Whether the event blocks the send.
    """

    return not event.roles
