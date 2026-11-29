#!/usr/bin/env python3
""" Decisions and writes shared by the API and the local client.

    Decides whether a run may be sent, and carries out keyed writes.

    The API service and the command line client's local mode both use
    these functions, so they make the same decisions.

    Each caller supplies its own exceptions and status codes.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

# Imports - Local
from star_pass._editing import edit
from star_pass._exceptions import ValidationError
from star_pass._opportunities import shifts_in_amplify
from star_pass._reading import read_run_detail, read_run_for_send
from star_pass._revising import revert, seal
from star_pass._records import (
    IdempotencyRecord,
    Job,
    OPERATION_EDIT,
    OPERATION_REVERT,
    OPERATION_SEAL,
    Run
)
from star_pass._repository import (
    IdempotencyRepository,
    JobRepository,
    RunRepository
)
from ._requests import EditRequest
from ._messages import (
    replay,
    REPLAY_DIFFERENT,
    REPLAY_RUNNING,
    why_not_change,
    why_not_resume,
    why_not_send,
    why_not_send_run
)
from ._views import (
    previewed,
    to_detail_view,
    to_edit_view,
    to_operations,
    to_revision_views
)

# Constants
# The status code for an edit.
EDIT_STATUS_CODE = 200

# The status code for a saved revision.
SEAL_STATUS_CODE = 201

# The status code for a revert, which returns the run.
REVERT_STATUS_CODE = 200


@dataclass(frozen=True)
class WriteRefusals:
    """ The exceptions a caller raises to refuse a keyed write.

        Attributes:
            missing (Callable):
                A function to call with 'run_id' when the run does not
                exist.

            conflict (Callable):
                Called with 'detail' when the write is refused.

            refuse (Callable):
                Called with 'detail' when the key was used for a
                different request.
    """

    missing: Callable[..., Exception]
    conflict: Callable[..., Exception]
    refuse: Callable[..., Exception]


def sendable(
        connection: sqlite3.Connection,
        run_id: str,
        expected: int
) -> Optional[Tuple[Run, Optional[str]]]:
    """ Read a run, and check whether it may be sent.

        Checks the run before a send job starts. The send also checks
        each opportunity before it writes to it.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            run_id (str):
                The ID of the run to send.

            expected (int):
                The number of shifts in the caller's preview.

        Raises:
            UpstreamError:
                If an opportunity cannot be read.

        Returns:
            found (Tuple[Run, str | None] | None):
                The run and the reason it may not be sent, or None when
                the run does not exist.
    """

    run = RunRepository(connection=connection).get(run_id=run_id)
    gathered = read_run_for_send(connection=connection, run_id=run_id)

    if run is None or gathered is None:
        return None

    # Check the run before reading Amplify.
    refusal = why_not_send_run(run=run)

    if refusal is not None:
        return run, refusal

    events, opportunities = gathered
    result = previewed(
        events=events,
        opportunities=opportunities,
        existing=shifts_in_amplify(events=events)
    )

    return run, why_not_send(
        run=run,
        blocking=result.blocking_events,
        will_create=result.will_create,
        expected=expected
    )


def resumable(
        connection: sqlite3.Connection,
        job_id: str
) -> Optional[Tuple[Job, Optional[str]]]:
    """ Read a job, and check whether it may be resumed.

        Reads the job's run to check for another active job.

        Args:
            connection (sqlite3.Connection):
                The database connection to read from.

            job_id (str):
                The job's ID.

        Raises:
            UpstreamError:
                If the job cannot be read.

        Returns:
            found (Tuple[Job, str | None] | None):
                The job and the reason it may not be resumed, or None
                when the job does not exist.
    """

    job = JobRepository(connection=connection).get(job_id=job_id)

    if job is None:
        return None

    run = RunRepository(connection=connection).get(run_id=job.run_id)

    if run is None:
        return None

    return job, why_not_resume(job=job, run=run)


def replayed(
        record: IdempotencyRecord,
        run_id: str,
        fingerprint: str,
        refuse: Callable[[str], Exception],
        conflict: Callable[[str], Exception]
) -> Dict[str, Any]:
    """ Return the first response for a used key, or refuse the request.

        Each caller supplies the exceptions for the two refusals.

        Args:
            record (IdempotencyRecord):
                The key's record.

            run_id (str):
                The run's ID.

            fingerprint (str):
                The request's fingerprint.

            refuse (Callable[[str], Exception]):
                The exception for a key used for a different request.

            conflict (Callable[[str], Exception]):
                The exception for a first request that has not finished.

        Raises:
            Exception:
                The value that the caller provided.

        Returns:
            answer (Dict[str, Any]):
                The first request's response.
    """

    kind, reason = replay(
        record=record,
        run_id=run_id,
        fingerprint=fingerprint
    )

    if kind == REPLAY_DIFFERENT:
        raise refuse(reason)

    if kind == REPLAY_RUNNING:
        raise conflict(reason)

    return record.response


@dataclass(frozen=True)
class KeyedWrite:
    """ A keyed write, and the function that performs it.

        Attributes:
            operation (str):
                Which write, one of 'IDEMPOTENT_OPERATIONS'. Each
                operation has its own keys.

            fingerprint (str):
                Identifies the request's content. A request that reuses
                the key with a different fingerprint is refused.

            status_code (int):
                The status code to record with the response.

            carry_out (Callable):
                Called with the connection after the key is claimed.
                Returns the response, or None when there is no such run.
    """

    operation: str
    fingerprint: str
    status_code: int
    carry_out: Callable[[sqlite3.Connection], Optional[Dict[str, Any]]]


def keyed_write(
        connection: sqlite3.Connection,
        run_id: str,
        key: str,
        principal_id: str,
        *,
        write: KeyedWrite,
        refusals: WriteRefusals
) -> Dict[str, Any]:
    """ Claim the key, perform the write, and record the response.

        Check the run, claim the key, write, and then record the
        response, in that order. Claiming the key before the write
        stops a retry from writing twice.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run's ID.

            key (str):
                The idempotency key.

            principal_id (str):
                Who made the request.

            write (KeyedWrite):
                The write to perform.

            refusals (WriteRefusals):
                The exceptions the caller raises.

        Raises:
            The exceptions in 'refusals', when there is no such run, the
            write is refused, or the key was used for a different
            request.

        Returns:
            answer (Dict[str, Any]):
                The response, in the API's format.
    """

    # Check the run before claiming the key. Claiming a key for a
    # missing run violates a foreign key.
    run = RunRepository(connection=connection).get(run_id=run_id)

    if run is None:
        raise refusals.missing(run_id=run_id)

    # Refuse a sent run before claiming the key, so that a refusal
    # does not use the key.
    refusal = why_not_change(run=run)

    if refusal is not None:
        raise refusals.conflict(detail=refusal)

    # 'claimed' is the key's record, or None for a new key.
    keys = IdempotencyRepository(connection=connection)
    claimed = keys.reserve(
        operation=write.operation,
        run_id=run_id,
        key=key,
        principal_id=principal_id,
        fingerprint=write.fingerprint
    )

    if claimed is not None:
        return replayed(
            record=claimed,
            run_id=run_id,
            fingerprint=write.fingerprint,
            refuse=refusals.refuse,
            conflict=refusals.conflict
        )

    try:
        answer = write.carry_out(connection)

    except ValidationError as error:
        # Keep the key claimed, so that a retry of the failed request
        # does not run as a new request.
        raise refusals.conflict(detail=str(error)) from error

    if answer is None:
        raise refusals.missing(run_id=run_id)

    keys.complete(
        operation=write.operation,
        key=key,
        status_code=write.status_code,
        response=answer
    )

    return answer


def edited(
        connection: sqlite3.Connection,
        run_id: str,
        asked: EditRequest,
        key: str,
        principal_id: str,
        *,
        refusals: WriteRefusals
) -> Dict[str, Any]:
    """ Edit a run's current revision.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The ID of the run to edit.

            asked (EditRequest):
                The edit request.

            key (str):
                The idempotency key.

            principal_id (str):
                The ID of the user who made the change.

            refusals (WriteRefusals):
                The exceptions the caller raises.

        Raises:
            The exceptions in 'refusals', when there is no such run, an
            operation is refused, or the key was used for a different
            request.

        Returns:
            answer (Dict[str, Any]):
                The edited revision and its new change log entries, in
                the API's format.
    """

    def apply_the_edit(
            open_connection: sqlite3.Connection
    ) -> Optional[Dict[str, Any]]:
        """ Edit a run, and return its current revision. """
        runs = RunRepository(connection=open_connection)
        run = runs.get(run_id=run_id)
        result = edit(
            connection=open_connection,
            run_id=run_id,
            operations=to_operations(asked=asked),
            principal_id=principal_id
        )

        if run is None or result is None:
            return None

        events, entries = result

        return to_edit_view(
            events=events,
            entries=entries,
            calendar=run.calendar
        ).model_dump(by_alias=True, mode='json')

    return keyed_write(
        connection=connection,
        run_id=run_id,
        key=key,
        principal_id=principal_id,
        write=KeyedWrite(
            operation=OPERATION_EDIT,
            fingerprint=asked.fingerprint(),
            status_code=EDIT_STATUS_CODE,
            carry_out=apply_the_edit
        ),
        refusals=refusals
    )


def sealed(
        connection: sqlite3.Connection,
        run_id: str,
        key: str,
        principal_id: str,
        *,
        refusals: WriteRefusals
) -> Dict[str, Any]:
    """ Save the current revision, and add one that copies it.

        The fingerprint is the operation name, because the request has
        no other content.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The ID of the run to save a revision of.

            key (str):
                The idempotency key.

            principal_id (str):
                The ID of the user who saved the revision.

            refusals (WriteRefusals):
                The exceptions the caller raises.

        Raises:
            The exceptions in 'refusals', when there is no such run, the
            run has no events to save, or the key was used for a
            different request.

        Returns:
            answer (Dict[str, Any]):
                The new current revision, in the API's format.
    """

    def seal_the_revision(
            open_connection: sqlite3.Connection
    ) -> Optional[Dict[str, Any]]:
        """ Save the current revision, and return the new one. """
        opened = seal(connection=open_connection, run_id=run_id)

        if opened is None:
            return None

        run = RunRepository(connection=open_connection).get(run_id=run_id)

        return to_revision_views(
            run=run,
            revisions=[opened]
        )[0].model_dump(by_alias=True, mode='json')

    return keyed_write(
        connection=connection,
        run_id=run_id,
        key=key,
        principal_id=principal_id,
        write=KeyedWrite(
            operation=OPERATION_SEAL,
            fingerprint=OPERATION_SEAL,
            status_code=SEAL_STATUS_CODE,
            carry_out=seal_the_revision
        ),
        refusals=refusals
    )


def reverted(
        connection: sqlite3.Connection,
        run_id: str,
        number: int,
        key: str,
        principal_id: str,
        *,
        refusals: WriteRefusals
) -> Dict[str, Any]:
    """ Restore the events of an earlier revision.

        The fingerprint is the revision number, so a key cannot be
        reused to revert to a different revision.

        Returns the full run, because a revert can change every event.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run to revert.

            number (int):
                The number of the revision to copy.

            key (str):
                The idempotency key.

            principal_id (str):
                The ID of the user who reverted the run.

            refusals (WriteRefusals):
                The exceptions the caller raises.

        Raises:
            The exceptions in 'refusals', when there is no such run or
            revision, or the key was used for a different request.

        Returns:
            answer (Dict[str, Any]):
                The run, in the API's format.
    """

    def revert_the_run(
            open_connection: sqlite3.Connection
    ) -> Optional[Dict[str, Any]]:
        """ Revert the run and return it. """
        if revert(
            connection=open_connection,
            run_id=run_id,
            number=number
        ) is None:
            return None

        return to_detail_view(
            detail=read_run_detail(
                connection=open_connection,
                run_id=run_id
            )
        ).model_dump(by_alias=True, mode='json')

    return keyed_write(
        connection=connection,
        run_id=run_id,
        key=key,
        principal_id=principal_id,
        write=KeyedWrite(
            operation=OPERATION_REVERT,
            fingerprint=str(number),
            status_code=REVERT_STATUS_CODE,
            carry_out=revert_the_run
        ),
        refusals=refusals
    )
