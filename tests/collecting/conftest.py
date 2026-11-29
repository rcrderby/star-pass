#!/usr/bin/env python3
""" Fixtures for collecting a date range into a run.

    Fixtures for the collection tests.

    Replaces 'Helpers.send_api_request', so there are no live requests.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from typing import Any, Callable, Dict, List

# Imports - Third-Party
import pytest

# Imports - Local
from collecting._arranging import CALENDAR, Script
from conftest import a_category, a_need
from star_pass._collect import collect
from star_pass._reporting import Reporter
from star_pass._repository import RunRepository

# Constants
# Who starts the collections, which is the API's principal ID.
COLLECTED_BY = 'static-token'


@pytest.fixture(name='answers')
def fixture_answers(
    answer_requests: Callable[[Script], None]
) -> Callable[..., None]:
    """ Return a function that sets the responses from the calendar and
        Amplify.
    """

    def script(
        items: List[Dict[str, Any]],
        titled: bool = True,
        unsearched: List[Dict[str, Any]] = None
    ) -> None:
        """ Set the calendar's items and the opportunities' titles.

            'titled' is whether each opportunity has a title.

            'unsearched' has the items that are returned only when there
            is no search term.
        """

        def need_body(url: str) -> Dict[str, Any]:
            """ Return an opportunity. """
            if not titled:
                return {'data': {}}

            return {
                'data': {'need_title': f'Need {url.rsplit("/", 1)[-1]}'}
            }

        def body_for(request: Dict[str, Any]) -> Dict[str, Any]:
            """ Return the response body for a request. """
            if '/needs/' in request['url']:
                return need_body(url=request['url'])

            if not request['params']['q'] and unsearched is not None:
                return {'items': [*items, *unsearched]}

            return {'items': items}

        answer_requests(body_for)

    return script


@pytest.fixture(name='window')
def fixture_window(monkeypatch: pytest.MonkeyPatch) -> None:
    """ Use a fixed time zone for dates with no UTC offset. """
    monkeypatch.setenv('GCAL_TIMEZONE', 'America/Los_Angeles')

    return None


@pytest.fixture(name='collecting')
def fixture_collecting(runs: RunRepository) -> str:
    """ Return a run with no events. """
    return runs.create(
        calendar=CALENDAR,
        window_start='2026-09-01',
        window_end='2026-10-01'
    ).id


# The five arguments are used by every test.
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
@pytest.fixture(name='collect_run')
def fixture_collect_run(
    connection: sqlite3.Connection,
    collecting: str,
    answers: Callable[..., None],
    shift_model: Callable[..., None],
    window: None
) -> Callable[..., Any]:
    """ Return a function that sets the responses and collects a run. """
    del window

    def run(
        items: List[Dict[str, Any]],
        *,
        categories: Dict[str, Any] = None,
        run_id: str = None,
        titled: bool = True,
        unsearched: List[Dict[str, Any]] = None,
        reporter: Reporter = None
    ):
        """ Set the responses, and collect the events. """
        shift_model(
            categories=(
                categories
                if categories is not None
                else {'adult_game': a_category(need_ids=[a_need()])}
            )
        )
        answers(items=items, titled=titled, unsearched=unsearched)

        return collect(
            connection=connection,
            run_id=run_id if run_id is not None else collecting,
            reporter=reporter or Reporter(),
            principal_id=COLLECTED_BY
        )

    return run
