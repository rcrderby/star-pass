#!/usr/bin/env python3
""" Tests for events that were not collected. """

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from collecting._arranging import an_item, REPEATING_CALENDAR
from conftest import a_category, a_need
from star_pass._exceptions import ValidationError
from star_pass._records import (
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_SEARCH,
    UNCOLLECTED_UNTITLED
)
from star_pass._repository import (
    EventRepository,
    RunRepository,
    UncollectedRepository
)


class TestWhatTheWindowHeldAndTheRunLeftOut:
    # The collection stores these events.

    def test_a_collected_event_is_not_among_them(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(items=[an_item()])

        assert uncollected.list_all(run_id=collecting) == []

    def test_an_excluded_title_is_recorded_as_excluded(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(
            items=[
                an_item(),
                an_item(
                    identifier='gcal-2',
                    summary='CANCELED: Wheels of Justice'
                )
            ]
        )

        stored = uncollected.list_all(run_id=collecting)

        assert [(row.id, row.reason) for row in stored] == [
            ('gcal-2', UNCOLLECTED_EXCLUDED)
        ]

    def test_an_all_day_event_keeps_its_day_and_no_times(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(
            items=[
                {
                    'id': 'gcal-2',
                    'summary': 'Board Retreat',
                    'start': {'date': '2026-09-12'},
                    'end': {'date': '2026-09-13'}
                }
            ]
        )

        stored = uncollected.list_all(run_id=collecting)[0]

        assert stored.reason == UNCOLLECTED_ALL_DAY
        assert stored.title == 'Board Retreat'
        assert stored.date == '2026-09-12'
        assert stored.calendar_start is None
        assert stored.calendar_end is None

    def test_an_untitled_event_is_recorded_with_no_title(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(
            items=[
                {
                    'id': 'gcal-2',
                    'start': {'dateTime': '2026-09-03T19:00:00-07:00'},
                    'end': {'dateTime': '2026-09-03T21:00:00-07:00'}
                }
            ]
        )

        stored = uncollected.list_all(run_id=collecting)[0]

        assert stored.reason == UNCOLLECTED_UNTITLED
        assert stored.title is None
        assert stored.date == '2026-09-03'

    def test_a_time_the_calendar_gave_badly_does_not_stop_the_run(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        # An invalid start time must not stop the collection, because
        # this event cannot create a shift.
        collect_run(
            items=[
                an_item(),
                an_item(
                    identifier='gcal-2',
                    summary='CANCELLED: Wheels of Justice',
                    start='next Tuesday'
                )
            ]
        )

        stored = uncollected.list_all(run_id=collecting)[0]

        assert stored.reason == UNCOLLECTED_EXCLUDED
        assert stored.date is None
        assert stored.calendar_start is None

    def test_the_times_are_read_in_the_league_zone(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        # Use the league's time zone, and not the event's UTC offset.
        collect_run(
            items=[
                an_item(
                    identifier='gcal-2',
                    summary='CANCELED: Wheels of Justice',
                    start='2026-09-04T02:00:00+00:00',
                    end='2026-09-04T04:00:00+00:00'
                )
            ]
        )

        stored = uncollected.list_all(run_id=collecting)[0]

        assert stored.date == '2026-09-03'
        assert stored.calendar_start == '19:00'
        assert stored.calendar_end == '21:00'

    def test_a_second_collection_replaces_them(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(
            items=[an_item(identifier='gone', summary='CANCELED: Bout')]
        )
        collect_run(
            items=[an_item(identifier='still', summary='CANCELED: Bout')]
        )

        assert [
            row.id for row in uncollected.list_all(run_id=collecting)
        ] == ['still']

    def test_a_run_that_stopped_records_none_of_them(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        uncollected: UncollectedRepository
    ) -> None:
        # These are saved in the same transaction as the events.
        with pytest.raises(ValidationError):
            collect_run(
                items=[
                    an_item(),
                    an_item(identifier='gcal-2', summary='CANCELED: Bout')
                ],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_start=0, offset_end=-180)
                        ]
                    )
                }
            )

        assert uncollected.list_all(run_id=collecting) == []


class TestAnEventNobodyLookedFor:
    # These events are returned only when there is no search term.  Only
    # these can be added to a run.

    @pytest.fixture(name='searched_run')
    def fixture_searched_run(self, runs: RunRepository) -> str:
        """ Return a run on a calendar searched for terms.

            'practices' has two search terms, so it is also read without
            one.
        """
        return runs.create(
            calendar=REPEATING_CALENDAR,
            window_start='2026-09-01',
            window_end='2026-10-01'
        ).id

    @pytest.fixture(name='missed')
    def fixture_missed(
        self,
        collect_run: Callable[..., Any],
        searched_run: str,
        uncollected: UncollectedRepository
    ) -> list:
        """ Return an event that the search terms did not return. """
        collect_run(
            items=[an_item()],
            run_id=searched_run,
            unsearched=[
                an_item(identifier='gcal-2', summary='Junior Bout')
            ]
        )

        return uncollected.list_all(run_id=searched_run)

    def test_an_event_the_searches_missed_is_recorded(
        self,
        missed: list
    ) -> None:
        assert [(row.id, row.reason) for row in missed] == [
            ('gcal-2', UNCOLLECTED_SEARCH)
        ]

    def test_it_keeps_everything_needed_to_pull_it_in(
        self,
        missed: list
    ) -> None:
        stored = missed[0]

        assert stored.title == 'Junior Bout'
        assert stored.date == '2026-09-03'
        assert stored.calendar_start == '19:00'
        assert stored.calendar_end == '21:00'

    def test_an_event_the_searches_found_is_collected_not_recorded(
        self,
        collect_run: Callable[..., Any],
        searched_run: str,
        events: EventRepository,
        uncollected: UncollectedRepository
    ) -> None:
        collect_run(items=[an_item()], run_id=searched_run, unsearched=[])

        assert len(events.list_all(run_id=searched_run, revision=1)) == 1
        assert uncollected.list_all(run_id=searched_run) == []

    def test_a_missed_event_that_cannot_become_a_shift_says_so_instead(
        self,
        collect_run: Callable[..., Any],
        searched_run: str,
        uncollected: UncollectedRepository
    ) -> None:
        # This event has two reasons.  The stored reason must prevent it
        # from being added.
        collect_run(
            items=[an_item()],
            run_id=searched_run,
            unsearched=[
                an_item(identifier='gcal-2', summary='CANCELED: Junior Bout')
            ]
        )

        stored = uncollected.list_all(run_id=searched_run)

        assert [(row.id, row.reason) for row in stored] == [
            ('gcal-2', UNCOLLECTED_EXCLUDED)
        ]

    def test_a_calendar_read_whole_already_misses_nothing(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository,
        uncollected: UncollectedRepository
    ) -> None:
        # 'events' has an empty search term, so the search returns every
        # event.
        collect_run(
            items=[an_item()],
            unsearched=[
                an_item(identifier='gcal-2', summary='Junior Bout')
            ]
        )

        assert len(events.list_all(run_id=collecting, revision=1)) == 2
        assert uncollected.list_all(run_id=collecting) == []
