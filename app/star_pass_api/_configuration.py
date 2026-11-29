#!/usr/bin/env python3
""" The endpoint for the service's configuration.

    Read-only.  To change a setting, change the environment and restart
    the service.

    Do not return credentials, calendar IDs, or upstream addresses.
"""

# Imports - Third-Party
from fastapi import APIRouter

# Imports - Local
from star_pass_contract import (
    ConfigView,
    CredentialTestLimitView,
    to_config_view
)
from . import _defaults
from ._security import Principal, requires, SCOPE_CONFIG_READ

router = APIRouter(tags=[_defaults.API_TAG_SERVICE])


@router.get(
    '/config',
    summary='Report what the service was configured with',
    description=(
        'The settings collections use, as the service read them at '
        'startup. To change a setting or a credential, edit its value '
        'in your `.env` file and restart `star-pass`.\n\nLists the '
        'calendars a collection request may name.'
    ),
    response_model=ConfigView
)
async def get_config(
        principal: Principal = requires(SCOPE_CONFIG_READ)
) -> ConfigView:
    """ Return the settings the service is running on.

        Args:
            principal (Principal):
                The authenticated caller.

        Returns:
            config (ConfigView):
                The service's configuration.
    """

    del principal

    return to_config_view(
        credential_test_limit=CredentialTestLimitView(
            attempts=_defaults.CREDENTIAL_TEST_ATTEMPTS,
            window_seconds=int(_defaults.CREDENTIAL_TEST_WINDOW_SECONDS)
        )
    )
