#!/usr/bin/env python3
""" Creates a run's events and opportunities.

    Collecting events and adding an event both use these functions, so
    that they create the same shifts.

    These functions do not read a calendar or the database.
"""

# Imports - Python Standard Library
from datetime import datetime

# Imports - Local
from . import _defaults
from ._helpers import CategoryMatch, Helpers
from ._opportunities import public_url, read_need, title_of
from ._records import Event, Opportunity
from ._shift_timing import role_timings, shift_times

# Constants
ISO_DATE_FORMAT = _defaults.ISO_DATE_FORMAT
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT


def event_from(
        identifier: str,
        title: str,
        start: datetime,
        end: datetime,
        matched: CategoryMatch,
        *,
        added_by_hand: bool = False
) -> Event:
    """ Create an event.

        Args:
            identifier (str):
                The event's calendar ID.

            title (str):
                The event's title, exactly as it is in the League
                Calendar.

            start (datetime):
                The event's start time, in the calendar's time zone.

            end (datetime):
                When the event ends, in the same time zone.

            matched (CategoryMatch):
                The category that matches the title.

            added_by_hand (bool):
                Whether a user added the event. Defaults to False, for
                a collected event.

        Raises:
            ValidationError:
                If the event cannot become a correct shift.

        Returns:
            event (Event):
                The event, with a role for each need ID, and its
                collected category for use by an undo.
    """

    timings = role_timings(matched=matched, title=title)

    # An event with no opportunity uses its calendar times. It has no
    # roles, so it blocks the run.
    shift_start, shift_end = (
        shift_times(
            start=start,
            end=end,
            timings=timings,
            title=title
        )
        if timings
        else (
            start.strftime(SIMPLE_TIME_FORMAT),
            end.strftime(SIMPLE_TIME_FORMAT)
        )
    )

    return Event(
        id=identifier,
        title=title,
        date=start.strftime(ISO_DATE_FORMAT),
        calendar_start=start.strftime(SIMPLE_TIME_FORMAT),
        calendar_end=end.strftime(SIMPLE_TIME_FORMAT),
        shift_start=shift_start,
        shift_end=shift_end,
        category=matched.category,
        collected_category=matched.category,
        match=matched.match,
        added_by_hand=added_by_hand,
        roles=tuple(timings)
    )


def opportunity_read(
        helpers: Helpers,
        need_id: str
) -> Opportunity:
    """ Return an opportunity, with its title from Amplify.

        Collecting events and adding an event both use this function.

        Does not include shift timing, which is part of each role.

        Args:
            helpers (Helpers):
                Sends the request to Amplify.

            need_id (str):
                The Amplify need ID.

        Raises:
            UpstreamError:
                If the opportunity cannot be read.

        Returns:
            opportunity (Opportunity):
                The opportunity to store.
    """

    return Opportunity(
        need_id=need_id,
        title=title_of(
            need=read_need(helpers=helpers, need_id=need_id)
        ),
        url=public_url(need_id=need_id)
    )
