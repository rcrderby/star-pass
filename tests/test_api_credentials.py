#!/usr/bin/env python3
""" Tests for the API's Amplify credential test.

    'test_credentials.py' tests the check.  These tests check the last
    four characters, the rate limit, and the time to wait.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict, Iterator, List

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._credentials import CREDENTIAL_VARIABLE
from star_pass_api import _credentials, _defaults
from star_pass_api._limiting import RateLimit
from star_pass_api._problems import PROBLEM_MEDIA_TYPE, RETRY_AFTER_HEADER

# Constants
CREDENTIALS_PATH = f'{_defaults.API_VERSION_PREFIX}/credentials/test'

# The test credential.
CONFIGURED = 'test-amplify-token'

# Do not calculate this value.  It tests the number of characters that
# can be shown.
SHOWN = 'oken'


@pytest.fixture(name='counted_afresh', autouse=True)
def fixture_counted_afresh() -> Iterator[None]:
    """ Give each test its own count of recent attempts.

        The process stores the count, so it must be reset for each test.
    """
    kept = _credentials.TESTS
    _credentials.TESTS = RateLimit(
        allowed=_defaults.CREDENTIAL_TEST_ATTEMPTS,
        window_seconds=_defaults.CREDENTIAL_TEST_WINDOW_SECONDS
    )

    yield

    _credentials.TESTS = kept


@pytest.fixture(name='test_credential')
def fixture_test_credential(
    authenticated_client: TestClient
) -> Callable[[], Any]:
    """ Return a function that tests the credential. """

    def ask() -> Any:
        """ Send a request, and return the response. """
        return authenticated_client.post(CREDENTIALS_PATH)

    return ask


class TestWhatItAnswers:
    def test_a_credential_amplify_takes_is_reported_as_working(
        self,
        credential_accepted: List[Dict[str, Any]],
        test_credential: Callable[[], Any]
    ) -> None:
        del credential_accepted

        answer = test_credential()

        assert answer.status_code == 200
        assert answer.json()['working'] is True

    def test_four_characters_of_it_are_published(
        self,
        credential_accepted: List[Dict[str, Any]],
        test_credential: Callable[[], Any]
    ) -> None:
        del credential_accepted

        assert test_credential().json()['lastFour'] == SHOWN

    def test_the_credential_itself_is_not(
        self,
        credential_accepted: List[Dict[str, Any]],
        test_credential: Callable[[], Any]
    ) -> None:
        del credential_accepted

        assert CONFIGURED not in test_credential().text

    def test_a_credential_amplify_refuses_is_an_answer_not_a_failure(
        self,
        monkeypatch: pytest.MonkeyPatch,
        test_credential: Callable[[], Any]
    ) -> None:
        # A failed credential test is still a successful request.
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        answer = test_credential()

        assert answer.status_code == 200
        assert answer.json()['working'] is False
        assert CREDENTIAL_VARIABLE in answer.json()['reason']


@pytest.fixture(name='asked_too_often')
def fixture_asked_too_often(
    credential_accepted: List[Dict[str, Any]],
    test_credential: Callable[[], Any]
) -> Any:
    """ Use the allowance up, and return what the next attempt got. """
    del credential_accepted

    for _attempt in range(_defaults.CREDENTIAL_TEST_ATTEMPTS):
        test_credential()

    return test_credential()


class TestAskingTooOften:
    def test_the_allowance_goes_through(
        self,
        credential_accepted: List[Dict[str, Any]],
        test_credential: Callable[[], Any]
    ) -> None:
        del credential_accepted

        for _attempt in range(_defaults.CREDENTIAL_TEST_ATTEMPTS):
            assert test_credential().status_code == 200

    def test_the_next_attempt_is_refused(
        self,
        asked_too_often: Any
    ) -> None:
        assert asked_too_often.status_code == 429
        assert asked_too_often.headers['content-type'] == PROBLEM_MEDIA_TYPE

    def test_the_refusal_says_when_to_come_back(
        self,
        asked_too_often: Any
    ) -> None:
        assert 0 < int(asked_too_often.headers[RETRY_AFTER_HEADER]) <= int(
            _defaults.CREDENTIAL_TEST_WINDOW_SECONDS
        )

    def test_the_refusal_states_the_limit(
        self,
        asked_too_often: Any
    ) -> None:
        assert asked_too_often.json()['detail'] == (
            f'You have used all {_defaults.CREDENTIAL_TEST_ATTEMPTS} '
            'tests allowed every minute. Try again later.'
        )

    @pytest.mark.parametrize(
        ('seconds', 'window'),
        [
            (60.0, 'minute'),
            (120.0, '2 minutes'),
            (30.0, '30 seconds'),
            (90.0, '90 seconds')
        ]
    )
    def test_the_window_is_named_in_minutes_where_it_can_be(
        self,
        seconds: float,
        window: str
    ) -> None:
        assert _credentials.per_window(seconds) == window

    def test_a_refused_attempt_reaches_nothing_upstream(
        self,
        credential_accepted: List[Dict[str, Any]],
        test_credential: Callable[[], Any]
    ) -> None:
        for _attempt in range(_defaults.CREDENTIAL_TEST_ATTEMPTS + 3):
            test_credential()

        assert len(credential_accepted) == _defaults.CREDENTIAL_TEST_ATTEMPTS

    def test_less_than_a_second_to_wait_is_still_a_second(
        self,
        monkeypatch: pytest.MonkeyPatch,
        test_credential: Callable[[], Any]
    ) -> None:
        # Round up, because clients would retry immediately if
        # 'Retry-After' were 0.
        monkeypatch.setattr(
            _credentials.TESTS,
            'claim',
            lambda caller: 0.4
        )

        answer = test_credential()

        assert answer.status_code == 429
        assert answer.headers[RETRY_AFTER_HEADER] == '1'


class TestWhoMayTestIt:
    def test_a_caller_without_a_credential_is_refused(
        self,
        anonymous_client: TestClient
    ) -> None:
        assert anonymous_client.post(CREDENTIALS_PATH).status_code == 401

    def test_the_endpoint_declares_the_scope_it_needs(
        self,
        client: TestClient
    ) -> None:
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][CREDENTIALS_PATH]['post']

        assert published['security'] == [{'Bearer token': ['config:read']}]
