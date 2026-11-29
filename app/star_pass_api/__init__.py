#!/usr/bin/env python3
""" The remote surface over the star-pass core.

    The API service.  The domain logic is in 'star_pass', which must not
    import this package.

    The command line client's local mode uses the core without this
    service.

    Run it with:

        uvicorn --factory star_pass_api:create_app
"""

# Imports - Local
from ._app import create_app

__all__ = ['create_app']
