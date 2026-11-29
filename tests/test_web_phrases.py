#!/usr/bin/env python3
""" Tests that the web UI has text for each of the core's values.

    The API returns IDs, and each client has its own text for them.  The
    web UI's text is in 'web/phrases.json'.  'test_cli_commands.py'
    checks the command line's text.

    There is no build step, and there are no JavaScript tests.  The text
    is in a JSON file, so both the page and these tests can read it.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import json
from pathlib import Path
from re import findall
from typing import Any, Dict

# Imports - Local
from star_pass._preview import BLOCKER_REASONS
from star_pass._records import (
    LOG_ACTIONS,
    MATCH_KINDS,
    REVISION_KINDS,
    RUN_STATUSES,
    UNCOLLECTED_REASONS
)
from star_pass._reporting import STEPS

# The path to the web UI's text.
PHRASES_PATH = Path(__file__).parent.parent / 'web' / 'phrases.json'


def phrases() -> Dict[str, Any]:
    return json.loads(PHRASES_PATH.read_text(encoding='utf-8'))


class TestWebPhrases:
    def test_the_page_ships_its_wordings(self) -> None:
        assert PHRASES_PATH.is_file()

    def test_every_run_status_the_core_publishes_is_worded(self) -> None:
        assert set(phrases()['runStatus']) == set(RUN_STATUSES)

    def test_no_wording_is_for_a_status_that_does_not_exist(self) -> None:
        # Find text for statuses that do not exist.
        for status in phrases()['runStatus']:
            assert status in RUN_STATUSES

    def test_nothing_is_worded_as_itself(self) -> None:
        # The text must be different from the ID.
        for status, wording in phrases()['runStatus'].items():
            assert wording != status

    def test_every_match_kind_the_core_publishes_is_worded(self) -> None:
        # The note below a row that explains how its title was matched.
        assert set(phrases()['matchKind']) == set(MATCH_KINDS)

    def test_no_match_wording_is_for_a_kind_that_does_not_exist(
        self
    ) -> None:
        for kind in phrases()['matchKind']:
            assert kind in MATCH_KINDS

    def test_every_step_the_core_publishes_is_worded(self) -> None:
        # The collecting and sending screens show these steps.
        assert set(phrases()['step']) == set(STEPS)

    def test_no_step_wording_is_for_a_step_that_does_not_exist(
        self
    ) -> None:
        for step in phrases()['step']:
            assert step in STEPS

    def test_no_step_is_worded_as_itself(self) -> None:
        for step, wording in phrases()['step'].items():
            assert wording != step

    def test_every_uncollected_reason_is_headed(self) -> None:
        # The headings on the Not collected tab.
        assert set(phrases()['uncollected']) == set(UNCOLLECTED_REASONS)

    def test_every_uncollected_reason_is_explained(self) -> None:
        # The text below each heading on the Not collected tab.
        assert set(phrases()['uncollectedNote']) == set(UNCOLLECTED_REASONS)

    def test_no_uncollected_reason_is_worded_as_itself(self) -> None:
        for group in ('uncollected', 'uncollectedNote'):
            for reason, wording in phrases()[group].items():
                assert wording != reason

    def test_a_heading_and_its_explanation_are_not_the_same(self) -> None:
        # A section's heading and its text must be different.
        for reason in UNCOLLECTED_REASONS:
            assert (
                phrases()['uncollected'][reason]
                != phrases()['uncollectedNote'][reason]
            )

    def test_every_revision_kind_the_core_publishes_is_worded(
        self
    ) -> None:
        # The names in the revision menu.
        assert set(phrases()['revision']) == set(REVISION_KINDS)

    def test_no_revision_kind_is_worded_as_itself(self) -> None:
        for kind, wording in phrases()['revision'].items():
            assert wording != kind

    def test_only_the_kinds_made_from_one_name_a_revision(self) -> None:
        # Only these two kinds have a source revision, so only their
        # text includes its number.
        asking = {
            kind
            for kind, wording in phrases()['revision'].items()
            if '{number}' in wording
        }

        assert asking == {'continued', 'reverted'}

    def test_every_blocker_the_core_publishes_is_worded(self) -> None:
        # The reasons shown below the send button.
        assert set(phrases()['blocker']) == set(BLOCKER_REASONS)

    def test_no_blocker_wording_is_for_a_reason_that_is_gone(
        self
    ) -> None:
        for reason in phrases()['blocker']:
            assert reason in BLOCKER_REASONS

    def test_no_blocker_is_worded_as_itself(self) -> None:
        for reason, wording in phrases()['blocker'].items():
            assert wording != reason

    def test_a_wording_only_asks_for_values_it_is_given(self) -> None:
        # The page must have a value for each placeholder.
        allowed = {
            'matchKind': {'keyword', 'category', 'score'},
            'step': {'subject'},
            'blocker': set(),
            'row': {
                'start', 'end', 'minutes', 'direction', 'title'
            },
            'uncollected': set(),
            'uncollectedNote': set(),
            'revision': {'number'},
            'logAction': {
                'subject', 'category', 'time', 'slots', 'opportunity',
                'minutes', 'direction'
            },
            'logSubject': {'title', 'count'},
            'logDirection': set(),
            'logValue': {'needId'}
        }

        for group, names in allowed.items():
            for wording in phrases()[group].values():
                assert set(findall(r'\{(\w+)\}', wording)) <= names


class TestTheChangeLogWordings:
    # These tests are in a separate class, because pylint limits the
    # number of methods in a class.

    def test_every_log_action_the_core_publishes_is_worded(self) -> None:
        # The actions in the change log.
        assert set(phrases()['logAction']) == set(LOG_ACTIONS)

    def test_no_log_wording_is_for_an_action_that_does_not_exist(
        self
    ) -> None:
        for action in phrases()['logAction']:
            assert action in LOG_ACTIONS

    def test_no_log_action_is_worded_as_itself(self) -> None:
        for action, wording in phrases()['logAction'].items():
            assert wording != action

    def test_every_log_wording_names_what_it_was_done_to(self) -> None:
        # Each action must include the event's name.
        for wording in phrases()['logAction'].values():
            assert '{subject}' in wording

    def test_only_the_actions_carrying_a_value_ask_for_one(self) -> None:
        # The text must use each of the action's values, and no others.
        carried = {
            'set_category': {'category'},
            'set_start': {'time'},
            'set_end': {'time'},
            'set_slots': {'slots', 'opportunity'},
            'nudge': {'minutes', 'direction'}
        }

        for action, wording in phrases()['logAction'].items():
            named = set(findall(r'\{(\w+)\}', wording)) - {'subject'}
            assert named == carried.get(action, set())
