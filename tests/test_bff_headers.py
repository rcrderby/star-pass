#!/usr/bin/env python3
""" The policy the page is served under, and who sets it.

    The frontend service and the Caddyfile both set the security
    headers.  The service sets them so that they apply when it runs
    without Caddy.

    These tests check that every response has the headers.

    They also check that the service and the Caddyfile set the same
    values.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from re import MULTILINE, search

# Imports - Third-Party
import pytest

# Imports - Local
from _bff_clients import opened
from star_pass_bff import _defaults
from star_pass_bff._headers import (
    CONTENT_SECURITY_POLICY,
    SECURITY_HEADERS
)

# Constants
REPOSITORY_ROOT = Path(__file__).parent.parent
CADDYFILE = REPOSITORY_ROOT / 'deploy' / 'caddy' / 'Caddyfile'
RUNS_PATH = f'{_defaults.API_PREFIX}/v1/runs'
HEADER_NAMES = sorted(SECURITY_HEADERS)


def _caddy_sets(name: str) -> str:
    """ Return the value the Caddyfile sets for one header. """
    found = search(
        rf'^\s*{name}\s+"(?P<value>[^"]*)"\s*$',
        CADDYFILE.read_text(encoding='utf-8'),
        flags=MULTILINE
    )

    assert found is not None, f'the Caddyfile sets no {name}'

    return found.group('value')


class TestWhatEveryAnswerCarries:
    @pytest.mark.parametrize('name', HEADER_NAMES)
    def test_the_page_carries_it(
        self,
        name: str
    ) -> None:
        client, _api = opened()

        assert client.get('/').headers[name] == SECURITY_HEADERS[name]

    @pytest.mark.parametrize('name', HEADER_NAMES)
    def test_a_proxied_answer_carries_it(
        self,
        name: str
    ) -> None:
        client, _api = opened()
        # A read without a session is refused.
        client.get('/')

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 200
        assert answer.headers[name] == SECURITY_HEADERS[name]

    def test_a_refusal_carries_the_policy(self) -> None:
        client, _api = opened()

        answer = client.post(RUNS_PATH)

        assert answer.status_code == 403
        assert answer.headers[
            'Content-Security-Policy'
        ] == CONTENT_SECURITY_POLICY


class TestTheTwoCopiesAgree:
    @pytest.mark.parametrize('name', HEADER_NAMES)
    def test_the_caddyfile_says_what_the_service_says(
        self,
        name: str
    ) -> None:
        assert _caddy_sets(name) == SECURITY_HEADERS[name]


class TestWhatThePolicyNames:
    def test_form_action_is_named(self) -> None:
        # 'form-action' does not use the 'default-src' value.
        assert "form-action 'none'" in CONTENT_SECURITY_POLICY

    def test_nothing_inline_is_allowed(self) -> None:
        assert 'unsafe-inline' not in CONTENT_SECURITY_POLICY
        assert 'unsafe-eval' not in CONTENT_SECURITY_POLICY
