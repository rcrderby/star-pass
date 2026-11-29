#!/usr/bin/env python3
""" Store titles the data model did not match, and their sightings.

    Each sighting is stored, and an entry counts a title's sightings.
    Each calendar has its own titles. Deleting a run keeps its
    sightings.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._repository import RunRepository, UnmatchedTitleRepository

# Constants
# A title with no alias, and two calendars. Each calendar has its own
# categories.
TITLE = 'Jet City vs Cherry City'
OTHER_TITLE = 'Rat City Invitational'
CALENDAR = 'events'
OTHER_CALENDAR = 'practices'

# The ID of the user who recorded the sighting.
RECORDED_BY = 'static-token'

# Two times that are a month apart. Stored times are in whole seconds,
# so new sightings could have the same time.
EARLIER = '2026-01-01T00:00:00+00:00'
LATER = '2026-02-01T00:00:00+00:00'


@pytest.fixture(name='record')
def fixture_record(
    unmatched: UnmatchedTitleRepository
) -> Callable[..., Any]:
    """ Return a function that records a sighting of a title. """

    def sighting(
        title: str = TITLE,
        calendar: str = CALENDAR,
        run_id: Any = None
    ) -> Any:
        """ Record a sighting, and return its entry. """
        return unmatched.record(
            calendar=calendar,
            title=title,
            run_id=run_id,
            principal_id=RECORDED_BY
        )

    return sighting


@pytest.fixture(name='at')
def fixture_at(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[[str], None]:
    """ Return a function that sets the time of the next sighting. """

    def moment(recorded_at: str) -> None:
        """ Use this time for the next sighting. """
        monkeypatch.setattr(
            'star_pass._repository._unmatched.utc_now',
            lambda: recorded_at
        )

    return moment


class TestRecordingASighting:
    def test_the_title_is_kept_as_it_was_given(
        self,
        record: Callable[..., Any]
    ) -> None:
        assert record().title == TITLE

    def test_the_first_sighting_counts_one(
        self,
        record: Callable[..., Any]
    ) -> None:
        assert record().times_seen == 1

    def test_the_answer_counts_every_sighting_so_far(
        self,
        record: Callable[..., Any]
    ) -> None:
        # The result includes every sighting.
        record()

        assert record().times_seen == 2

    def test_the_same_title_stays_one_entry(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        record()
        record()

        assert len(unmatched.list_all()) == 1

    def test_the_first_and_most_recent_sightings_are_both_kept(
        self,
        at: Callable[[str], None],
        record: Callable[..., Any]
    ) -> None:
        at(EARLIER)
        record()
        at(LATER)

        entry = record()

        assert entry.first_seen == EARLIER
        assert entry.last_seen == LATER


class TestWhatMakesTwoTitlesDifferent:
    def test_a_different_title_is_a_different_entry(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        record()

        record(title=OTHER_TITLE)

        assert len(unmatched.list_all()) == 2

    def test_the_same_title_in_another_calendar_is_another_entry(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # Each calendar has its own categories.
        record()

        record(calendar=OTHER_CALENDAR)

        assert [
            entry.calendar for entry in unmatched.list_all()
        ] == [OTHER_CALENDAR, CALENDAR]

    def test_one_title_is_read_on_its_own(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        record()
        record(calendar=OTHER_CALENDAR)

        entry = unmatched.get(calendar=CALENDAR, title=TITLE)

        assert entry.calendar == CALENDAR
        assert entry.times_seen == 1

    def test_a_title_nothing_recorded_reads_as_nothing(
        self,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        assert unmatched.get(calendar=CALENDAR, title=TITLE) is None


class TestReadingTheLog:
    def test_an_empty_log_reads_as_nothing(
        self,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        assert unmatched.list_all() == []

    def test_the_most_recently_seen_title_comes_first(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        record()
        record(title=OTHER_TITLE)

        assert [
            entry.title for entry in unmatched.list_all()
        ] == [OTHER_TITLE, TITLE]


class TestWhatTheLogOutlives:
    def test_it_belongs_to_no_run(
        self,
        record: Callable[..., Any],
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # A sighting may have no run.
        record()

        assert unmatched.list_all()[0].times_seen == 1

    def test_deleting_the_run_it_was_noticed_in_leaves_it(
        self,
        record: Callable[..., Any],
        run_id: str,
        runs: RunRepository,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # Unmatched titles are still useful after their run is deleted.
        record(run_id=run_id)

        runs.delete(run_id=run_id)

        assert len(unmatched.list_all()) == 1


class TestHowOftenOneRunMayBeCounted:
    def test_a_run_recording_a_title_twice_is_one_sighting(
        self,
        record: Callable[..., Any],
        run_id: str
    ) -> None:
        # Count a title only once for each run.
        record(run_id=run_id)

        assert record(run_id=run_id).times_seen == 1

    def test_a_second_run_seeing_it_counts_again(
        self,
        other_run_id: str,
        record: Callable[..., Any],
        run_id: str
    ) -> None:
        record(run_id=run_id)

        assert record(run_id=other_run_id).times_seen == 2

    def test_the_same_run_seeing_another_title_counts_it(
        self,
        record: Callable[..., Any],
        run_id: str,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # A run can have a sighting of each title.
        record(run_id=run_id)
        record(title=OTHER_TITLE, run_id=run_id)

        assert sorted(
            entry.title for entry in unmatched.list_all()
        ) == sorted((TITLE, OTHER_TITLE))

    def test_a_sighting_against_no_run_is_always_a_new_one(
        self,
        record: Callable[..., Any]
    ) -> None:
        # Without a run, each sighting is counted.
        record()

        assert record().times_seen == 2

    def test_a_run_does_not_dedupe_a_hand_recorded_sighting(
        self,
        record: Callable[..., Any],
        run_id: str
    ) -> None:
        record(run_id=run_id)

        assert record().times_seen == 2
