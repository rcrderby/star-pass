#!/usr/bin/env python3
""" Whether the service is up.

    This endpoint does not require authentication, so that container
    health checks and proxies can use it.

    Reports only that the service is running.  Do not check the database
    or Amplify here.  That would show their status to unauthenticated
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
        description='Always "ok": a reply at all is the health report.',
        examples=[HEALTH_STATUS_OK]
    )


@router.get(
    '/health',
    summary='Report that the service is serving',
    description=(
        'Answers without authentication, for a container runtime or a '
        'proxy deciding whether to route to this process. It reports '
        'that the process is serving and does not check the database '
        'or any upstream service.'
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
