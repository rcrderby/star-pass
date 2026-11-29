#!/usr/bin/env python3
""" SQL statements and values that the repositories share.

    Code shared by the repositories.

    Statements that insert or copy records must use the same column
    lists.
"""

# Imports - Python Standard Library
import re
import sqlite3
from datetime import datetime, timezone
from typing import Sequence

# Imports - Local
from .._exceptions import ValidationError
from .._logging import get_logger

# Constants
# An event's columns, for every insert, copy, and select statement.
EVENT_COLUMNS = (
    'run_id',
    'revision',
    'id',
    'title',
    'date',
    'calendar_start',
    'calendar_end',
    'shift_start',
    'shift_end',
    'category',
    'match_kind',
    'match_keyword',
    'match_score',
    'added_by_hand',
    'collected_category',
    'calendar_note'
)
EVENT_ROLE_COLUMNS = (
    'run_id',
    'revision',
    'event_id',
    'need_id',
    'slots',
    'edited',
    'offset_start',
    'offset_end',
    'max_length',
    'default_slots'
)

# The format of a table or column name. SQLite has no placeholders for
# names, so the statement builders add them to the SQL. Names must come
# from this package, and 'check_identifiers' checks their format.
# Always use placeholders for values.
IDENTIFIER = re.compile(r'^[a-z][a-z0-9_]*$')

# The SQL expression for a run's latest activity. Uses the run's
# collection, revisions, and change log, because saving a revision and
# reverting do not add change log entries. All times have the same
# format, so the latest time is the largest string. 'revisions' needs an
# alias, because one statement also deletes from it.
LAST_TOUCHED = """
    MAX(
        runs.collected_at,
        COALESCE(
            (
                SELECT MAX(change_log.logged_at)
                FROM change_log
                WHERE change_log.run_id = runs.id
            ),
            runs.collected_at
        ),
        COALESCE(
            (
                SELECT MAX(touched.created_at)
                FROM revisions AS touched
                WHERE touched.run_id = runs.id
            ),
            runs.collected_at
        )
    )
"""

# Module logger
logger = get_logger(__name__)


def check_identifiers(
        names: Sequence[str]
) -> None:
    """ Raise an error if a name cannot be used in a statement.

        Args:
            names (Sequence[str]):
                The table and column names to use in a statement.

        Raises:
            ValidationError:
                If a name has characters other than lowercase letters,
                numbers, and underscores.

        Returns:
            None.
    """

    for name in names:
        if not IDENTIFIER.match(name):
            message = f'"{name}" is not a table or column name.'
            logger.error(message)
            raise ValidationError(message)

    return None


class Repository:
    """ The base class for the repositories.

        Repositories that share a connection can share a transaction.
    """

    def __init__(
            self,
            connection: sqlite3.Connection
    ) -> None:
        """ Save the database connection.

            Args:
                connection (sqlite3.Connection):
                    An open connection from '_database.connect'.

            Returns:
                None.
        """

        self._connection = connection


def require_one_of(
        value: str,
        allowed: Sequence[str],
        description: str
) -> None:
    """ Raise an error if a value is not allowed.

        Check these values before writing them, so that the error lists
        the valid values.

        Args:
            value (str):
                The value to check.

            allowed (Sequence[str]):
                The allowed values.

            description (str):
                The value's description for the error message, such as
                "a run status".

        Raises:
            ValidationError:
                If the value is not one of 'allowed'.

        Returns:
            None.
    """

    if value not in allowed:
        message = (
            f'"{value}" is not {description}. Use one of: '
            f'{", ".join(allowed)}.'
        )
        logger.error(message)
        raise ValidationError(message)

    return None


def utc_now() -> str:
    """ Return the current time, as an ISO 8601 UTC time.

        Args:
            None.

        Returns:
            timestamp (str):
                The current time in whole seconds, with its UTC offset.
    """

    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def placeholders(
        columns: Sequence[str]
) -> str:
    """ Return a placeholder for each column.

        Args:
            columns (Sequence[str]):
                The columns to write.

        Returns:
            placeholders (str):
                The placeholders, separated by commas.
    """

    return ', '.join('?' * len(columns))


def insert_statement(
        table: str,
        columns: Sequence[str],
        or_ignore: bool = False
) -> str:
    """ Return an INSERT statement for a table and its columns.

        Args:
            table (str):
                The table to insert rows into.

            columns (Sequence[str]):
                The columns to write, in the same order as their values.

            or_ignore (bool, optional):
                Whether to ignore a row with an existing primary key.
                Defaults to False. Use the cursor's row count to check
                whether the row was inserted. A foreign key violation
                still raises an error.

        Raises:
            ValidationError:
                If a name is not a table or column name.

        Returns:
            statement (str):
                The INSERT statement.
    """

    check_identifiers(names=(table, *columns))

    verb = 'INSERT OR IGNORE INTO' if or_ignore else 'INSERT INTO'

    return (
        f'{verb} {table} ({", ".join(columns)}) '
        f'VALUES ({placeholders(columns)})'
    )


def copy_statement(
        table: str,
        columns: Sequence[str]
) -> str:
    """ Return a statement that copies rows to another revision.

        Copies every column except the revision number.

        Args:
            table (str):
                The table to copy rows in.

            columns (Sequence[str]):
                The columns to copy, including 'revision'.

        Raises:
            ValidationError:
                If a name is not a table or column name.

        Returns:
            statement (str):
                The SQL statement. Its values are the new revision
                number, the run ID, and the source revision number.
    """

    check_identifiers(names=(table, *columns))

    selected = [
        '?' if column == 'revision' else column
        for column in columns
    ]

    return (
        f'INSERT INTO {table} ({", ".join(columns)}) '  # nosec B608
        f'SELECT {", ".join(selected)} FROM {table} '
        f'WHERE run_id = ? AND revision = ?'
    )


def require_row(
        cursor: sqlite3.Cursor,
        message: str
) -> None:
    """ Raise an error when a statement did not change any rows.

        Args:
            cursor (sqlite3.Cursor):
                The statement's cursor.

            message (str):
                The message.

        Raises:
            ValidationError:
                If the statement did not change any rows.

        Returns:
            None.
    """

    if cursor.rowcount == 0:
        logger.error(message)
        raise ValidationError(message)

    return None
