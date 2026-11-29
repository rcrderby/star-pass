#!/usr/bin/env python3
""" Choose and format the dates in a sign-up summary.

    Selects the shifts in a summary's dates, and formats dates and times
    for Slack.

    Amplify's dates and times have no time zone, so these functions use
    datetimes with no time zone.
"""

# Imports - Python Standard Library
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Imports - Local
from . import _defaults
from ._helpers import parse_amplify_datetime
from ._logging import get_logger

# Constants
LOCAL_TIMEZONE = _defaults.LOCAL_TIMEZONE

# Module logger
logger = get_logger(__name__)


def _shift_start_dt(
        shift: Dict[str, Any]
) -> Optional[datetime]:
    """ Return when a shift starts, or None if its time is not valid.

        Args:
            shift (Dict[str, Any]):
                A shift with a 'start' date and time.

        Returns:
            start (datetime | None):
                When the shift starts, or None.
    """

    return parse_amplify_datetime((shift or {}).get('start'))


def _response_created_dt(
        response: Dict[str, Any]
) -> Optional[datetime]:
    """ Return when a response was created, or None.

        The API returns 'created_at', but its documentation uses
        'response_date_added'. Accept both.

        Args:
            response (Dict[str, Any]):
                A response from Amplify.

        Returns:
            created (datetime | None):
                When the response was created, or None.
    """

    raw = response.get('created_at') or response.get('response_date_added')

    return parse_amplify_datetime(raw)


def local_now() -> datetime:
    """ Return the current local time, without a time zone.

        Uses the league's time zone, because servers often use UTC,
        where the date can be different.

        Returns a datetime with no time zone, to compare with Amplify's.

        Raises:
            ValueError:
                If 'LOCAL_TIMEZONE' is not a known time zone.

        Returns:
            now (datetime):
                The current time in 'LOCAL_TIMEZONE', without its time
                zone.
    """

    # 'ZoneInfoNotFoundError' is a subclass of 'KeyError', so raise a
    # clearer error.
    try:
        timezone = ZoneInfo(LOCAL_TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError) as error:
        message = (
            f'LOCAL_TIMEZONE is not a known time zone: {LOCAL_TIMEZONE!r}. '
            'Use an IANA name, such as America/Los_Angeles.'
        )
        logger.error(message)
        raise ValueError(message) from error

    return datetime.now(tz=timezone).replace(tzinfo=None)


def _window_end(
        now: datetime,
        days: int
) -> datetime:
    """ Return the end of a summary's dates.

        Includes the first day. 'days=1' ends at the end of that day.

        Args:
            now (datetime):
                When the summary starts. Its date counts as one day.

            days (int):
                The number of days in the summary, which must be at
                least 1.

        Raises:
            ValueError:
                If 'days' is less than 1.

        Returns:
            window_end (datetime):
                The end of the last day.
    """

    if days < 1:
        raise ValueError(
            f'The summary must cover at least 1 day, not {days}.'
        )

    last_day = now + timedelta(days=days - 1)

    return last_day.replace(
        hour=23,
        minute=59,
        second=59,
        microsecond=999999
    )


def _window_start(
        now: datetime,
        start_in_days: int
) -> datetime:
    """ Return the start of a summary's dates.

        A summary that starts today starts at 'now', and does not
        include shifts that have started. Any other summary starts at
        midnight.

        Args:
            now (datetime):
                The current time.

            start_in_days (int):
                The number of days from 'now' to the first day. 0 is
                today.

        Raises:
            ValueError:
                If 'start_in_days' is negative.

        Returns:
            window_start (datetime):
                When the summary starts.
    """

    if start_in_days < 0:
        raise ValueError(
            'The summary may not start before today. Set '
            f'-D/--start-in-days to 0 or more, not {start_in_days}.'
        )

    if start_in_days == 0:
        return now

    return (now + timedelta(days=start_in_days)).replace(
        hour=0,
        minute=0,
        second=0,
        microsecond=0
    )


def _upcoming_shifts(
        shifts: List[Dict[str, Any]],
        now: datetime,
        window_end: datetime
) -> List[Dict[str, Any]]:
    """ Return the shifts in a summary's dates, earliest first.

        Does not include shifts that have started, or that have an
        invalid start time.

        Args:
            shifts (List[Dict[str, Any]]):
                An opportunity's shifts.

            now (datetime):
                When the summary starts. Earlier shifts are not
                included.

            window_end (datetime):
                When the summary ends, from '_window_end'.

        Returns:
            upcoming (List[Dict[str, Any]]):
                The shifts in the summary's dates, earliest first.
    """

    dated = []
    for shift in shifts:
        start_dt = _shift_start_dt(shift=shift)
        if start_dt is not None and now <= start_dt <= window_end:
            dated.append((start_dt, shift))
    dated.sort(key=lambda pair: pair[0])

    return [shift for _start_dt, shift in dated]


def _window_title(
        now: datetime,
        window_end: datetime
) -> str:
    """ Return the default title, which has the summary's dates.

        Args:
            now (datetime):
                When the summary starts.

            window_end (datetime):
                When the summary ends, from '_window_end'.

        Returns:
            title (str):
                A title with the summary's date, or its first and last
                dates.
    """

    start_label = _format_long_date(value=now)
    end_label = _format_long_date(value=window_end)

    if start_label == end_label:
        return f'Shift sign-ups for {start_label}'

    return f'Shift sign-ups for {start_label} - {end_label}'


def _format_long_date(
        value: datetime
) -> str:
    """ Format a date, such as 'Monday, August 3, 2026'.

        Does not use '%-d', because Windows does not support it.

        Args:
            value (datetime):
                The date to format.

        Returns:
            date (str):
                The weekday, month, day, and year.
    """

    return f'{value.strftime("%A, %B")} {value.day}, {value.year}'


def _format_short_date(
        value: datetime
) -> str:
    """ Return a date heading for a summary, without the year.

        Does not include the year, such as 'Wednesday, August 5'.

        Args:
            value (datetime):
                The date to format.

        Returns:
            date (str):
                The weekday, month, and day.
    """

    return f'{value.strftime("%A, %B")} {value.day}'


def _format_clock(
        value: datetime
) -> str:
    """ Format a time, such as '6:00 p.m.'.

        Args:
            value (datetime):
                The time to format.

        Returns:
            clock (str):
                The time, such as '6:00 p.m.'.
    """

    hour = value.strftime('%I').lstrip('0') or '12'
    meridiem = 'a.m.' if value.hour < 12 else 'p.m.'

    return f'{hour}:{value.strftime("%M")} {meridiem}'


def _format_time_range(
        start_dt: datetime,
        end_dt: datetime
) -> str:
    """ Format a shift's start and end times as a range.

        Shows 'a.m.' or 'p.m.' once if both times use it, such as
        '6:00-7:00 p.m.'.

        Args:
            start_dt (datetime):
                Shift start.

            end_dt (datetime):
                Shift end.

        Returns:
            when (str):
                The time range.
    """

    start = _format_clock(value=start_dt)
    end = _format_clock(value=end_dt)

    # Remove the first 'a.m.' or 'p.m.' if both are the same.
    if start.rsplit(' ', 1)[-1] == end.rsplit(' ', 1)[-1]:
        start = start.rsplit(' ', 1)[0]

    return f'{start}-{end}'


def _format_slot_when(
        shift: Dict[str, Any]
) -> str:
    """ Return the time range for a shift.

        Does not include the date, which is in the heading.

        Args:
            shift (Dict[str, Any]):
                A shift with 'start' and 'end' dates and times.

        Returns:
            when (str):
                The time range, or the original start value if it is
                invalid.
    """

    start_dt = parse_amplify_datetime(shift.get('start'))
    end_dt = parse_amplify_datetime(shift.get('end'))

    if start_dt is None or end_dt is None:
        return shift.get('start') or 'Time TBD'

    return _format_time_range(start_dt=start_dt, end_dt=end_dt)


def _format_day_heading(
        shift: Dict[str, Any]
) -> str:
    """ Return the date heading for a shift.

        Args:
            shift (Dict[str, Any]):
                A shift with a 'start' date and time.

        Returns:
            day (str):
                The shift's date, or an empty string if its start time
                is invalid.
    """

    start_dt = _shift_start_dt(shift=shift)

    if start_dt is None:
        return ''

    return _format_short_date(value=start_dt)
