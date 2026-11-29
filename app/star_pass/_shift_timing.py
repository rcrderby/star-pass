#!/usr/bin/env python3
""" Calculates a category's roles and shift times.

    Collections and edits both use these functions, so that they create
    the same shifts.

    **An event has one start time and one end time.**  All of the need
    IDs in its category must have the same offsets.  Different
    categories can use the same opportunity with different offsets.

    Shift times do not include a date, so a shift must end on the same
    day.  Both of these errors stop a collection or an edit.
"""

# Imports - Python Standard Library
from datetime import datetime, timedelta
from typing import List, Sequence, Tuple

# Imports - Local
from . import _defaults
from ._exceptions import ValidationError
from ._helpers import CategoryMatch
from ._logging import get_logger
from ._records import EventRole

# Constants
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT

# The number of minutes in a day.
MINUTES_PER_DAY = 24 * 60

# Module logger
logger = get_logger(__name__)


def role_timings(
        matched: CategoryMatch,
        title: str
) -> List[EventRole]:
    """ Return the timing for each of a category's need IDs.

        Ignores empty need IDs.  If there are no others, the event has
        no roles and blocks the run.

        Args:
            matched (CategoryMatch):
                The event's category.

            title (str):
                The event's title, for the error message.

        Raises:
            ValidationError:
                If the need IDs have different offsets.

        Returns:
            timings (List[EventRole]):
                The timing for each need ID that can create a shift.
    """

    timings = [
        EventRole(
            need_id=str(need['id']),
            slots=int(need['slots']),
            offset_start=int(need.get('offset_start', 0)),
            offset_end=int(need.get('offset_end', 0)),
            max_length=need.get('max_length'),
            default_slots=int(need['slots'])
        )
        for need in matched.need_details.get('need_ids', ())
        if str(need.get('id', '')) != ''
    ]

    offsets = {
        (timing.offset_start, timing.offset_end)
        for timing in timings
    }

    if len(offsets) > 1:
        message = (
            f'"{title}" matched the "{matched.category}" category. Its '
            'opportunities have different start and end offsets. Give '
            'them the same offsets, or move them to separate '
            'categories.'
        )
        logger.error(message)
        raise ValidationError(message)

    return timings


def shift_times(
        start: datetime,
        end: datetime,
        timings: Sequence[EventRole],
        title: str
) -> Tuple[str, str]:
    """ Return the times the shift an event creates runs between.

        Adds the offsets to the calendar times, and then applies the
        maximum length.

        Args:
            start (datetime):
                When the event starts, in the league's zone.

            end (datetime):
                When it ends.

            timings (Sequence[EventRole]):
                The event's roles, which must have the same offsets.

            title (str):
                The event's title, for the messages.

        Raises:
            ValidationError:
                If the shift does not end after it starts, or ends on a
                different day.

        Returns:
            times (Tuple[str, str]):
                The shift's start and end, as times of day.
    """

    first = timings[0]
    shift_start = start + timedelta(minutes=first.offset_start)
    shift_end = end + timedelta(minutes=first.offset_end)
    minutes = round((shift_end - shift_start).total_seconds() / 60)

    if minutes <= 0:
        message = (
            f'"{title}" would create a shift with a length of {minutes} '
            'minutes. A shift must end after it starts. Correct the '
            'offsets for its category.'
        )
        logger.error(message)
        raise ValidationError(message)

    # Use the smallest maximum.
    maximums = [
        role.max_length
        for role in timings
        if role.max_length is not None
    ]

    if maximums and minutes > min(maximums):
        minutes = min(maximums)
        shift_end = shift_start + timedelta(minutes=minutes)

    started = shift_start.hour * 60 + shift_start.minute

    if started + minutes >= MINUTES_PER_DAY:
        message = (
            f'"{title}" would create a shift that ends after midnight. '
            'A shift cannot span multiple days.'
        )
        logger.error(message)
        raise ValidationError(message)

    return (
        shift_start.strftime(SIMPLE_TIME_FORMAT),
        shift_end.strftime(SIMPLE_TIME_FORMAT)
    )
