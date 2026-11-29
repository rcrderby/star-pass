#!/usr/bin/env python3
""" Tests for the 'Cache-Control' header in the frontend's responses.

    The web UI's files have 'no-cache'. Proxied API responses keep
    the API's own header.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Third-Party
import httpx2
import pytest

# Imports - Local
from _bff_clients import opened
from star_pass_bff import _defaults
from star_pass_bff._caching import CACHE_CONTROL, is_proxied

# Constants
RUNS_PATH = f'{_defaults.API_PREFIX}/v1/runs'


class TestWhatTheFrontEndServes:
    @pytest.mark.parametrize(
        'path',
        [
            pytest.param('/', id='page'),
            pytest.param('/runs/some-run/sent', id='screen'),
            pytest.param('/js/main.js', id='module'),
            pytest.param('/js/review/sent.js', id='nested-module'),
            pytest.param('/css/app.css', id='stylesheet'),
            pytest.param('/phrases.json', id='data'),
            pytest.param('/assets/icons.svg', id='asset')
        ]
    )
    def test_a_browser_is_told_to_ask_before_reusing_it(
        self,
        path: str
    ) -> None:
        client, _api = opened()

        answer = client.get(path)

        assert answer.status_code == 200
        assert answer.headers['Cache-Control'] == CACHE_CONTROL

    def test_asking_about_an_unchanged_module_costs_no_body(self) -> None:
        client, _api = opened()
        first = client.get('/js/main.js')

        again = client.get(
            '/js/main.js',
            headers={'If-None-Match': first.headers['ETag']}
        )

        assert again.status_code == 304
        assert again.content == b''


class TestWhatTheApiAnswers:
    def test_the_api_s_own_answer_is_passed_through(self) -> None:
        client, api = opened()
        api.state.api = httpx2.AsyncClient(
            transport=httpx2.MockTransport(
                lambda _request: httpx2.Response(
                    status_code=200,
                    json=[],
                    headers={'Cache-Control': 'private, max-age=5'}
                )
            ),
            base_url=_defaults.API_URL
        )
        # A read without a session is refused.
        client.get('/')

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 200
        assert answer.headers['Cache-Control'] == 'private, max-age=5'

    def test_an_answer_the_api_gave_no_rule_is_given_none(self) -> None:
        client, _api = opened()
        client.get('/')

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 200
        assert 'Cache-Control' not in answer.headers

    @pytest.mark.parametrize(
        ('path', 'proxied'),
        [
            pytest.param(_defaults.API_PREFIX, True, id='prefix'),
            pytest.param(RUNS_PATH, True, id='below'),
            pytest.param(f'{_defaults.API_PREFIX}x', False, id='lookalike'),
            pytest.param('/runs', False, id='screen')
        ]
    )
    def test_only_the_prefix_and_below_is_proxied(
        self,
        path: str,
        proxied: bool
    ) -> None:
        assert is_proxied(path=path) is proxied
