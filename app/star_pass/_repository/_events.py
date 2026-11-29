#!/usr/bin/env python3
""" Store a revision's events and their roles. """

# Imports - Python Standard Library
import sqlite3
from collections import defaultdict
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

# Imports - Local
from .._database import execute, execute_many, query, query_one, transaction
from .._logging import get_logger
from .._records import Event, EventRole, Match
from ._common import (
    EVENT_COLUMNS,
    EVENT_ROLE_COLUMNS,
    insert_statement,
    Repository,
    require_row
)

# Module logger
logger = get_logger(__name__)


def _to_event_role(
        row: sqlite3.Row
) -> EventRole:
    """ Create an event role from a row.

        Args:
            row (sqlite3.Row):
                A row from the event roles table.

        Returns:
            role (EventRole):
                The event role.
    """

    return EventRole(
        need_id=row['need_id'],
        slots=row['slots'],
        edited=bool(row['edited']),
        offset_start=row['offset_start'],
        offset_end=row['offset_end'],
        max_length=row['max_length'],
        default_slots=row['default_slots']
    )


def _to_event(
        row: sqlite3.Row,
        roles: Tuple[EventRole, ...]
) -> Event:
    """ Create an event from its row and roles.

        Args:
            row (sqlite3.Row):
                A row from the events table.

            roles (Tuple[EventRole, ...]):
                The event's roles, from a separate query for the
                revision.

        Returns:
            event (Event):
                The row's event.
    """

    match = None
    if row['match_kind'] is not None:
        match = Match(
            kind=row['match_kind'],
            keyword=row['match_keyword'],
            score=row['match_score']
        )

    return Event(
        id=row['id'],
        title=row['title'],
        date=row['date'],
        calendar_start=row['calendar_start'],
        calendar_end=row['calendar_end'],
        shift_start=row['shift_start'],
        shift_end=row['shift_end'],
        category=row['category'],
        collected_category=row['collected_category'],
        match=match,
        added_by_hand=bool(row['added_by_hand']),
        calendar_note=row['calendar_note'],
        roles=roles
    )


def _event_values(
        run_id: str,
        revision: int,
        event: Event
) -> Tuple:
    """ Return an event's values, in the order of 'EVENT_COLUMNS'.

        Args:
            run_id (str):
                The run's ID.

            revision (int):
                The revision's number.

            event (Event):
                The event to write.

        Returns:
            values (Tuple):
                A value for each column.
    """

    match = event.match

    return (
        run_id,
        revision,
        event.id,
        event.title,
        event.date,
        event.calendar_start,
        event.calendar_end,
        event.shift_start,
        event.shift_end,
        event.category,
        match.kind if match is not None else None,
        match.keyword if match is not None else None,
        match.score if match is not None else None,
        event.added_by_hand,
        event.collected_category,
        event.calendar_note
    )


def _role_values(
        run_id: str,
        revision: int,
        events: Iterable[Event]
) -> List[Tuple]:
    """ Return the values for the roles of a group of events.

        Args:
            run_id (str):
                The run's ID.

            revision (int):
                The revision's number.

            events (Iterable[Event]):
                The events to write the roles of.

        Returns:
            values (List[Tuple]):
                A tuple for each role, in the order of
                'EVENT_ROLE_COLUMNS'.
    """

    return [
        (
            run_id,
            revision,
            event.id,
            role.need_id,
            role.slots,
            role.edited,
            role.offset_start,
            role.offset_end,
            role.max_length,
            role.default_slots
        )
        for event in events
        for role in event.roles
    ]


class EventRepository(Repository):
    """ Stores the events in a revision.

        Always read and write an event with its roles.
    """

    def add_all(
            self,
            run_id: str,
            revision: int,
            events: Sequence[Event]
    ) -> None:
        """ Add events and their roles to a revision.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The revision to add the events to.

                events (Sequence[Event]):
                    The events to add.

            Raises:
                ValidationError:
                    If there is no such revision, or it already has an
                    event with one of the IDs.

                UpstreamError:
                    If the events cannot be written.

            Returns:
                None.
        """

        with transaction(connection=self._connection):
            execute_many(
                connection=self._connection,
                statement=insert_statement(
                    table='events',
                    columns=EVENT_COLUMNS
                ),
                parameters=[
                    _event_values(
                        run_id=run_id,
                        revision=revision,
                        event=event
                    )
                    for event in events
                ]
            )
            execute_many(
                connection=self._connection,
                statement=insert_statement(
                    table='event_roles',
                    columns=EVENT_ROLE_COLUMNS
                ),
                parameters=_role_values(
                    run_id=run_id,
                    revision=revision,
                    events=events
                )
            )

        return None

    def add(
            self,
            run_id: str,
            revision: int,
            event: Event
    ) -> None:
        """ Add an event and its roles to a revision.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The revision to add the event to.

                event (Event):
                    The event to add.

            Raises:
                ValidationError:
                    If there is no such revision, or it already has an
                    event with that ID.

                UpstreamError:
                    If the event cannot be written.

            Returns:
                None.
        """

        return self.add_all(
            run_id=run_id,
            revision=revision,
            events=(event,)
        )

    def replace(
            self,
            run_id: str,
            revision: int,
            event: Event
    ) -> None:
        """ Replace an event and its roles.

            Replaces the event and its roles together.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The event's revision.

                event (Event):
                    The new version of the event, with the same ID.

            Raises:
                ValidationError:
                    If the revision has no event with that ID.

                UpstreamError:
                    If the event cannot be written.

            Returns:
                None.
        """

        with transaction(connection=self._connection):
            self.remove(
                run_id=run_id,
                revision=revision,
                event_id=event.id
            )
            self.add(
                run_id=run_id,
                revision=revision,
                event=event
            )

        return None

    def remove(
            self,
            run_id: str,
            revision: int,
            event_id: str
    ) -> None:
        """ Remove an event and its roles from a revision.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The event's revision.

                event_id (str):
                    The event's ID.

            Raises:
                ValidationError:
                    If the revision has no event with that ID.

                UpstreamError:
                    If the event cannot be removed.

            Returns:
                None.
        """

        cursor = execute(
            connection=self._connection,
            statement=(
                'DELETE FROM events '
                'WHERE run_id = ? AND revision = ? AND id = ?'
            ),
            parameters=(run_id, revision, event_id)
        )

        require_row(
            cursor=cursor,
            message=(
                f'Revision {revision} of run ID {run_id} has no event '
                f'"{event_id}".'
            )
        )

        return None

    def get(
            self,
            run_id: str,
            revision: int,
            event_id: str
    ) -> Optional[Event]:
        """ Return an event and its roles.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The event's revision.

                event_id (str):
                    The event's ID.

            Raises:
                UpstreamError:
                    If the event cannot be read.

            Returns:
                event (Event | None):
                    The event, or None when there is no such event.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                'SELECT * FROM events '
                'WHERE run_id = ? AND revision = ? AND id = ?'
            ),
            parameters=(run_id, revision, event_id)
        )

        if row is None:
            return None

        return _to_event(
            row=row,
            roles=self._roles(
                run_id=run_id,
                revision=revision,
                event_id=event_id
            ).get(event_id, ())
        )

    def list_all(
            self,
            run_id: str,
            revision: int
    ) -> List[Event]:
        """ Return a revision's events, earliest first.

            Uses two queries, for any number of events.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The revision's number.

            Raises:
                UpstreamError:
                    If the events cannot be read.

            Returns:
                events (List[Event]):
                    The revision's events, ordered by date and start
                    time.
        """

        rows = query(
            connection=self._connection,
            statement=(
                'SELECT * FROM events WHERE run_id = ? AND revision = ? '
                'ORDER BY date, shift_start, id'
            ),
            parameters=(run_id, revision)
        )
        roles = self._roles(
            run_id=run_id,
            revision=revision
        )

        return [
            _to_event(
                row=row,
                roles=roles.get(row['id'], ())
            )
            for row in rows
        ]

    def _roles(
            self,
            run_id: str,
            revision: int,
            event_id: Optional[str] = None
    ) -> Dict[str, Tuple[EventRole, ...]]:
        """ Return a revision's roles, grouped by event ID.

            Args:
                run_id (str):
                    The run's ID.

                revision (int):
                    The revision's number.

                event_id (str, optional):
                    The event whose roles to read. Defaults to None,
                    which reads the roles of every event.

            Raises:
                UpstreamError:
                    If the roles cannot be read.

            Returns:
                roles (Dict[str, Tuple[EventRole, ...]]):
                    Each event ID and its roles, in order of need ID.
        """

        statement = (
            'SELECT * FROM event_roles WHERE run_id = ? AND revision = ?'
        )
        parameters = [run_id, revision]

        if event_id is not None:
            statement = f'{statement} AND event_id = ?'
            parameters.append(event_id)

        rows = query(
            connection=self._connection,
            statement=f'{statement} ORDER BY need_id',
            parameters=parameters
        )

        collected: Dict[str, List[EventRole]] = defaultdict(list)
        for row in rows:
            collected[row['event_id']].append(_to_event_role(row=row))

        return {
            key: tuple(value)
            for key, value in collected.items()
        }
