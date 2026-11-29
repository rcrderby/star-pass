#!/usr/bin/env python3
""" The repository for idempotency keys and their responses. """

# Imports - Python Standard Library
import json
import sqlite3
from typing import Any, Dict, Optional

# Imports - Local
from .._database import execute, query_one
from .._logging import get_logger
from .._records import IdempotencyRecord, IDEMPOTENT_OPERATIONS
from ._common import (
    insert_statement,
    Repository,
    require_one_of,
    require_row,
    utc_now
)

# Constants
# The columns for a new reservation, which has no response.
RESERVATION_COLUMNS = (
    'operation',
    'key',
    'run_id',
    'fingerprint',
    'principal_id',
    'created_at'
)

# The operation's description for error messages.
OPERATION_DESCRIPTION = 'an operation an idempotency key can be used on'

# Module logger
logger = get_logger(__name__)


def _to_record(
        row: sqlite3.Row
) -> IdempotencyRecord:
    """ Build an idempotency record from a row.

        Args:
            row (sqlite3.Row):
                A row from the idempotency keys table.

        Returns:
            record (IdempotencyRecord):
                The reservation the row describes.
    """

    response = row['response']

    return IdempotencyRecord(
        operation=row['operation'],
        key=row['key'],
        run_id=row['run_id'],
        fingerprint=row['fingerprint'],
        principal_id=row['principal_id'],
        created_at=row['created_at'],
        status_code=row['status_code'],
        response=json.loads(response) if response is not None else None
    )


class IdempotencyRepository(Repository):
    """ Reserves idempotency keys, and records their responses.

        Reserve the key before the write, and record the response after
        it.

        Reserve a key with one insert statement.  If it were a read and
        then a write, two requests could reserve the same key.
    """

    def reserve(
            self,
            operation: str,
            key: str,
            run_id: str,
            fingerprint: str,
            principal_id: str
    ) -> Optional[IdempotencyRecord]:
        """ Claim a key for a write, or report who claimed it first.

            Args:
                operation (str):
                    Which write, one of 'IDEMPOTENT_OPERATIONS'.

                key (str):
                    The key from the request.

                run_id (str):
                    Run the write acts on.

                fingerprint (str):
                    The request's fingerprint.

                principal_id (str):
                    Who made the request.

            Raises:
                ValidationError:
                    If the operation cannot use a key, or there is no
                    such run.

                UpstreamError:
                    If the reservation cannot be written.

            Returns:
                existing (IdempotencyRecord | None):
                    The key's existing reservation, or None for a new
                    one.  Compare the existing reservation's fingerprint
                    with the request's.
        """

        require_one_of(
            value=operation,
            allowed=IDEMPOTENT_OPERATIONS,
            description=OPERATION_DESCRIPTION
        )

        # 'OR IGNORE' ignores an existing key.  A missing run still
        # raises a foreign key violation.
        cursor = execute(
            connection=self._connection,
            statement=insert_statement(
                table='idempotency_keys',
                columns=RESERVATION_COLUMNS,
                or_ignore=True
            ),
            parameters=(
                operation,
                key,
                run_id,
                fingerprint,
                principal_id,
                utc_now()
            )
        )

        if cursor.rowcount:
            message = f'Reserved a {operation} for run {run_id}'
            logger.debug(message)

            return None

        message = (
            f'An idempotency key already reserved a {operation}; '
            'answering from what it recorded'
        )
        logger.info(message)

        return self.get(
            operation=operation,
            key=key
        )

    def complete(
            self,
            operation: str,
            key: str,
            status_code: int,
            response: Dict[str, Any]
    ) -> None:
        """ Record the response to a write.

            Does not replace an existing response.

            Args:
                operation (str):
                    Which write, one of 'IDEMPOTENT_OPERATIONS'.

                key (str):
                    The key it was reserved under.

                status_code (int):
                    The response's status code.

                response (Dict[str, Any]):
                    The response's body.

            Raises:
                ValidationError:
                    If the operation cannot use a key, or the key has no
                    reservation that needs a response.

                UpstreamError:
                    If the response cannot be recorded.

            Returns:
                None.
        """

        require_one_of(
            value=operation,
            allowed=IDEMPOTENT_OPERATIONS,
            description=OPERATION_DESCRIPTION
        )

        cursor = execute(
            connection=self._connection,
            statement=(
                'UPDATE idempotency_keys SET status_code = ?, '
                'response = ? WHERE operation = ? AND key = ? '
                'AND status_code IS NULL'
            ),
            parameters=(
                status_code,
                json.dumps(response, sort_keys=True),
                operation,
                key
            )
        )

        require_row(
            cursor=cursor,
            message=(
                f'This {operation} cannot be recorded: nothing is '
                'reserved under its idempotency key, or what is '
                'reserved has already answered.'
            )
        )

        return None

    def forget_abandoned(
            self,
            cutoff: str
    ) -> int:
        """ Delete old reservations that have no response.

            If a process stops before it records a response, the key
            cannot be used again until this deletes its reservation.

            Does not delete a reservation that has a response.

            Args:
                cutoff (str):
                    An ISO-8601 UTC timestamp.  Deletes older
                    reservations that have no response.

            Raises:
                UpstreamError:
                    If the reservations cannot be removed.

            Returns:
                removed (int):
                    How many reservations were deleted.
        """

        cursor = execute(
            connection=self._connection,
            statement=(
                'DELETE FROM idempotency_keys '
                'WHERE status_code IS NULL AND created_at < ?'
            ),
            parameters=(cutoff,)
        )

        return cursor.rowcount

    def get(
            self,
            operation: str,
            key: str
    ) -> Optional[IdempotencyRecord]:
        """ Return what a key reserved.

            Args:
                operation (str):
                    Which write, one of 'IDEMPOTENT_OPERATIONS'.

                key (str):
                    The key to look up.

            Raises:
                UpstreamError:
                    If the reservation cannot be read.

            Returns:
                record (IdempotencyRecord | None):
                    The reservation, or None when the operation has no
                    reservation for the key.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                'SELECT * FROM idempotency_keys '
                'WHERE operation = ? AND key = ?'
            ),
            parameters=(operation, key)
        )

        return _to_record(row=row) if row is not None else None
