#!/usr/bin/env python3
""" Tests for adding an uncollected event with the API.

    'test_adding.py' tests the changes to the run. These tests check
    the response, the refusals, and that the event can no longer be
    added.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._records import (
    LOG_ADDED,
    UncollectedEvent,
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_SEARCH
)
from star_pass._repository import (
    RevisionRepository,
    UncollectedRepository
)
from star_pass_api import _defaults
from star_pass_api._problems import PROBLEM_MEDIA_TYPE

# Constants
RUNS_PATH = f'{_defaults.API_VERSION_PREFIX}/runs'

# The event's calendar ID, and a title that matches the "practices"
# calendar's data model.
MISSED_ID = 'gcal-missed'
MISSED_TITLE = 'Adult Scrimmages'

# A title that matches a keyword in the test data model.
MATCHED_TITLE = 'Wheels of Justice vs Rose City'


def events_path(run_id: str) -> str:
    """ Return the URL for adding events to a run. """
    return f'{RUNS_PATH}/{run_id}/events'


def uncollected_path(run_id: str) -> str:
    """ Return the URL for a run's uncollected events. """
    return f'{RUNS_PATH}/{run_id}/uncollected'


@pytest.fixture(name='missed')
def fixture_missed(
    uncollected: UncollectedRepository
) -> Callable[..., str]:
    """ Return a function that adds an uncollected event to a run's
        list.
    """

    def record(run_id: str, **overrides: Any) -> str:
        """ Store an uncollected event with the fields in 'overrides'. """
        fields: dict = {
            'id': MISSED_ID,
            'reason': UNCOLLECTED_SEARCH,
            'title': MISSED_TITLE,
            'date': '2026-09-11',
            'calendar_start': '18:00',
            'calendar_end': '20:00'
        }
        fields.update(overrides)
        uncollected.replace(
            run_id=run_id,
            uncollected=[UncollectedEvent(**fields)]
        )

        return fields['id']

    return record


@pytest.fixture(name='add')
def fixture_add(
    authenticated_client: TestClient,
    amplify_holds: Callable[..., list],
    service_database: Path
) -> Callable[..., Any]:
    """ Return a function that adds an event to a run.

        Amplify returns a title for every opportunity.
    """
    del service_database
    amplify_holds()

    def send(run_id: str, uncollected_id: str = MISSED_ID) -> Any:
        """ Send a request, and return the response. """
        return authenticated_client.post(
            events_path(run_id=run_id),
            json={'uncollectedId': uncollected_id}
        )

    return send


@pytest.fixture(name='groups')
def fixture_groups(
    authenticated_client: TestClient
) -> Callable[[str], List[Dict[str, Any]]]:
    """ Return a function that reads a run's uncollected events. """

    def read(run_id: str) -> List[Dict[str, Any]]:
        """ Read the groups, and fail the test if there is an error. """
        response = authenticated_client.get(uncollected_path(run_id=run_id))

        assert response.status_code == 200

        return response.json()

    return read


class TestWhatPullingOneInAnswers:
    def test_the_event_is_reported_as_created(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected)

        answer = add(run_id=collected)

        assert answer.status_code == 201

    def test_the_revision_comes_back_holding_it(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        # The response includes every event in the revision.
        missed(run_id=collected)

        events = add(run_id=collected).json()['events']

        assert [event['id'] for event in events] == ['event-1', MISSED_ID]

    def test_the_event_says_a_person_put_it_there(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected)

        added = add(run_id=collected).json()['events'][-1]

        assert added['addedByHand'] is True
        assert added['title'] == MISSED_TITLE

    def test_the_revision_says_which_rows_have_been_edited(
        self,
        add: Callable[..., Any],
        missed: Callable[..., str],
        moved_event: str
    ) -> None:
        # The moved event was edited, but the added event was not.
        missed(run_id=moved_event, title=MATCHED_TITLE)

        returned = add(run_id=moved_event).json()['events']

        assert [event['edited'] for event in returned] == [True, False]

    def test_the_change_log_entry_it_wrote_comes_back(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected)

        log = add(run_id=collected).json()['log']

        assert len(log) == 1
        assert log[0]['action'] == LOG_ADDED
        assert log[0]['subject'] == MISSED_TITLE

    def test_the_entry_records_who_pulled_it_in(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        # Each write records the user who made it.
        missed(run_id=collected)

        log = add(run_id=collected).json()['log']

        assert log[0]['principalId'] == _defaults.API_PRINCIPAL_ID

    def test_the_event_joins_the_revision_being_edited_now(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str],
        revisions: RevisionRepository
    ) -> None:
        # The response must be from the current revision, and not the
        # first one.
        revisions.create(run_id=collected)
        missed(run_id=collected)

        answer = add(run_id=collected).json()

        assert answer['log'][0]['revision'] == 2
        assert [event['id'] for event in answer['events']] == [
            'event-1',
            MISSED_ID
        ]


class TestTheListItWasPulledFrom:
    @pytest.fixture(name='around')
    def fixture_around(
        self,
        add: Callable[..., Any],
        collected: str,
        groups: Callable[[str], List[Dict[str, Any]]],
        missed: Callable[..., str]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """ Return the list from before and after the event is added. """
        missed(run_id=collected)
        before = groups(collected)[0]['events']
        add(run_id=collected)

        return before, groups(collected)[0]['events']

    def test_the_event_stops_being_addable(
        self,
        around: Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]
    ) -> None:
        # Check the list before and after adding the event.
        before, after = around

        assert [before[0]['addable'], after[0]['addable']] == [True, False]

    def test_its_entry_is_still_published(
        self,
        around: Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]
    ) -> None:
        _, after = around

        assert [event['id'] for event in after] == [MISSED_ID]


class TestWhatIsRefused:
    def test_an_event_that_cannot_become_a_shift_is_refused(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected, reason=UNCOLLECTED_EXCLUDED)

        answer = add(run_id=collected)

        assert answer.status_code == 422
        assert answer.headers['content-type'] == PROBLEM_MEDIA_TYPE
        assert UNCOLLECTED_EXCLUDED in answer.json()['detail']

    def test_an_all_day_event_is_refused_by_its_own_reason(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected, reason=UNCOLLECTED_ALL_DAY)

        assert UNCOLLECTED_ALL_DAY in add(
            run_id=collected
        ).json()['detail']

    def test_pulling_the_same_event_in_twice_is_refused(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        # The request does not need an idempotency key, because
        # repeating it is refused.
        missed(run_id=collected)
        add(run_id=collected)

        answer = add(run_id=collected)

        assert answer.status_code == 422
        assert 'is already in revision' in answer.json()['detail']

    def test_an_identifier_the_run_left_nothing_out_under_is_refused(
        self,
        add: Callable[..., Any],
        collected: str,
        missed: Callable[..., str]
    ) -> None:
        missed(run_id=collected)

        answer = add(run_id=collected, uncollected_id='gcal-nothing')

        assert answer.status_code == 422
        assert 'gcal-nothing' in answer.json()['detail']

    def test_an_unknown_run_is_not_found(
        self,
        add: Callable[..., Any]
    ) -> None:
        answer = add(run_id='no-such-run')

        assert answer.status_code == 404
        assert answer.headers['content-type'] == PROBLEM_MEDIA_TYPE
        assert 'no-such-run' in answer.json()['detail']

    def test_a_request_naming_nothing_is_refused(
        self,
        add: Callable[..., Any],
        collected: str
    ) -> None:
        answer = add(run_id=collected, uncollected_id='')

        assert answer.status_code == 422


class TestWhoMayPullOneIn:
    def test_a_caller_without_a_credential_is_refused(
        self,
        anonymous_client: TestClient,
        collected: str
    ) -> None:
        response = anonymous_client.post(
            events_path(run_id=collected),
            json={'uncollectedId': MISSED_ID}
        )

        assert response.status_code == 401

    def test_the_endpoint_declares_the_scope_it_needs(
        self,
        client: TestClient
    ) -> None:
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][f'{RUNS_PATH}/{{run_id}}/events']['post']

        assert published['security'] == [{'Bearer token': ['runs:write']}]

    def test_no_idempotency_key_is_asked_for(
        self,
        client: TestClient
    ) -> None:
        # The request does not need an idempotency key, because
        # repeating it is refused.
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][f'{RUNS_PATH}/{{run_id}}/events']['post']

        assert [
            parameter['name'] for parameter in published['parameters']
        ] == ['run_id']
