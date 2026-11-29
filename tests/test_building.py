#!/usr/bin/env python3
""" Tests for creating events.

    Other tests cover collecting events and adding an event.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from datetime import datetime
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._building import event_from
from star_pass._helpers import CategoryMatch, Helpers

# Constants
# Two titles. The "events" calendar's data model matches only the first
# one.
MATCHED_TITLE = 'Petals Scrimmage'
UNMATCHED_TITLE = 'Quilting Circle Meetup'

# An event that ends on the next day. It must not have an opportunity,
# because a shift must end on the same day.
LATE_START = datetime(2026, 9, 11, 23, 0)
LATE_END = datetime(2026, 9, 12, 1, 0)


@pytest.fixture(name='matched')
def fixture_matched() -> Callable[[str], CategoryMatch]:
    """ Return a function that matches a title as a collection does. """

    def match(title: str) -> CategoryMatch:
        """ Return the category that matches a title. """
        return Helpers().match_shift_info(
            gcal_name='events',
            need_name=title
        )

    return match


@pytest.fixture(name='built')
def fixture_built(
    matched: Callable[[str], CategoryMatch]
) -> Callable[..., Any]:
    """ Return a function that creates an event. """

    def build(
        title: str = MATCHED_TITLE,
        start: datetime = datetime(2026, 9, 11, 18, 0),
        end: datetime = datetime(2026, 9, 11, 19, 0),
        **overrides: Any
    ) -> Any:
        """ Create the event, with the fields in 'overrides'. """
        return event_from(
            identifier='gcal-1',
            title=title,
            start=start,
            end=end,
            matched=matched(title),
            **overrides
        )

    return build


class TestTheDayAnEventIsOn:
    def test_the_date_is_the_day_the_event_starts(
        self,
        built: Callable[..., Any]
    ) -> None:
        # Use the date of the start time. Only an event with no
        # opportunity can end on a different day.
        event = built(
            title=UNMATCHED_TITLE,
            start=LATE_START,
            end=LATE_END
        )

        assert event.date == '2026-09-11'


class TestAnEventServingNoOpportunity:
    def test_it_keeps_the_calendar_times_as_its_shift_times(
        self,
        built: Callable[..., Any]
    ) -> None:
        # An event with no roles uses its calendar times, and blocks the
        # run.
        event = built(title=UNMATCHED_TITLE)

        assert (event.shift_start, event.shift_end) == ('18:00', '19:00')
        assert event.roles == ()

    def test_it_records_that_nothing_matched(
        self,
        built: Callable[..., Any]
    ) -> None:
        event = built(title=UNMATCHED_TITLE)

        assert event.category is None
        assert event.collected_category is None
        assert event.match is None


class TestAnEventTheModelMatched:
    def test_the_offsets_move_the_shift_times(
        self,
        built: Callable[..., Any]
    ) -> None:
        event = built()

        assert (event.calendar_start, event.calendar_end) == (
            '18:00',
            '19:00'
        )
        assert (event.shift_start, event.shift_end) == ('17:45', '19:30')

    def test_it_records_which_category_it_reached_and_how(
        self,
        built: Callable[..., Any]
    ) -> None:
        event = built()

        assert event.category == 'junior_game_petals'
        assert event.match is not None

    def test_it_records_the_category_as_what_the_collection_matched(
        self,
        built: Callable[..., Any]
    ) -> None:
        # An undo uses this category, because the data model can change.
        event = built()

        assert event.collected_category == 'junior_game_petals'


class TestWhoPutItThere:
    def test_a_collected_event_is_not_marked_as_added_by_hand(
        self,
        built: Callable[..., Any]
    ) -> None:
        assert built().added_by_hand is False

    def test_an_event_pulled_in_by_hand_says_so(
        self,
        built: Callable[..., Any]
    ) -> None:
        assert built(added_by_hand=True).added_by_hand is True
