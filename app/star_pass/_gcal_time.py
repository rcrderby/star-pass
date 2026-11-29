#!/usr/bin/env python3
""" Google Calendar search window.

    Validates the start and end of a calendar search.  Do not add
    default values, because an old window has no new events.

    A time with no UTC offset is in 'GCAL_TIMEZONE', and adjusts for
    Daylight Saving Time.
"""

# Imports - Python Standard Library
from datetime import date, datetime, timedelta
from os import getenv
from typing import Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Imports - Local
from . import _defaults
from ._logging import get_logger

# The time zone for values with no UTC offset.
GCAL_TIMEZONE = _defaults.GCAL_TIMEZONE

# Module logger
logger = get_logger(__name__)


def gcal_timezone() -> ZoneInfo:
    """ Read the time zone applied to offset-less window values.

        Raises:
            ValueError:
                If 'GCAL_TIMEZONE' does not name a known time zone.

        Returns:
            timezone (ZoneInfo):
                The configured time zone.
    """

    name = getenv('GCAL_TIMEZONE', GCAL_TIMEZONE)

    # 'ZoneInfoNotFoundError' is a subclass of 'KeyError', so raise a
    # clearer error.
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as error:
        message = (
            f'GCAL_TIMEZONE is not a known time zone: {name!r}. Use an '
            'IANA name, such as America/Los_Angeles.'
        )
        logger.error(message)
        raise ValueError(message) from error


def _parse_gcal_time(
        name: str,
        value: str,
        timezone: ZoneInfo
) -> datetime:
    """ Parse a calendar search window value.

        A value with no UTC offset uses 'timezone', which adjusts for
        Daylight Saving Time.  A value with an offset does not change.

        Args:
            name (str):
                Environment variable name, for the error message.

            value (str):
                An ISO 8601 date or datetime, such as '2099-01-01',
                '2099-01-01T00:00', or '2099-01-01T00:00:00-08:00'.

            timezone (ZoneInfo):
                Time zone applied when 'value' has no UTC offset.

        Raises:
            ValueError:
                If 'value' is not a valid ISO 8601 date or datetime.

        Returns:
            parsed (datetime):
                The parsed, time zone aware datetime.
    """

    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as error:
        message = (
            f'{name} is not a valid date and time: {value!r}. Use a local '
            'date, such as 2099-01-01, or an ISO 8601 date and time, such '
            'as 2099-01-01T00:00:00-08:00.'
        )
        logger.error(message)
        raise ValueError(message) from error

    # Accept times during a Daylight Saving Time change.  Windows
    # usually start and end at midnight, and the change is at 02:00.
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone)

    return parsed


def _order_message(
        start: str,
        end: str,
        start_name: str,
        end_name: str
) -> str:
    """ Return what to say about a window that does not move forward.

        Args:
            start (str):
                First moment the window covers.

            end (str):
                Moment the window stops covering, exclusive.

            start_name (str):
                What to call the first value.

            end_name (str):
                What to call the second value.

        Returns:
            message (str):
                The message.  If the end is a date, the message shows
                the last day of the window.
    """

    try:
        last_day = date.fromisoformat(end) - timedelta(days=1)
    except ValueError:
        return (
            f'{start_name} ({start}) must be earlier than '
            f'{end_name} ({end}).'
        )

    return (
        f'{start_name} ({start}) must be on or before '
        f'{end_name} ({last_day.isoformat()}).'
    )


def resolve_window(
        start: str,
        end: str,
        start_name: str,
        end_name: str
) -> Tuple[str, str]:
    """ Return a window's start and end for a calendar request.

        Args:
            start (str):
                The start of the window, as an ISO 8601 date or
                datetime.

            end (str):
                The exclusive end of the window.  If it is a date, error
                messages show the day before it.

            start_name (str):
                The start's name for the error message.

            end_name (str):
                What to call the second value in a message.

        Raises:
            ValueError:
                If a value or 'GCAL_TIMEZONE' is invalid, or the window
                does not end after it starts.

        Returns:
            window (Tuple[str, str]):
                The start and end, as ISO 8601 strings with a UTC
                offset.
    """

    # Validate the values here, because the API may not report an error.
    timezone = gcal_timezone()
    parsed_start = _parse_gcal_time(
        name=start_name,
        value=start,
        timezone=timezone
    )
    parsed_end = _parse_gcal_time(
        name=end_name,
        value=end,
        timezone=timezone
    )

    # Compare the times with their UTC offsets.
    if parsed_start >= parsed_end:
        message = _order_message(
            start=start,
            end=end,
            start_name=start_name,
            end_name=end_name
        )
        logger.error(message)
        raise ValueError(message)

    # The API requires a UTC offset.  The log also includes it.
    resolved_start = parsed_start.isoformat()
    resolved_end = parsed_end.isoformat()
    message = (
        f'League Calendar date range: {resolved_start} to {resolved_end}'
    )
    logger.info(message)

    return resolved_start, resolved_end
