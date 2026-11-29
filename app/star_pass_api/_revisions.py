#!/usr/bin/env python3
""" The numbered versions of a run's events, and moving between them.

    Endpoints to list, seal, and revert revisions.

    Sealing and reverting each add a revision, and do not change or
    delete earlier revisions.

    Both require an idempotency key, because each request adds a
    revision.

    'star_pass_contract._deciding' performs both writes.
"""

# Imports - Python Standard Library
from typing import List

# Imports - Third-Party
from fastapi import APIRouter, Header, Path, status

# Imports - Local
from star_pass._reading import read_run_history
from star_pass_contract import (
    IDEMPOTENCY_KEY_HEADER,
    reverted,
    RevisionView,
    RunDetailView,
    sealed,
    to_revision_views
)
from . import _defaults
from ._runs import missing_run, REFUSALS
from ._security import (
    Principal,
    requires,
    SCOPE_RUNS_READ,
    SCOPE_RUNS_WRITE
)
from ._storage import in_the_database

router = APIRouter(tags=[_defaults.API_TAG_RUNS])


@router.get(
    '/runs/{run_id}/revisions',
    summary="List a run's revisions",
    description=(
        "All of the run's revisions, oldest to newest, with the number of "
        'changes made while each revision was current.\n\n'
        'You may only edit the current revision. Saving a revision, '
        'reverting to one, or collecting a run again adds a new revision.'
    ),
    response_model=List[RevisionView]
)
async def list_revisions(
        run_id: str = Path(
            description="The run's ID."
        ),
        principal: Principal = requires(SCOPE_RUNS_READ)
) -> List[RevisionView]:
    """ Return a run's revisions.

        Args:
            run_id (str):
                Identifier of the run to read the history of.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run.  A run with no revisions
                returns an empty list.

        Returns:
            revisions (List[RevisionView]):
                Every revision of the run, oldest first.
    """

    del principal

    history = await in_the_database(
        lambda connection: read_run_history(
            connection=connection,
            run_id=run_id
        )
    )

    if history is None:
        raise missing_run(run_id=run_id)

    run, revisions = history

    return to_revision_views(run=run, revisions=revisions)


@router.post(
    '/runs/{run_id}/revisions',
    status_code=status.HTTP_201_CREATED,
    summary='Save the current revision',
    description=(
        'Saves the current revision, and adds a new revision that copies '
        'it. You may edit the new revision. The saved revision does not '
        'change, and you may revert to it later.\n\n'
        'You may not save a revision of a run with no collected events, '
        'or of a run that sent shifts to Amplify.\n\n'
        'Requires an `Idempotency-Key` header. A request with a key that '
        'this run has already used is a retry, and receives the original '
        'response.'
    ),
    response_model=RevisionView
)
async def seal_revision(
        run_id: str = Path(
            description="The run's ID."
        ),
        idempotency_key: str = Header(
            alias=IDEMPOTENCY_KEY_HEADER,
            min_length=1,
            description=(
                'A unique value for this save. To retry the save, use the '
                'same value. For a new save, use a new value.'
            )
        ),
        principal: Principal = requires(SCOPE_RUNS_WRITE)
) -> RevisionView:
    """ Seal the revision a run is working in and open the next one.

        Args:
            run_id (str):
                Identifier of the run to seal.

            idempotency_key (str):
                The idempotency key.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run, 409 when the run has no
                events to seal or sent shifts, and 422 when the key was
                used for a different request.

        Returns:
            opened (RevisionView):
                The revision now being worked in.
    """

    return RevisionView.model_validate(
        await in_the_database(
            lambda connection: sealed(
                connection=connection,
                run_id=run_id,
                key=idempotency_key,
                principal_id=principal.id,
                refusals=REFUSALS
            )
        )
    )


@router.post(
    '/runs/{run_id}/revisions/{number}/revert',
    summary='Revert to an earlier revision',
    description=(
        'Adds a new revision that copies an earlier one. You may edit the '
        'new revision.\n\n'
        'Reverting does not change any other revision. To undo a revert, '
        'revert to the revision that was current before it.\n\n'
        'Reverting to revision 1 removes manually added events, and you '
        'may then add them again.\n\n'
        'You may not revert a run that sent shifts to Amplify.\n\n'
        'Returns the full run.\n\n'
        'Requires an `Idempotency-Key` header. A retry with the same key '
        'and revision number receives the original response. A request '
        'with the same key and a different revision number is refused.'
    ),
    response_model=RunDetailView
)
async def revert_revision(
        run_id: str = Path(
            description="The run's ID."
        ),
        number: int = Path(
            ge=1,
            description=(
                'The number of the revision to copy.'
            )
        ),
        idempotency_key: str = Header(
            alias=IDEMPOTENCY_KEY_HEADER,
            min_length=1,
            description=(
                'A unique value for this revert. To retry the revert, use '
                'the same value. For a new revert, use a new value.'
            )
        ),
        principal: Principal = requires(SCOPE_RUNS_WRITE)
) -> RunDetailView:
    """ Restore the events of an earlier revision.

        Args:
            run_id (str):
                The run's ID.

            number (int):
                Which revision to go back to the contents of.

            idempotency_key (str):
                The idempotency key.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run, 409 when there is no such
                revision or the run sent shifts, and 422 when the key
                was used for a different request.

        Returns:
            run (RunDetailView):
                The run.
    """

    return RunDetailView.model_validate(
        await in_the_database(
            lambda connection: reverted(
                connection=connection,
                run_id=run_id,
                number=number,
                key=idempotency_key,
                principal_id=principal.id,
                refusals=REFUSALS
            )
        )
    )
