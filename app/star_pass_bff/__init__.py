#!/usr/bin/env python3
""" The frontend service, which manages sessions and forwards requests
    to the API.

    Browsers use this service to reach the API. The service adds the
    API token to each request, and never sends the token to a browser.
    All requests have the same origin, so there is no CORS
    configuration.

    The frontend's container does not have the Amplify credential.

    This package must not import the core.

    To run it:

        uvicorn --factory star_pass_bff:create_app
"""

# Imports - Local
from ._app import create_app

__all__ = ['create_app']
