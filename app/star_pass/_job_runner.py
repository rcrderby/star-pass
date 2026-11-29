#!/usr/bin/env python3
""" Run jobs in the background and record their events.

    'JobReporter' saves progress to a job's event log.

    'JobRunner' starts a job, runs it, and records its result.

    The API service and the command line both run jobs.

    Do not share a SQLite connection between threads. Each job opens
    and closes its own connection. With write-ahead logging, requests
    can read while a job writes.
"""

# Imports - Python Standard Library
import sqlite3
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Dict, List

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError, StarPassError
from ._logging import get_logger
from ._records import (
    JOB_STATUS_FAILED,
    JOB_STATUS_SUCCEEDED
)
from ._reporting import Reporter, ShiftBatch
from ._repository import JobRepository

# Constants
JOB_WORKERS = _defaults.JOB_WORKERS

# The name of job threads, for use in stack traces.
THREAD_NAME_PREFIX = 'star-pass-job'

# The message for an unexpected error. Store the messages only of
# 'ValidationError' and 'UpstreamError'. Other messages can include
# credentials or volunteers' data, so write them only to the log.
UNEXPECTED_DETAIL = (
    'The job failed unexpectedly. The reason is in the service log.'
)

# The message for a configuration error. Do not store the error's
# message, because the API returns it. Write it only to the log.
CONFIGURATION_DETAIL = (
    'The service is not configured correctly. The reason is in the '
    'service log.'
)

# Module logger
logger = get_logger(__name__)


class JobReporter(Reporter):
    """ Saves progress as job events.

        The kind of each event is the name of its 'Reporter' method.
    """

    def __init__(
            self,
            jobs: JobRepository,
            job_id: str
    ) -> None:
        """ Record a job's events.

            Args:
                jobs (JobRepository):
                    The database connection to write to.

                job_id (str):
                    The job's ID.

            Returns:
                None.
        """

        self._jobs = jobs
        self._job_id = job_id

    def _record(
            self,
            kind: str,
            **payload: Any
    ) -> None:
        """ Record an event.

            Args:
                kind (str):
                    What happened.

                **payload (Any):
                    The event's data.

            Returns:
                None.
        """

        self._jobs.add_event(
            job_id=self._job_id,
            kind=kind,
            payload=payload
        )

        return None

    def step_started(
            self,
            step: str,
            subject: str = ''
    ) -> None:
        """ A step started.

            Stores the step's ID and its subject. Clients create the
            text.

            Args:
                step (str):
                    The step's name, from 'STEPS'.

                subject (str, optional):
                    The step's subject, or an empty string.

            Returns:
                None.
        """

        return self._record(
            kind='step_started',
            step=step,
            subject=subject
        )

    def step_finished(self) -> None:
        """ The current step finished.

            Args:
                None.

            Returns:
                None.
        """

        return self._record(kind='step_finished')

    def step_failed(self) -> None:
        """ The current step failed.

            Records the failed step. The exception ends the job.

            Args:
                None.

            Returns:
                None.
        """

        return self._record(kind='step_failed')

    def sending_started(
            self,
            opportunities: int
    ) -> None:
        """ The send started.

            Args:
                opportunities (int):
                    The number of opportunities in the send.

            Returns:
                None.
        """

        return self._record(
            kind='sending_started',
            opportunities=opportunities
        )

    def slack_dry_run(
            self,
            payload: List[Dict[str, Any]]
    ) -> None:
        """ Check mode created a Slack message, but did not post it.

            Stores the number of blocks, and not the blocks.

            Args:
                payload (List[Dict[str, Any]]):
                    The Block Kit blocks for the message.

            Returns:
                None.
        """

        return self._record(
            kind='slack_dry_run',
            blocks=len(payload or ())
        )

    def summary_skipped(self) -> None:
        """ There were no shifts in the summary's dates, so there was no
            message.

            Args:
                None.

            Returns:
                None.
        """

        return self._record(kind='summary_skipped')

    def opportunity_sent(
            self,
            batch: ShiftBatch
    ) -> None:
        """ The send finished with an opportunity.

            Stores the shifts, and not the request body. Stores the
            need ID as text in 'needId', the field name that the API
            uses.

            Args:
                batch (ShiftBatch):
                    The opportunity, its created shifts, and the shifts
                    it already had.

            Returns:
                None.
        """

        return self._record(
            kind='opportunity_sent',
            index=batch.index,
            needId=str(batch.need_id),
            title=batch.title,
            url=batch.url,
            shifts=batch.shifts,
            skipped=batch.skipped
        )


class JobRunner:
    """ Runs each job on a thread, and records its result.

        Queues each job and returns before it finishes. Runs one job at
        a time by default.
    """

    def __init__(
            self,
            connect: Callable[[], sqlite3.Connection],
            workers: int = JOB_WORKERS
    ) -> None:
        """ Create a thread pool for jobs.

            Args:
                connect (Callable[[], sqlite3.Connection]):
                    A function that opens a connection. Each job calls
                    it on its own thread.

                workers (int, optional):
                    The number of jobs that can run at the same time.
                    Defaults to the configured value.

            Returns:
                None.
        """

        self._connect = connect
        self._pool = ThreadPoolExecutor(
            max_workers=workers,
            thread_name_prefix=THREAD_NAME_PREFIX
        )

    def submit(
            self,
            job_id: str,
            work: Callable[[Reporter], None]
    ) -> 'Future[None]':
        """ Start a queued job, and return before it finishes.

            Args:
                job_id (str):
                    The ID of a queued job.

                work (Callable[[Reporter], None]):
                    The function to run on a worker thread. It uses a
                    reporter to record its progress.

            Returns:
                future (Future[None]):
                    A future that completes when the job ends. API
                    clients use the job's status and events instead.
        """

        return self._pool.submit(
            self._run,
            job_id,
            work
        )

    def shutdown(
            self,
            wait: bool = True
    ) -> None:
        """ Stop accepting jobs, and optionally wait for the active
            ones.

            Args:
                wait (bool, optional):
                    Whether to wait for running jobs to finish and
                    record their results. Defaults to True.

            Returns:
                None.
        """

        self._pool.shutdown(wait=wait)

        return None

    def _run(
            self,
            job_id: str,
            work: Callable[[Reporter], None]
    ) -> None:
        """ Start a job, run it, and record its result.

            Args:
                job_id (str):
                    The job's ID.

                work (Callable[[Reporter], None]):
                    The function to run.

            Returns:
                None.
        """

        connection = self._connect()

        try:
            jobs = JobRepository(connection=connection)
            jobs.start(job_id=job_id)

            self._work(
                jobs=jobs,
                job_id=job_id,
                work=work
            )

        finally:
            connection.close()

        return None

    def _work(
            self,
            jobs: JobRepository,
            job_id: str,
            work: Callable[[Reporter], None]
    ) -> None:
        """ Run a job's function, and record whether it succeeded.

            Args:
                jobs (JobRepository):
                    The repository that records the result.

                job_id (str):
                    The job's ID.

                work (Callable[[Reporter], None]):
                    The function to run.

            Returns:
                None.
        """

        try:
            work(
                JobReporter(
                    jobs=jobs,
                    job_id=job_id
                )
            )

        except ConfigurationError as error:
            # Write the reason only to the log, and not to the job.
            message = (
                f'Job ID {job_id} failed because of a configuration error: '
                f'{error}'
            )
            logger.error(message)
            jobs.finish(
                job_id=job_id,
                status=JOB_STATUS_FAILED,
                detail=CONFIGURATION_DETAIL
            )

        except StarPassError as error:
            # This message is safe to store. It is already redacted.
            message = f'Job ID {job_id} failed: {error}'
            logger.error(message)
            jobs.finish(
                job_id=job_id,
                status=JOB_STATUS_FAILED,
                detail=str(error)
            )

        # Catch unexpected errors, so that the job does not stay
        # 'running'. Do not store the error's message.
        except Exception as error:  # pylint: disable=broad-except
            message = f'Job ID {job_id} failed unexpectedly: {error!r}'
            logger.exception(message)
            jobs.finish(
                job_id=job_id,
                status=JOB_STATUS_FAILED,
                detail=UNEXPECTED_DETAIL
            )

        else:
            jobs.finish(
                job_id=job_id,
                status=JOB_STATUS_SUCCEEDED
            )

        return None
