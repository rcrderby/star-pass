#!/usr/bin/env python3
""" Response models for the credential tests.

    The results of the Amplify and League Calendar credential tests.
"""

# Imports - Python Standard Library
from typing import List, Optional

# Imports - Third-Party
from pydantic import Field

# Imports - Local
from ._schemas import ApiModel


class CredentialView(ApiModel):
    """ The result of the Amplify token test. """

    working: bool = Field(
        description=(
            "Whether Amplify accepted the service's token. False if the "
            'token was refused or is not configured.'
        ),
        examples=[True]
    )
    last_four: Optional[str] = Field(
        default=None,
        description=(
            "The token's last four characters, or null when no token is "
            'configured. The full token is not visible.'
        ),
        examples=['4f2a']
    )
    reason: Optional[str] = Field(
        default=None,
        description=(
            'Why the token did not work, or null when it did.'
        ),
        examples=[None]
    )


class CalendarAccessView(ApiModel):
    """ The result of the League Calendar key test for one calendar. """

    calendar: str = Field(
        description="The calendar's key.",
        examples=['events']
    )
    working: bool = Field(
        description='Whether the service read this calendar with its key.',
        examples=[True]
    )
    reason: Optional[str] = Field(
        default=None,
        description=(
            'Why the read was not successful, or null when it was.'
        ),
        examples=[None]
    )


class CalendarCredentialView(ApiModel):
    """ The result of the League Calendar key test. """

    working: bool = Field(
        description=(
            'Whether the service read every configured calendar with its '
            'key. False if a read was not successful or no key is '
            'configured.'
        ),
        examples=[True]
    )
    last_four: Optional[str] = Field(
        default=None,
        description=(
            "The key's last four characters, or null when no key is "
            'configured. The full key is not visible.'
        ),
        examples=['9c1e']
    )
    reason: Optional[str] = Field(
        default=None,
        description=(
            'Why no calendar was read, or null when the calendars were '
            "read. Each calendar's own reason is under `calendars`."
        ),
        examples=[None]
    )
    calendars: List[CalendarAccessView] = Field(
        description=(
            'The result for each configured calendar, in configuration '
            'order. Empty when no calendar was read.'
        )
    )
