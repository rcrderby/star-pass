#!/usr/bin/env python3
""" Checks for the service's required settings.

    Checks the API token, the session secret, and the web UI's files
    when the application is built.
"""

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError


def check_configuration() -> None:
    """ Raise an error if a required value is missing or invalid.

        Stops the application from starting if a required value is
        missing.

        Args:
            None.

        Raises:
            ConfigurationError:
                If a required value is missing or invalid.

        Returns:
            None.
    """

    if not _defaults.API_TOKEN:
        raise ConfigurationError(
            'No API token. Set STAR_PASS_API_TOKEN and restart star-pass.'
        )

    if not _defaults.SESSION_SECRET:
        raise ConfigurationError(
            'No session secret. Set STAR_PASS_SESSION_SECRET and restart '
            'star-pass.'
        )

    if len(_defaults.SESSION_SECRET) < _defaults.SESSION_SECRET_MINIMUM_LENGTH:
        raise ConfigurationError(
            'STAR_PASS_SESSION_SECRET must be at least '
            f'{_defaults.SESSION_SECRET_MINIMUM_LENGTH} characters. '
            'Generate a new secret and restart star-pass.'
        )

    if not (_defaults.WEB_ROOT / _defaults.WEB_INDEX).is_file():
        raise ConfigurationError(
            f'There is no {_defaults.WEB_INDEX} file in '
            f'{_defaults.WEB_ROOT}. Set STAR_PASS_WEB_ROOT to the '
            'directory that contains the web UI.'
        )

    return None
