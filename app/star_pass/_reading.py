#!/usr/bin/env python3
""" What to read to answer a question about a run.

    A question like "show me this run" is answered from four places:
    the run, the events of its current revision, the opportunities
    labelling them, and the log of what was done to it.  The read plan
    lives here, below the service and the command line, so both answer
    the question the same way.

    One connection per answer, not one per read: four reads on four
    connections would describe the run at four moments, and a caller
    would see events that had already been replaced beside a log that
    knew it.

    A run that is not there is reported as None rather than raised.
    The repository reports a value it cannot use and a missing run the
    same way, and only the caller knows which of those it asked for.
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
    """ Everything one read of a run gathered.

        Attributes:
            run (Run):
                The run itself.

            events (List[Event]):
                The current revision's events.

            opportunities (List[Opportunity]):
                Every opportunity the run resolved.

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
    """ Read a run and everything shown beside it.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            run_id (str):
                Run to read.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            detail (RunDetail | None):
                Everything about the run, or None when there is no
                such run.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        return None

    return RunDetail(
        run=run,
        # A run before its first revision reports revision 0, which
        # holds nothing and reads back as nothing.  No guard for it:
        # the answer is already the right one.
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

        The run is read as well as the revisions, and not only to know
        it exists: it is what says which revision is the current one.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            run_id (str):
                Run to read the history of.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            history (Tuple[Run, List[Revision]] | None):
                The run and its revisions oldest first, or None when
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
    """ What a run's window held that the run does not hold now.

        Two readings rather than one, because "does the run hold it"
        is not a property of the stored row.  A row stays after the
        event it describes is pulled in, so the revision is what says
        whether it is still missing -- and reading the two together is
        what keeps a caller from being told it may pull in something
        the run already has.

        Attributes:
            uncollected (List[UncollectedEvent]):
                Everything the collection left out, earliest first.

            in_revision (FrozenSet[str]):
                The identifiers the current revision holds.

            run (Run):
                The run the events belong to.
    """

    uncollected: List[UncollectedEvent]
    in_revision: FrozenSet[str]
    run: Run


def read_run_uncollected(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[RunUncollected]:
    """ Read what a run's window held and the run left out.

        The run is read to know it exists and to know which revision
        is being edited: a run that collected nothing and a run that
        is not there both hold no rows, and only one of them is a
        mistake the caller made.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            run_id (str):
                Run to read.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            read (RunUncollected | None):
                What the run left out and what its current revision
                holds, or None when there is no such run.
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
    """ Read the shifts a run created in Amplify, and its opportunities.

        The list of shifts is empty for a run that sent nothing.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            run_id (str):
                Run to read.

        Raises:
            UpstreamError:
                If the run or its record cannot be read.

        Returns:
            gathered (Tuple[List[SentShift], List[Opportunity]] | None):
                The sent record and the opportunities, or None when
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
    """ Read what a send would work from.

        The events of the current revision and the opportunities
        labelling them: a preview assembled from two moments could
        label a shift with a title that no longer belongs to it.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            run_id (str):
                Run to read.

        Raises:
            UpstreamError:
                If the run cannot be read.

        Returns:
            gathered (Tuple[List[Event], List[Opportunity]] | None):
                The events and the opportunities, or None when there
                is no such run.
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
    """ Return how much has been done to a run's current revision.

        A run with no revision yet has had nothing done to one, which
        is what a caller confirming against a count needs to hear
        rather than an absence.

        Args:
            run (Run):
                The run, which names its current revision.

            revisions (Sequence[Revision]):
                Its revisions, as 'read_run_history' returns them.

        Returns:
            changed (int):
                How many changes were made while the current revision
                has been the current one.
    """

    for revision in revisions:
        if revision.number == run.current_revision:
            return revision.change_count

    return 0
