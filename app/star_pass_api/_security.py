#!/usr/bin/env python3
""" Authentication and scopes.

    'get_principal' authenticates every caller.  Do not read the token
    or the Authorization header anywhere else.

    Every route that requires authentication declares its scopes. The
    API token has every scope.

    Returns 401 and a challenge when authentication fails.  Returns 403
    when the caller does not have a required scope.
"""

# Imports - Python Standard Library
from dataclasses import dataclass
from secrets import compare_digest
from typing import FrozenSet, Optional

# Imports - Third-Party
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
    SecurityScopes
)

# Imports - Local
from star_pass._exceptions import ConfigurationError
from star_pass._logging import get_logger
from . import _defaults

# Constants
# The scopes, named for a resource and an action.
SCOPE_RUNS_READ = 'runs:read'
SCOPE_RUNS_WRITE = 'runs:write'
SCOPE_SEND_EXECUTE = 'send:execute'
SCOPE_CONFIG_READ = 'config:read'
SCOPES = {
    SCOPE_RUNS_READ: 'Read runs, revisions, events and the change log.',
    SCOPE_RUNS_WRITE: 'Collect a run and edit what it collected.',
    SCOPE_SEND_EXECUTE: 'Create shifts in Amplify.',
    SCOPE_CONFIG_READ: 'Read the service configuration and version.'
}

# The header for the authentication challenge, which RFC 9110 requires
# in a 401 response.
AUTHENTICATE_HEADER = 'WWW-Authenticate'
AUTHENTICATE_CHALLENGE = 'Bearer'

# Adds bearer authentication to the API specification.  'get_principal'
# returns the error for a missing token, so that it is a problem
# document.
bearer_scheme = HTTPBearer(
    scheme_name='Bearer token',
    description='The value of STAR_PASS_API_TOKEN.',
    auto_error=False
)

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class Principal:
    """ An authenticated caller and its scopes.

        Attributes:
            id (str):
                The ID to record with the caller's changes.

            scopes (FrozenSet[str]):
                What this caller is allowed to do.
    """

    id: str
    scopes: FrozenSet[str]


def api_token() -> str:
    """ Return the configured API token.

        Checks the token's length.  Tests can set the token by changing
        one attribute.

        '_defaults' reads the token when it is imported, so a new token
        requires a restart.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the token is missing or too short.

        Returns:
            token (str):
                The token a caller has to present.
    """

    token = _defaults.API_TOKEN

    if not token:
        message = (
            'STAR_PASS_API_TOKEN is not set. The service authenticates '
            'every request against it and will not start without one.'
        )
        logger.error(message)
        raise ConfigurationError(message)

    if len(token) < _defaults.API_TOKEN_MINIMUM_LENGTH:
        message = (
            'STAR_PASS_API_TOKEN must be at least '
            f'{_defaults.API_TOKEN_MINIMUM_LENGTH} characters. Generate '
            'a new token and try again.'
        )
        logger.error(message)
        raise ConfigurationError(message)

    return token


def check_configuration() -> None:
    """ Fail now if the service cannot authenticate anyone.

        Stops the application from starting if the token is missing or
        too short.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the token is missing or unusable.

        Returns:
            None.
    """

    api_token()

    return None


def _unauthenticated(
        reason: str
) -> HTTPException:
    """ Return the failure for a caller the service cannot identify.

        Args:
            reason (str):
                Why authentication failed.

        Returns:
            error (HTTPException):
                A 401 error with the challenge.
    """

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=reason,
        headers={AUTHENTICATE_HEADER: AUTHENTICATE_CHALLENGE}
    )


async def get_principal(
        security_scopes: SecurityScopes,
        credentials: Optional[HTTPAuthorizationCredentials] = Depends(
            bearer_scheme
        )
) -> Principal:
    """ Authenticate the caller, and check its scopes.

        Use this dependency to read the token.

        Args:
            security_scopes (SecurityScopes):
                Scopes the route declared.

            credentials (HTTPAuthorizationCredentials, optional):
                The parsed Authorization header, or None when it is
                missing or invalid.

        Raises:
            HTTPException:
                401 when authentication fails, and 403 when the caller
                does not have a required scope.

            ConfigurationError:
                If the service has no token to check against.

        Returns:
            principal (Principal):
                Who is calling.
    """

    if credentials is None:
        raise _unauthenticated(
            reason='This endpoint requires a bearer token.'
        )

    # Use a constant-time comparison to protect the token.  Compare
    # bytes, because the string comparison does not accept non-ASCII
    # characters.
    presented = credentials.credentials.encode('utf-8')
    expected = api_token().encode('utf-8')

    if not compare_digest(presented, expected):
        raise _unauthenticated(
            reason='The bearer token is not valid.'
        )

    principal = Principal(
        id=_defaults.API_PRINCIPAL_ID,
        scopes=frozenset(SCOPES)
    )

    missing = set(security_scopes.scopes) - principal.scopes
    if missing:
        message = (
            'This endpoint requires the '
            f'{", ".join(sorted(missing))} scope.'
        )
        logger.warning(message)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=message
        )

    return principal


def requires(
        *scopes: str
) -> Security:
    """ Declare the scopes a route needs.

        Args:
            *scopes (str):
                The route's required scopes.

        Returns:
            dependency (Security):
                A dependency that requires those scopes.
    """

    return Security(
        get_principal,
        scopes=list(scopes)
    )
