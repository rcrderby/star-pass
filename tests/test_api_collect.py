#!/usr/bin/env python3
""" Tests for collecting events with the API.

    'test_collect.py' tests the collection, which is replaced here.
    These tests check that the API creates a run, starts a job, and
    refuses invalid requests before it makes any changes.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, List, Tuple

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._exceptions import ValidationError as CoreValidationError
from star_pass._repository import JobRepository, RunRepository
from star_pass_api import _defaults

# Constants
RUNS_PATH = f'{_defaults.API_VERSION_PREFIX}/runs'


def run_path(run_id: str) -> str:
    """ Return the address of one run. """
    return f'{RUNS_PATH}/{run_id}'


@pytest.fixture(name='collecting')
def fixture_collecting(
    started_client: TestClient,
    monkeypatch: pytest.MonkeyPatch
) -> Callable[..., Any]:
    """ Return a function that starts a collection, and waits for its
        job.

        Replaces the collection.
    """
    collected: List[str] = []

    def record(
        connection: Any,
        run_id: str,
        reporter: Any,
        principal_id: str
    ) -> None:
        """ Stand in for the collection, recording the run. """
        del connection, reporter, principal_id
        collected.append(run_id)

    monkeypatch.setattr('star_pass_api._runs.collect', record)

    def ask(
        calendar: str = 'events',
        start: str = '2026-09-01',
        end: str = '2026-10-01'
    ) -> Any:
        """ Start a collection, and wait for its job. """
        response = started_client.post(
            RUNS_PATH,
            json={
                'calendar': calendar,
                'window': {'start': start, 'end': end}
            }
        )

        for future in started_client.app.state.runner.futures:
            future.result()

        return response, collected

    return ask


class TestCollectingARun:
    def test_a_collection_is_accepted_with_the_job_doing_it(
        self,
        collecting: Callable[..., Any]
    ) -> None:
        response, _ = collecting()

        assert response.status_code == 202
        assert response.json()['kind'] == 'collect'

    def test_the_run_exists_before_the_answer_comes_back(
        self,
        collecting: Callable[..., Any],
        started_client: TestClient
    ) -> None:
        response, _ = collecting()
        run_id = response.json()['runId']

        listed = started_client.get(RUNS_PATH).json()

        assert [one['id'] for one in listed] == [run_id]

    def test_the_run_is_collected_into(
        self,
        collecting: Callable[..., Any]
    ) -> None:
        response, collected = collecting()

        assert collected == [response.json()['runId']]

    def test_the_run_records_what_was_asked_for(
        self,
        collecting: Callable[..., Any],
        started_client: TestClient
    ) -> None:
        response, _ = collecting()
        run_id = response.json()['runId']

        run = started_client.get(run_path(run_id=run_id)).json()

        assert run['calendar'] == 'events'
        assert run['window']['start'] == '2026-09-01'
        assert run['window']['end'] == '2026-10-01'

    def test_the_job_records_who_asked_for_it(
        self,
        collecting: Callable[..., Any],
        started_client: TestClient
    ) -> None:
        response, _ = collecting()
        run = started_client.get(
            run_path(run_id=response.json()['runId'])
        ).json()

        assert run['activeJobId'] is None or run['activeJobId']

    def test_a_run_whose_job_cannot_be_written_is_not_created(
        self,
        collecting: Callable[..., Any],
        started_client: TestClient,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The run and its job are saved in one transaction.
        def refuse(*_: Any, **__: Any) -> None:
            raise CoreValidationError('The job could not be written.')

        monkeypatch.setattr(JobRepository, 'create', refuse)
        collecting()

        assert started_client.get(RUNS_PATH).json() == []

    def test_a_calendar_the_service_does_not_read_is_refused(
        self,
        collecting: Callable[..., Any]
    ) -> None:
        response, _ = collecting(calendar='knitting')

        assert response.status_code == 422
        assert 'knitting' in response.json()['detail']
        assert 'events' in response.json()['detail']

    def test_a_calendar_the_service_does_not_read_collects_nothing(
        self,
        collecting: Callable[..., Any],
        started_client: TestClient
    ) -> None:
        collecting(calendar='knitting')

        assert started_client.get(RUNS_PATH).json() == []

    @pytest.mark.parametrize(
        'start, end',
        [
            ('2026-10-01', '2026-09-01'),
            ('2026-09-01', '2026-09-01'),
            ('the first of September', '2026-10-01'),
            ('2026-09-01', '')
        ]
    )
    def test_a_window_selecting_no_days_is_refused(
        self,
        collecting: Callable[..., Any],
        start: str,
        end: str
    ) -> None:
        response, _ = collecting(start=start, end=end)

        assert response.status_code == 422

    def test_a_one_day_window_is_accepted(
        self,
        collecting: Callable[..., Any]
    ) -> None:
        # The end is exclusive, so one day is two consecutive dates.
        response, _ = collecting(start='2026-09-01', end='2026-09-02')

        assert response.status_code == 202

    def test_a_window_longer_than_sixty_days_is_accepted(
        self,
        collecting: Callable[..., Any]
    ) -> None:
        # An earlier design invented a cap; it is not real.
        response, _ = collecting(start='2026-01-01', end='2026-12-31')

        assert response.status_code == 202

    def test_the_contract_says_collecting_needs_the_write_scope(
        self,
        api: Any
    ) -> None:
        # Use the API specification.
        published = api.openapi()['paths'][RUNS_PATH]['post']

        assert [
            scope
            for requirement in published['security']
            for scope in requirement.values()
        ] == [['runs:write']]


@pytest.fixture(name='recollecting')
def fixture_recollecting(
    started_client: TestClient,
    collecting: Callable[..., Any]
) -> Tuple[str, Callable[..., Any], List[str]]:
    """ Return a run, a function that collects it again, and the list of
        collections.
    """
    response, collected = collecting()
    run_id = response.json()['runId']

    def again(expected: int = 0, run: str = None) -> Any:
        """ Collect the run again, and wait for the job. """
        answered = started_client.post(
            f'{run_path(run_id=run if run is not None else run_id)}'
            '/recollect',
            json={'expectedChangeCount': expected}
        )

        for future in started_client.app.state.runner.futures:
            future.result()

        return answered

    return run_id, again, collected


class TestCollectingARunAgain:
    def test_a_recollection_is_accepted_with_the_job_doing_it(
        self,
        recollecting: Any
    ) -> None:
        _, again, _collected = recollecting

        response = again()

        assert response.status_code == 202
        assert response.json()['kind'] == 'recollect'

    def test_the_run_keeps_its_identifier(
        self,
        recollecting: Any
    ) -> None:
        run_id, again, _collected = recollecting

        assert again().json()['runId'] == run_id

    def test_the_run_is_collected_into_again(
        self,
        recollecting: Any
    ) -> None:
        run_id, again, collected = recollecting

        again()

        assert collected == [run_id, run_id]

    def test_a_run_that_is_not_there_is_not_found(
        self,
        recollecting: Any
    ) -> None:
        _, again, _collected = recollecting

        response = again(run='no-such-run')

        assert response.status_code == 404
        assert 'no-such-run' in response.json()['detail']

    def test_a_change_count_that_has_moved_is_refused(
        self,
        recollecting: Any
    ) -> None:
        # The stale-tab case a confirmation dialog cannot see.
        _, again, _collected = recollecting

        response = again(expected=3)

        # Check the position of each number in the message.
        assert response.status_code == 409
        assert 'has 0 changes, not the 3' in response.json()['detail']

    def test_a_change_count_that_has_moved_collects_nothing(
        self,
        recollecting: Any
    ) -> None:
        run_id, again, collected = recollecting

        again(expected=3)

        assert collected == [run_id]

    def test_a_run_something_is_already_doing_is_refused(
        self,
        recollecting: Any,
        connection: Any
    ) -> None:
        run_id, again, collected = recollecting
        JobRepository(connection=connection).create(
            run_id=run_id,
            kind='collect',
            principal_id='static-token'
        )

        response = again()

        assert response.status_code == 409
        assert 'has an active job' in response.json()['detail']
        assert collected == [run_id]

    def test_the_run_says_it_is_being_collected_again(
        self,
        recollecting: Any,
        started_client: TestClient,
        connection: Any
    ) -> None:
        run_id, again, _collected = recollecting
        RunRepository(connection=connection).set_status(
            run_id=run_id,
            status='unsent'
        )

        again()

        assert started_client.get(
            run_path(run_id=run_id)
        ).json()['status'] == 'collecting'

    def test_a_run_that_has_sent_shifts_is_refused(
        self,
        recollecting: Any,
        connection: Any
    ) -> None:
        run_id, again, _collected = recollecting
        RunRepository(connection=connection).set_status(
            run_id=run_id,
            status='sent'
        )

        response = again()

        assert response.status_code == 409
        assert 'may not be collected again' in response.json()['detail']
