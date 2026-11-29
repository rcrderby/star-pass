#!/usr/bin/env python3
""" The local client's write operations.

    These operations change the database, run jobs, and send requests to
    Amplify.

    A local job runs before its operation returns, and the operation
    returns the finished job. Records match the API service's records.

    The job's holder is the command line. The API service and the
    command line each end only their own unfinished jobs.

    'LocalClient' inherits from this class.
"""

# Imports - Python Standard Library
import sqlite3
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator

# Imports - Local
from star_pass._collect import collect
from star_pass._database import transaction
from star_pass._defaults import GCAL_CALENDARS
from star_pass._gcal_time import resolve_window
from star_pass._job_runner import JobRunner
from star_pass._logging import get_logger
from star_pass._wording import counted
from star_pass._reading import changes_in_current
from star_pass._records import (
    JOB_HOLDER_LOCAL,
    JOB_KIND_COLLECT,
    JOB_KIND_RECOLLECT,
    JOB_KIND_SEND,
    RUN_STATUS_COLLECTING
)
from star_pass._reporting import Reporter
from star_pass._repository import (
    IdempotencyRepository,
    JobRepository,
    RunRepository
)
from star_pass._resume import work_for
from star_pass._send import claim, send
from star_pass_contract import (
    CollectRequest,
    IDEMPOTENCY_KEY_HEADER,
    no_such_job,
    no_such_run,
    RecollectRequest,
    replayed,
    resumable,
    sendable,
    SendRequest,
    to_job_view,
    why_not_delete,
    why_not_recollect
)
from ._client import ApiProblem

# Constants
# The status code for an operation that runs a job, which matches the
# API's status code. A local job is already finished.
ACCEPTED = 202

# The principal ID for local writes. It must be different from the
# API's principal ID, to show which one made each change.
LOCAL_PRINCIPAL_ID = 'local-cli'

# Module logger
logger = get_logger(__name__)


class LocalWrites:
    """ Write operations for the local database.

        'LocalClient' defines the connection and error methods.
    """

    # 'LocalClient' defines these attributes.
    _connect_to: Callable[[], sqlite3.Connection]
    _opened: Callable[..., Any]
    _history: Callable[..., Any]
    _missing: Callable[[str], ApiProblem]
    _refused: Callable[[str], ApiProblem]
    _conflicted: Callable[[str], ApiProblem]

    @contextmanager
    def _writing(self) -> Iterator[sqlite3.Connection]:
        """ Open a connection for a write, and mark any interrupted
            jobs.

            First ends any unfinished jobs from an earlier command line
            process. The API service does this at startup.

            Ends only the command line's jobs, because the API service
            may have an active send.

            Do not run two write commands at the same time. The second
            command ends the first command's job.

            Args:
                None.

            Raises:
                ConfigurationError:
                    If the database cannot be opened.

            Yields:
                connection (sqlite3.Connection):
                    A new connection.
        """

        with self._opened() as connection:
            with transaction(connection=connection):
                ended = JobRepository(
                    connection=connection
                ).interrupt_unfinished(held_by=JOB_HOLDER_LOCAL)

            if ended:
                them = 'it' if ended == 1 else 'them'
                message = (
                    'Marked '
                    f"{counted(count=ended, noun='interrupted job')}. You "
                    f'may resume {them} with "jobs resume".'
                )
                logger.warning(message)

            yield connection

    def _collect(
            self,
            body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """ Create a run, and collect its events.

            Collects the events before it returns, and returns the
            finished job.

            Records the same run, job, and events as the API service.

            Args:
                body (Dict[str, Any]):
                    The calendar and the date range.

            Raises:
                ApiProblem:
                    If the calendar or the date range is invalid.

                StarPassError:
                    If the collection fails.

            Returns:
                answer (Dict[str, Any]):
                    The finished job.
        """

        asked = CollectRequest.model_validate(body)
        self._checked(asked=asked)

        with self._writing() as connection:
            with transaction(connection=connection):
                run = RunRepository(connection=connection).create(
                    calendar=asked.calendar,
                    window_start=asked.window.start,
                    window_end=asked.window.end
                )
                jobs = JobRepository(connection=connection)
                job = jobs.create(
                    run_id=run.id,
                    kind=JOB_KIND_COLLECT,
                    principal_id=LOCAL_PRINCIPAL_ID,
                    held_by=JOB_HOLDER_LOCAL
                )

            JobRunner(
                connect=self._connect_to,
                workers=1
            ).submit(
                job_id=job.id,
                work=lambda reporter: self._collected(
                    run_id=run.id,
                    reporter=reporter
                )
            ).result()

            return to_job_view(
                job=jobs.get(job_id=job.id)
            ).model_dump(by_alias=True, mode='json')

    def _collected(
            self,
            run_id: str,
            reporter: Reporter
    ) -> None:
        """ Collect a run with its own database connection.

            Args:
                run_id (str):
                    The ID of the run to collect events into.

                reporter (Reporter):
                    Records the job's progress.

            Raises:
                StarPassError:
                    If the collection fails.

            Returns:
                None.
        """

        with self._opened() as connection:
            collect(
                connection=connection,
                run_id=run_id,
                reporter=reporter,
                principal_id=LOCAL_PRINCIPAL_ID
            )

        return None

    def _checked(
            self,
            asked: CollectRequest
    ) -> None:
        """ Raise an error for a collection request that the API would
            refuse.

            Uses the same error messages as the API.

            Args:
                asked (CollectRequest):
                    The ID in the request.

            Raises:
                ApiProblem:
                    If the calendar or the date range is invalid.

            Returns:
                None.
        """

        if asked.calendar not in GCAL_CALENDARS:
            raise self._refused(
                detail=(
                    f'"{asked.calendar}" is not a configured calendar. Use '
                    f"one of: {', '.join(sorted(GCAL_CALENDARS))}."
                )
            )

        try:
            resolve_window(
                start=asked.window.start,
                end=asked.window.end,
                start_name='The first day',
                end_name='the last day'
            )

        except ValueError as error:
            raise self._refused(detail=str(error)) from error

        return None

    def _delete(
            self,
            run_id: str
    ) -> None:
        """ Delete a run.

            Refuses the same runs as the API.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                ApiProblem:
                    If there is no such run, or it cannot be deleted.

            Returns:
                None:
                    Nothing, to match a 204 response.
        """

        with self._writing() as connection:
            runs = RunRepository(connection=connection)
            run = runs.get(run_id=run_id)

            if run is None:
                raise self._missing(detail=no_such_run(run_id=run_id))

            refusal = why_not_delete(run=run)

            if refusal is not None:
                raise self._conflicted(detail=refusal)

            runs.delete(run_id=run_id)

        return None

    def _recollect(
            self,
            run_id: str,
            body: Dict[str, Any]
    ) -> Dict[str, Any]:
        """ Collect a run's date range again.

            Refuses the same runs as the API.

            Args:
                run_id (str):
                    The run's ID.

                body (Dict[str, Any]):
                    The number of changes the caller confirmed.

            Raises:
                ApiProblem:
                    If there is no such run, or it cannot be collected
                    again.

                StarPassError:
                    If the collection fails.

            Returns:
                answer (Dict[str, Any]):
                    The finished job.
        """

        asked = RecollectRequest.model_validate(body)

        with self._writing() as connection:
            run, revisions = self._history(
                connection=connection,
                run_id=run_id
            )
            refusal = why_not_recollect(
                run=run,
                changed=changes_in_current(
                    run=run,
                    revisions=revisions
                ),
                expected=asked.expected_change_count
            )

            if refusal is not None:
                raise self._conflicted(detail=refusal)

            with transaction(connection=connection):
                RunRepository(connection=connection).set_status(
                    run_id=run_id,
                    status=RUN_STATUS_COLLECTING
                )
                jobs = JobRepository(connection=connection)
                job = jobs.create(
                    run_id=run_id,
                    kind=JOB_KIND_RECOLLECT,
                    principal_id=LOCAL_PRINCIPAL_ID,
                    held_by=JOB_HOLDER_LOCAL
                )

            JobRunner(
                connect=self._connect_to,
                workers=1
            ).submit(
                job_id=job.id,
                work=lambda reporter: self._collected(
                    run_id=run_id,
                    reporter=reporter
                )
            ).result()

            return to_job_view(
                job=jobs.get(job_id=job.id)
            ).model_dump(by_alias=True, mode='json')

    def _send(
            self,
            run_id: str,
            body: Dict[str, Any],
            headers: Dict[str, str]
    ) -> Dict[str, Any]:
        """ Send a run's missing shifts to Amplify.

            Makes the same checks as the API, and uses the idempotency
            key. Records the send with the 'local-cli' principal ID.

            Args:
                run_id (str):
                    The ID of the run to send.

                body (Dict[str, Any]):
                    The number of shifts the caller confirmed.

                headers (Dict[str, str]):
                    The headers, which include the idempotency key.

            Raises:
                ApiProblem:
                    If there is no such run, it cannot be sent, or the
                    key was used for a different request.

                StarPassError:
                    If the send fails.

            Returns:
                answer (Dict[str, Any]):
                    The finished job.
        """

        asked = SendRequest.model_validate(body)
        key = headers[IDEMPOTENCY_KEY_HEADER]

        with self._writing() as connection:
            self._refused_send(
                connection=connection,
                run_id=run_id,
                expected=asked.expected_shift_count
            )
            existing, job = claim(
                connection=connection,
                run_id=run_id,
                key=key,
                fingerprint=asked.fingerprint(),
                principal_id=LOCAL_PRINCIPAL_ID,
                held_by=JOB_HOLDER_LOCAL
            )

            if existing is not None:
                return replayed(
                    record=existing,
                    run_id=run_id,
                    fingerprint=asked.fingerprint(),
                    refuse=self._refused,
                    conflict=self._conflicted
                )

            JobRunner(
                connect=self._connect_to,
                workers=1
            ).submit(
                job_id=job.id,
                work=lambda reporter: self._sent(
                    run_id=run_id,
                    reporter=reporter,
                    key=key
                )
            ).result()

            answer = to_job_view(
                job=JobRepository(connection=connection).get(job_id=job.id)
            ).model_dump(by_alias=True, mode='json')

            IdempotencyRepository(connection=connection).complete(
                operation=JOB_KIND_SEND,
                key=key,
                status_code=ACCEPTED,
                response=answer
            )

            return answer

    def _refused_send(
            self,
            connection: sqlite3.Connection,
            run_id: str,
            expected: int
    ) -> None:
        """ Raise an error for a send that the API would refuse.

            Uses the same checks as the API.

            Args:
                connection (sqlite3.Connection):
                    The database connection to read from.

                run_id (str):
                    The ID of the run to send.

                expected (int):
                    The number of shifts in the caller's preview.

            Raises:
                ApiProblem:
                    If there is no such run, or it cannot be sent.

            Returns:
                None.
        """

        found = sendable(
            connection=connection,
            run_id=run_id,
            expected=expected
        )

        if found is None:
            raise self._missing(detail=no_such_run(run_id=run_id))

        _run, refusal = found

        if refusal is not None:
            raise self._conflicted(detail=refusal)

        return None

    def _sent(
            self,
            run_id: str,
            reporter: Reporter,
            key: str
    ) -> None:
        """ Send a run with its own database connection.

            Args:
                run_id (str):
                    The ID of the run to send.

                reporter (Reporter):
                    Records the job's progress.

                key (str):
                    The send's idempotency key.

            Raises:
                StarPassError:
                    If the send fails.

            Returns:
                None.
        """

        with self._opened() as connection:
            send(
                connection=connection,
                run_id=run_id,
                reporter=reporter,
                principal_id=LOCAL_PRINCIPAL_ID,
                idempotency_key=key
            )

        return None

    def _resume(
            self,
            job_id: str
    ) -> Dict[str, Any]:
        """ Resume an interrupted job.

            Makes the same checks as the API. The command line becomes
            the job's holder, so the API service does not end the job.

            Args:
                job_id (str):
                    The job's ID.

            Raises:
                ApiProblem:
                    If there is no such job, or it cannot be resumed.

                StarPassError:
                    If the job fails.

            Returns:
                answer (Dict[str, Any]):
                    The finished job.
        """

        with self._writing() as connection:
            found = resumable(connection=connection, job_id=job_id)

            if found is None:
                raise self._missing(detail=no_such_job(job_id=job_id))

            job, refusal = found

            if refusal is not None:
                raise self._conflicted(detail=refusal)

            jobs = JobRepository(connection=connection)
            jobs.requeue(job_id=job.id, held_by=JOB_HOLDER_LOCAL)

            work = work_for(job=job, principal_id=LOCAL_PRINCIPAL_ID)

            JobRunner(
                connect=self._connect_to,
                workers=1
            ).submit(
                job_id=job.id,
                work=lambda reporter: self._resumed(
                    work=work,
                    reporter=reporter
                )
            ).result()

            return to_job_view(
                job=jobs.get(job_id=job.id)
            ).model_dump(by_alias=True, mode='json')

    def _resumed(
            self,
            work: Callable[..., None],
            reporter: Reporter
    ) -> None:
        """ Resume a job with its own database connection.

            Args:
                work (Callable[..., None]):
                    The function that runs the resumed job.

                reporter (Reporter):
                    Records the job's progress.

            Raises:
                StarPassError:
                    If the job fails.

            Returns:
                None.
        """

        with self._opened() as connection:
            work(connection, reporter)

        return None
