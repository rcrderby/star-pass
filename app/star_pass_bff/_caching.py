#!/usr/bin/env python3
""" The 'Cache-Control' header for the web UI's files.

    'no-cache' makes a browser check with the server before it reuses
    a file. Proxied API responses keep the API's own header.
"""

# Imports - Python Standard Library
from typing import Awaitable, Callable

# Imports - Third-Party
from fastapi import FastAPI, Request, Response

# Imports - Local
from . import _defaults

# Constants
# Set on every response except proxied API responses.
CACHE_CONTROL = 'no-cache'


def is_proxied(
        path: str
) -> bool:
    """ Return whether this service forwards a path to the API.

        Args:
            path (str):
                The request's path.

        Returns:
            proxied (bool):
                Whether the path is the API prefix or a path below it.
    """

    return (
        path == _defaults.API_PREFIX
        or path.startswith(f'{_defaults.API_PREFIX}/')
    )


def add_cache_headers(
        api: FastAPI
) -> None:
    """ Set 'Cache-Control' on responses that do not come from the API.

        Args:
            api (FastAPI):
                The application to set it on.

        Returns:
            None.
    """

    @api.middleware('http')
    async def _set_cache_control(
            request: Request,
            call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """ Set the header on a response that does not come from the
            API.
        """
        response = await call_next(request)

        if not is_proxied(path=request.url.path):
            response.headers['Cache-Control'] = CACHE_CONTROL

        return response

    return None
