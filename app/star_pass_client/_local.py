#!/usr/bin/env python3
""" The client that uses the local database.

    The command line client uses this client by default. It does not
    need the API service.

    It inherits the same generated operations as the remote client.

    It uses 'star_pass_contract' to return the same responses as the API
    service. The tests in 'tests/two_modes' compare the two clients.

    An operation that is not available in local mode raises an error.
"""

# Imports - Python Standard Library
import sqlite3
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

# Imports - Local
from __version__ import __version__
from star_pass._credentials import (
    check_calendar_credential,
    check_credential
)
from star_pass._database import connect
from star_pass._opportunities import shifts_in_amplify
from star_pass._reading import (
    read_run_detail,
    read_run_for_send,
    read_run_history,
    read_run_sent,
    read_run_uncollected
)
from star_pass._records import Revision, Run
from star_pass._repository import (
    JobRepository,
    RunRepository,
    UnmatchedTitleRepository
)
from star_pass_contract import (
    no_such_job,
    no_such_run,
    why_not_change,
    to_calendar_credential_view,
    to_config_view,
    to_credential_view,
    to_detail_view,
    to_job_view,
    to_preview_view,
    to_revision_views,
    to_run_view,
    to_sent_views,
    to_uncollected_views,
    to_unmatched_title_views
)
from ._calling import Operation, OperationCaller
from ._client import ApiProblem
from ._local_writes import LocalWrites
from ._operations import Operations
from ._stream import StreamEvent

# Constants
# The method for each operation. The keys must match the methods and
# paths in the API specification.
HANDLERS = {
    ('GET', '/v1/version'): '_version',
    ('GET', '/v1/config'): '_config',
    ('POST', '/v1/credentials/test'): '_credential',
    ('POST', '/v1/credentials/calendar/test'): '_calendar_credential',
    ('GET', '/v1/unmatched-titles'): '_unmatched_titles',
    ('POST', '/v1/runs'): '_collect',
    ('DELETE', '/v1/runs/{run_id}'): '_delete',
    ('POST', '/v1/runs/{run_id}/recollect'): '_recollect',
    ('POST', '/v1/runs/{run_id}/send'): '_send',
    ('POST', '/v1/jobs/{job_id}/resume'): '_resume',
    ('GET', '/v1/runs'): '_runs',
    ('GET', '/v1/runs/{run_id}'): '_run',
    ('GET', '/v1/runs/{run_id}/revisions'): '_revisions',
    ('GET', '/v1/runs/{run_id}/uncollected'): '_uncollected',
    ('GET', '/v1/runs/{run_id}/sent'): '_sent_record',
    ('GET', '/v1/runs/{run_id}/preview'): '_preview',
    ('GET', '/v1/jobs/{job_id}'): '_job'
}

# The operations that are not available in local mode, and why. A test
# checks that every operation is either here or in 'HANDLERS'.
UNAVAILABLE = {
    (
        'GET', '/v1/health'
    ): (
        'Health checks are not available in local mode.'
    ),
    (
        'GET', '/v1/jobs/{job_id}/events'
    ): (
        'Following a job is not available in local mode. Read the job instead.'
    ),
    (
        'PATCH', '/v1/runs/{run_id}/events'
    ): (
        'Editing a run is available in the web UI. The command line '
        'interface collects, reads, and sends runs.'
    ),
    (
        'POST', '/v1/runs/{run_id}/revisions'
    ): (
        'Saving a revision is available in the web UI. The command line '
        "interface reads a run's revisions."
    ),
    (
        'POST', '/v1/runs/{run_id}/revisions/{number}/revert'
    ): (
        'Reverting to a revision is available in the web UI. The command '
        "line interface reads a run's revisions."
    ),
    (
        'POST', '/v1/unmatched-titles'
    ): (
        'Noting an unmatched title is available in the web UI. The '
        'command line interface reads the unmatched titles.'
    ),
    (
        'POST', '/v1/runs/{run_id}/events'
    ): (
        'Adding an event to a run is available in the web UI. The command '
        'line interface lists the uncollected events.'
    )
}

# The status code for a missing item.
NOT_FOUND = 404
NOT_FOUND_TITLE = 'Not Found'

# The status code for a request that conflicts with an item's state.
CONFLICT = 409
CONFLICT_TITLE = 'Conflict'

# The status code for an invalid request.
UNPROCESSABLE = 422
UNPROCESSABLE_TITLE = 'Unprocessable Entity'


class LocalOperationUnavailable(Exception):
    """ An operation that is not available in local mode. """


class LocalClient(OperationCaller, LocalWrites, Operations):
    """ A client that uses the local database.

        Opens a connection for each operation, because a SQLite
        connection must stay on one thread.
    """

    def __init__(
            self,
            connect_to: Optional[Callable[[], sqlite3.Connection]] = None
    ) -> None:
        """ Set the database for the client.

            Args:
                connect_to (Callable[[], sqlite3.Connection], optional):
                    A function that opens a connection. Defaults to
                    None, which opens the configured database.

            Returns:
                None.
        """

        self._connect_to = connect_to if connect_to is not None else connect

    @contextmanager
    def _opened(self) -> Iterator[sqlite3.Connection]:
        """ Open a connection, and close it after use.

            Args:
                None.

            Raises:
                ConfigurationError:
                    If the database cannot be opened.

            Yields:
                connection (sqlite3.Connection):
                    A new connection.
        """

        connection = self._connect_to()

        try:
            yield connection

        finally:
            connection.close()

    def _answer(
            self,
            operation: Operation
    ) -> Any:
        """ Run an operation with the local database.

            Passes any headers to the operation's method.

            Args:
                operation (Operation):
                    The operation's request.

            Raises:
                LocalOperationUnavailable:
                    If the operation is not available in local mode.

                ApiProblem:
                    If the operation fails.

            Returns:
                answer (Any):
                    The response, in the same format as the API's
                    response.
        """

        published = (operation.method, operation.path)

        if published in UNAVAILABLE:
            raise LocalOperationUnavailable(UNAVAILABLE[published])

        if published not in HANDLERS:
            raise LocalOperationUnavailable(
                f'{operation.method} {operation.path} is not available in '
                'local mode.'
            )

        asked = dict(operation.parameters)

        if operation.body is not None:
            asked['body'] = operation.body

        if operation.headers is not None:
            asked['headers'] = operation.headers

        return getattr(self, HANDLERS[published])(**asked)

    def _stream(
            self,
            method: str,
            path: str,
            **parameters: Any
    ) -> Iterator[StreamEvent]:
        """ Raise an error, because local mode cannot follow a job.

            Args:
                method (str):
                    The operation's HTTP method.

                path (str):
                    The operation's path template.

                **parameters (Any):
                    The values to use in the path.

            Raises:
                LocalOperationUnavailable:
                    Always, because streams are not available in local
                    mode.

            Yields:
                Nothing.
        """

        del parameters

        raise LocalOperationUnavailable(
            UNAVAILABLE.get(
                (method, path),
                f'{method} {path} is not available in local mode.'
            )
        )

    def _missing(
            self,
            detail: str
    ) -> ApiProblem:
        """ Return the error for a missing item.

            The remote client raises the same error.

            Args:
                detail (str):
                    The message.

            Returns:
                error (ApiProblem):
                    A 404 error with the reason.
        """

        del self

        return ApiProblem(
            status=NOT_FOUND,
            document={
                'title': NOT_FOUND_TITLE,
                'status': NOT_FOUND,
                'detail': detail
            }
        )

    def _version(self) -> Dict[str, Any]:
        """ Return the version of star-pass.

            Args:
                None.

            Returns:
                answer (Dict[str, Any]):
                    The version.
        """

        del self

        return {'version': __version__}

    def _config(self) -> Dict[str, Any]:
        """ Return the settings.

            Reads the settings, and does not open the database.

            Args:
                None.

            Returns:
                answer (Dict[str, Any]):
                    The current settings.
        """

        del self

        return to_config_view().model_dump(
            by_alias=True,
            mode='json'
        )

    def _credential(self) -> Dict[str, Any]:
        """ Return whether Amplify accepts the configured token.

            Does not open the database.

            Does not have a rate limit, which applies only to the API
            service.

            Args:
                None.

            Returns:
                answer (Dict[str, Any]):
                    Whether the token works, and its last four
                    characters.
        """

        del self

        return to_credential_view(
            checked=check_credential()
        ).model_dump(
            by_alias=True,
            mode='json'
        )

    def _calendar_credential(self) -> Dict[str, Any]:
        """ Return whether each calendar accepts the configured key.

            Does not have a rate limit.

            Args:
                None.

            Returns:
                answer (Dict[str, Any]):
                    Each calendar's result, and the key's last four
                    characters.
        """

        del self

        return to_calendar_credential_view(
            checked=check_calendar_credential()
        ).model_dump(
            by_alias=True,
            mode='json'
        )

    def _unmatched_titles(self) -> List[Dict[str, Any]]:
        """ Return the titles that the data model has not matched.

            Args:
                None.

            Returns:
                answer (List[Dict[str, Any]]):
                    An entry for each title in each calendar, newest to
                    oldest.
        """

        with self._opened() as connection:
            unmatched = UnmatchedTitleRepository(
                connection=connection
            ).list_all()

        return [
            view.model_dump(by_alias=True, mode='json')
            for view in to_unmatched_title_views(unmatched=unmatched)
        ]

    def _runs(self) -> List[Dict[str, Any]]:
        """ Return all runs, newest to oldest.

            Args:
                None.

            Returns:
                answer (List[Dict[str, Any]]):
                    The runs.
        """

        with self._opened() as connection:
            return [
                to_run_view(run=run).model_dump(
                    by_alias=True,
                    mode='json'
                )
                for run in RunRepository(
                    connection=connection
                ).list_all()
            ]

    def _run(
            self,
            run_id: str
    ) -> Dict[str, Any]:
        """ Return a run with its events, opportunities, and change log.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

            Returns:
                answer (Dict[str, Any]):
                    The run and its details.
        """

        with self._opened() as connection:
            detail = read_run_detail(
                connection=connection,
                run_id=run_id
            )

        if detail is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        return to_detail_view(detail=detail).model_dump(
            by_alias=True,
            mode='json'
        )

    def _history(
            self,
            connection: sqlite3.Connection,
            run_id: str
    ) -> Tuple[Run, List[Revision]]:
        """ Return a run and its revisions, or raise an error when there
            is no such run.

            Args:
                connection (sqlite3.Connection):
                    The database connection to read from.

                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

            Returns:
                history (Tuple[Run, List[Revision]]):
                    The run and its revisions, oldest to newest.
        """

        history = read_run_history(
            connection=connection,
            run_id=run_id
        )

        if history is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        return history

    def _revisions(
            self,
            run_id: str
    ) -> List[Dict[str, Any]]:
        """ Return a run's revisions, oldest to newest.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

            Returns:
                answer (List[Dict[str, Any]]):
                    The revisions.
        """

        with self._opened() as connection:
            run, revisions = self._history(
                connection=connection,
                run_id=run_id
            )

        return [
            view.model_dump(by_alias=True, mode='json')
            for view in to_revision_views(run=run, revisions=revisions)
        ]

    def _uncollected(
            self,
            run_id: str
    ) -> List[Dict[str, Any]]:
        """ Return the events in a run's date range that the run did not
            collect.

            Uses the stored results of the collection.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

            Returns:
                answer (List[Dict[str, Any]]):
                    One group for each reason that has events.
        """

        with self._opened() as connection:
            found = read_run_uncollected(
                connection=connection,
                run_id=run_id
            )

        if found is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        return [
            view.model_dump(by_alias=True, mode='json')
            for view in to_uncollected_views(
                uncollected=found.uncollected,
                in_revision=found.in_revision,
                may_change=why_not_change(run=found.run) is None
            )
        ]

    def _sent_record(
            self,
            run_id: str
    ) -> List[Dict[str, Any]]:
        """ Return the shifts the run created in Amplify.

            Read from the local database.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

            Returns:
                answer (List[Dict[str, Any]]):
                    A group for each opportunity with shifts that the
                    run created.
        """

        with self._opened() as connection:
            found = read_run_sent(connection=connection, run_id=run_id)

        if found is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        sent, opportunities = found

        return [
            view.model_dump(by_alias=True, mode='json')
            for view in to_sent_views(
                sent=sent,
                opportunities=opportunities
            )
        ]

    def _preview(
            self,
            run_id: str
    ) -> Dict[str, Any]:
        """ Return a preview of sending the run's current revision.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run.

                UpstreamError:
                    If an opportunity cannot be read.

            Returns:
                answer (Dict[str, Any]):
                    The preview.
        """

        with self._opened() as connection:
            gathered = read_run_for_send(
                connection=connection,
                run_id=run_id
            )

        if gathered is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        events, opportunities = gathered

        return to_preview_view(
            events=events,
            opportunities=opportunities,
            existing=shifts_in_amplify(events=events)
        ).model_dump(by_alias=True, mode='json')

    def _job(
            self,
            job_id: str
    ) -> Dict[str, Any]:
        """ Return a job's progress.

            Args:
                job_id (str):
                    The job's ID.

            Raises:
                ApiProblem:
                    If the job does not exist.

            Returns:
                answer (Dict[str, Any]):
                    The job.
        """

        with self._opened() as connection:
            job = JobRepository(connection=connection).get(job_id=job_id)

            if job is None:
                raise self._missing(detail=no_such_job(job_id=job_id))

            return to_job_view(job=job).model_dump(
                by_alias=True,
                mode='json'
            )

    def _refused(
            self,
            detail: str
    ) -> ApiProblem:
        """ Return the error for an invalid request.

            Args:
                detail (str):
                    The message.

            Returns:
                error (ApiProblem):
                    A 422 error with the reason.
        """

        del self

        return ApiProblem(
            status=UNPROCESSABLE,
            document={
                'title': UNPROCESSABLE_TITLE,
                'status': UNPROCESSABLE,
                'detail': detail
            }
        )

    def _conflicted(
            self,
            detail: str
    ) -> ApiProblem:
        """ Return the error for a request that conflicts with an item's
            state.

            Args:
                detail (str):
                    The message.

            Returns:
                error (ApiProblem):
                    A 409 error with the reason.
        """

        del self

        return ApiProblem(
            status=CONFLICT,
            document={
                'title': CONFLICT_TITLE,
                'status': CONFLICT,
                'detail': detail
            }
        )
