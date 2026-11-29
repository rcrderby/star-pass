#!/usr/bin/env python3
""" Changing the events in a run's current revision.

    An edit finishes during its request and does not start a job. Edits
    require an idempotency key, because a repeated edit can change an
    event again.

    'star_pass_contract._deciding' performs the edit.

    Adding an event does not require a key, because an event that is
    already in the revision is refused.
"""

# Imports - Python Standard Library
import sqlite3

# Imports - Third-Party
from fastapi import APIRouter, Header, Path, status

# Imports - Local
from star_pass._adding import add_event as pull_in
from star_pass._repository import EventRepository, RunRepository
from star_pass_contract import (
    AddEventRequest,
    edited,
    EditRequest,
    EditView,
    IDEMPOTENCY_KEY_HEADER,
    to_edit_view,
    why_not_change,
    WriteRefusals
)
from . import _defaults
from ._problems import conflict, unprocessable
from ._runs import missing_run
from ._security import Principal, requires, SCOPE_RUNS_WRITE
from ._storage import in_the_database

router = APIRouter(tags=[_defaults.API_TAG_RUNS])

# The exceptions for refused writes.
REFUSALS = WriteRefusals(
    missing=missing_run,
    conflict=conflict,
    refuse=unprocessable
)


@router.patch(
    '/runs/{run_id}/events',
    status_code=status.HTTP_200_OK,
    summary="Edit events in a run's current revision",
    description=(
        'Applies one user action as a list of operations. An operation '
        'may set a category, a shift start or end time, or a volunteer '
        'count. It may also move shift times, reset volunteer counts, '
        "remove an opportunity, remove events, or undo an event's "
        'changes.\n\n'
        'An action on more than one event is one request. Each operation '
        'is one change log entry. The operations apply in order, and each '
        'operation uses the result of the one before it.\n\n'
        '**The service applies all of the operations or none of them.** '
        'If an operation would leave an event unable to become a correct '
        'shift, the service refuses the request and writes no changes.\n\n'
        '`set_start` and `set_end` set the **shift** times sent to '
        "Amplify. `undo` restores an event's collected opportunity, shift "
        'times, and volunteer count.\n\n'
        '**You may not edit a run that sent shifts to Amplify**, partly '
        'or fully. Start a new run instead.\n\n'
        'Requires an `Idempotency-Key` header. A retry with the same key '
        'and operations receives the original response. A request with '
        'the same key and different operations is refused.'
    ),
    response_model=EditView
)
async def edit_events(
        asked: EditRequest,
        run_id: str = Path(
            description="The run's ID."
        ),
        idempotency_key: str = Header(
            alias=IDEMPOTENCY_KEY_HEADER,
            min_length=1,
            description=(
                'A unique value for this action. To retry the action, use '
                'the same value. For a new action, use a new value.'
            )
        ),
        principal: Principal = requires(SCOPE_RUNS_WRITE)
) -> EditView:
    """ Apply one action's operations to a run's current revision.

        Args:
            asked (EditRequest):
                The edit request.

            run_id (str):
                Identifier of the run to edit.

            idempotency_key (str):
                The idempotency key.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run, 409 when an operation is
                refused or the run sent shifts, and 422 when the key was
                used for a different request.

        Returns:
            edited (EditView):
                The revision and its new change log entries.
    """

    return EditView.model_validate(
        await in_the_database(
            lambda connection: edited(
                connection=connection,
                run_id=run_id,
                asked=asked,
                key=idempotency_key,
                principal_id=principal.id,
                refusals=REFUSALS
            )
        )
    )


def _pulled_in(
        connection: sqlite3.Connection,
        run_id: str,
        uncollected_id: str,
        principal_id: str
) -> EditView:
    """ Pull an event in and return the revision it joined.

        Returns every event in the revision, because a new event can
        change values for other events.

        Args:
            connection (sqlite3.Connection):
                Connection to write on.

            run_id (str):
                Run whose current revision to add to.

            uncollected_id (str):
                The event to pull in.

            principal_id (str):
                Who added the event.

        Raises:
            HTTPException:
                404 when there is no such run, 409 when the run has
                sent shifts to Amplify.

            ValidationError:
                If the event may not be pulled into this run.

            UpstreamError:
                If an opportunity it names cannot be read.

        Returns:
            added (EditView):
                The revision and its new change log entries.
    """

    # Refuse a sent run before reading the event or Amplify.
    before = RunRepository(connection=connection).get(run_id=run_id)

    if before is None:
        raise missing_run(run_id=run_id)

    refusal = why_not_change(run=before)

    if refusal is not None:
        raise conflict(detail=refusal)

    added = pull_in(
        connection=connection,
        run_id=run_id,
        event_id=uncollected_id,
        principal_id=principal_id
    )

    if added is None:
        raise missing_run(run_id=run_id)

    _, entry = added
    runs = RunRepository(connection=connection)
    run = runs.get(run_id=run_id)

    # Read the run for its calendar.
    if run is None:
        raise missing_run(run_id=run_id)

    return to_edit_view(
        events=EventRepository(connection=connection).list_all(
            run_id=run_id,
            revision=entry.revision
        ),
        entries=[entry],
        calendar=run.calendar
    )


@router.post(
    '/runs/{run_id}/events',
    status_code=status.HTTP_201_CREATED,
    summary='Add an uncollected event to a run',
    description=(
        "Adds an uncollected event to the run's current revision, by its "
        "ID in the run's uncollected list.\n\n"
        '**You may only add an event with the `search` reason**, which '
        'means it did not match a search term. You may not add events '
        'excluded by title, all-day events, or untitled events. You also '
        'may not add an event that is already in the revision, or add an '
        'event to a run that sent shifts to Amplify, partly or fully.\n\n'
        'The event gets its category and shift times in the same way as a '
        'collected event, and is marked as manually added. Reverting to '
        'revision 1 removes the event, and you may then add it again.\n\n'
        "If the run does not have the title of the event's Amplify "
        'opportunity, the service reads it from Amplify.\n\n'
        'Returns the current revision.'
    ),
    response_model=EditView
)
async def add_event(
        asked: AddEventRequest,
        run_id: str = Path(
            description="The run's ID."
        ),
        principal: Principal = requires(SCOPE_RUNS_WRITE)
) -> EditView:
    """ Pull one of a run's uncollected events into its revision.

        Args:
            asked (AddEventRequest):
                Which event to pull in.

            run_id (str):
                Identifier of the run to add to.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run.

            ValidationError:
                If the event cannot be added.  The response is a 422.

            UpstreamError:
                If an opportunity it names cannot be read.

        Returns:
            added (EditView):
                The revision and its new change log entries.
    """

    return await in_the_database(
        lambda connection: _pulled_in(
            connection=connection,
            run_id=run_id,
            uncollected_id=asked.uncollected_id,
            principal_id=principal.id
        )
    )
