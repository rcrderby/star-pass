#!/usr/bin/env python3
""" Tests the Amplify credential and the League Calendar key.

    Returns each test's result and the credential's last four
    characters.  Never return any other part of a credential.

    Reads one row from Amplify, and one event from each calendar. Does
    not read the responses' bodies.
"""

# Imports - Python Standard Library
from dataclasses import dataclass
from os import getenv
from typing import Optional, Tuple

# Imports - Local
from . import _defaults
from ._exceptions import UpstreamError
from ._helpers import amplify_headers, Helpers
from ._logging import get_logger

# Constants
BASE_AMPLIFY_URL = _defaults.BASE_AMPLIFY_URL
BASE_GCAL_ENDPOINT = _defaults.BASE_GCAL_ENDPOINT
BASE_GCAL_URL = _defaults.BASE_GCAL_URL
HTTP_TIMEOUT = _defaults.HTTP_TIMEOUT

# The environment variables for the credentials.
CREDENTIAL_VARIABLE = 'AMPLIFY_TOKEN'
CALENDAR_CREDENTIAL_VARIABLE = 'GCAL_TOKEN'

# The number of characters of a credential that can be shown.
VISIBLE_CHARACTERS = 4

# The Amplify path to read one active row from.
CHECK_PATH = 'responses'
CHECK_PARAMETERS = {
    'per_page': 1,
    'show_inactive': 'No'
}

# The parameters to read one event from a calendar.  Do not add the key
# here.
CALENDAR_CHECK_PARAMETERS = {
    'maxResults': 1
}

# The message when there is no Amplify credential.
NOT_CONFIGURED = (
    f'No Amplify token. Configure the {CREDENTIAL_VARIABLE} environment '
    'variable and restart the application.'
)

# The messages when there is no key, and when a calendar has no ID.
CALENDAR_NOT_CONFIGURED = (
    f'No League Calendar key. Configure the {CALENDAR_CREDENTIAL_VARIABLE} '
    'environment variable and restart the application.'
)
CALENDAR_ID_NOT_CONFIGURED = (
    'This calendar has no ID. Set the appropriate environment variable '
    'and restart the application.'
)

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class CredentialCheck:
    """ The result of testing the Amplify credential.

        Attributes:
            working (bool):
                Whether Amplify accepted the credential.

            last_four (str | None):
                The credential's last four characters, or None.

            reason (str | None):
                The reason the test failed, or None.
    """

    working: bool
    last_four: Optional[str]
    reason: Optional[str]


def check_credential(
        timeout: int = HTTP_TIMEOUT
) -> CredentialCheck:
    """ Test the Amplify credential.

        Returns a failed request as a result, with a redacted reason.

        Args:
            timeout (int, optional):
                The request's timeout.  Defaults to the configured
                value.

        Returns:
            checked (CredentialCheck):
                The result, the last four characters, and any reason for
                a failure.
    """

    credential = getenv(CREDENTIAL_VARIABLE)

    if not credential:
        logger.error(NOT_CONFIGURED)

        return CredentialCheck(
            working=False,
            last_four=None,
            reason=NOT_CONFIGURED
        )

    shown = credential[-VISIBLE_CHARACTERS:]

    try:
        Helpers().send_api_request(
            api_request_data={
                'method': 'GET',
                'url': f'{BASE_AMPLIFY_URL}/{CHECK_PATH}',
                'headers': amplify_headers(),
                'json': None,
                'timeout': timeout,
                'params': dict(CHECK_PARAMETERS)
            },
            display_request_status=False
        )

    except UpstreamError as error:
        return CredentialCheck(
            working=False,
            last_four=shown,
            reason=str(error)
        )

    message = f'The credential ending {shown} was accepted by Amplify'
    logger.info(message)

    return CredentialCheck(
        working=True,
        last_four=shown,
        reason=None
    )


@dataclass(frozen=True)
class CalendarAccess:
    """ The result of reading one calendar with the key.

        Attributes:
            calendar (str):
                The configured calendar's name, such as 'events'.

            working (bool):
                Whether the read succeeded.

            reason (str | None):
                The reason the read failed, or None.
    """

    calendar: str
    working: bool
    reason: Optional[str]


@dataclass(frozen=True)
class CalendarCredentialCheck:
    """ The result of testing the League Calendar key.

        Attributes:
            working (bool):
                Whether every configured calendar accepted it.

            last_four (str | None):
                The key's last four characters, or None.

            reason (str | None):
                The reason the test could not run, or None.

            calendars (Tuple[CalendarAccess, ...]):
                The results, in the order of the configured calendars.
                Empty when the test could not run.
    """

    working: bool
    last_four: Optional[str]
    reason: Optional[str]
    calendars: Tuple[CalendarAccess, ...]


def check_calendar(
        calendar: str,
        gcal_id: Optional[str],
        key: str,
        timeout: int
) -> CalendarAccess:
    """ Test the key with one calendar.

        Returns a failed request as a result.  The reason is redacted,
        because the request's URL includes the key.

        Args:
            calendar (str):
                The configured calendar's name.

            gcal_id (str | None):
                Its identifier, or None when none is configured.

            key (str):
                The key to read it with.

            timeout (int):
                How long to wait for the calendar.

        Returns:
            access (CalendarAccess):
                The result, and any reason for a failure.
    """

    if not gcal_id:
        return CalendarAccess(
            calendar=calendar,
            working=False,
            reason=CALENDAR_ID_NOT_CONFIGURED
        )

    try:
        Helpers().send_api_request(
            api_request_data={
                'method': 'GET',
                'url': f'{BASE_GCAL_URL}/{gcal_id}{BASE_GCAL_ENDPOINT}',
                'headers': dict(_defaults.BASE_HEADERS),
                'json': None,
                'timeout': timeout,
                'params': {**CALENDAR_CHECK_PARAMETERS, 'key': key}
            },
            display_request_status=False
        )
    except UpstreamError as error:
        return CalendarAccess(
            calendar=calendar,
            working=False,
            reason=str(error)
        )

    return CalendarAccess(calendar=calendar, working=True, reason=None)


def check_calendar_credential(
        timeout: int = HTTP_TIMEOUT
) -> CalendarCredentialCheck:
    """ Test the key with each configured calendar.

        Args:
            timeout (int, optional):
                Each request's timeout.  Defaults to the configured
                value.

        Returns:
            checked (CalendarCredentialCheck):
                The overall result, the last four characters, and each
                calendar's result.
    """

    key = getenv(CALENDAR_CREDENTIAL_VARIABLE)

    if not key:
        logger.error(CALENDAR_NOT_CONFIGURED)

        return CalendarCredentialCheck(
            working=False,
            last_four=None,
            reason=CALENDAR_NOT_CONFIGURED,
            calendars=()
        )

    shown = key[-VISIBLE_CHARACTERS:]
    calendars = tuple(
        check_calendar(
            calendar=name,
            gcal_id=settings['gcal_id'],
            key=key,
            timeout=timeout
        )
        for name, settings in _defaults.GCAL_CALENDARS.items()
    )
    working = bool(calendars) and all(
        access.working for access in calendars
    )

    accepted = sum(access.working for access in calendars)
    message = (
        f'The League Calendar key ending {shown} was accepted by '
        f'{accepted} of {len(calendars)} '
        f'{"calendar" if len(calendars) == 1 else "calendars"}'
    )
    logger.info(message)

    return CalendarCredentialCheck(
        working=working,
        last_four=shown,
        reason=None,
        calendars=calendars
    )
