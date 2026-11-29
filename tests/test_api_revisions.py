#!/usr/bin/env python3
""" Tests for saving and reverting revisions with the API.

    'test_revising.py' tests the changes to revisions. These tests
    check the idempotency keys and the refusals.

    A save's fingerprint is always the same. A revert's fingerprint is
    the revision number, so its key cannot be used for another revision.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from typing import Any, Callable, Dict, List

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._records import Event, OPERATION_REVERT, OPERATION_SEAL
from star_pass._repository import (
    EventRepository,
    IdempotencyRepository,
    RunRepository
)
from star_pass_api import _defaults
from star_pass_api._problems import PROBLEM_MEDIA_TYPE
from star_pass_contract import IDEMPOTENCY_KEY_HEADER

# Constants
RUNS_PATH = f'{_defaults.API_VERSION_PREFIX}/runs'

# Idempotency keys. Gitleaks flags names that look like credentials.
SEAL_ATTEMPT = 'seal-attempt-one'
SECOND_ATTEMPT = 'seal-attempt-two'
REVERT_ATTEMPT = 'revert-attempt-one'

# The event in 'not_collected' that can be added.
MISSED_ID = 'gcal-11'


def revisions_path(run_id: str) -> str:
    """ Return the URL for a run's revisions. """
    return f'{RUNS_PATH}/{run_id}/revisions'


def revert_path(run_id: str, number: int) -> str:
    """ Return the path for a revert. """
    return f'{RUNS_PATH}/{run_id}/revisions/{number}/revert'


@pytest.fixture(name='seal')
def fixture_seal(
    authenticated_client: TestClient,
    service_database: Path
) -> Callable[..., Any]:
    """ Return a function that saves a revision. """
    del service_database

    def send(run_id: str, key: str = SEAL_ATTEMPT) -> Any:
        """ Send a request, and return the response. """
        return authenticated_client.post(
            revisions_path(run_id=run_id),
            headers={IDEMPOTENCY_KEY_HEADER: key}
        )

    return send


@pytest.fixture(name='listed')
def fixture_listed(
    authenticated_client: TestClient
) -> Callable[[str], List[Dict[str, Any]]]:
    """ Return a function that reads a run's revisions. """

    def read(run_id: str) -> List[Dict[str, Any]]:
        """ Read the revisions, and fail the test if there is an error. """
        response = authenticated_client.get(revisions_path(run_id=run_id))

        assert response.status_code == 200

        return response.json()

    return read


class TestWhatSealingAnswers:
    def test_the_revision_it_opened_is_reported_as_created(
        self,
        collected: str,
        seal: Callable[..., Any]
    ) -> None:
        answer = seal(run_id=collected)

        assert answer.status_code == 201
        assert answer.json()['number'] == 2

    def test_the_revision_it_opened_is_the_current_one(
        self,
        collected: str,
        seal: Callable[..., Any]
    ) -> None:
        assert seal(run_id=collected).json()['current'] is True

    def test_the_revision_it_opened_says_what_it_continues_from(
        self,
        collected: str,
        seal: Callable[..., Any]
    ) -> None:
        opened = seal(run_id=collected).json()

        assert opened['kind'] == 'continued'
        assert opened['sourceRevision'] == 1

    def test_the_new_revision_has_had_nothing_done_to_it(
        self,
        collected: str,
        seal: Callable[..., Any]
    ) -> None:
        assert seal(run_id=collected).json()['changes'] == 0


class TestWhatSealingLeavesBehind:
    def test_the_revision_that_was_current_is_still_readable(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        seal: Callable[..., Any]
    ) -> None:
        seal(run_id=collected)

        assert [
            revision['number'] for revision in listed(collected)
        ] == [1, 2]

    def test_the_new_revision_holds_a_copy_of_what_was_sealed(
        self,
        authenticated_client: TestClient,
        collected: str,
        seal: Callable[..., Any]
    ) -> None:
        seal(run_id=collected)

        run = authenticated_client.get(f'{RUNS_PATH}/{collected}').json()

        assert run['currentRevision'] == 2
        assert [event['id'] for event in run['events']] == ['event-1']

    def test_sealing_twice_opens_two_revisions(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        seal: Callable[..., Any]
    ) -> None:
        seal(run_id=collected)
        seal(run_id=collected, key=SECOND_ATTEMPT)

        assert [
            revision['number'] for revision in listed(collected)
        ] == [1, 2, 3]


class TestTheKeyItIsClaimedUnder:
    def test_a_second_arrival_is_answered_from_the_first(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        seal: Callable[..., Any]
    ) -> None:
        first = seal(run_id=collected)

        second = seal(run_id=collected)

        assert second.status_code == first.status_code
        assert second.json() == first.json()
        assert [
            revision['number'] for revision in listed(collected)
        ] == [1, 2]

    def test_the_key_is_recorded_against_the_operation(
        self,
        collected: str,
        idempotency: IdempotencyRepository,
        seal: Callable[..., Any]
    ) -> None:
        # Each operation has its own keys.
        seal(run_id=collected)

        reserved = idempotency.get(
            operation=OPERATION_SEAL,
            key=SEAL_ATTEMPT
        )

        assert reserved is not None
        # The response must be saved with the key.
        assert reserved.status_code == 201

    def test_a_key_naming_another_run_is_refused(
        self,
        collected: str,
        other_run_id: str,
        runs: RunRepository,
        seal: Callable[..., Any]
    ) -> None:
        del runs
        seal(run_id=collected)

        answer = seal(run_id=other_run_id)

        assert answer.status_code == 422
        assert answer.headers['content-type'] == PROBLEM_MEDIA_TYPE

    def test_a_request_without_a_key_is_refused(
        self,
        authenticated_client: TestClient,
        collected: str,
        service_database: Path
    ) -> None:
        del service_database

        response = authenticated_client.post(
            revisions_path(run_id=collected)
        )

        assert response.status_code == 422


class TestWhatIsRefused:
    def test_a_run_with_nothing_collected_is_refused(
        self,
        run_id: str,
        seal: Callable[..., Any]
    ) -> None:
        # Only a collection can add the first revision.
        answer = seal(run_id=run_id)

        assert answer.status_code == 409
        assert 'has no revision to save' in answer.json()['detail']

    def test_an_unknown_run_is_not_found(
        self,
        seal: Callable[..., Any]
    ) -> None:
        answer = seal(run_id='no-such-run')

        assert answer.status_code == 404
        assert 'no-such-run' in answer.json()['detail']

    def test_a_refused_run_is_left_with_no_revision(
        self,
        listed: Callable[[str], List[Dict[str, Any]]],
        run_id: str,
        seal: Callable[..., Any]
    ) -> None:
        seal(run_id=run_id)

        assert listed(run_id) == []


class TestWhoMaySeal:
    def test_a_caller_without_a_credential_is_refused(
        self,
        anonymous_client: TestClient,
        collected: str
    ) -> None:
        response = anonymous_client.post(
            revisions_path(run_id=collected),
            headers={IDEMPOTENCY_KEY_HEADER: SEAL_ATTEMPT}
        )

        assert response.status_code == 401

    def test_the_endpoint_declares_the_scope_it_needs(
        self,
        client: TestClient
    ) -> None:
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][f'{RUNS_PATH}/{{run_id}}/revisions']['post']

        assert published['security'] == [{'Bearer token': ['runs:write']}]


@pytest.fixture(name='revert')
def fixture_revert(
    authenticated_client: TestClient,
    service_database: Path
) -> Callable[..., Any]:
    """ Return a function that reverts a run. """
    del service_database

    def send(
        run_id: str,
        number: int = 1,
        key: str = REVERT_ATTEMPT
    ) -> Any:
        """ Send a request, and return the response. """
        return authenticated_client.post(
            revert_path(run_id=run_id, number=number),
            headers={IDEMPOTENCY_KEY_HEADER: key}
        )

    return send


@pytest.fixture(name='was_pulled_in')
def fixture_was_pulled_in(
    events: EventRepository,
    make_event: Callable[..., Event],
    not_collected: Callable[[str], Any]
) -> Callable[[str], None]:
    """ Return a function that adds an uncollected event to a run.

        The event has the same calendar ID as an uncollected event, so
        that event cannot be added again.
    """

    def arrange(run_id: str) -> None:
        """ Add the uncollected events, and add one of them to the run. """
        not_collected(run_id)
        events.add(
            run_id=run_id,
            revision=1,
            event=make_event(id=MISSED_ID, added_by_hand=True)
        )

    return arrange


@pytest.fixture(name='offered')
def fixture_offered(
    authenticated_client: TestClient,
    service_database: Path
) -> Callable[[str], Any]:
    """ Return a function that lists the events that can be added. """
    del service_database

    def read(run_id: str) -> Any:
        """ Return the IDs of the events that can be added, and fail the
            test if there is an error.
        """
        response = authenticated_client.get(
            f'{RUNS_PATH}/{run_id}/uncollected'
        )

        assert response.status_code == 200

        return [
            event['id']
            for group in response.json()
            for event in group['events']
            if event['addable']
        ]

    return read


class TestWhatRevertingAnswers:
    def test_the_run_comes_back_in_full(
        self,
        collected: str,
        revert: Callable[..., Any],
        seal: Callable[..., Any]
    ) -> None:
        # The response is the full run.
        seal(run_id=collected)

        answer = revert(run_id=collected)

        assert answer.status_code == 200
        assert answer.json()['id'] == collected
        assert [event['id'] for event in answer.json()['events']] == [
            'event-1'
        ]

    def test_the_run_is_working_in_the_revision_it_opened(
        self,
        collected: str,
        revert: Callable[..., Any],
        seal: Callable[..., Any]
    ) -> None:
        seal(run_id=collected)

        assert revert(run_id=collected).json()['currentRevision'] == 3


class TestHowManyRevisionsARevertAdds:
    def test_one(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        revert: Callable[..., Any],
        seal: Callable[..., Any]
    ) -> None:
        # A revert adds only one revision.
        seal(run_id=collected)

        revert(run_id=collected)

        assert [
            revision['number'] for revision in listed(collected)
        ] == [1, 2, 3]

    def test_the_revision_it_left_is_still_readable(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        revert: Callable[..., Any]
    ) -> None:
        revert(run_id=collected)

        assert [
            (revision['kind'], revision['sourceRevision'])
            for revision in listed(collected)
        ] == [('collected', None), ('reverted', 1)]


class TestWhatGoingBackToTheCollectionOffersAgain:
    def test_an_event_somebody_pulled_in_is_offered_once_more(
        self,
        collected: str,
        offered: Callable[[str], Any],
        revert: Callable[..., Any],
        was_pulled_in: Callable[[str], None]
    ) -> None:
        was_pulled_in(collected)

        revert(run_id=collected)

        assert offered(collected) == [MISSED_ID]

    def test_it_was_not_offered_while_the_run_held_it(
        self,
        collected: str,
        offered: Callable[[str], Any],
        was_pulled_in: Callable[[str], None]
    ) -> None:
        # Check that the event cannot be added before the revert.
        was_pulled_in(collected)

        assert offered(collected) == []

    def test_the_run_no_longer_holds_it(
        self,
        collected: str,
        revert: Callable[..., Any],
        was_pulled_in: Callable[[str], None]
    ) -> None:
        was_pulled_in(collected)

        answer = revert(run_id=collected)

        assert [event['id'] for event in answer.json()['events']] == [
            'event-1'
        ]


class TestTheKeyARevertIsClaimedUnder:
    def test_a_second_arrival_is_answered_from_the_first(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        revert: Callable[..., Any]
    ) -> None:
        first = revert(run_id=collected)

        second = revert(run_id=collected)

        assert second.status_code == first.status_code
        assert second.json() == first.json()
        assert [
            revision['number'] for revision in listed(collected)
        ] == [1, 2]

    def test_the_same_key_naming_another_revision_is_refused(
        self,
        collected: str,
        revert: Callable[..., Any],
        seal: Callable[..., Any]
    ) -> None:
        # A key cannot be used for a different revision.
        seal(run_id=collected)
        revert(run_id=collected, number=1)

        answer = revert(run_id=collected, number=2)

        assert answer.status_code == 422
        assert answer.headers['content-type'] == PROBLEM_MEDIA_TYPE

    def test_the_key_is_recorded_against_reverting(
        self,
        collected: str,
        idempotency: IdempotencyRepository,
        revert: Callable[..., Any]
    ) -> None:
        # Each operation has its own keys.
        revert(run_id=collected)

        reserved = idempotency.get(
            operation=OPERATION_REVERT,
            key=REVERT_ATTEMPT
        )

        assert reserved is not None
        assert reserved.status_code == 200

    def test_a_request_without_a_key_is_refused(
        self,
        authenticated_client: TestClient,
        collected: str,
        service_database: Path
    ) -> None:
        del service_database

        response = authenticated_client.post(
            revert_path(run_id=collected, number=1)
        )

        assert response.status_code == 422


class TestWhatCannotBeRevertedTo:
    def test_a_revision_the_run_has_never_had_is_refused(
        self,
        collected: str,
        revert: Callable[..., Any]
    ) -> None:
        answer = revert(run_id=collected, number=9)

        assert answer.status_code == 409
        assert 'no revision 9' in answer.json()['detail']

    def test_a_revision_number_below_the_first_is_malformed(
        self,
        collected: str,
        revert: Callable[..., Any]
    ) -> None:
        # Revision numbers start at 1.
        assert revert(run_id=collected, number=0).status_code == 422

    def test_an_unknown_run_is_not_found(
        self,
        revert: Callable[..., Any]
    ) -> None:
        answer = revert(run_id='no-such-run')

        assert answer.status_code == 404
        assert 'no-such-run' in answer.json()['detail']

    def test_a_refused_run_gains_no_revision(
        self,
        collected: str,
        listed: Callable[[str], List[Dict[str, Any]]],
        revert: Callable[..., Any]
    ) -> None:
        revert(run_id=collected, number=9)

        assert [
            revision['number'] for revision in listed(collected)
        ] == [1]


class TestWhoMayRevert:
    def test_a_caller_without_a_credential_is_refused(
        self,
        anonymous_client: TestClient,
        collected: str
    ) -> None:
        response = anonymous_client.post(
            revert_path(run_id=collected, number=1),
            headers={IDEMPOTENCY_KEY_HEADER: REVERT_ATTEMPT}
        )

        assert response.status_code == 401

    def test_the_endpoint_declares_the_scope_it_needs(
        self,
        client: TestClient
    ) -> None:
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][
            f'{RUNS_PATH}/{{run_id}}/revisions/{{number}}/revert'
        ]['post']

        assert published['security'] == [{'Bearer token': ['runs:write']}]
