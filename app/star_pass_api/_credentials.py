#!/usr/bin/env python3
""" Endpoints that test the service's credentials.

    Tests the Amplify credential and the League Calendar key. Do not
    add an endpoint that changes a credential.

    Returns each test's result and the credential's last four
    characters. Do not return any other part of a credential.

    Each caller has a rate limit, because each test sends an upstream
    request.
"""

# Imports - Third-Party
from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

# Imports - Local
from star_pass._credentials import (
    check_calendar_credential,
    check_credential
)
from star_pass_contract import (
    CalendarCredentialView,
    CredentialView,
    to_calendar_credential_view,
    to_credential_view
)
from . import _defaults
from ._limiting import RateLimit
from ._problems import too_many
from ._security import Principal, requires, SCOPE_CONFIG_READ

router = APIRouter(tags=[_defaults.API_TAG_SERVICE])


def per_window(seconds: float) -> str:
    """ Return the name of a rate limit period, such as 'minute' or '30
        seconds'.

        Args:
            seconds (float):
                The length of the period.

        Returns:
            window (str):
                The text to use after "every" or "per".
    """

    whole = int(seconds)

    if whole == 60:
        return 'minute'

    if whole % 60 == 0:
        return f'{whole // 60} minutes'

    return f'{whole} seconds'


# The message for a caller who exceeds the rate limit. The
# 'Retry-After' header has the time to wait.
TOO_OFTEN = (
    f'You have used all {_defaults.CREDENTIAL_TEST_ATTEMPTS} tests allowed '
    f'every {per_window(_defaults.CREDENTIAL_TEST_WINDOW_SECONDS)}. Try '
    'again later.'
)

# The rate limits. Each credential has its own limit.
TESTS = RateLimit(
    allowed=_defaults.CREDENTIAL_TEST_ATTEMPTS,
    window_seconds=_defaults.CREDENTIAL_TEST_WINDOW_SECONDS
)
CALENDAR_TESTS = RateLimit(
    allowed=_defaults.CREDENTIAL_TEST_ATTEMPTS,
    window_seconds=_defaults.CREDENTIAL_TEST_WINDOW_SECONDS
)


def claim_or_refuse(
        limit: RateLimit,
        principal: Principal
) -> None:
    """ Count a caller's credential test, or refuse it.

        Args:
            limit (RateLimit):
                The credential test's rate limit.

            principal (Principal):
                The caller to count the test for.

        Raises:
            HTTPException:
                429 when the caller exceeds the rate limit.
    """

    wait = limit.claim(caller=principal.id)

    if wait is not None:
        raise too_many(
            detail=TOO_OFTEN,
            # Round up, so that a retry is after the limit ends.
            retry_after=int(wait) + 1
        )


@router.post(
    '/credentials/test',
    summary="Test the service's Amplify token",
    description=(
        'Sends one read request to Amplify, and indicates whether or not '
        "Amplify accepted the token. The token's last four characters are "
        'visible in the response. To change the token, edit its value in '
        'your `.env` file and restart `star-pass`.\n\n'
        'A refused token is a result, not an application error.\n\n'
        'The API rate limits this test for each caller. A request over '
        'the limit receives a `429` response with a `Retry-After` header, '
        'and is not sent to Amplify.\n\n'
        'This request stores no data and does not use an idempotency key.'
    ),
    response_model=CredentialView
)
async def test_credential(
        principal: Principal = requires(SCOPE_CONFIG_READ)
) -> CredentialView:
    """ Return whether Amplify accepts the configured token.

        Args:
            principal (Principal):
                The authenticated caller. The rate limit applies to
                each caller.

        Raises:
            HTTPException:
                429 when the caller exceeds the rate limit.

        Returns:
            checked (CredentialView):
                Whether the token works, and its last four characters.
    """

    claim_or_refuse(limit=TESTS, principal=principal)

    return to_credential_view(
        # Use a worker thread, because the request to Amplify blocks the
        # event loop.
        checked=await run_in_threadpool(check_credential)
    )


@router.post(
    '/credentials/calendar/test',
    summary="Test the service's League Calendar key",
    description=(
        'Reads one event from each configured calendar, and indicates '
        "whether or not each read was successful. The key's last four "
        'characters are visible in the response. To change the key, edit '
        'its value in your `.env` file and restart `star-pass`.\n\n'
        "Each calendar produces its own result because Google's API may "
        'successfully authenticate a key and determine the key is not '
        'authorized for a calendar. A refused key is a result, not an '
        'application error.\n\n'
        'The API rate limits this test for each caller, separately from '
        'the Amplify test. A request over the limit receives a `429` '
        'response with a `Retry-After` header, and is not sent to '
        'Google.\n\n'
        'This request stores no data and does not use an idempotency key.'
    ),
    response_model=CalendarCredentialView
)
async def test_calendar_credential(
        principal: Principal = requires(SCOPE_CONFIG_READ)
) -> CalendarCredentialView:
    """ Return whether each calendar accepts the configured key.

        Args:
            principal (Principal):
                The authenticated caller. The rate limit applies to
                each caller.

        Raises:
            HTTPException:
                429 when the caller exceeds the rate limit.

        Returns:
            checked (CalendarCredentialView):
                Each calendar's result, and the key's last four
                characters.
    """

    claim_or_refuse(limit=CALENDAR_TESTS, principal=principal)

    return to_calendar_credential_view(
        # Use a worker thread, because the request to Google blocks the
        # event loop.
        checked=await run_in_threadpool(check_calendar_credential)
    )
