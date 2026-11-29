#!/usr/bin/env python3
""" Tests that the page and the frontend service have the same paths.

    Each screen has its own path, which is sent to the service when a
    user reloads the page.

    The paths are in 'ROUTES' in 'web/js/router.js' and in
    'SCREEN_PATHS' in the frontend service.  If a path is missing from
    the service, reloading that screen fails.  If it is missing from the
    page, the screen is blank.

    There are no JavaScript tests, so this Python test reads the route
    table as text.

    Other paths must return a 404 error, because a missing module must
    not return the page.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from re import findall, sub
from typing import List

# Imports - Third-Party
from fastapi.testclient import TestClient
import pytest

# Imports - Local
from star_pass_bff import _defaults, create_app

# The path to the page's route table.
ROUTER_PATH = Path(__file__).parent.parent / 'web' / 'js' / 'router.js'

# Finds the path of each route.  Compare only the paths, because the
# names are different.
ROUTE = r'\{\s*name:\s*\w+,\s*path:\s*\'([^\']+)\'\s*\}'

# Finds each parameter.  The page uses '{runId}' and the service uses
# '{run_id}', so compare only their positions.
PARAMETER = r'\{[^}]+\}'


def routed() -> List[str]:
    """ Return every path the page routes. """
    return findall(ROUTE, ROUTER_PATH.read_text(encoding='utf-8'))


def shaped(paths: List[str]) -> List[str]:
    """ Return the paths with their parameters made anonymous. """
    return sorted(sub(PARAMETER, '{}', path) for path in paths)


@pytest.fixture(name='browser')
def fixture_browser() -> TestClient:
    """ Return a client for the frontend service. """
    return TestClient(create_app())


class TestTheTwoListsAgree:
    def test_the_page_ships_a_route_table(self) -> None:
        assert ROUTER_PATH.is_file()

    def test_the_table_was_read(self) -> None:
        # Check that this is not empty.  Otherwise, the next test could
        # compare two empty lists.
        assert len(routed()) > 1

    def test_every_path_the_page_routes_is_answered_with_the_page(
        self
    ) -> None:
        # Otherwise, reloading a screen would fail.
        assert shaped(routed()) == shaped(list(_defaults.SCREEN_PATHS))

    def test_the_root_is_one_of_them(self) -> None:
        # The mount also returns the page for '/', so another test would
        # not find that this path is missing.
        assert '/' in routed()
        assert '/' in _defaults.SCREEN_PATHS


class TestWhatTheFrontEndAnswers:
    def test_every_screen_is_answered_with_the_page(
        self,
        browser: TestClient
    ) -> None:
        for path in _defaults.SCREEN_PATHS:
            answer = browser.get(path.replace('{run_id}', 'a-run'))

            assert answer.status_code == 200, path
            assert answer.headers['content-type'].startswith('text/html')

    def test_a_module_that_is_not_there_is_still_refused(
        self,
        browser: TestClient
    ) -> None:
        # A missing module must return a 404 error, and not the page.
        assert browser.get('/js/review/tabel.js').status_code == 404

    def test_a_path_below_a_screen_is_refused(
        self,
        browser: TestClient
    ) -> None:
        # A run ID is only one part of a path.
        assert browser.get('/runs/a-run/preview/extra').status_code == 404

    def test_every_screen_answers_its_trailing_slash_form(
        self,
        browser: TestClient
    ) -> None:
        # For example, deleting the ID from '/runs/<id>' leaves
        # '/runs/'.
        for path in _defaults.SCREEN_PATHS:
            if path == '/':
                continue

            asked = path.replace('{run_id}', 'a-run')
            answer = browser.get(f'{asked}/', follow_redirects=False)

            assert answer.status_code == 307, path
            assert answer.headers['location'].endswith(asked), path

    def test_the_slash_lands_on_the_page(
        self,
        browser: TestClient
    ) -> None:
        # The redirect must go to the page.
        answer = browser.get('/runs/')

        assert answer.status_code == 200
        assert answer.headers['content-type'].startswith('text/html')
        assert str(answer.url).endswith('/runs')

    def test_the_slash_keeps_what_came_after_it(
        self,
        browser: TestClient
    ) -> None:
        # The redirect must use the request's path, which has the run's
        # ID, and not the route's path.
        answer = browser.get(
            '/runs/a-run/preview/?revision=2',
            follow_redirects=False
        )

        assert answer.headers['location'].endswith(
            '/runs/a-run/preview?revision=2'
        )

    def test_a_slash_is_not_a_way_past_the_enumeration(
        self,
        browser: TestClient
    ) -> None:
        # Only the screens' paths are redirected.
        for path in ('/nope/', '/js/', '/runs/a-run/preview/extra/'):
            assert browser.get(
                path,
                follow_redirects=False
            ).status_code == 404, path

    def test_the_root_is_given_no_redirect(self) -> None:
        # '//' is not a valid path.  Check the routes and not a
        # response, because the mount also answers '//'.
        registered = [
            getattr(route, 'path', '')
            for route in create_app().routes
        ]

        assert '/' in registered
        assert '//' not in registered

    def test_a_module_that_is_there_is_still_served_as_one(
        self,
        browser: TestClient
    ) -> None:
        # Check that the mount still returns the page's files.
        answer = browser.get('/js/router.js')

        assert answer.status_code == 200
        assert answer.headers['content-type'].startswith('text/javascript')
