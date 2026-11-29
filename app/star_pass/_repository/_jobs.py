#!/usr/bin/env python3
""" Long operations, and what they reported while they ran. """

# Imports - Python Standard Library
import json
import sqlite3
from typing import Any, Dict, List, Optional
from uuid import uuid4

# Imports - Local
from .._database import execute, query, query_one
from .._logging import get_logger
from .._wording import counted
from .._records import (
    Job,
    JobEvent,
    JOB_HOLDER_SERVICE,
    JOB_HOLDERS,
    JOB_KINDS,
    JOB_STATUS_INTERRUPTED,
    JOB_STATUS_QUEUED,
    JOB_STATUS_RUNNING,
    JOB_STATUSES_FINISHED,
    JOB_STATUSES_UNFINISHED
)
from ._common import (
    insert_statement,
    Repository,
    require_one_of,
    require_row,
    utc_now
)

# Constants
JOB_COLUMNS = (
    'id',
    'run_id',
    'kind',
    'status',
    'principal_id',
    'held_by',
    'created_at'
)

# Module logger
logger = get_logger(__name__)


def _to_job(
        row: sqlite3.Row
) -> Job:
    """ Build a job record from a row.

        Args:
            row (sqlite3.Row):
                A row from the jobs table.

        Returns:
            job (Job):
                The job the row describes.
    """

    return Job(
        id=row['id'],
        run_id=row['run_id'],
        kind=row['kind'],
        status=row['status'],
        principal_id=row['principal_id'],
        held_by=row['held_by'],
        created_at=row['created_at'],
        started_at=row['started_at'],
        finished_at=row['finished_at'],
        detail=row['detail']
    )


def _to_job_event(
        row: sqlite3.Row
) -> JobEvent:
    """ Build a job event record from a row.

        Args:
            row (sqlite3.Row):
                A row from the job events table.

        Returns:
            event (JobEvent):
                The row's event.
    """

    return JobEvent(
        id=row['id'],
        job_id=row['job_id'],
        recorded_at=row['recorded_at'],
        kind=row['kind'],
        payload=json.loads(row['payload'])
    )


class JobRepository(Repository):
    """ Jobs, and the events each one recorded.

        Each status change checks the current status in the same
        statement, so that two processes cannot start the same job.
    """

    def create(
            self,
            run_id: str,
            kind: str,
            principal_id: str,
            held_by: str = JOB_HOLDER_SERVICE
    ) -> Job:
        """ Create a queued job.

            Args:
                run_id (str):
                    Run the job works on.

                kind (str):
                    One of 'JOB_KINDS'.

                principal_id (str):
                    Who made the request.

                held_by (str, optional):
                    Which of 'JOB_HOLDERS' runs the job.  Defaults to
                    the service.

            Raises:
                ValidationError:
                    If the kind or the holder is invalid, or there is no
                    such run.

                UpstreamError:
                    If the job cannot be written.

            Returns:
                job (Job):
                    The job as stored, queued and not yet started.
        """

        require_one_of(
            value=kind,
            allowed=JOB_KINDS,
            description='a job kind'
        )
        require_one_of(
            value=held_by,
            allowed=JOB_HOLDERS,
            description='something that can hold a job'
        )

        job_id = uuid4().hex
        created_at = utc_now()

        execute(
            connection=self._connection,
            statement=insert_statement(
                table='jobs',
                columns=JOB_COLUMNS
            ),
            parameters=(
                job_id,
                run_id,
                kind,
                JOB_STATUS_QUEUED,
                principal_id,
                held_by,
                created_at
            )
        )

        message = f'Queued {kind} job {job_id} for run {run_id}'
        logger.debug(message)

        return Job(
            id=job_id,
            run_id=run_id,
            kind=kind,
            status=JOB_STATUS_QUEUED,
            principal_id=principal_id,
            held_by=held_by,
            created_at=created_at
        )

    def get(
            self,
            job_id: str
    ) -> Optional[Job]:
        """ Return one job.

            Args:
                job_id (str):
                    Identifier of the job to read.

            Raises:
                UpstreamError:
                    If the job cannot be read.

            Returns:
                job (Job | None):
                    The job, or None when there is no such job.
        """

        row = query_one(
            connection=self._connection,
            statement='SELECT * FROM jobs WHERE id = ?',
            parameters=(job_id,)
        )

        return _to_job(row=row) if row is not None else None

    def list_for_run(
            self,
            run_id: str
    ) -> List[Job]:
        """ Return a run's jobs, newest first.

            Args:
                run_id (str):
                    Run to read the jobs of.

            Raises:
                UpstreamError:
                    If they cannot be read.

            Returns:
                jobs (List[Job]):
                    Every job for the run, newest first.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM jobs WHERE run_id = ? '
                'ORDER BY created_at DESC, id'
            ),
            parameters=(run_id,)
        )

        return [_to_job(row=row) for row in rows]

    def start(
            self,
            job_id: str
    ) -> None:
        """ Record that a queued job has begun.

            Starts only a queued job, so that a job cannot run twice at
            the same time.

            Args:
                job_id (str):
                    Identifier of the job to start.

            Raises:
                ValidationError:
                    If there is no such job, or it is not queued.

                UpstreamError:
                    If the job cannot be updated.

            Returns:
                None.
        """

        cursor = execute(
            connection=self._connection,
            statement=(
                'UPDATE jobs SET status = ?, started_at = ? '
                'WHERE id = ? AND status = ?'
            ),
            parameters=(
                JOB_STATUS_RUNNING,
                utc_now(),
                job_id,
                JOB_STATUS_QUEUED
            )
        )

        require_row(
            cursor=cursor,
            message=(
                f'Job "{job_id}" cannot be started: there is no such '
                'job, or it is not queued.'
            )
        )

        return None

    def finish(
            self,
            job_id: str,
            status: str,
            detail: Optional[str] = None
    ) -> None:
        """ Record that a running job is over.

            Args:
                job_id (str):
                    Identifier of the job that finished.

                status (str):
                    How it ended: one of 'JOB_STATUSES_FINISHED'.

                detail (str, optional):
                    The reason for a failure.  Defaults to None.  The
                    API returns this text, so do not include upstream
                    responses or tracebacks.

            Raises:
                ValidationError:
                    If the status is not a finished status, or the job
                    is not running.

                UpstreamError:
                    If the job cannot be updated.

            Returns:
                None.
        """

        require_one_of(
            value=status,
            allowed=JOB_STATUSES_FINISHED,
            description='a status a job finishes in'
        )

        cursor = execute(
            connection=self._connection,
            statement=(
                'UPDATE jobs SET status = ?, finished_at = ?, '
                'detail = ? WHERE id = ? AND status = ?'
            ),
            parameters=(
                status,
                utc_now(),
                detail,
                job_id,
                JOB_STATUS_RUNNING
            )
        )

        require_row(
            cursor=cursor,
            message=(
                f'Job "{job_id}" cannot be finished: there is no such '
                'job, or it is not running.'
            )
        )

        return None

    def interrupt_unfinished(
            self,
            held_by: str = JOB_HOLDER_SERVICE
    ) -> int:
        """ End every unfinished job one holder was left with.

            Call this when a process starts, to end jobs from an earlier
            process.

            Ends only one holder's jobs, because the other holder may
            have an active send.

            Marks the jobs as interrupted, and does not resume them.

            Args:
                held_by (str, optional):
                    Which of 'JOB_HOLDERS' to end jobs for.  Defaults to
                    the service.

            Raises:
                ValidationError:
                    If the holder is not one a job can have.

                UpstreamError:
                    If the jobs cannot be updated.

            Returns:
                count (int):
                    How many jobs were ended.
        """

        require_one_of(
            value=held_by,
            allowed=JOB_HOLDERS,
            description='something that can hold a job'
        )

        # SQLite needs a placeholder for each value in an 'IN' list.
        # Add only placeholders to the SQL.
        placeholders = ', '.join('?' * len(JOB_STATUSES_UNFINISHED))

        cursor = execute(
            connection=self._connection,
            statement=(
                # Adds only placeholders to the SQL.
                'UPDATE jobs SET status = ?, finished_at = ? '  # nosec B608
                f'WHERE held_by = ? AND status IN ({placeholders})'
            ),
            parameters=(
                JOB_STATUS_INTERRUPTED,
                utc_now(),
                held_by,
                *JOB_STATUSES_UNFINISHED
            )
        )
        count = cursor.rowcount

        if count:
            message = (
                f'Marked {counted(count=count, noun="job")} from '
                f'{held_by} as interrupted'
            )
            logger.warning(message)

        return count

    def requeue(
            self,
            job_id: str,
            held_by: str = JOB_HOLDER_SERVICE
    ) -> None:
        """ Put an interrupted job back in the queue.

            Requeues only an interrupted job.

            Updates the holder, which may be different from the previous
            one.

            Args:
                job_id (str):
                    Identifier of the job to queue again.

                held_by (str, optional):
                    Which of 'JOB_HOLDERS' resumes the job.  Defaults to
                    the service.

            Raises:
                ValidationError:
                    If the holder is invalid, there is no such job, or
                    the job is not interrupted.

                UpstreamError:
                    If the job cannot be updated.

            Returns:
                None.
        """

        require_one_of(
            value=held_by,
            allowed=JOB_HOLDERS,
            description='something that can hold a job'
        )

        cursor = execute(
            connection=self._connection,
            statement=(
                'UPDATE jobs SET status = ?, held_by = ?, '
                'started_at = NULL, finished_at = NULL, detail = NULL '
                'WHERE id = ? AND status = ?'
            ),
            parameters=(
                JOB_STATUS_QUEUED,
                held_by,
                job_id,
                JOB_STATUS_INTERRUPTED
            )
        )

        require_row(
            cursor=cursor,
            message=(
                f'Job "{job_id}" cannot be resumed: there is no such '
                'job, or it is not one that was interrupted.'
            )
        )

        return None

    def add_event(
            self,
            job_id: str,
            kind: str,
            payload: Optional[Dict[str, Any]] = None
    ) -> JobEvent:
        """ Add an event to a job's log.

            Args:
                job_id (str):
                    Job that reported it.

                kind (str):
                    What happened.

                payload (Dict[str, Any], optional):
                    The event's data.  Defaults to None, for an event
                    with no data.

            Raises:
                ValidationError:
                    If there is no such job.

                UpstreamError:
                    If the event cannot be written.

            Returns:
                event (JobEvent):
                    The stored event, with its ID.
        """

        recorded_at = utc_now()
        members = payload or {}

        cursor = execute(
            connection=self._connection,
            statement=insert_statement(
                table='job_events',
                columns=('job_id', 'recorded_at', 'kind', 'payload')
            ),
            parameters=(
                job_id,
                recorded_at,
                kind,
                json.dumps(members, sort_keys=True)
            )
        )

        return JobEvent(
            id=cursor.lastrowid or 0,
            job_id=job_id,
            recorded_at=recorded_at,
            kind=kind,
            payload=members
        )

    def forget_events_before(
            self,
            cutoff: str
    ) -> int:
        """ Delete the event logs of jobs that finished before a time.

            Deletes job logs, which can include volunteers' names, but
            keeps the jobs.

            Does not delete the log of an unfinished job.

            Args:
                cutoff (str):
                    An ISO-8601 UTC timestamp.  Deletes the logs of jobs
                    that finished before it.

            Raises:
                UpstreamError:
                    If the events cannot be removed.

            Returns:
                removed (int):
                    How many events were deleted.
        """

        cursor = execute(
            connection=self._connection,
            statement=(
                'DELETE FROM job_events WHERE job_id IN ('
                '    SELECT id FROM jobs '
                '    WHERE finished_at IS NOT NULL AND finished_at < ?'
                ')'
            ),
            parameters=(cutoff,)
        )

        return cursor.rowcount

    def events(
            self,
            job_id: str,
            after: int = 0
    ) -> List[JobEvent]:
        """ Return what a job reported, oldest first.

            Args:
                job_id (str):
                    Job to read the events of.

                after (int, optional):
                    Return only events after this ID.  Defaults to 0,
                    which returns every event.  To continue a stream,
                    use the last ID received.

            Raises:
                UpstreamError:
                    If the events cannot be read.

            Returns:
                events (List[JobEvent]):
                    The matching events, in the order they happened.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM job_events '
                'WHERE job_id = ? AND id > ? ORDER BY id'
            ),
            parameters=(job_id, after)
        )

        return [_to_job_event(row=row) for row in rows]
