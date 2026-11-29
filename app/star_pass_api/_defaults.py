#!/usr/bin/env python3
""" star_pass_api default values.

    Separate from the core's settings, which do not include the API
    service's settings.
"""

# Imports - Python Standard Library
from os import getenv

# Imports - Local
from __version__ import __version__
# Use the core's functions to read settings.
from star_pass._defaults import float_env, int_env

# The API's bearer token.  Read it only from the environment, because
# other users on the host can see command line flags.
API_TOKEN = getenv('STAR_PASS_API_TOKEN')

# The minimum length of the API token.
API_TOKEN_MINIMUM_LENGTH = 32

# The principal ID for every caller that uses the API token.
API_PRINCIPAL_ID = 'static-token'

# The encoding for the API specification file.
FILE_ENCODING = 'utf-8'

# The path prefix for every endpoint.  Changes within a version must be
# additive.
API_VERSION_PREFIX = '/v1'

# The 'info' section of the API specification.
API_TITLE = 'star-pass'
API_VERSION = __version__
API_SUMMARY = 'Bulk volunteer shift operations for the Rose City Rollers.'
API_DESCRIPTION = (
    'The remote surface over the star-pass core. Everything the web '
    'interface can do is reachable here, and the command line client '
    'can do anything the web interface can.'
)

# The documentation's paths, which do not require authentication.
API_DOCS_PATH = '/docs'
API_REDOC_PATH = '/redoc'
API_OPENAPI_PATH = f'{API_VERSION_PREFIX}/openapi.json'

# How often an event stream checks for new job events.
JOB_EVENT_POLL_SECONDS = float_env(
    'STAR_PASS_JOB_EVENT_POLL_SECONDS',
    '0.5'
)

# How long an event stream can be idle before it sends a comment.
# Proxies can close idle connections.
JOB_EVENT_HEARTBEAT_SECONDS = float_env(
    'STAR_PASS_JOB_EVENT_HEARTBEAT_SECONDS',
    '15'
)

# The number of credential tests each caller can run, and the length of
# the rate limit period.
CREDENTIAL_TEST_ATTEMPTS = int_env(
    'STAR_PASS_CREDENTIAL_TEST_ATTEMPTS',
    '5'
)
CREDENTIAL_TEST_WINDOW_SECONDS = float_env(
    'STAR_PASS_CREDENTIAL_TEST_WINDOW_SECONDS',
    '60'
)

# The groups of endpoints in the API documentation.
API_TAG_SERVICE = 'service'
API_TAG_JOBS = 'jobs'
API_TAG_RUNS = 'runs'
