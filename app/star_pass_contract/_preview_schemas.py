#!/usr/bin/env python3
""" Response models for a preview.

    The preview of the shifts a send would create.  'star_pass._preview'
    calculates the values.
"""

# Imports - Python Standard Library
from typing import List

# Imports - Third-Party
from pydantic import Field

# Imports - Local
from star_pass._preview import BLOCKER_REASONS
from ._schemas import ApiModel


# The API publishes this docstring.
class PreviewTotalsView(ApiModel):
    """ What a send would do, totaled over the entire revision. """

    will_create: int = Field(
        description=(
            'Shifts a send would create, not including shifts already '
            'in Amplify. Counted by need ID, date, start, and end. Two '
            'events that would create the same shift count once. A '
            'send confirms against this number.'
        )
    )
    already_in_amplify: int = Field(
        description=(
            'Shifts in the revision that Amplify already has, read '
            'from the opportunities in Amplify. A send skips them.'
        )
    )
    repeated_rows: int = Field(
        description=(
            'How many shifts the revision includes more than once. '
            'Each repeated shift is created once.'
        )
    )
    blocking_events: int = Field(
        description=(
            'Events that cannot be sent. While this is above 0, the '
            'run may not be sent.'
        )
    )


class PreviewRowView(ApiModel):
    """ What one Amplify opportunity would receive. """

    need_id: str = Field(
        description='The Amplify need ID for the shifts.'
    )
    title: str | None = Field(
        default=None,
        description=(
            "The opportunity's title, or null when the collection did not "
            'read one.'
        )
    )
    will_create: int = Field(
        description=(
            'Shifts this opportunity would receive, not including '
            'shifts it already has.'
        )
    )
    already_in_amplify: int = Field(
        description=(
            'Shifts this opportunity already has. A send skips them. '
            'When `willCreate` is 0, a send creates no shifts for this '
            'opportunity.'
        )
    )
    slots: int = Field(
        description=(
            'Volunteer count across the shifts a send would create. '
            'Skipped shifts are not included.'
        )
    )
    first_date: str | None = Field(
        default=None,
        description=(
            'The first date a shift would be created on, or null when '
            'there are none.'
        )
    )
    last_date: str | None = Field(
        default=None,
        description=(
            'The last date a shift would be created on, or null when '
            'there are none. Includes only the shifts that would be '
            'created.'
        )
    )


class SkippedShiftView(ApiModel):
    """ One shift in the revision that Amplify already has. Each skipped
        shift is listed by date and time.
    """

    need_id: str = Field(
        description=(
            'The Amplify need ID for the shift.'
        )
    )
    date: str = Field(
        description="The shift's date, as an ISO date."
    )
    shift_start: str = Field(
        description="The shift's start time."
    )
    shift_end: str = Field(
        description="The shift's end time."
    )


class BlockerView(ApiModel):
    """ One reason an event cannot become a shift. """

    event_id: str = Field(
        description='The title of the event that cannot be sent.'
    )
    reason: str = Field(
        description=(
            f"The reason: {', '.join(BLOCKER_REASONS)}. An event with two "
            'reasons is listed twice.'
        )
    )


class PreviewView(ApiModel):
    """ What sending the current revision would create, grouped by
        Amplify opportunity. Several categories may share one
        opportunity.

        The service reads every opportunity from Amplify to answer. The
        totals do not include shifts already in Amplify. A send checks
        Amplify again before it writes.
    """

    totals: PreviewTotalsView = Field(
        description=(
            'What a send would do, totaled over the entire revision.'
        )
    )
    rows: List[PreviewRowView] = Field(
        description=(
            'One row for each opportunity with shifts in the revision, '
            'including opportunities whose shifts are all in Amplify. The '
            'rows are in order of title, and then need ID. A row with no '
            'title uses its need ID. Clients display the rows in this '
            'order.'
        )
    )
    skipped: List[SkippedShiftView] = Field(
        description=(
            'Every shift Amplify already has, by need ID and then by '
            'time. A send skips these shifts.'
        )
    )
    blockers: List[BlockerView] = Field(
        description=(
            'Every reason an event cannot be sent, in the order the '
            'events are displayed.'
        )
    )
