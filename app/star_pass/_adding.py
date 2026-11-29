#!/usr/bin/env python3
""" Pulling into a run an event the search missed.

    Adds a stored uncollected event to a revision.  Adds only an event
    with the 'search' reason, because events with other reasons cannot
    create correct shifts.

    Uses '_building', as a collection does.

    Does not delete the uncollected event.  Reverting to the first
    revision removes the added event.

    Reads an opportunity from Amplify if the run does not have it.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import replace
from datetime import datetime
from typing import Dict, List, Optional, Tuple

# Imports - Local
from ._building import event_from, opportunity_read
from ._database import transaction
from ._exceptions import ValidationError
from ._helpers import Helpers
from ._logging import get_logger
from ._records import (
    Event,
    EventRole,
    LOG_ADDED,
    LogEntry,
    Opportunity,
    Run,
    UncollectedEvent,
    UNCOLLECTED_SEARCH
)
from ._repository import (
    ChangeLogRepository,
    EventRepository,
    RunRepository,
    UncollectedRepository
)
from ._shift_timing import role_timings

# Module logger
logger = get_logger(__name__)


def _refuse(
        message: str
) -> ValidationError:
    """ Return the error for an event that cannot be added.

        Logs the error.

        Args:
            message (str):
                The message.

        Returns:
            error (ValidationError):
                The failure to raise.
    """

    logger.error(message)

    return ValidationError(message)


def _addable(
        uncollected: Optional[UncollectedEvent],
        run_id: str,
        event_id: str
) -> UncollectedEvent:
    """ Return the uncollected event, or raise an error if it cannot be
        added.

        Args:
            uncollected (UncollectedEvent | None):
                The uncollected event, if there is one.

            run_id (str):
                Run being added to, for the message.

            event_id (str):
                The event's ID, for the message.

        Raises:
            ValidationError:
                If there is no such event, or it cannot be added.

        Returns:
            uncollected (UncollectedEvent):
                The row to build an event from.
    """

    if uncollected is None:
        raise _refuse(
            f'Run ID {run_id} has no uncollected event "{event_id}". '
            'You may only add events that were not collected.'
        )

    if uncollected.reason != UNCOLLECTED_SEARCH:
        raise _refuse(
            f'You may not add "{event_id}" to run ID {run_id} because its '
            f'reason is "{uncollected.reason}". You may only add events '
            'that do not match a search term.'
        )

    if not uncollected.title:
        raise _refuse(
            f'"{event_id}" has no title. Events with no title cannot be '
            'matched to an opportunity.'
        )

    return uncollected


def _moments(
        uncollected: UncollectedEvent
) -> Tuple[datetime, datetime]:
    """ Return an uncollected event's start and end times.

        Returns times with no time zone, because the stored times are
        already in the calendar's time zone.

        Args:
            uncollected (UncollectedEvent):
                The row to read.

        Raises:
            ValidationError:
                If the date or a time is missing or invalid.

        Returns:
            moments (Tuple[datetime, datetime]):
                When the event starts and ends.
    """

    if not (
        uncollected.date
        and uncollected.calendar_start
        and uncollected.calendar_end
    ):
        raise _refuse(
            f'"{uncollected.id}" does not have a date with a start and '
            'end time. Correct the event in the League Calendar, then '
            'collect the run again.'
        )

    return (
        datetime.fromisoformat(
            f'{uncollected.date}T{uncollected.calendar_start}'
        ),
        datetime.fromisoformat(
            f'{uncollected.date}T{uncollected.calendar_end}'
        )
    )


def _opportunities_for(
        roles: List[EventRole],
        held: Dict[str, Opportunity],
        helpers: Helpers
) -> List[Opportunity]:
    """ Return the opportunities the run has to gain, if any.

        Reads only the opportunities that the run does not have.

        Does not compare timing, because each role has its own.

        Args:
            roles (List[EventRole]):
                The event's roles.

            held (Dict[str, Opportunity]):
                The run's opportunities, by need ID.

            helpers (Helpers):
                Sends the requests to Amplify.

        Raises:
            UpstreamError:
                If an opportunity cannot be read.

        Returns:
            gained (List[Opportunity]):
                The opportunities to add to the run.
    """

    return [
        opportunity_read(helpers=helpers, need_id=role.need_id)
        for role in roles
        if role.need_id not in held
    ]


def _built(
        run: Run,
        uncollected: UncollectedEvent,
        held: Dict[str, Opportunity]
) -> Tuple[Event, List[Opportunity]]:
    """ Return what the row becomes and what the run gains for it.

        Uses the title's category for the roles, the shift times, and
        the opportunities.

        Args:
            run (Run):
                The run, which has the calendar to use for the match.

            uncollected (UncollectedEvent):
                The uncollected event, which can be added.

            held (Dict[str, Opportunity]):
                The run's opportunities, by need ID.

        Raises:
            ValidationError:
                If the event cannot create a correct shift.

            UpstreamError:
                If an opportunity it names cannot be read.

        Returns:
            built (Tuple[Event, List[Opportunity]]):
                The event, and the opportunities to add to the run.
    """

    helpers = Helpers()
    matched = helpers.match_shift_info(
        gcal_name=run.calendar,
        need_name=uncollected.title
    )
    start, end = _moments(uncollected=uncollected)

    return (
        # Use the stored note.  Adding an event does not read the
        # calendar.
        replace(
            event_from(
                identifier=uncollected.id,
                title=uncollected.title,
                start=start,
                end=end,
                matched=matched,
                added_by_hand=True
            ),
            calendar_note=uncollected.calendar_note
        ),
        _opportunities_for(
            roles=role_timings(
                matched=matched,
                title=uncollected.title
            ),
            held=held,
            helpers=helpers
        )
    )


def add_event(
        connection: sqlite3.Connection,
        run_id: str,
        event_id: str,
        principal_id: str
) -> Optional[Tuple[Event, LogEntry]]:
    """ Add an uncollected event to a run's current revision.

        Args:
            connection (sqlite3.Connection):
                Connection to write on.

            run_id (str):
                Run whose current revision to add to.

            event_id (str):
                The event's calendar ID.

            principal_id (str):
                Who added the event.

        Raises:
            ValidationError:
                If the run has no revisions, there is no such event, the
                event cannot be added, or it is already in the revision.

            UpstreamError:
                If an opportunity the event names cannot be read.

        Returns:
            added (Tuple[Event, LogEntry] | None):
                The added event and its change log entry, or None when
                there is no such run.
    """

    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    if run is None:
        return None

    revision = run.current_revision

    if revision == 0:
        raise _refuse(
            f'Run ID {run_id} has no revision to add an event to. '
            'Collect events first.'
        )

    events = EventRepository(connection=connection)

    if events.get(
        run_id=run_id,
        revision=revision,
        event_id=event_id
    ) is not None:
        raise _refuse(
            f'"{event_id}" is already in revision {revision} of run ID '
            f'{run_id}.'
        )

    uncollected = _addable(
        uncollected=UncollectedRepository(connection=connection).get(
            run_id=run_id,
            event_id=event_id
        ),
        run_id=run_id,
        event_id=event_id
    )
    held = {
        opportunity.need_id: opportunity
        for opportunity in runs.get_opportunities(run_id=run_id)
    }
    event, gained = _built(
        run=run,
        uncollected=uncollected,
        held=held
    )

    with transaction(connection=connection):
        events.add(
            run_id=run_id,
            revision=revision,
            event=event
        )

        if gained:
            runs.set_opportunities(
                run_id=run_id,
                opportunities=list(held.values()) + gained
            )

        entry = ChangeLogRepository(connection=connection).add(
            run_id=run_id,
            revision=revision,
            principal_id=principal_id,
            recorded=LogEntry(
                action=LOG_ADDED,
                subject=uncollected.title
            )
        )

    message = (
        f'Added "{uncollected.id}" to revision {revision} of run ID {run_id}'
    )
    logger.info(message)

    return event, entry
