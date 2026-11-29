#!/usr/bin/env python3
""" The repository for shifts sent to Amplify. """

# Imports - Python Standard Library
import sqlite3
from typing import List, Optional, Sequence, Set

# Imports - Local
from .._database import execute_many, query
from .._logging import get_logger
from .._wording import counted
from .._records import SentShift, ShiftIdentity
from ._common import insert_statement, Repository, utc_now

# Constants
# The columns to write, in the order of their values. The first five
# are the primary key: the run ID and the fields of a 'ShiftIdentity'.
SENT_SHIFT_COLUMNS = (
    'run_id',
    'need_id',
    'date',
    'shift_start',
    'shift_end',
    'sent_at',
    'principal_id',
    'idempotency_key',
    'slots'
)

# Module logger
logger = get_logger(__name__)


def _to_sent_shift(
        row: sqlite3.Row
) -> SentShift:
    """ Create a sent shift from a row.

        Args:
            row (sqlite3.Row):
                A row from the sent shifts table.

        Returns:
            shift (SentShift):
                The sent shift.
    """

    return SentShift(
        run_id=row['run_id'],
        need_id=row['need_id'],
        date=row['date'],
        shift_start=row['shift_start'],
        shift_end=row['shift_end'],
        sent_at=row['sent_at'],
        principal_id=row['principal_id'],
        idempotency_key=row['idempotency_key'],
        slots=row['slots']
    )


class SentShiftRepository(Repository):
    """ Store the shifts that runs created in Amplify.

        Record each batch only after its request to Amplify succeeds.

        Do not delete sent shifts, because they prevent duplicate
        shifts.
    """

    def record(
            self,
            run_id: str,
            identities: Sequence[ShiftIdentity],
            principal_id: str,
            idempotency_key: str,
            slots: Optional[Sequence[int]] = None
    ) -> List[SentShift]:
        """ Record the shifts a send created.

            A shift that is already recorded raises an error.

            Args:
                run_id (str):
                    The run's ID.

                identities (Sequence[ShiftIdentity]):
                    The created shifts' need IDs, dates, start times,
                    and end times.

                principal_id (str):
                    The ID of the user who sent the shifts.

                idempotency_key (str):
                    The send's idempotency key.

                slots (Sequence[int], optional):
                    The number of volunteer slots for each shift, in the
                    same order as 'identities'. Defaults to None, which
                    does not record them.

            Raises:
                ValueError:
                    If 'slots' and 'identities' have different lengths.

                ValidationError:
                    If the run does not exist, or a shift is already
                    recorded.

                UpstreamError:
                    If the record cannot be written.

            Returns:
                shifts (List[SentShift]):
                    The records, in the same order as 'identities'.
        """

        wanted: Sequence[Optional[int]] = (
            [None] * len(identities) if slots is None else slots
        )

        if len(wanted) != len(identities):
            raise ValueError(
                f'Volunteer slots were provided for {len(wanted)} shifts, '
                f'but there are {len(identities)} shifts.'
            )

        sent_at = utc_now()
        shifts = [
            SentShift(
                run_id=run_id,
                need_id=need_id,
                date=date,
                shift_start=shift_start,
                shift_end=shift_end,
                sent_at=sent_at,
                principal_id=principal_id,
                idempotency_key=idempotency_key,
                slots=count
            )
            for (need_id, date, shift_start, shift_end), count in zip(
                identities,
                wanted
            )
        ]

        execute_many(
            connection=self._connection,
            statement=insert_statement(
                table='sent_shifts',
                columns=SENT_SHIFT_COLUMNS
            ),
            parameters=[
                (
                    shift.run_id,
                    shift.need_id,
                    shift.date,
                    shift.shift_start,
                    shift.shift_end,
                    shift.sent_at,
                    shift.principal_id,
                    shift.idempotency_key,
                    shift.slots
                )
                for shift in shifts
            ]
        )

        message = (
            f'Recorded {counted(count=len(shifts), noun="sent shift")} '
            f'for run ID {run_id}'
        )
        logger.debug(message)

        return shifts

    def already_sent(
            self,
            run_id: str
    ) -> Set[ShiftIdentity]:
        """ Return the identities of the shifts a run created.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                UpstreamError:
                    If the record cannot be read.

            Returns:
                identities (Set[ShiftIdentity]):
                    The shifts the run created.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT need_id, date, shift_start, shift_end '
                'FROM sent_shifts WHERE run_id = ?'
            ),
            parameters=(run_id,)
        )

        return {
            (
                row['need_id'],
                row['date'],
                row['shift_start'],
                row['shift_end']
            )
            for row in rows
        }

    def list_for_run(
            self,
            run_id: str
    ) -> List[SentShift]:
        """ Return a run's sent shifts, in the order they were created.

            Ordered by the time sent and then by identity, because the
            shifts in a batch have the same time.

            Args:
                run_id (str):
                    The run's ID.

            Raises:
                UpstreamError:
                    If the record cannot be read.

            Returns:
                shifts (List[SentShift]):
                    The shifts the run created.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM sent_shifts WHERE run_id = ? '
                'ORDER BY sent_at, need_id, date, shift_start, shift_end'
            ),
            parameters=(run_id,)
        )

        return [_to_sent_shift(row=row) for row in rows]
