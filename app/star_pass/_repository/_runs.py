#!/usr/bin/env python3
""" Runs, and the opportunities each one resolved. """

# Imports - Python Standard Library
import sqlite3
from typing import Any, Iterable, List, Optional, Tuple
from uuid import uuid4

# Imports - Local
from .._database import execute, execute_many, query, query_one, transaction
from .._logging import get_logger
from .._records import (
    JOB_STATUS_INTERRUPTED,
    JOB_STATUSES_UNFINISHED,
    Opportunity,
    Run,
    RUN_STATUS_COLLECTING,
    RUN_STATUSES,
    RUN_STATUSES_SENT
)
from ._common import (
    insert_statement,
    LAST_TOUCHED,
    Repository,
    require_one_of,
    require_row,
    utc_now
)

# Constants
# SQLite needs a placeholder for each value in an 'IN' list.  Add only
# placeholders to the SQL.
UNFINISHED_PLACEHOLDERS = ', '.join('?' * len(JOB_STATUSES_UNFINISHED))

# Selects runs with their counts, jobs, and latest activity.
#
# Joins each run to its current revision.  A run with no revisions has
# revision number 0 and counts of 0.  The uncollected count is for the
# run, and not for a revision.
RUN_SELECT = f"""
    SELECT
        runs.id            AS id,
        runs.calendar      AS calendar,
        runs.window_start  AS window_start,
        runs.window_end    AS window_end,
        runs.status        AS status,
        runs.collected_at  AS collected_at,
        runs.sent_at       AS sent_at,
        COALESCE(current.number, 0) AS current_revision,
        {LAST_TOUCHED} AS revised_at,
        (
            SELECT COUNT(*)
            FROM events
            WHERE events.run_id = runs.id
              AND events.revision = current.number
        ) AS event_count,
        (
            SELECT COUNT(*)
            FROM event_roles
            WHERE event_roles.run_id = runs.id
              AND event_roles.revision = current.number
        ) AS shift_count,
        (
            SELECT COUNT(*)
            FROM events
            WHERE events.run_id = runs.id
              AND events.revision = current.number
              AND NOT EXISTS (
                  SELECT 1
                  FROM event_roles
                  WHERE event_roles.run_id = events.run_id
                    AND event_roles.revision = events.revision
                    AND event_roles.event_id = events.id
              )
        ) AS unmatched_count,
        (
            SELECT COUNT(*)
            FROM uncollected_events
            WHERE uncollected_events.run_id = runs.id
        ) AS uncollected_count,
        -- The newest unfinished job, by rowid: 'created_at' is written
        -- to the second, and a job identifier is a random value, so two
        -- jobs asked for in the same second would tie.
        (
            SELECT jobs.id
            FROM jobs
            WHERE jobs.run_id = runs.id
              AND jobs.status IN ({UNFINISHED_PLACEHOLDERS})
            ORDER BY jobs.rowid DESC
            LIMIT 1
        ) AS active_job_id,
        -- Whether the last thing that happened to this run was
        -- interrupted.  The newest job is read whatever state it is in
        -- and named only when that state is 'interrupted'.
        (
            SELECT CASE WHEN jobs.status = ? THEN jobs.id END
            FROM jobs
            WHERE jobs.run_id = runs.id
            ORDER BY jobs.rowid DESC
            LIMIT 1
        ) AS interrupted_job_id
    FROM runs
    LEFT JOIN (
        SELECT
            revisions.run_id      AS run_id,
            MAX(revisions.number) AS number
        FROM revisions
        GROUP BY revisions.run_id
    ) AS current ON current.run_id = runs.id
"""  # nosec B608

# Module logger
logger = get_logger(__name__)


def _to_run(
        row: sqlite3.Row
) -> Run:
    """ Build a run record from a row.

        Args:
            row (sqlite3.Row):
                A row from 'RUN_SELECT'.

        Returns:
            run (Run):
                The run the row describes.
    """

    return Run(
        id=row['id'],
        calendar=row['calendar'],
        window_start=row['window_start'],
        window_end=row['window_end'],
        status=row['status'],
        collected_at=row['collected_at'],
        sent_at=row['sent_at'],
        current_revision=row['current_revision'],
        revised_at=row['revised_at'],
        event_count=row['event_count'],
        shift_count=row['shift_count'],
        unmatched_count=row['unmatched_count'],
        uncollected_count=row['uncollected_count'],
        active_job_id=row['active_job_id'],
        interrupted_job_id=row['interrupted_job_id']
    )


def _run_parameters(
        *rest: Any
) -> Tuple:
    """ Return what 'RUN_SELECT' binds, followed by a caller's own.

        Adds the values for 'RUN_SELECT' before any other values.  They
        must be in the same order as their placeholders.

        Args:
            *rest (Any):
                Values the caller's own clauses bind, in their order.

        Returns:
            parameters (Tuple):
                Every value the statement binds, in order.
    """

    return (*JOB_STATUSES_UNFINISHED, JOB_STATUS_INTERRUPTED, *rest)


def _to_opportunity(
        row: sqlite3.Row
) -> Opportunity:
    """ Build an opportunity record from a row.

        Args:
            row (sqlite3.Row):
                A row from the opportunities table.

        Returns:
            opportunity (Opportunity):
                The opportunity the row describes.
    """

    return Opportunity(
        need_id=row['need_id'],
        title=row['title'],
        url=row['url']
    )


class RunRepository(Repository):
    """ Runs, and the opportunities each one resolved.

        Includes each run's opportunities, which are always replaced as
        a complete set.
    """

    def create(
            self,
            *,
            calendar: str,
            window_start: str,
            window_end: str
    ) -> Run:
        """ Create a run and mint its identifier.

            Creates the run's ID.

            Args:
                calendar (str):
                    Which configured calendar is being collected.

                window_start (str):
                    First day the run covers, as an ISO date.

                window_end (str):
                    Day after the last day it covers, as an ISO date.

            Raises:
                UpstreamError:
                    If the run cannot be written.

            Returns:
                run (Run):
                    The run as stored, with no revision yet.
        """

        run_id = uuid4().hex
        collected_at = utc_now()

        execute(
            connection=self._connection,
            statement=insert_statement(
                table='runs',
                columns=(
                    'id',
                    'calendar',
                    'window_start',
                    'window_end',
                    'status',
                    'collected_at'
                )
            ),
            parameters=(
                run_id,
                calendar,
                window_start,
                window_end,
                RUN_STATUS_COLLECTING,
                collected_at
            )
        )

        message = f'Created run {run_id} for calendar "{calendar}"'
        logger.debug(message)

        # A new run has no revisions, counts, or jobs.
        return Run(
            id=run_id,
            calendar=calendar,
            window_start=window_start,
            window_end=window_end,
            status=RUN_STATUS_COLLECTING,
            collected_at=collected_at,
            sent_at=None,
            current_revision=0,
            revised_at=collected_at,
            event_count=0,
            shift_count=0,
            unmatched_count=0,
            uncollected_count=0,
            active_job_id=None,
            interrupted_job_id=None
        )

    def get(
            self,
            run_id: str
    ) -> Optional[Run]:
        """ Return one run.

            Args:
                run_id (str):
                    Identifier of the run to read.

            Raises:
                UpstreamError:
                    If the run cannot be read.

            Returns:
                run (Run | None):
                    The run, or None when there is no such run.
        """

        row = query_one(
            connection=self._connection,
            statement=f'{RUN_SELECT} WHERE runs.id = ?',
            parameters=_run_parameters(run_id)
        )

        return _to_run(row=row) if row is not None else None

    def list_all(self) -> List[Run]:
        """ Return every run, most recently collected first.

            Args:
                None.

            Raises:
                UpstreamError:
                    If the runs cannot be read.

            Returns:
                runs (List[Run]):
                    Every run, newest first.
        """

        rows = query(
            connection=self._connection,
            statement=(
                f'{RUN_SELECT} '
                'ORDER BY runs.collected_at DESC, runs.id'
            ),
            parameters=_run_parameters()
        )

        return [_to_run(row=row) for row in rows]

    def set_status(
            self,
            run_id: str,
            status: str,
            sent_at: Optional[str] = None
    ) -> None:
        """ Record what has become of a run.

            Updates the status and the send time together.  If 'sent_at'
            is None, keeps the existing send time.

            Args:
                run_id (str):
                    Identifier of the run to update.

                status (str):
                    One of 'RUN_STATUSES'.

                sent_at (str, optional):
                    The send time, as an ISO-8601 UTC timestamp.
                    Defaults to None, which keeps the existing send
                    time.

            Raises:
                ValidationError:
                    If the status is invalid, or there is no such run.

                UpstreamError:
                    If the run cannot be updated.

            Returns:
                None.
        """

        require_one_of(
            value=status,
            allowed=RUN_STATUSES,
            description='a run status'
        )

        cursor = execute(
            connection=self._connection,
            statement=(
                'UPDATE runs '
                'SET status = ?, sent_at = COALESCE(?, sent_at) '
                'WHERE id = ?'
            ),
            parameters=(status, sent_at, run_id)
        )

        require_row(
            cursor=cursor,
            message=f'There is no run with the ID "{run_id}".'
        )

        return None

    def mark_sent(
            self,
            run_id: str,
            status: str
    ) -> None:
        """ Set a run's status and send time after shifts reach Amplify.

            Sets 'sent_at' to the current time.

            Args:
                run_id (str):
                    Identifier of the run to update.

                status (str):
                    One of 'RUN_STATUSES_SENT'.  Use 'partly_sent' until
                    all of the shifts are in Amplify, and then 'sent'.

            Raises:
                ValidationError:
                    If the status is not in 'RUN_STATUSES_SENT', or
                    there is no such run.

                UpstreamError:
                    If the run cannot be updated.

            Returns:
                None.
        """

        require_one_of(
            value=status,
            allowed=RUN_STATUSES_SENT,
            description='a status meaning shifts reached Amplify'
        )

        return self.set_status(
            run_id=run_id,
            status=status,
            sent_at=utc_now()
        )

    def set_opportunities(
            self,
            run_id: str,
            opportunities: Iterable[Opportunity]
    ) -> None:
        """ Replace the opportunities a run resolved.

            Replaces all of the run's opportunities, and does not merge
            them.

            Args:
                run_id (str):
                    Identifier of the run.

                opportunities (Iterable[Opportunity]):
                    Every opportunity the run touches.

            Raises:
                ValidationError:
                    If there is no such run.

                UpstreamError:
                    If they cannot be written.

            Returns:
                None.
        """

        columns = (
            'run_id',
            'need_id',
            'title',
            'url'
        )

        with transaction(connection=self._connection):
            execute(
                connection=self._connection,
                statement='DELETE FROM opportunities WHERE run_id = ?',
                parameters=(run_id,)
            )
            execute_many(
                connection=self._connection,
                statement=insert_statement(
                    table='opportunities',
                    columns=columns
                ),
                parameters=[
                    (
                        run_id,
                        opportunity.need_id,
                        opportunity.title,
                        opportunity.url
                    )
                    for opportunity in opportunities
                ]
            )

        return None

    def get_opportunities(
            self,
            run_id: str
    ) -> List[Opportunity]:
        """ Return the opportunities a run resolved.

            Args:
                run_id (str):
                    Identifier of the run.

            Raises:
                UpstreamError:
                    If they cannot be read.

            Returns:
                opportunities (List[Opportunity]):
                    Every opportunity stored for the run, by need ID.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM opportunities '
                'WHERE run_id = ? ORDER BY need_id'
            ),
            parameters=(run_id,)
        )

        return [_to_opportunity(row=row) for row in rows]

    def delete(
            self,
            run_id: str
    ) -> None:
        """ Delete a run and its records.

            A run with sent shifts cannot be deleted.  Its foreign key
            does not cascade, so the database refuses the deletion.
            'why_not_delete' also checks for this.

            Does not delete unmatched titles from the run.

            Args:
                run_id (str):
                    Identifier of the run to delete.

            Raises:
                ValidationError:
                    If the run sent shifts, whose record outlives it.

                UpstreamError:
                    If the run cannot be deleted.

            Returns:
                None.
        """

        execute(
            connection=self._connection,
            statement='DELETE FROM runs WHERE id = ?',
            parameters=(run_id,)
        )

        return None
