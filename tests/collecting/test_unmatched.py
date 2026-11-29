#!/usr/bin/env python3
""" Tests for unmatched titles in a collection.

    An event with an unmatched title has no roles.  The log of unmatched
    titles is separate from the run.

    A run records each title once, even when it is collected again.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from collecting._arranging import an_item, CALENDAR
from collecting.conftest import COLLECTED_BY
from star_pass._database import query
from star_pass._repository import RunRepository, UnmatchedTitleRepository

# Constants
# A title no category in the arranged model has an alias for.
UNMATCHED_TITLE = 'Quilting Circle Meetup'
OTHER_UNMATCHED_TITLE = 'Board Game Night'

# A title that matches the data model.
MATCHED_TITLE = 'Wheels of Justice vs Rose City'


@pytest.fixture(name='recorded')
def fixture_recorded(
    unmatched: UnmatchedTitleRepository
) -> Callable[[], Any]:
    """ Return a way to read the log back, newest first. """

    def read() -> Any:
        """ Return every title recorded, as entries. """
        return unmatched.list_all()

    return read


class TestWhatACollectionWritesDown:
    def test_a_title_no_category_matched_is_recorded(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        assert [entry.title for entry in recorded()] == [UNMATCHED_TITLE]

    def test_it_is_recorded_against_the_calendar_it_was_seen_in(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        # Each calendar has its own categories.
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        assert recorded()[0].calendar == CALENDAR

    def test_who_asked_for_the_collection_is_recorded(
        self,
        collect_run: Callable[..., Any],
        connection: Any
    ) -> None:
        # Read the row, because an entry does not include these values.
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        stored = query(
            connection=connection,
            statement='SELECT principal_id, run_id FROM unmatched_titles'
        )

        assert [row['principal_id'] for row in stored] == [COLLECTED_BY]

    def test_the_run_it_was_seen_in_is_recorded(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        connection: Any
    ) -> None:
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        stored = query(
            connection=connection,
            statement='SELECT run_id FROM unmatched_titles'
        )

        assert [row['run_id'] for row in stored] == [collecting]

    def test_a_title_the_model_matched_is_not_recorded(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        collect_run(items=[an_item(summary=MATCHED_TITLE)])

        assert recorded() == []

    def test_each_unmatched_title_gets_its_own_entry(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        collect_run(
            items=[
                an_item(summary=UNMATCHED_TITLE),
                an_item(
                    identifier='gcal-2',
                    summary=OTHER_UNMATCHED_TITLE
                )
            ]
        )

        assert sorted(entry.title for entry in recorded()) == sorted(
            (UNMATCHED_TITLE, OTHER_UNMATCHED_TITLE)
        )


class TestWhatTheCountMeasures:
    def test_a_window_holding_a_title_four_times_saw_it_once(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        collect_run(
            items=[
                an_item(identifier=f'gcal-{number}', summary=UNMATCHED_TITLE)
                for number in range(1, 5)
            ]
        )

        assert recorded()[0].times_seen == 1

    def test_collecting_the_same_window_again_adds_nothing(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        assert recorded()[0].times_seen == 1

    def test_a_second_run_seeing_it_counts_again(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any],
        runs: RunRepository
    ) -> None:
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])
        later = runs.create(
            calendar=CALENDAR,
            window_start='2026-10-01',
            window_end='2026-11-01'
        )

        collect_run(
            items=[an_item(summary=UNMATCHED_TITLE)],
            run_id=later.id
        )

        assert recorded()[0].times_seen == 2

    def test_a_title_that_stops_appearing_keeps_its_entry(
        self,
        collect_run: Callable[..., Any],
        recorded: Callable[[], Any]
    ) -> None:
        # A title can match after an alias is added.
        collect_run(items=[an_item(summary=UNMATCHED_TITLE)])

        collect_run(items=[an_item(summary=MATCHED_TITLE)])

        assert [entry.title for entry in recorded()] == [UNMATCHED_TITLE]
