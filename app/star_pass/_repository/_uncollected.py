#!/usr/bin/env python3
""" The repository for events that a run did not collect.

    A collection stores these events.  Reading them does not send a
    request to the calendar.

    Each collection replaces all of the run's uncollected events.
"""

# Imports - Python Standard Library
import sqlite3
from typing import Iterable, List, Optional

# Imports - Local
from .._database import (
    execute,
    execute_many,
    query,
    query_one,
    transaction
)
from .._records import UncollectedEvent, UNCOLLECTED_REASONS
from ._common import (
    insert_statement,
    Repository,
    require_one_of
)

# Constants
# The columns for every insert and select statement.
UNCOLLECTED_COLUMNS = (
    'run_id',
    'id',
    'reason',
    'title',
    'date',
    'calendar_start',
    'calendar_end',
    'calendar_note'
)


def _to_uncollected(
        row: sqlite3.Row
) -> UncollectedEvent:
    """ Build an uncollected event record from a row.

        Args:
            row (sqlite3.Row):
                A row from the uncollected events table.

        Returns:
            uncollected (UncollectedEvent):
                The row's event.
    """

    return UncollectedEvent(
        id=row['id'],
        reason=row['reason'],
        title=row['title'],
        date=row['date'],
        calendar_start=row['calendar_start'],
        calendar_end=row['calendar_end'],
        calendar_note=row['calendar_note']
    )


class UncollectedRepository(Repository):
    """ Stores the events that a run did not collect. """

    def replace(
            self,
            run_id: str,
            uncollected: Iterable[UncollectedEvent]
    ) -> None:
        """ Replace a run's uncollected events.

            Args:
                run_id (str):
                    Identifier of the run.

                uncollected (Iterable[UncollectedEvent]):
                    The events that were not collected, with their
                    reasons.

            Raises:
                ValidationError:
                    If a reason is invalid, or there is no such run.

                UpstreamError:
                    If they cannot be written.

            Returns:
                None.
        """

        rows = list(uncollected)

        for event in rows:
            require_one_of(
                value=event.reason,
                allowed=UNCOLLECTED_REASONS,
                description='a reason an event was not collected'
            )

        with transaction(connection=self._connection):
            execute(
                connection=self._connection,
                statement=(
                    'DELETE FROM uncollected_events WHERE run_id = ?'
                ),
                parameters=(run_id,)
            )
            execute_many(
                connection=self._connection,
                statement=insert_statement(
                    table='uncollected_events',
                    columns=UNCOLLECTED_COLUMNS
                ),
                parameters=[
                    (
                        run_id,
                        event.id,
                        event.reason,
                        event.title,
                        event.date,
                        event.calendar_start,
                        event.calendar_end,
                        event.calendar_note
                    )
                    for event in rows
                ]
            )

        return None

    def get(
            self,
            run_id: str,
            event_id: str
    ) -> Optional[UncollectedEvent]:
        """ Return one uncollected event.

            Requires the run ID, because different runs can have an
            event with the same calendar ID.

            Args:
                run_id (str):
                    Identifier of the run.

                event_id (str):
                    The calendar's identifier for the event.

            Raises:
                UpstreamError:
                    If it cannot be read.

            Returns:
                uncollected (UncollectedEvent | None):
                    The event, or None when there is no such event.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                'SELECT * FROM uncollected_events '
                'WHERE run_id = ? AND id = ?'
            ),
            parameters=(run_id, event_id)
        )

        if row is None:
            return None

        return _to_uncollected(row=row)

    def list_all(
            self,
            run_id: str
    ) -> List[UncollectedEvent]:
        """ Return the events in a run's window that the run did not
            collect.

            Ordered by date and time.  Events with no valid date are
            first.

            Args:
                run_id (str):
                    Identifier of the run.

            Raises:
                UpstreamError:
                    If they cannot be read.

            Returns:
                uncollected (List[UncollectedEvent]):
                    The run's uncollected events, in order.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM uncollected_events '
                'WHERE run_id = ? '
                'ORDER BY date, calendar_start, id'
            ),
            parameters=(run_id,)
        )

        return [_to_uncollected(row=row) for row in rows]
