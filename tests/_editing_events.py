#!/usr/bin/env python3
""" The event, the role and the model the editing tests are written against.

    Events and data models for 'test_editing' and 'test_event_edited'.
"""

# Imports - Python Standard Library
from typing import Any, Callable, Dict, List, Optional

# Imports - Third-Party
import pytest

# Imports - Local
from conftest import (
    a_category,
    a_need,
    an_event as event_record,
    OTHER_SHIFT_NEED_ID as OTHER_NEED_ID,
    SHIFT_CALENDAR as CALENDAR,
    SHIFT_NEED_ID as NEED_ID
)
from star_pass._editing import apply, Operation
from star_pass._records import Event, EventRole, Match


def a_role(
    need_id: str = NEED_ID,
    slots: int = 12,
    edited: bool = False,
    default_slots: Optional[int] = None
) -> EventRole:
    """ Return a role.

        The offsets change the calendar times (19:00 to 21:00) to the
        shift times (19:15 to 21:30).
    """
    return EventRole(
        need_id=need_id,
        slots=slots,
        edited=edited,
        offset_start=15,
        offset_end=30,
        max_length=165,
        default_slots=slots if default_slots is None else default_slots
    )


def an_event(**overrides: Any) -> Event:
    """ Return the event these tests are written against.

        The title, category, and role match the data model in these
        tests.

        The default offsets (+15 and +30) change the calendar times
        (19:00 to 21:00) to the shift times (19:15 to 21:30).
    """
    fields: dict = {
        'id': 'gcal-1',
        'title': 'Wheels of Justice vs Rose City',
        'category': 'adult_game',
        'match': Match(kind='MATCH_KIND_KEYWORD', keyword='wheels'),
        'roles': (a_role(),)
    }
    fields.update(overrides)

    return event_record(**fields)


def two_categories(
    offset_start: int = 15,
    offset_end: int = 30,
    max_length: Optional[int] = 165
) -> Dict[str, Any]:
    """ Return a model with the collected category and one more.

        Has the event's category, and a second category with a different
        opportunity.  Tests can change the second category's offsets.
    """
    return {
        'adult_game': a_category(need_ids=[a_need()]),
        'junior_game': a_category(
            need_ids=[
                a_need(
                    identifier=OTHER_NEED_ID,
                    slots=6,
                    offset_start=offset_start,
                    offset_end=offset_end,
                    max_length=max_length
                )
            ]
        )
    }


def a_row_under_another_category(**overrides: Any) -> Event:
    """ Return an event whose category was changed.

        Its collected category is 'adult_game', and its category is
        'junior_game' with no offsets.
    """
    return an_event(
        category='junior_game',
        collected_category='adult_game',
        roles=(a_role(need_id=OTHER_NEED_ID, slots=6),),
        shift_start='19:00',
        shift_end='21:00',
        **overrides
    )


def install_model(
    shift_model: Callable[..., None],
    categories: Optional[Dict[str, Any]] = None
) -> None:
    """ Set the data model.

        Its category and offsets match 'an_event'.
    """
    shift_model(
        categories=categories
        if categories is not None
        else {'adult_game': a_category(need_ids=[a_need()])},
        calendars=(CALENDAR,)
    )


@pytest.fixture(name='edit')
def fixture_edit(shift_model: Callable[..., None]) -> Callable[..., Any]:
    """ Return a way to apply operations to a set of events. """

    def run(
        operations: List[Operation],
        events: Optional[List[Event]] = None,
        categories: Optional[Dict[str, Any]] = None
    ) -> Any:
        install_model(shift_model=shift_model, categories=categories)

        return apply(
            operations=operations,
            events=events if events is not None else [an_event()],
            calendar=CALENDAR
        )

    return run
