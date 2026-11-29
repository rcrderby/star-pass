#!/usr/bin/env python3
""" Sample API responses for tests.

    These are written as dictionaries, so that tests can change any
    field. Tests check that the keys match the API.

    'conftest' imports these fixtures.
"""

# pylint: disable=missing-function-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest


@pytest.fixture(name='window_document')
def fixture_window_document() -> dict:
    """ Return a one-month date range from a response. """
    return {
        'start': '2026-09-01',
        'end': '2026-10-01',
        'lastDay': '2026-09-30',
        'timezone': 'America/Los_Angeles'
    }


@pytest.fixture(name='make_run_document')
def fixture_make_run_document(
    window_document: dict
) -> Callable[..., dict]:
    """ Return a function that creates a run from a response. """

    def build(**overrides: Any) -> dict:
        """ Return the response with the fields in 'overrides'. """
        return {
            'id': 'r-1',
            'calendar': 'practices',
            'window': dict(window_document),
            'status': 'unsent',
            'revisedAt': '2026-09-02T01:00:00+00:00',
            'counts': {
                'events': overrides.get('events', 1),
                'shifts': overrides.get('shifts', 1),
                'unmatched': overrides.get('unmatched', 0),
                'uncollected': overrides.get('uncollected', 0)
            }
        }

    return build


# A role from a response, used by the fixture and by a test of its keys.
ROLE_DOCUMENT = {
    'needId': '905196',
    'slots': 4,
    'edited': False,
    'offsetStart': 15,
    'offsetEnd': 30,
    'maxLength': 165,
    'defaultSlots': 4
}


@pytest.fixture(name='make_event_document')
def fixture_make_event_document() -> Callable[..., dict]:
    """ Return a function that creates an event from a response.

        A test checks that the keys match the API.
    """

    def build(**overrides: Any) -> dict:
        """ Return the response with the fields in 'overrides'. """
        document: dict = {
            'id': 'event-1',
            'title': 'Adult Scrimmages',
            'date': '2026-09-03',
            'calendarStart': '19:00',
            'calendarEnd': '21:00',
            'calendarNote': None,
            'shiftStart': '19:15',
            'shiftEnd': '21:30',
            'lengthMinutes': 135,
            'cappedAt': None,
            'category': 'scrimmage',
            'match': None,
            'addedByHand': False,
            'edited': False,
            'roles': [dict(ROLE_DOCUMENT)],
            'duplicateOf': None,
            'blocking': False,
            'mayUnassign': False
        }
        document.update(overrides)

        return document

    return build
