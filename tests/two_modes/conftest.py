#!/usr/bin/env python3
""" Fixtures that compare the local and remote clients.

    Both modes must return the same results, so these tests run each
    operation in both modes and compare the results.

    The tests for reads and writes both use these fixtures.  The
    fixtures in 'tests/conftest.py' are also available.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from io import BytesIO
from typing import Any, Callable, List, Tuple

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient
from requests import Response, Session
from requests.adapters import BaseAdapter

# Imports - Local
from star_pass_client import ApiProblem, Client, LocalClient
from two_modes._asked import A_COLLECTION

# Constants
# The application's URL.  Requests are not sent over a network.
SERVICE_URL = 'http://star-pass.test'


class InProcessAdapter(BaseAdapter):
    """ Send requests to an application in this process.

        Records each request, so a test can check that the remote client
        was used.

        The service returns before a job finishes, but the local client
        does not.  Wait for each job, so that the results can be
        compared.
    """

    def __init__(
        self,
        served_by: TestClient
    ) -> None:
        """ Save the application's client. """
        super().__init__()
        self._served_by = served_by
        self.requests: List[str] = []

    # This adapter does not use a network connection.
    # pylint: disable=arguments-differ
    def send(self, request, **kwargs) -> Response:
        """ Return the application's response. """
        del kwargs

        self.requests.append(request.url)
        answered = self._served_by.request(
            method=request.method,
            url=request.url,
            headers=dict(request.headers),
            content=request.body
        )

        for started in self._served_by.app.state.runner.futures:
            started.result()

        response = Response()
        response.status_code = answered.status_code
        response.headers.update(answered.headers)
        # pylint: disable=protected-access
        response._content = answered.content
        response.raw = BytesIO(answered.content)
        response.url = request.url

        return response

    def close(self) -> None:
        """ Keep the application open, because the test did not create
            it.
        """
        return None


@pytest.fixture(name='adapter')
def fixture_adapter(
    started_client: TestClient
) -> InProcessAdapter:
    """ Return the remote client's adapter.

        The adapter waits for the service's jobs.
    """
    return InProcessAdapter(served_by=started_client)


@pytest.fixture(name='remote_client')
def fixture_remote_client(
    adapter: InProcessAdapter,
    api_credential: str
) -> Client:
    """ Return a remote client for the application in this process. """
    session = Session()
    session.mount(SERVICE_URL, adapter)

    return Client(
        base_url=SERVICE_URL,
        token=api_credential,
        session=session
    )


@pytest.fixture(name='local_client')
def fixture_local_client(
    connect_to_database: Callable[[], sqlite3.Connection]
) -> LocalClient:
    """ Return a local client on the same database. """
    return LocalClient(connect_to=connect_to_database)


@pytest.fixture(name='collecting_service')
def fixture_collecting_service(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """ Replace the collection in both modes.

        'test_collect.py' tests collections.  These tests compare what
        the two modes create and refuse.
    """

    def nothing(
        connection: Any,
        run_id: str,
        reporter: Any,
        principal_id: str
    ) -> None:
        """ Stand in for the collection. """
        del connection, run_id, reporter, principal_id

    monkeypatch.setattr('star_pass_api._runs.collect', nothing)
    monkeypatch.setattr('star_pass_client._local_writes.collect', nothing)

    return None


@pytest.fixture(name='collected_in_both')
def fixture_collected_in_both(
    both: Callable[..., Tuple[Any, Any]]
) -> Tuple[str, str]:
    """ Return a run that was collected in each mode.

        Each mode creates its own run ID.
    """
    local, remote = both('collect_run', body=A_COLLECTION)

    return local['runId'], remote['runId']


@pytest.fixture(name='both')
def fixture_both(
    adapter: InProcessAdapter,
    local_client: LocalClient,
    remote_client: Client
) -> Callable[..., Tuple[Any, Any]]:
    """ Return a function that runs an operation in both modes.

        It checks that the service gets one request, so that the local
        client's result is not compared with itself.
    """

    def ask(operation: str, **parameters: Any) -> Tuple[Any, Any]:
        """ Return the local result, and then the remote result. """
        return asked(
            operation=operation,
            local=parameters,
            remote=parameters
        )

    def asked(
        operation: str,
        local: dict,
        remote: dict
    ) -> Tuple[Any, Any]:
        """ Run an operation with different parameters in each mode.

            Each mode has its own run ID.
        """
        before = len(adapter.requests)
        answers = (
            getattr(local_client, operation)(**local),
            getattr(remote_client, operation)(**remote)
        )

        assert len(adapter.requests) == before + 1, (
            f'{operation} did not reach the service, so the two '
            'answers compared did not come from two modes.'
        )

        return answers

    ask.asked = asked

    return ask


@pytest.fixture(name='problem_from')
def fixture_problem_from() -> Callable[..., ApiProblem]:
    """ Return a way to read the failure an operation raised. """

    def raised(
        client: Any,
        operation: str,
        **parameters: Any
    ) -> ApiProblem:
        """ Return the error.  Fail the test if there is no error. """
        with pytest.raises(ApiProblem) as error:
            getattr(client, operation)(**parameters)

        return error.value

    return raised


@pytest.fixture(name='both_refuse')
def fixture_both_refuse(
    local_client: LocalClient,
    remote_client: Client,
    problem_from: Callable[..., ApiProblem]
) -> Callable[..., int]:
    """ Return a function that checks that both modes refuse a request
        in the same way.

        Each mode has its own run ID, so remove the IDs before comparing
        the messages.
    """

    def refused(
        collected: Tuple[str, str],
        operation: str = 'recollect_run',
        **parameters: Any
    ) -> int:
        """ Return the status both modes refused with. """
        local_run, remote_run = collected
        local = problem_from(
            local_client,
            operation,
            run_id=local_run,
            **parameters
        )
        remote = problem_from(
            remote_client,
            operation,
            run_id=remote_run,
            **parameters
        )

        assert local.status == remote.status
        assert local.detail.replace(local_run, '') == (
            remote.detail.replace(remote_run, '')
        )

        return local.status

    return refused
