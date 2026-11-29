#!/usr/bin/env python3
""" The front end's own service: session, CSRF, and a proxy.

    Browsers use this service to reach the API.  The service adds the
    API token to each request, and never sends the token to a browser.
    All requests have the same origin, so there is no CORS
    configuration.

    The frontend's container does not have the Amplify credential.

    This package must not import the core.

    Run it with:

        uvicorn --factory star_pass_bff:create_app
"""

# Imports - Local
from ._app import create_app

__all__ = ['create_app']
