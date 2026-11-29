#!/usr/bin/env python3
""" Running work in the background, and recording what it reported.

    'JobReporter' saves progress to a job's event log.

    'JobRunner' starts a job, runs it, and records its result.

    The API service and the command line both run jobs.

    Do not share a SQLite connection between threads.  Each job opens
    and closes its own connection.  With write-ahead logging, requests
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

# The message for an unexpected error.  Store the messages only of
# 'ValidationError' and 'UpstreamError'.  Other messages can include
# credentials or volunteers' data, so write them only to the log.
UNEXPECTED_DETAIL = (
    'The job failed unexpectedly. The reason is in the service log.'
)

# The message for a configuration error.  Do not store the error's
# message, because the API returns it.  Write it only to the log.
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
        """ Record against one job.

            Args:
                jobs (JobRepository):
                    Where the events are written.

                job_id (str):
                    Job the events belong to.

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
        """ Write one event.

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
        """ A named unit of work began.

            Stores the step's ID and its subject.  Clients create the
            text.

            Args:
                step (str):
                    Which one, from 'STEPS'.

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
        """ The step most recently started completed.

            Args:
                None.

            Returns:
                None.
        """

        return self._record(kind='step_finished')

    def step_failed(self) -> None:
        """ The step most recently started did not complete.

            Records the failed step.  The exception ends the job.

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
        """ The run began sending shift data to Amplify.

            Args:
                opportunities (int):
                    How many opportunities the send will work through.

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
        """ A Slack post was prepared but not sent.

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
        """ There were no shifts in the window, so there was no message.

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
        """ One opportunity's turn in the send is over.

            Stores the shifts, and not the request body.  Stores the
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
    """ Runs a job's work on a thread and records how it ended.

        Queues each job and returns before it finishes.  Runs one job at
        a time by default.
    """

    def __init__(
            self,
            connect: Callable[[], sqlite3.Connection],
            workers: int = JOB_WORKERS
    ) -> None:
        """ Prepare to run jobs.

            Args:
                connect (Callable[[], sqlite3.Connection]):
                    A function that opens a connection.  Each job calls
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
        """ Run a queued job's work, and return without waiting for it.

            Args:
                job_id (str):
                    Job to run, which must be queued.

                work (Callable[[Reporter], None]):
                    The function to run on a worker thread.  It uses a
                    reporter to record its progress.

            Returns:
                future (Future[None]):
                    A future that completes when the job ends.  API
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
        """ Stop accepting jobs, and optionally wait for the current one.

            Args:
                wait (bool, optional):
                    Whether to wait for running jobs to finish and
                    record their results.  Defaults to True.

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
        """ Start the job, do the work, and record the outcome.

            Args:
                job_id (str):
                    Job being run.

                work (Callable[[Reporter], None]):
                    What to do.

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
        """ Do the work and record whether it succeeded.

            Args:
                jobs (JobRepository):
                    Where the outcome is recorded.

                job_id (str):
                    Job being run.

                work (Callable[[Reporter], None]):
                    What to do.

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
            # This message is safe to store.  It is already redacted.
            message = f'Job ID {job_id} failed: {error}'
            logger.error(message)
            jobs.finish(
                job_id=job_id,
                status=JOB_STATUS_FAILED,
                detail=str(error)
            )

        # Catch unexpected errors, so that the job does not stay
        # 'running'.  Do not store the error's message.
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
