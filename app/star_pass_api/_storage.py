#!/usr/bin/env python3
""" Database connections for the service.

    Do not share a SQLite connection between threads. 'in_database'
    opens, uses, and closes a connection on one thread.

    Use a worker thread, because SQLite calls block the event loop.

    The database uses write-ahead logging, so requests can read while a
    job writes.
"""

# Imports - Python Standard Library
import sqlite3
from typing import Callable, TypeVar

# Imports - Third-Party
from starlette.concurrency import run_in_threadpool

# Imports - Local
from star_pass._database import connect

# The return type of a database function.
Result = TypeVar('Result')


def open_connection() -> sqlite3.Connection:
    """ Open a connection to the configured database.

        Requests and jobs both use this function.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the database cannot be opened or created.

        Returns:
            connection (sqlite3.Connection):
                An open connection with the current schema.
    """

    return connect()


def in_database(
        work: Callable[[sqlite3.Connection], Result]
) -> Result:
    """ Open a connection, call a function with it, and close it.

        Args:
            work (Callable[[sqlite3.Connection], Result]):
                The function to call with the connection, on the calling
                thread.

        Raises:
            ConfigurationError:
                If the database cannot be opened.

            StarPassError:
                Any error from the function.

        Returns:
            result (Result):
                The function's result.
    """

    connection = open_connection()

    try:
        return work(connection)

    finally:
        connection.close()


async def in_the_database(
        work: Callable[[sqlite3.Connection], Result]
) -> Result:
    """ Call a function with a database connection, on another thread.

        Use this function in endpoints, so that a slow database call
        does not block other requests.

        Args:
            work (Callable[[sqlite3.Connection], Result]):
                The function to call with the connection.

        Raises:
            ConfigurationError:
                If the database cannot be opened.

            StarPassError:
                Any error from the function.

        Returns:
            result (Result):
                The function's result.
    """

    return await run_in_threadpool(in_database, work)
