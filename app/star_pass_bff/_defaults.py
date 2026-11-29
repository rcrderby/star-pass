#!/usr/bin/env python3
""" What the front-end service was configured with.

    Separate from the API service's settings.  The frontend must not
    have access to the Amplify credential.
"""
# '_number' repeats a function in the core.  This package must not
# import the core, and 'tests/test_bff_configuration.py' checks that it
# does not.
# pylint: disable=duplicate-code

# Imports - Python Standard Library
from os import getenv
from pathlib import Path
from typing import Callable, TypeVar, Union

# Imports - Local
from ._exceptions import ConfigurationError

# What a setting below is read as.
Number = TypeVar('Number', int, float)


def _number(
        var_name: str,
        default: str,
        kind: Callable[[str], Number],
        description: str
) -> Number:
    """ Return a numeric setting, or say which one is unusable.

        An invalid value produces an error that names the variable.

        Args:
            var_name (str):
                Name of the environment variable to read.

            default (str):
                What to read when it is unset.

            kind (Callable[[str], Number]):
                What to read it as.

            description (str):
                How to describe an acceptable value.

        Raises:
            ConfigurationError:
                When the value cannot be read as that kind.

        Returns:
            value (Number):
                The number.
    """

    raw: Union[str, None] = getenv(var_name, default)

    try:
        return kind(raw)

    except (TypeError, ValueError) as error:
        raise ConfigurationError(
            f'{var_name} must be {description}, and is {raw!r}. It is '
            'read from the environment or the .env file at the '
            'repository root (see .env.example).'
        ) from error


# The API service's address.
API_URL = getenv('STAR_PASS_API_URL', 'http://api:8000')

# The token this service sends to the API.  Never send it to a browser.
API_TOKEN = getenv('STAR_PASS_API_TOKEN')

# Signs the session cookie and the CSRF token.  Required at startup.
SESSION_SECRET = getenv('STAR_PASS_SESSION_SECRET')

# The minimum length of the session secret.
SESSION_SECRET_MINIMUM_LENGTH = 32

# The browser's cookies.  The session cookie is HttpOnly.  The web UI
# must read the CSRF cookie to send its value in a header.
SESSION_COOKIE = 'star_pass_session'
CSRF_COOKIE = 'star_pass_csrf'
CSRF_HEADER = 'X-Star-Pass-CSRF'

# How long an unused session lasts.
SESSION_MAX_AGE_SECONDS = _number(
    var_name='STAR_PASS_SESSION_MAX_AGE_SECONDS',
    default='43200',
    kind=int,
    description='a whole number of seconds'
)

# Whether cookies are 'Secure'.  Turn this off only for local
# development over HTTP, where browsers reject Secure cookies.
COOKIES_ARE_SECURE = getenv(
    'STAR_PASS_COOKIES_SECURE',
    'true'
).strip().lower() not in ('false', 'no', '0')

# The log level.  The core reads the same variable.  '_logging' rejects
# an invalid level.
LOG_LEVEL = getenv(
    'LOG_LEVEL',
    'INFO'
)

# The path prefix for requests to proxy to the API.
API_PREFIX = '/api'

# How long to wait for the API on a request that is not a stream.
# Generous: the slow ones read Amplify.
REQUEST_TIMEOUT_SECONDS = _number(
    var_name='STAR_PASS_BFF_TIMEOUT_SECONDS',
    default='120',
    kind=float,
    description='a number of seconds'
)

# The directory of the web UI's files.  The web UI must have the same
# origin as this service, because it reads the CSRF cookie and the
# session cookie is 'SameSite=Strict'.
WEB_ROOT = Path(
    getenv(
        'STAR_PASS_WEB_ROOT',
        str(
            Path(__file__).parent.parent.parent / 'web'
        )
    )
)

# The file to return for the root path.  The application does not start
# without it.
WEB_INDEX = 'index.html'

# The paths the page routes itself, each answered with the page.
#
# List each path.  A catch-all path would return HTML for a missing
# JavaScript module.  'tests/test_web_routes.py' checks that this list
# matches the web UI's routes.
SCREEN_PATHS = (
    '/',
    '/runs',
    '/runs/{run_id}',
    '/runs/{run_id}/uncollected',
    '/runs/{run_id}/preview',
    '/runs/{run_id}/sent',
    '/settings'
)
