#!/usr/bin/env python3
""" Tests for showing a run's change log in the command line interface.

    The API returns each action and its values, and the command line has
    their text. These tests check that every action has text.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from re import findall
from typing import Any, Callable, Dict

# Imports - Local
from star_pass._records import (
    LOG_ACTIONS,
    OP_NUDGE,
    OP_REMOVE,
    OP_SET_CATEGORY,
    OP_SET_SLOTS,
    OP_SET_START
)
from star_pass_cli import _render

# Each action's values, in addition to its events. The text must use
# all of these values, and no others.
CARRIED = {
    OP_SET_CATEGORY: {'category'},
    OP_SET_START: {'time'},
    'set_end': {'time'},
    OP_SET_SLOTS: {'slots', 'needId'},
    OP_NUDGE: {'minutes', 'direction'}
}


def an_entry(**values: Any) -> Dict[str, Any]:
    """ Return an entry from a response. """
    entry: Dict[str, Any] = {
        'id': 1,
        'revision': 1,
        'loggedAt': '2026-09-01T00:00:00+00:00',
        'principalId': 'static-token',
        'action': OP_REMOVE,
        'subject': 'Adult Scrimmages',
        'subjectCount': 1,
        'category': None,
        'shiftTime': None,
        'minutes': None,
        'slots': None,
        'needId': None
    }
    entry.update(values)

    return entry


class TestTheWordings:
    def test_every_action_the_core_publishes_is_worded(self) -> None:
        assert set(_render.LOG_ACTION_PHRASES) == set(LOG_ACTIONS)

    def test_no_wording_is_for_an_action_that_does_not_exist(
        self
    ) -> None:
        # There must not be any text for an action that does not exist.
        for action in _render.LOG_ACTION_PHRASES:
            assert action in LOG_ACTIONS

    def test_no_action_is_worded_as_itself(self) -> None:
        for action, wording in _render.LOG_ACTION_PHRASES.items():
            assert wording != action

    def test_every_wording_names_what_it_was_done_to(self) -> None:
        for wording in _render.LOG_ACTION_PHRASES.values():
            assert '{subject}' in wording

    def test_only_the_actions_carrying_a_value_ask_for_one(self) -> None:
        for action, wording in _render.LOG_ACTION_PHRASES.items():
            named = set(findall(r'\{(\w+)\}', wording)) - {'subject'}

            assert named == CARRIED.get(action, set())


class TestWhatALineSays:
    def test_one_event_is_named(self) -> None:
        line = _render.log_words(entry=an_entry())

        assert line == 'Removed "Adult Scrimmages".'

    def test_a_selection_is_counted(self) -> None:
        line = _render.log_words(
            entry=an_entry(subject=None, subjectCount=30)
        )

        assert line == 'Removed 30 events.'

    def test_a_nudge_later_says_later(self) -> None:
        # The entry has positive or negative minutes. The text has the
        # direction.
        line = _render.log_words(
            entry=an_entry(action=OP_NUDGE, minutes=30)
        )

        assert line == (
            'Moved the shift times for "Adult Scrimmages" 30 minutes later.'
        )

    def test_a_nudge_earlier_says_earlier_and_drops_the_sign(
        self
    ) -> None:
        line = _render.log_words(
            entry=an_entry(action=OP_NUDGE, minutes=-15)
        )

        assert line == (
            'Moved the shift times for "Adult Scrimmages" 15 minutes earlier.'
        )

    def test_a_nudge_of_one_minute_says_minute(self) -> None:
        line = _render.log_words(
            entry=an_entry(action=OP_NUDGE, minutes=1)
        )

        assert line == (
            'Moved the shift times for "Adult Scrimmages" 1 minute later.'
        )

    def test_a_category_is_shown_by_the_key_the_run_names_it_by(
        self
    ) -> None:
        # The EVENTS table also shows this ID.
        line = _render.log_words(
            entry=an_entry(
                action=OP_SET_CATEGORY,
                category='junior_scrimmage'
            )
        )

        assert 'junior_scrimmage' in line

    def test_slots_are_shown_against_the_need_id(self) -> None:
        # The OPPORTUNITIES table also shows this ID.
        line = _render.log_words(
            entry=an_entry(
                action=OP_SET_SLOTS,
                slots=4,
                needId='905196'
            )
        )

        assert line == (
            'Set 4 volunteer slots for "Adult Scrimmages" in '
            'opportunity 905196.'
        )

    def test_one_slot_says_volunteer(self) -> None:
        line = _render.log_words(
            entry=an_entry(action=OP_SET_SLOTS, slots=1, needId='905196')
        )

        assert line == (
            'Set 1 volunteer slot for "Adult Scrimmages" in '
            'opportunity 905196.'
        )

    def test_an_action_with_no_wording_is_shown_as_itself(self) -> None:
        # Use the action's name if it has no text.
        line = _render.log_words(entry=an_entry(action=''))

        assert line == ''


class TestARunShowsItsLog:
    def test_the_log_is_shown_under_its_own_heading(
        self,
        capsys: Any,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        cli('runs', 'show', populated)
        shown = capsys.readouterr().out

        assert 'CHANGE LOG' in shown
        assert (
            'Moved the shift times for "Adult Scrimmages" 30 minutes later.'
        ) in shown
