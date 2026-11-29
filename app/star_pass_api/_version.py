#!/usr/bin/env python3
""" Which version of star-pass is serving.

    Requires authentication, so that unauthenticated callers cannot see
    which version is running.
"""

# Imports - Third-Party
from fastapi import APIRouter
from pydantic import BaseModel, Field

# Imports - Local
from . import _defaults
from ._security import Principal, requires, SCOPE_CONFIG_READ

router = APIRouter(tags=[_defaults.API_TAG_SERVICE])


class Version(BaseModel):
    """ The running version of the application. """

    version: str = Field(
        description="The service's `star-pass` version.",
        examples=[_defaults.API_VERSION]
    )


@router.get(
    '/version',
    summary="Show the service's version",
    description=(
        'Returns the version of `star-pass` that the service is running.'
    ),
    response_model=Version
)
async def get_version(
        principal: Principal = requires(SCOPE_CONFIG_READ)
) -> Version:
    """ Return the running version.

        Args:
            principal (Principal):
                The authenticated caller.

        Returns:
            version (Version):
                The version of the application that is serving.
    """

    del principal

    return Version(version=_defaults.API_VERSION)
