#!/usr/bin/env python3
""" Choose the local database or the API for a command.

    The default is local mode, which uses the database. Remote mode
    requires the API service's address.

    The command line option for the address overrides the environment
    variable.
"""

# Imports - Python Standard Library
from os import getenv
from typing import Optional, Union

# Imports - Local
from star_pass._exceptions import ConfigurationError
from star_pass._logging import get_logger
from star_pass_client import Client, LocalClient

# Constants
# The variable with the API address, which is optional.
API_URL_VARIABLE = 'STAR_PASS_API_URL'

# The API token, which the API service also reads.
API_TOKEN_VARIABLE = 'STAR_PASS_API_TOKEN'  # nosec B105

# Module logger
logger = get_logger(__name__)


def service_url(
        supplied: Optional[str] = None
) -> Optional[str]:
    """ Return the API address, if it is set.

        Args:
            supplied (str, optional):
                The address from the command line. Defaults to None,
                which uses the environment variable.

        Returns:
            url (str | None):
                The API address, or None to use the local database.
    """

    return supplied or getenv(API_URL_VARIABLE) or None


def client_for(
        api_url: Optional[str] = None
) -> Union[Client, LocalClient]:
    """ Return the client for a command.

        Args:
            api_url (str, optional):
                The API service's address. Defaults to None, which uses
                the environment variable, or local mode if it is not
                set.

        Raises:
            ConfigurationError:
                If there is an address but no API token.

        Returns:
            client (Client | LocalClient):
                The remote or local client.
    """

    url = service_url(supplied=api_url)

    if url is None:
        return LocalClient()

    token = getenv(API_TOKEN_VARIABLE)

    if not token:
        message = (
            f'{API_TOKEN_VARIABLE} is not set, and {url} requires it. Set '
            'it, or remove the API address to use the local database.'
        )
        logger.error(message)
        raise ConfigurationError(message)

    return Client(base_url=url, token=token)
