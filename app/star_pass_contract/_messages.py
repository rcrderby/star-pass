#!/usr/bin/env python3
""" What a caller is told when what they asked for is not there.

    Here rather than in the routes because both things that speak the
    contract have to say it the same way.  The service answers a
    missing run with a problem document and the command line client
    answers it from the same database in the same process; a
    caller reading one message in one mode and another in the other
    would be reading a difference between the modes, which is the
    thing Step 5 exists to rule out.

    Written for a person and safe to show: an identifier the caller
    supplied, and nothing else.

    Choosing between them lives here too, for the same reason.  Two
    halves that each decided which refusal applied could refuse
    different things about one run, which is a difference between the
    modes that no comparison of messages would find.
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
# What a request arriving on an idempotency key that is already in use
# turns out to be.  Named rather than described, because each half
# answers a different one differently and a comparison of messages
# would not catch a half that classified one wrongly.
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
    """ Return what to say when a run was asked for by an unused ID.

        Args:
            run_id (str):
                What the caller asked for.

        Returns:
            message (str):
                What to tell them.
    """

    return f'There is no run with the ID "{run_id}".'


def no_such_job(
        job_id: str
) -> str:
    """ Return what to say when a job was asked for by an unused ID.

        Args:
            job_id (str):
                What the caller asked for.

        Returns:
            message (str):
                What to tell them.
    """

    return f'There is no job with the ID "{job_id}".'


def already_working(
        run_id: str,
        job_id: str
) -> str:
    """ Return what to say when a run already has a job on it.

        Args:
            run_id (str):
                Run the caller asked about.

            job_id (str):
                What is already working on it.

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
    """ Return what to say when a sent run is asked to change.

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
    """ Return what to say when a finished send is asked for again.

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
                How many changes it holds.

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
    """ Return what to say when a run's collection never finished.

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
    """ Return what to say when a send would not create what was shown.

        Args:
            run_id (str):
                Run the caller asked about.

            will_create (int):
                How many shifts a send would create now.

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
                The run the caller asked to change.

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

    # Refused rather than allowed to send nothing.  A run whose first
    # collection failed holds no revision, and a send of nothing would
    # still stamp 'sent_at', which is what refuses a deletion, so the
    # run would become permanent litter.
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

        In that order, because each earlier one makes the next
        meaningless.

        Args:
            run (Run):
                The run being sent.

            blocking (int):
                How many of its events cannot become shifts.

            will_create (int):
                How many shifts a send would create now, net of what
                Amplify already holds.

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

        Two refusals: a job in any state but interrupted is not one
        the question applies to, and a run something else is working on
        would gain a second worker.

        In that order, so a reader is not told the run is busy about a
        job that was never resumable.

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
    """ Return what to say when the first request is still being answered.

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
    """ Return what a request arriving on a used key is.

        Three things it can be.  A key carrying a different request
        has broken the promise a key makes and is refused.  A key whose
        first request has not answered is still in hand.  Anything else
        is the ordinary replay: the first answer, returned rather than
        written again.

        Args:
            record (IdempotencyRecord):
                What the key already reserved.

            run_id (str):
                Run this request is about.  Checked, because a key
                claims one operation and not one run: a second run
                asked for under a used key would otherwise be answered
                with the first run's job and be reported as sending
                when nothing was.

            fingerprint (str):
                What this request asks for, as the caller summarized
                it.

        Returns:
            classified (Tuple[str, str | None]):
                One of 'REPLAY_KINDS', and what to tell the caller, or
                None for the replay that is answered rather than
                refused.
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

        Two refusals: a run something is working on becomes deletable
        when the work finishes, and a run that has sent never does.

        The send is read off 'sent_at' rather than the status, so the
        refusal stays correct for a status this list has not thought
        of.

        The job is answered first because it is the temporary one.

        Args:
            run (Run):
                The run the caller asked to delete.

        Returns:
            reason (str | None):
                What to tell them, or None when the run may go.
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

        Three refusals: a run something is working on would have two
        jobs writing the same revisions; a run that has put shifts into
        Amplify cannot have the events describing them replaced; and a
        change count that has moved says the caller confirmed against a
        run that no longer exists.

        In that order, because the first is temporary and the others
        are not.

        Args:
            run (Run):
                The run being collected again.

            changed (int):
                How many changes its current revision holds.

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
