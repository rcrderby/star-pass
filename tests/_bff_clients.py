#!/usr/bin/env python3
""" A browser and a test API for the frontend service.

    Replace the API connection after the application starts, because
    startup creates the real one. Enter the test client to run startup.

    The API always returns the same response.
"""

# Imports - Python Standard Library
from typing import Tuple

# Imports - Third-Party
import httpx2
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Imports - Local
from star_pass_bff import _defaults, create_app


def _answer(
        _request: httpx2.Request
) -> httpx2.Response:
    """ Return a response from the API.

        Args:
            _request (httpx2.Request):
                The request, which is not used.

        Returns:
            answer (httpx2.Response):
                Always return an empty list of runs.
    """

    return httpx2.Response(
        status_code=200,
        json={'runs': []}
    )


def opened() -> Tuple[TestClient, FastAPI]:
    """ Return a browser for the frontend service, and its test API.

        Returns:
            opened (Tuple[TestClient, FastAPI]):
                A client for the started application, and the
                application.
    """

    api = create_app()
    client = TestClient(api)
    client.__enter__()  # pylint: disable=unnecessary-dunder-call
    api.state.api = httpx2.AsyncClient(
        transport=httpx2.MockTransport(_answer),
        base_url=_defaults.API_URL
    )

    return client, api
