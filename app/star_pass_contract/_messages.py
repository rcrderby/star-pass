#!/usr/bin/env python3
""" Messages for refused requests, and the checks that select them.

    The API service and the command line client's local mode both use
    these messages.

    Messages are safe to show to users.  They include only run and job
    IDs, and counts.

    This module also selects the message for each refusal.
"""

# Imports - Python Standard Library
from typing import Optional, Tuple

# Imports - Local
from star_pass._records import (
    IdempotencyRecord,
    Job,
    JOB_STATUS_INTERRUPTED,
    Run,
    RUN_STATUS_COLLECTING,
    RUN_STATUS_FAILED,
    RUN_STATUS_SENT,
    RUN_STATUSES_SENT
)
from star_pass._send import (  # noqa: F401
    blocked_message,
    finished_message
)

# Constants
# The results of checking a request that reuses an idempotency key.
REPLAY_ANSWERED = 'answered'
REPLAY_DIFFERENT = 'different'
REPLAY_RUNNING = 'running'
REPLAY_KINDS = (
    REPLAY_ANSWERED,
    REPLAY_DIFFERENT,
    REPLAY_RUNNING
)


def no_such_run(
        run_id: str
) -> str:
    """ Return the message for a missing run.

        Args:
            run_id (str):
                The run's ID.

        Returns:
            message (str):
                What to tell them.
    """

    return f'There is no run with the ID "{run_id}".'


def no_such_job(
        job_id: str
) -> str:
    """ Return the message for a missing job.

        Args:
            job_id (str):
                The job's ID.

        Returns:
            message (str):
                What to tell them.
    """

    return f'There is no job with the ID "{job_id}".'


def already_working(
        run_id: str,
        job_id: str
) -> str:
    """ Return the message for a run with an active job.

        Args:
            run_id (str):
                Run the caller asked about.

            job_id (str):
                The active job's ID.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Run "{run_id}" already has job "{job_id}" working on it. '
        'Wait for it to finish, or read the job to see how far it '
        'has got.'
    )


def already_sent(
        run_id: str
) -> str:
    """ Return what to say when a run has put shifts into Amplify.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Run ID {run_id} sent shifts to Amplify and may not be '
        'collected again. Start a new run to collect events.'
    )


def run_is_sent(
        run_id: str
) -> str:
    """ Return the message for a change to a run that sent shifts.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Run ID {run_id} sent shifts to Amplify and may not be '
        'changed. Start a new run to collect events.'
    )


def run_was_sent(
        run_id: str
) -> str:
    """ Return the message for sending a sent run again.

        The same message the send uses.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return finished_message(run_id=run_id)


def has_moved(
        run_id: str,
        changed: int,
        expected: int
) -> str:
    """ Return what to say when a run changed since the caller read it.

        Args:
            run_id (str):
                Run the caller asked about.

            changed (int):
                The run's current number of changes.

            expected (int):
                How many the caller was shown.

        Returns:
            message (str):
                What to tell them.
    """

    changes = 'change' if changed == 1 else 'changes'

    return (
        f'Run "{run_id}" has {changed} {changes}, not the '
        f'{expected} this request expected. It has been edited since '
        'the number you were shown was read. Read the run again and '
        'confirm against what it says now.'
    )


def collection_failed(
        run_id: str
) -> str:
    """ Return the message for a run whose collection failed.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'The event collection for run ID {run_id} was unsuccessful. '
        'Try collecting events from the same date range again.'
    )


def still_collecting(
        run_id: str
) -> str:
    """ Return what to say when a run has not finished being collected.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Run ID {run_id} is still collecting events. Wait for the '
        'collection to finish, then send the run again. If the service '
        'stopped during collection, resume the collection first.'
    )


def shift_count_moved(
        run_id: str,
        will_create: int,
        expected: int
) -> str:
    """ Return the message for a changed shift count.

        Args:
            run_id (str):
                Run the caller asked about.

            will_create (int):
                The number of shifts a send would create.

            expected (int):
                How many the caller was shown.

        Returns:
            message (str):
                What to tell them.
    """

    shifts = 'shift' if will_create == 1 else 'shifts'

    return (
        f'Sending run ID {run_id} would create {will_create} {shifts}, '
        f'not the {expected} shown in the preview. The run or Amplify '
        'changed after the preview loaded. Review the preview again and '
        'confirm before sending.'
    )


def why_not_change(
        run: Run
) -> Optional[str]:
    """ Return why a run's events cannot be changed, if they cannot.

        Refuses a run that sent shifts to Amplify, partly or fully.
        Both set 'sent_at'.

        Args:
            run (Run):
                The run to change.

        Returns:
            reason (str | None):
                What to tell them, or None when the run may change.
    """

    if run.sent_at is not None:
        return run_is_sent(run_id=run.id)

    return None


def why_not_send_run(
        run: Run
) -> Optional[str]:
    """ Return why a run cannot be sent, judged from the run alone.

        Refuses a run with an active job, a run that is collecting, a
        run whose collection failed, and a sent run.  A partly sent run
        may be sent, which creates its missing shifts.

        Does not read Amplify.

        Args:
            run (Run):
                The run being sent.

        Returns:
            reason (str | None):
                What to tell them, or None when the run may be sent.
    """

    if run.active_job_id is not None:
        return already_working(
            run_id=run.id,
            job_id=run.active_job_id
        )

    if run.status == RUN_STATUS_COLLECTING:
        return still_collecting(run_id=run.id)

    # A run whose first collection failed has no events to send.  A send
    # would set 'sent_at', and the run could not be deleted.
    if run.status == RUN_STATUS_FAILED:
        return collection_failed(run_id=run.id)

    # Sending again would recreate shifts deleted in Amplify.
    if run.status == RUN_STATUS_SENT:
        return run_was_sent(run_id=run.id)

    return None


def why_not_send(
        run: Run,
        blocking: int,
        will_create: int,
        expected: int
) -> Optional[str]:
    """ Return why a run cannot be sent, if it cannot.

        Makes the 'why_not_send_run' checks, then refuses a run with
        events that cannot become shifts, and a run whose shift count
        differs from the count the caller confirmed.

        Args:
            run (Run):
                The run being sent.

            blocking (int):
                How many of its events cannot become shifts.

            will_create (int):
                The number of shifts a send would create, without the
                shifts already in Amplify.

            expected (int):
                How many the caller was shown.

        Returns:
            reason (str | None):
                What to tell them, or None when the run may be sent.
    """

    refusal = why_not_send_run(run=run)

    if refusal is not None:
        return refusal

    if blocking:
        return blocked_message(blocking=blocking)

    if will_create != expected:
        return shift_count_moved(
            run_id=run.id,
            will_create=will_create,
            expected=expected
        )

    return None


def not_interrupted(
        job_id: str,
        status: str
) -> str:
    """ Return what to say when a job is not one that may be resumed.

        Args:
            job_id (str):
                Job the caller asked about.

            status (str):
                Where it is.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Job ID {job_id} is {status}. You may only resume an '
        'interrupted job.'
    )


def why_not_resume(
        job: Job,
        run: Run
) -> Optional[str]:
    """ Return why a job cannot be resumed, if it cannot.

        Refuses a job that is not interrupted, and then a run with an
        active job.

        Args:
            job (Job):
                The job being resumed.

            run (Run):
                The run it works on.

        Returns:
            reason (str | None):
                What to tell them, or None when the job may be
                resumed.
    """

    if job.status != JOB_STATUS_INTERRUPTED:
        return not_interrupted(job_id=job.id, status=job.status)

    if run.active_job_id is not None:
        return already_working(
            run_id=run.id,
            job_id=run.active_job_id
        )

    return None


def key_used_differently(
        run_id: str
) -> str:
    """ Return what to say when a key was reused for another request.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'This request does not match the earlier send of run ID '
        f'{run_id} with the same key. Send again with a new key.'
    )


def send_in_flight(
        run_id: str
) -> str:
    """ Return the message for a first request that has not finished.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'A send of run ID {run_id} is already in progress. Try again '
        'when the send completes.'
    )


def replay(
        record: IdempotencyRecord,
        run_id: str,
        fingerprint: str
) -> Tuple[str, Optional[str]]:
    """ Check a request that reuses an idempotency key.

        Refuses a key used for a different request, and a key whose
        first request has not finished.  Otherwise, returns the first
        response.

        Args:
            record (IdempotencyRecord):
                The key's record.

            run_id (str):
                The request's run.  A key used for a different run is
                refused.

            fingerprint (str):
                The request's fingerprint.

        Returns:
            classified (Tuple[str, str | None]):
                One of 'REPLAY_KINDS', and the message for a refusal.
                The message is None when the first response is returned.
    """

    if record.run_id != run_id or record.fingerprint != fingerprint:
        return REPLAY_DIFFERENT, key_used_differently(run_id=record.run_id)

    if record.status_code is None:
        return REPLAY_RUNNING, send_in_flight(run_id=record.run_id)

    return REPLAY_ANSWERED, None


def sent_and_kept(
        run_id: str
) -> str:
    """ Return what to say when a run that sent may not be deleted.

        Args:
            run_id (str):
                Run the caller asked about.

        Returns:
            message (str):
                What to tell them.
    """

    return (
        f'Run ID {run_id} sent shifts to Amplify. You may delete runs '
        'that have not been sent to Amplify.'
    )


def why_not_delete(
        run: Run
) -> Optional[str]:
    """ Return why a run cannot be deleted, if it cannot.

        Refuses a run with an active job, and a run that sent shifts to
        Amplify.

        Checks 'sent_at', which is set for both sent and partly sent
        runs.

        Checks for an active job first, because that refusal is
        temporary.

        Args:
            run (Run):
                The run to delete.

        Returns:
            reason (str | None):
                The message, or None when the run may be deleted.
    """

    if run.active_job_id is not None:
        return already_working(
            run_id=run.id,
            job_id=run.active_job_id
        )

    if run.sent_at is not None:
        return sent_and_kept(run_id=run.id)

    return None


def why_not_recollect(
        run: Run,
        changed: int,
        expected: int
) -> Optional[str]:
    """ Return why a run cannot be collected again, if it cannot.

        Refuses a run with an active job, a run that sent shifts to
        Amplify, and a run whose change count differs from the count the
        caller confirmed.

        Checks for an active job first, because that refusal is
        temporary.

        Args:
            run (Run):
                The run being collected again.

            changed (int):
                The number of changes in its current revision.

            expected (int):
                How many the caller was shown.

        Returns:
            reason (str | None):
                What to tell them, or None when the run may be
                collected again.
    """

    if run.active_job_id is not None:
        return already_working(
            run_id=run.id,
            job_id=run.active_job_id
        )

    if run.status in RUN_STATUSES_SENT:
        return already_sent(run_id=run.id)

    if changed != expected:
        return has_moved(
            run_id=run.id,
            changed=changed,
            expected=expected
        )

    return None
