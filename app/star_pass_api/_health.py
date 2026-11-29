#!/usr/bin/env python3
""" Check whether the service is running.

    This endpoint does not require authentication, so that container
    health checks and proxies can use it.

    Reports only that the service is running. Do not check the database
    or Amplify here. That would show their status to unauthenticated
    callers.
"""

# Imports - Third-Party
from fastapi import APIRouter
from pydantic import BaseModel, Field

# Imports - Local
from ._defaults import API_TAG_SERVICE

# Constants
HEALTH_STATUS_OK = 'ok'

router = APIRouter(tags=[API_TAG_SERVICE])


class Health(BaseModel):
    """ The service's status. """

    status: str = Field(
        description=(
            'Always "ok", because a response means that the service is '
            'running.'
        ),
        examples=[HEALTH_STATUS_OK]
    )


@router.get(
    '/health',
    summary='Check that the service is running',
    description=(
        'Does not require authentication, so that a container or a proxy '
        'can use it. Does not check the database, Amplify, or the League '
        'Calendar.'
    ),
    response_model=Health
)
async def get_health() -> Health:
    """ Return the service's status.

        Args:
            None.

        Returns:
            health (Health):
                The status, which is always 'ok'.
    """

    return Health(status=HEALTH_STATUS_OK)
