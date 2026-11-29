#!/usr/bin/env python3
""" Tests for checking whether an event was edited.

    An event was edited if an undo would change it.  The review screen
    uses this to show the undo button.

    These tests replace the data model.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict, Optional

# Imports - Third-Party
import pytest

# Imports - Local
# Pytest finds fixtures that are imported here.
# pylint: disable-next=unused-import
from _editing_events import (  # noqa: F401
    a_role,
    a_row_under_another_category,
    an_event,
    fixture_edit,
    install_model,
    two_categories
)
from conftest import (
    a_category,
    a_need,
    OTHER_SHIFT_NEED_ID as OTHER_NEED_ID,
    SHIFT_CALENDAR as CALENDAR,
    SHIFT_NEED_ID as NEED_ID
)
from star_pass._editing import Operation
from star_pass._records import OP_NUDGE
from star_pass._event_edits import was_edited
from star_pass._helpers import Helpers
from star_pass._records import Event


@pytest.fixture(name='ask_if_edited')
def fixture_ask_if_edited(
    shift_model: Callable[..., None]
) -> Callable[..., bool]:
    """ Return a function that checks whether an event was edited. """

    def ask(
        event: Event,
        categories: Optional[Dict[str, Any]] = None
    ) -> bool:
        install_model(shift_model=shift_model, categories=categories)

        return was_edited(
            event=event,
            calendar=CALENDAR,
            helpers=Helpers()
        )

    return ask


class TestWhetherAnEventHasBeenEdited:

    def test_an_event_as_collection_left_it_is_not_edited(
        self,
        ask_if_edited
    ):
        # The offsets (15 and 30) change 19:00-21:00 to 19:15-21:30.
        assert ask_if_edited(an_event()) is False

    def test_a_note_the_calendar_wrote_is_not_an_edit(
        self,
        ask_if_edited
    ):
        # Edits do not change the note.
        assert ask_if_edited(
            an_event(calendar_note='Doors at 6 PM, Game at 7 PM')
        ) is False

    def test_a_moved_start_is_edited(self, ask_if_edited):
        assert ask_if_edited(an_event(shift_start='18:45')) is True

    def test_a_moved_end_is_edited(self, ask_if_edited):
        assert ask_if_edited(an_event(shift_end='22:00')) is True

    def test_a_changed_number_of_volunteers_is_edited(
        self,
        ask_if_edited
    ):
        # An undo also resets the volunteer counts.
        assert ask_if_edited(
            an_event(roles=(a_role(need_id=NEED_ID, slots=6),))
        ) is True

    def test_an_event_moved_and_moved_back_is_not_edited(
        self,
        edit,
        ask_if_edited
    ):
        # Two edits that cancel each other leave the event unedited.
        moved = edit([
            Operation(op=OP_NUDGE, event_ids=('gcal-1',), minutes=15),
            Operation(op=OP_NUDGE, event_ids=('gcal-1',), minutes=-15)
        ])

        assert moved.events[0].shift_start == '19:15'
        assert ask_if_edited(moved.events[0]) is False

    def test_an_event_under_no_category_holds_the_calendar_times(
        self,
        ask_if_edited
    ):
        # An event with no category has its calendar times and no roles.
        assert ask_if_edited(
            an_event(
                shift_start='19:00',
                shift_end='21:00',
                category=None,
                roles=()
            )
        ) is False

    def test_an_event_under_no_category_that_was_moved_is_edited(
        self,
        ask_if_edited
    ):
        assert ask_if_edited(
            an_event(
                shift_start='18:45',
                shift_end='21:00',
                category=None,
                roles=()
            )
        ) is True

    def test_roles_in_a_different_order_are_not_an_edit(
        self,
        ask_if_edited
    ):
        # The order of the roles can change when the data model does.
        both = [a_need(), a_need(identifier=OTHER_NEED_ID)]
        reversed_roles = (
            a_role(need_id=OTHER_NEED_ID, slots=12),
            a_role(need_id=NEED_ID, slots=12)
        )

        assert ask_if_edited(
            an_event(roles=reversed_roles),
            categories={'adult_game': a_category(need_ids=both)}
        ) is False

    def test_a_role_the_model_does_not_ask_for_is_edited(
        self,
        ask_if_edited
    ):
        # Check that different opportunities are still different.
        assert ask_if_edited(
            an_event(
                roles=(a_role(need_id=OTHER_NEED_ID, slots=12),)
            )
        ) is True

    def test_a_changed_category_is_edited(self, ask_if_edited):
        # Only the collected category shows that this event was edited.
        assert ask_if_edited(
            a_row_under_another_category(),
            categories=two_categories(
                offset_start=0,
                offset_end=0,
                max_length=None
            )
        ) is True

    def test_a_category_given_where_nothing_matched_is_edited(
        self,
        ask_if_edited
    ):
        assert ask_if_edited(
            an_event(collected_category=None)
        ) is True

    def test_a_row_still_unassigned_is_not_edited(self, ask_if_edited):
        assert ask_if_edited(
            an_event(
                category=None,
                shift_start='19:00',
                shift_end='21:00',
                roles=()
            )
        ) is False

    def test_a_category_the_model_no_longer_holds_is_not_edited(
        self,
        ask_if_edited
    ):
        # An undo would fail, so do not show the undo button.
        assert ask_if_edited(
            an_event(shift_start='18:45'),
            categories={'other_game': a_category(need_ids=[a_need()])}
        ) is False
