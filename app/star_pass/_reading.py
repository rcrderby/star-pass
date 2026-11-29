#!/usr/bin/env python3
""" Reads a run and its related records.

    The API and the command line both use these functions.

    Use one connection for all of a function's reads.

    Returns None when there is no such run.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import dataclass
from typing import FrozenSet, List, Optional, Sequence, Tuple

# Imports - Local
from ._records import (
    Event,
    LogEntry,
    Opportunity,
    Revision,
    Run,
    SentShift,
    UncollectedEvent
)
from ._repository import (
    ChangeLogRepository,
    EventRepository,
    RevisionRepository,
    RunRepository,
    SentShiftRepository,
    UncollectedRepository
)


@dataclass(frozen=True)
class RunDetail:
    """ A run and its related records.

        Attributes:
            run (Run):
                The run.

            events (List[Event]):
                The current revision's events.

            opportunities (List[Opportunity]):
                The run's opportunities.

            log (List[LogEntry]):
                The run's change log.
    """

    run: Run
    events: List[Event]
    opportunities: List[Opportunity]
    log: List[LogEntry]


def read_run_detail(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[RunDetail]:
    """ Read a run with its events, opportunities, and change log.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The run's ID.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            detail (RunDetail | None):
                The run's details, or None when there is no such run.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        return None

    return RunDetail(
        run=run,
        # A run with no revisions has revision number 0, which has no
        # events.
        events=EventRepository(connection=connection).list_all(
            run_id=run_id,
            revision=run.current_revision
        ),
        opportunities=runs.get_opportunities(run_id=run_id),
        log=ChangeLogRepository(connection=connection).list_all(
            run_id=run_id
        )
    )


def read_run_history(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[Tuple[Run, List[Revision]]]:
    """ Read a run and its revisions together.

        Includes the run, which has the current revision number.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The run's ID.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            history (Tuple[Run, List[Revision]] | None):
                The run and its revisions, oldest first, or None when
                there is no such run.
    """

    run = RunRepository(connection=connection).get(run_id=run_id)

    if run is None:
        return None

    return (
        run,
        RevisionRepository(connection=connection).list_all(run_id=run_id)
    )


@dataclass(frozen=True)
class RunUncollected:
    """ The events in a run's date range that the run did not collect.

        Includes the current revision's event IDs, because an added
        event is still in the list of uncollected events.

        Attributes:
            uncollected (List[UncollectedEvent]):
                The uncollected events, earliest first.

            in_revision (FrozenSet[str]):
                The event IDs in the current revision.

            run (Run):
                The run's ID.
    """

    uncollected: List[UncollectedEvent]
    in_revision: FrozenSet[str]
    run: Run


def read_run_uncollected(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[RunUncollected]:
    """ Read a run's uncollected events.

        A run with no uncollected events returns an empty list.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The run's ID.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            read (RunUncollected | None):
                The uncollected events and the current revision's event
                IDs, or None when there is no such run.
    """

    run = RunRepository(connection=connection).get(run_id=run_id)

    if run is None:
        return None

    return RunUncollected(
        uncollected=UncollectedRepository(
            connection=connection
        ).list_all(run_id=run_id),
        in_revision=frozenset(
            event.id
            for event in EventRepository(connection=connection).list_all(
                run_id=run_id,
                revision=run.current_revision
            )
        ),
        run=run
    )


def read_run_sent(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[Tuple[List[SentShift], List[Opportunity]]]:
    """ Read the shifts a run created in Amplify, and the run's
        opportunities.

        The list of shifts is empty if the run has not created any.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The run's ID.

        Raises:
            UpstreamError:
                If the run or its record cannot be read.

        Returns:
            gathered (Tuple[List[SentShift], List[Opportunity]] | None):
                The sent shifts and the opportunities, or None when
                there is no such run.
    """

    runs = RunRepository(connection=connection)

    if runs.get(run_id=run_id) is None:
        return None

    return (
        SentShiftRepository(connection=connection).list_for_run(
            run_id=run_id
        ),
        runs.get_opportunities(run_id=run_id)
    )


def read_run_for_send(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[Tuple[List[Event], List[Opportunity]]]:
    """ Read a run's events and opportunities for a send.

        Reads the events in the current revision.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The run's ID.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            gathered (Tuple[List[Event], List[Opportunity]] | None):
                The events and the opportunities, or None if the run
                does not exist.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        return None

    return (
        EventRepository(connection=connection).list_all(
            run_id=run_id,
            revision=run.current_revision
        ),
        runs.get_opportunities(run_id=run_id)
    )


def changes_in_current(
        run: Run,
        revisions: Sequence[Revision]
) -> int:
    """ Return the number of changes in a run's current revision.

        Returns 0 for a run with no revisions.

        Args:
            run (Run):
                The run, which has its current revision's number.

            revisions (Sequence[Revision]):
                The run's revisions, from 'read_run_history'.

        Returns:
            changed (int):
                The number of changes in the current revision.
    """

    for revision in revisions:
        if revision.number == run.current_revision:
            return revision.change_count

    return 0
