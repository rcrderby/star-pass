#!/usr/bin/env python3
""" The repository for change logs. """

# Imports - Python Standard Library
import sqlite3
from dataclasses import replace
from typing import List

# Imports - Local
from .._database import execute, query
from .._logging import get_logger
from .._records import LogEntry
from ._common import insert_statement, Repository, utc_now

# The columns to write, in the order of their values.
LOG_COLUMNS = (
    'run_id',
    'revision',
    'logged_at',
    'principal_id',
    'action',
    'subject',
    'subject_count',
    'category',
    'shift_time',
    'minutes',
    'slots',
    'need_id'
)

# Module logger
logger = get_logger(__name__)


def _to_log_entry(
        row: sqlite3.Row
) -> LogEntry:
    """ Build a change log record from a row.

        Args:
            row (sqlite3.Row):
                A row from the change log table.

        Returns:
            entry (LogEntry):
                The entry the row describes.
    """

    return LogEntry(
        id=row['id'],
        run_id=row['run_id'],
        revision=row['revision'],
        logged_at=row['logged_at'],
        principal_id=row['principal_id'],
        action=row['action'],
        subject=row['subject'],
        subject_count=row['subject_count'],
        category=row['category'],
        shift_time=row['shift_time'],
        minutes=row['minutes'],
        slots=row['slots'],
        need_id=row['need_id']
    )


class ChangeLogRepository(Repository):
    """ Adds and lists a run's change log entries.

        Do not change existing entries.
    """

    def add(
            self,
            run_id: str,
            revision: int,
            principal_id: str,
            recorded: LogEntry
    ) -> LogEntry:
        """ Append one entry to a run's change log.

            Args:
                run_id (str):
                    Run the entry belongs to.

                revision (int):
                    Revision that was current when the change was made.

                principal_id (str):
                    Who made the change.

                recorded (LogEntry):
                    The action and its values.  This method sets the ID,
                    run, revision, time, and principal.

            Raises:
                ValidationError:
                    If there is no such run.

                UpstreamError:
                    If the entry cannot be written.

            Returns:
                entry (LogEntry):
                    The stored entry, with its ID.
        """

        stored = replace(
            recorded,
            id=0,
            run_id=run_id,
            revision=revision,
            logged_at=utc_now(),
            principal_id=principal_id
        )

        cursor = execute(
            connection=self._connection,
            statement=insert_statement(
                table='change_log',
                columns=LOG_COLUMNS
            ),
            parameters=(
                stored.run_id,
                stored.revision,
                stored.logged_at,
                stored.principal_id,
                stored.action,
                stored.subject,
                stored.subject_count,
                stored.category,
                stored.shift_time,
                stored.minutes,
                stored.slots,
                stored.need_id
            )
        )

        return replace(stored, id=cursor.lastrowid or 0)

    def list_all(
            self,
            run_id: str
    ) -> List[LogEntry]:
        """ Return a run's change log, oldest entry first.

            Ordered by ID, because entries can have the same time.

            Args:
                run_id (str):
                    Run to read the log of.

            Raises:
                UpstreamError:
                    If the log cannot be read.

            Returns:
                entries (List[LogEntry]):
                    Every entry for the run, in order.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM change_log WHERE run_id = ? ORDER BY id'
            ),
            parameters=(run_id,)
        )

        return [_to_log_entry(row=row) for row in rows]
