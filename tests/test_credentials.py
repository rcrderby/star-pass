#!/usr/bin/env python3
""" Tests for checking the Amplify credential.

    **Never return** more than the credential's last four characters, or
    any data about its account.

    A refused credential is a result, and not an error.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict, List

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._credentials import (
    check_credential,
    CREDENTIAL_VARIABLE,
    VISIBLE_CHARACTERS
)
from star_pass._exceptions import UpstreamError

# Constants
# The test credential.
CONFIGURED = 'test-amplify-token'

# Do not calculate this value.  It tests the number of characters that
# can be shown.
SHOWN = 'oken'

# The message for a refused credential.
REFUSED = 'The request returned a bad status code (401): Unauthorized'


@pytest.fixture(name='amplify_refuses')
def fixture_amplify_refuses(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[[], None]:
    """ Return a way to have Amplify reject every request. """

    def refuse() -> None:
        """ Raise what the core raises for a request it was refused. """

        def send(*_args: Any, **_kwargs: Any) -> None:
            """ Refuse one request. """
            raise UpstreamError(REFUSED)

        monkeypatch.setattr(
            'star_pass._helpers.Helpers.send_api_request',
            send
        )

    return refuse


class TestACredentialAmplifyAccepts:
    def test_it_is_reported_as_working(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        del credential_accepted

        assert check_credential().working is True

    def test_its_last_four_characters_are_published(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        del credential_accepted

        assert check_credential().last_four == SHOWN

    def test_four_is_how_many(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        # Do not change this number without considering security.
        del credential_accepted

        assert VISIBLE_CHARACTERS == 4
        assert len(check_credential().last_four) == 4

    def test_nothing_more_of_it_is(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        del credential_accepted

        assert CONFIGURED not in repr(check_credential())

    def test_a_working_credential_carries_no_reason(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        del credential_accepted

        assert check_credential().reason is None


class TestTheRequestItIsCheckedWith:
    def test_one_request_is_sent(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        check_credential()

        assert len(credential_accepted) == 1

    def test_it_reads_rather_than_writes(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        check_credential()

        assert credential_accepted[0]['method'] == 'GET'
        assert credential_accepted[0]['json'] is None

    def test_it_asks_for_one_row(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        # Request only one row.
        check_credential()

        assert credential_accepted[0]['params']['per_page'] == 1

    def test_it_carries_the_credential(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        # The request must include the credential.
        check_credential()

        assert CONFIGURED in credential_accepted[0]['headers']['Authorization']

    def test_it_names_no_need(
        self,
        credential_accepted: List[Dict[str, Any]]
    ) -> None:
        # Do not use a need ID from the data model, because it might be
        # wrong.
        check_credential()

        assert 'needs' not in credential_accepted[0]['url']


class TestACredentialAmplifyRefuses:
    def test_it_is_reported_as_not_working(
        self,
        amplify_refuses: Callable[[], None]
    ) -> None:
        amplify_refuses()

        assert check_credential().working is False

    def test_the_refusal_is_answered_rather_than_raised(
        self,
        amplify_refuses: Callable[[], None]
    ) -> None:
        amplify_refuses()

        assert REFUSED in check_credential().reason

    def test_which_credential_was_refused_is_still_said(
        self,
        amplify_refuses: Callable[[], None]
    ) -> None:
        amplify_refuses()

        assert check_credential().last_four == SHOWN


class TestNoCredentialAtAll:
    def test_it_is_reported_as_not_working(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        assert check_credential().working is False

    def test_there_are_no_characters_to_show(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        assert check_credential().last_four is None

    def test_the_reason_names_what_to_set(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        assert CREDENTIAL_VARIABLE in check_credential().reason

    def test_nothing_is_asked_of_amplify(
        self,
        credential_accepted: List[Dict[str, Any]],
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Do not send a request that uses "Bearer None".
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        check_credential()

        assert credential_accepted == []


class TestWhatIsLogged:
    def test_a_working_credential_is_logged_by_its_last_four(
        self,
        credential_accepted: List[Dict[str, Any]],
        caplog: pytest.LogCaptureFixture
    ) -> None:
        del credential_accepted

        check_credential()

        assert SHOWN in caplog.text
        assert CONFIGURED not in caplog.text

    def test_a_missing_credential_reaches_the_log(
        self,
        caplog: pytest.LogCaptureFixture,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv(CREDENTIAL_VARIABLE, raising=False)

        check_credential()

        assert CREDENTIAL_VARIABLE in caplog.text
