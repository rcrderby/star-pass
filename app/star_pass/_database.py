#!/usr/bin/env python3
""" SQLite connection, schema and statement helpers.

    Opens SQLite connections, creates the schema, and runs statements.
    An environment variable sets the database file.

    '_repository' has the SQL statements for records.  Other modules do
    not use 'sqlite3'.

    '_migrations' updates an existing database.

    Raises 'ConfigurationError' if the database cannot be opened,
    'ValidationError' for a constraint violation, and 'UpstreamError'
    for other failures.
"""

# Imports - Python Standard Library
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, List, Optional, Sequence

# Imports - Local
from ._migrations import MIGRATIONS, Step
from . import _defaults
from ._exceptions import (
    ConfigurationError,
    StarPassError,
    UpstreamError,
    ValidationError
)
from ._logging import get_logger

# Constants
DATABASE_FILE = _defaults.DATABASE_FILE
DATABASE_BUSY_TIMEOUT = _defaults.DATABASE_BUSY_TIMEOUT

# The schema version, stored in SQLite's 'user_version' setting.  New
# databases use this version, and earlier versions are updated to it.
# Later versions are not supported.
SCHEMA_VERSION = 12

# The settings for each connection.  SQLite turns off foreign keys by
# default, so every connection must turn them on.  With write-ahead
# logging, requests can read during a write.  With 'synchronous =
# NORMAL', an operating system failure can lose the latest
# transactions, but does not corrupt the database.
CONNECTION_PRAGMAS = (
    'PRAGMA foreign_keys = ON',
    'PRAGMA journal_mode = WAL',
    'PRAGMA synchronous = NORMAL'
)

# The schema.  Times are ISO-8601 text, which SQL can sort and compare.
# Timestamps are in UTC.  A window's dates are local dates in the
# league's time zone.
#
# Do not store values that can be calculated from these columns.
SCHEMA_STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS runs (
        id            TEXT NOT NULL PRIMARY KEY,
        calendar      TEXT NOT NULL,
        window_start  TEXT NOT NULL,
        window_end    TEXT NOT NULL,
        status        TEXT NOT NULL,
        collected_at  TEXT NOT NULL,
        sent_at       TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_runs_collected_at
        ON runs (collected_at)
    """,
    """
    CREATE TABLE IF NOT EXISTS revisions (
        run_id      TEXT    NOT NULL
                            REFERENCES runs (id) ON DELETE CASCADE,
        number      INTEGER NOT NULL,
        created_at  TEXT    NOT NULL,
        kind        TEXT    NOT NULL,
        source      INTEGER,
        PRIMARY KEY (run_id, number)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS opportunities (
        run_id  TEXT NOT NULL
                     REFERENCES runs (id) ON DELETE CASCADE,
        need_id TEXT NOT NULL,
        title   TEXT NOT NULL,
        url     TEXT NOT NULL,
        PRIMARY KEY (run_id, need_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS events (
        run_id              TEXT    NOT NULL,
        revision            INTEGER NOT NULL,
        id                  TEXT    NOT NULL,
        title               TEXT    NOT NULL,
        date                TEXT    NOT NULL,
        calendar_start      TEXT    NOT NULL,
        calendar_end        TEXT    NOT NULL,
        shift_start         TEXT    NOT NULL,
        shift_end           TEXT    NOT NULL,
        category            TEXT,
        match_kind          TEXT,
        match_keyword       TEXT,
        match_score         INTEGER,
        added_by_hand       INTEGER NOT NULL,
        collected_category  TEXT,
        calendar_note       TEXT,
        PRIMARY KEY (run_id, revision, id),
        FOREIGN KEY (run_id, revision)
            REFERENCES revisions (run_id, number) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS event_roles (
        run_id         TEXT    NOT NULL,
        revision       INTEGER NOT NULL,
        event_id       TEXT    NOT NULL,
        need_id        TEXT    NOT NULL,
        slots          INTEGER NOT NULL,
        edited         INTEGER NOT NULL,
        offset_start   INTEGER NOT NULL,
        offset_end     INTEGER NOT NULL,
        max_length     INTEGER,
        default_slots  INTEGER NOT NULL,
        PRIMARY KEY (run_id, revision, event_id, need_id),
        FOREIGN KEY (run_id, revision, event_id)
            REFERENCES events (run_id, revision, id) ON DELETE CASCADE
    )
    """,
    # The events in the run's window that the run did not collect, and
    # the reason for each.  These are for a run, and not for a revision.
    #
    # Only the IDs and the reason are required.
    """
    CREATE TABLE IF NOT EXISTS uncollected_events (
        run_id          TEXT NOT NULL
                             REFERENCES runs (id) ON DELETE CASCADE,
        id              TEXT NOT NULL,
        reason          TEXT NOT NULL,
        title           TEXT,
        date            TEXT,
        calendar_start  TEXT,
        calendar_end    TEXT,
        calendar_note   TEXT,
        PRIMARY KEY (run_id, id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS change_log (
        id             INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
        run_id         TEXT    NOT NULL
                               REFERENCES runs (id) ON DELETE CASCADE,
        revision       INTEGER NOT NULL,
        logged_at      TEXT    NOT NULL,
        principal_id   TEXT    NOT NULL,
        action         TEXT    NOT NULL,
        subject        TEXT,
        subject_count  INTEGER NOT NULL,
        category       TEXT,
        shift_time     TEXT,
        minutes        INTEGER,
        slots          INTEGER,
        need_id        TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_change_log_run
        ON change_log (run_id, id)
    """,
    """
    CREATE TABLE IF NOT EXISTS jobs (
        id            TEXT NOT NULL PRIMARY KEY,
        run_id        TEXT NOT NULL
                           REFERENCES runs (id) ON DELETE CASCADE,
        kind          TEXT NOT NULL,
        status        TEXT NOT NULL,
        principal_id  TEXT NOT NULL,
        held_by       TEXT NOT NULL DEFAULT 'service',
        created_at    TEXT NOT NULL,
        started_at    TEXT,
        finished_at   TEXT,
        detail        TEXT
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_jobs_run
        ON jobs (run_id, created_at)
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_jobs_status
        ON jobs (status)
    """,
    """
    CREATE TABLE IF NOT EXISTS job_events (
        id           INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
        job_id       TEXT    NOT NULL
                             REFERENCES jobs (id) ON DELETE CASCADE,
        recorded_at  TEXT    NOT NULL,
        kind         TEXT    NOT NULL,
        payload      TEXT    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_job_events_job
        ON job_events (job_id, id)
    """,
    # The shifts sent to Amplify.  The primary key is the run ID and the
    # fields that identify a shift.
    #
    # Do not delete these rows.  The foreign key to 'runs' does not
    # cascade, so a run with sent shifts cannot be deleted.  'slots' is
    # outside the key and null on rows recorded before it was tracked.
    """
    CREATE TABLE IF NOT EXISTS sent_shifts (
        run_id           TEXT NOT NULL REFERENCES runs (id),
        need_id          TEXT NOT NULL,
        date             TEXT NOT NULL,
        shift_start      TEXT NOT NULL,
        shift_end        TEXT NOT NULL,
        sent_at          TEXT NOT NULL,
        principal_id     TEXT NOT NULL,
        idempotency_key  TEXT NOT NULL,
        slots            INTEGER,
        PRIMARY KEY (run_id, need_id, date, shift_start, shift_end)
    )
    """,
    # The keyed writes and their responses.  The primary key includes
    # the operation, so each operation has its own keys.
    #
    # The response columns are empty until the write finishes.
    """
    CREATE TABLE IF NOT EXISTS idempotency_keys (
        operation     TEXT NOT NULL,
        key           TEXT NOT NULL,
        run_id        TEXT NOT NULL
                           REFERENCES runs (id) ON DELETE CASCADE,
        fingerprint   TEXT NOT NULL,
        principal_id  TEXT NOT NULL,
        created_at    TEXT NOT NULL,
        status_code   INTEGER,
        response      TEXT,
        PRIMARY KEY (operation, key)
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_idempotency_keys_run
        ON idempotency_keys (run_id, created_at)
    """,
    # The titles that did not match the data model.  Each row is a
    # sighting of a title.  A run has one row for each title.
    #
    # Deleting a run does not delete its rows.
    """
    CREATE TABLE IF NOT EXISTS unmatched_titles (
        id            INTEGER NOT NULL PRIMARY KEY AUTOINCREMENT,
        calendar      TEXT    NOT NULL,
        title         TEXT    NOT NULL,
        run_id        TEXT,
        recorded_at   TEXT    NOT NULL,
        principal_id  TEXT    NOT NULL
    )
    """,
    """
    CREATE INDEX IF NOT EXISTS ix_unmatched_titles_seen
        ON unmatched_titles (calendar, title)
    """
)


# Module logger
logger = get_logger(__name__)


def connect(
        path: Optional[Path] = None
) -> sqlite3.Connection:
    """ Open a connection and make sure the schema is present.

        Args:
            path (Path, optional):
                The database file.  Defaults to None, which uses the
                configured path.  Use ':memory:' for a temporary
                database.

        Raises:
            ConfigurationError:
                If the file cannot be created or opened, or its schema
                version is not supported.

        Returns:
            connection (sqlite3.Connection):
                An open connection with the schema applied.
    """

    database_path = Path(path) if path is not None else DATABASE_FILE

    try:
        database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    except OSError as error:
        message = (
            f'Cannot create the directory for the database '
            f'"{database_path}": {error}'
        )
        logger.error(message)
        raise ConfigurationError(message) from error

    try:
        connection = sqlite3.connect(
            database=str(database_path),
            timeout=DATABASE_BUSY_TIMEOUT,
            # Turn off automatic transactions.  Use 'transaction' to
            # group statements.
            isolation_level=None
        )

    except sqlite3.Error as error:
        message = f'Cannot open the database "{database_path}": {error}'
        logger.error(message)
        raise ConfigurationError(message) from error

    connection.row_factory = sqlite3.Row
    _apply_pragmas(connection=connection)
    _apply_schema(
        connection=connection,
        database_path=database_path
    )

    message = f'Opened the database "{database_path}"'
    logger.debug(message)

    return connection


def _apply_pragmas(
        connection: sqlite3.Connection
) -> None:
    """ Apply the per-connection pragmas.

        Args:
            connection (sqlite3.Connection):
                The connection to configure.

        Raises:
            UpstreamError:
                If a pragma is refused.

        Returns:
            None.
    """

    for pragma in CONNECTION_PRAGMAS:
        execute(
            connection=connection,
            statement=pragma
        )

    return None


def _lacks_column(
        connection: sqlite3.Connection,
        table: str,
        column: str
) -> bool:
    """ Return whether a table is still without one of its columns.

        Args:
            connection (sqlite3.Connection):
                The database to look at.

            table (str):
                Table to examine.

            column (str):
                Column to look for.

        Returns:
            lacking (bool):
                Whether the column has still to be added.
    """

    # PRAGMA statements do not support placeholders.  The table name
    # must come from this package.
    rows = query(
        connection=connection,
        statement=f'PRAGMA table_info({table})'
    )

    return column not in {row['name'] for row in rows}


def _still_to_do(
        connection: sqlite3.Connection,
        step: Step
) -> bool:
    """ Return whether a migration step needs to run.

        Args:
            connection (sqlite3.Connection):
                The database to look at.

            step (Step):
                The migration step.

        Returns:
            to_do (bool):
                Whether to run it.
    """

    lacking = _lacks_column(
        connection=connection,
        table=step.table,
        column=step.column
    )

    return lacking is not step.removes


def _migrations_from(
        connection: sqlite3.Connection,
        version: int
) -> List[str]:
    """ Return the migration steps that a database needs.

        Returns no steps for a new database, because the schema
        statements create the current version.

        Args:
            connection (sqlite3.Connection):
                The database to update.

            version (int):
                The database's schema version, or 0 for a new database.

        Returns:
            statements (List[str]):
                What to run, in the order the versions came.
    """

    if not version:
        return []

    return [
        step.statement
        for level in range(version + 1, SCHEMA_VERSION + 1)
        for step in MIGRATIONS.get(level, ())
        if _still_to_do(connection=connection, step=step)
    ]


def _apply_schema(
        connection: sqlite3.Connection,
        database_path: Path
) -> None:
    """ Create the schema in an empty database, or check an existing one.

        SQLite's 'user_version' setting has the schema version.  It is 0
        for a new file.

        Args:
            connection (sqlite3.Connection):
                The connection to apply the schema to.

            database_path (Path):
                Where the database is, for the error message.

        Raises:
            ConfigurationError:
                If the database's schema version is not supported.

        Returns:
            None.
    """

    row = query_one(
        connection=connection,
        statement='PRAGMA user_version'
    )
    version = row[0] if row is not None else 0

    if version == SCHEMA_VERSION:
        return None

    if version > SCHEMA_VERSION:
        message = (
            f'The database "{database_path}" is at schema version '
            f'{version}. This release reads version {SCHEMA_VERSION}. '
            'Run the release that created the database.'
        )
        logger.error(message)
        raise ConfigurationError(message)

    # These statements create any missing tables and indexes, and do not
    # change existing ones.  'MIGRATIONS' changes existing tables.
    with transaction(connection=connection):
        for statement in SCHEMA_STATEMENTS:
            execute(
                connection=connection,
                statement=statement
            )

        for statement in _migrations_from(
            connection=connection,
            version=version
        ):
            execute(
                connection=connection,
                statement=statement
            )

        # PRAGMA statements do not support placeholders.  The version
        # must be a constant in this module.
        execute(
            connection=connection,
            statement=f'PRAGMA user_version = {SCHEMA_VERSION}'
        )

    message = (
        f'Created schema version {SCHEMA_VERSION} in "{database_path}"'
        if version == 0
        else (
            f'Updated "{database_path}" from schema version {version} to '
            f'{SCHEMA_VERSION}'
        )
    )
    logger.debug(message)

    return None


@contextmanager
def transaction(
        connection: sqlite3.Connection
) -> Iterator[sqlite3.Connection]:
    """ Apply a group of statements as one unit, or none of them.

        A nested call uses the outer transaction.  Do not commit in a
        nested call, because that would end the outer transaction early.

        Args:
            connection (sqlite3.Connection):
                The connection to run the statements on.

        Raises:
            UpstreamError:
                If the transaction cannot be started or committed.

        Yields:
            connection (sqlite3.Connection):
                The same connection, for use inside the block.
    """

    if connection.in_transaction:
        yield connection
        return

    committed = False

    try:
        connection.execute('BEGIN')
        yield connection
        connection.commit()
        committed = True

    except sqlite3.Error as error:
        raise _translated(error=error) from error

    finally:
        if not committed:
            connection.rollback()


def execute(
        connection: sqlite3.Connection,
        statement: str,
        parameters: Sequence[Any] = ()
) -> sqlite3.Cursor:
    """ Run one statement.

        Args:
            connection (sqlite3.Connection):
                The connection to run the statement on.

            statement (str):
                SQL, with placeholders for every supplied value.

            parameters (Sequence[Any], optional):
                The placeholder values.  Defaults to none.

        Raises:
            UpstreamError:
                If the statement fails.

        Returns:
            cursor (sqlite3.Cursor):
                The cursor the statement ran on.
    """

    try:
        return connection.execute(statement, parameters)

    except sqlite3.Error as error:
        raise _translated(error=error) from error


def execute_many(
        connection: sqlite3.Connection,
        statement: str,
        parameters: Sequence[Sequence[Any]]
) -> None:
    """ Run one statement once per set of values.

        Args:
            connection (sqlite3.Connection):
                The connection to run the statement on.

            statement (str):
                SQL, with placeholders for every supplied value.

            parameters (Sequence[Sequence[Any]]):
                One set of placeholder values per execution.

        Raises:
            UpstreamError:
                If any execution fails.

        Returns:
            None.
    """

    try:
        connection.executemany(statement, parameters)

    except sqlite3.Error as error:
        raise _translated(error=error) from error

    return None


def query(
        connection: sqlite3.Connection,
        statement: str,
        parameters: Sequence[Any] = ()
) -> List[sqlite3.Row]:
    """ Run a query and return every row.

        Args:
            connection (sqlite3.Connection):
                The connection to run the query on.

            statement (str):
                SQL, with placeholders for every supplied value.

            parameters (Sequence[Any], optional):
                The placeholder values.  Defaults to none.

        Raises:
            UpstreamError:
                If the query fails.

        Returns:
            rows (List[sqlite3.Row]):
                Every matching row, in the query's own order.
    """

    cursor = execute(
        connection=connection,
        statement=statement,
        parameters=parameters
    )

    try:
        return cursor.fetchall()

    except sqlite3.Error as error:
        raise _translated(error=error) from error


def query_one(
        connection: sqlite3.Connection,
        statement: str,
        parameters: Sequence[Any] = ()
) -> Optional[sqlite3.Row]:
    """ Run a query written to match one row, and return it.

        Use this for a statement that returns one row.

        Args:
            connection (sqlite3.Connection):
                Connection to run it on.

            statement (str):
                SQL matching at most one row.

            parameters (Sequence[Any], optional):
                Placeholder values.  Defaults to none.

        Raises:
            UpstreamError:
                If it fails.

        Returns:
            row (sqlite3.Row | None):
                The first row, or None when there are no rows.
    """

    rows = query(
        connection=connection,
        statement=statement,
        parameters=parameters
    )

    return rows[0] if rows else None


def _translated(
        error: sqlite3.Error
) -> StarPassError:
    """ Return the core exception a database failure belongs to.

        Returns 'ValidationError' for a constraint violation, and
        'UpstreamError' for other failures.

        Do not include the statement or its values, which can include
        volunteers' names.

        Args:
            error (sqlite3.Error):
                The failure to describe.

        Returns:
            exception (StarPassError):
                The exception to raise.  It is already logged.
    """

    if isinstance(error, sqlite3.IntegrityError):
        message = f'The database rejected the data: {error}'
        logger.error(message)

        return ValidationError(message)

    message = f'The database reported an error: {error}'
    logger.error(message)

    return UpstreamError(message)
