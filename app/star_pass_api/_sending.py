#!/usr/bin/env python3
""" Putting a run's shifts into Amplify.

    The endpoint to send a run.  A send cannot be undone.

    **Two checks protect a send.**  This endpoint checks the run and the
    confirmed shift count before it creates a job.  The core checks each
    opportunity immediately before it writes to it.

    Both protections are required.  The idempotency key stops a request
    from running twice.  Reading Amplify stops a send from creating
    shifts that already exist.
"""

# Imports - Third-Party
from fastapi import APIRouter, Header, Path, Request, status

# Imports - Local
from star_pass._records import JOB_KIND_SEND
from star_pass._reporting import Reporter
from star_pass._repository import IdempotencyRepository, JobRepository
from star_pass._send import claim, send
from star_pass_contract import (
    IDEMPOTENCY_KEY_HEADER,
    JobView,
    replayed,
    sendable,
    SendRequest,
    to_job_view
)
from . import _defaults
from ._problems import conflict, unprocessable
from ._runs import missing_run
from ._security import Principal, requires, SCOPE_SEND_EXECUTE
from ._storage import in_database, in_the_database

router = APIRouter(tags=[_defaults.API_TAG_RUNS])


async def _handed_over(
        request: Request,
        job_id: str,
        run_id: str,
        principal_id: str,
        key: str
) -> JobView:
    """ Start the send job, and return the job.

        Records the response with the key before returning it, so that a
        retry returns the same job.

        Args:
            request (Request):
                The request, which has the job runner.

            job_id (str):
                The queued job.

            run_id (str):
                Run to send.

            principal_id (str):
                Who made the request.

            key (str):
                The key the send is made under.

        Returns:
            job (JobView):
                The job's current state.
    """

    def work(reporter: Reporter) -> None:
        """ Send, on a connection belonging to the job's thread. """
        in_database(
            lambda connection: send(
                connection=connection,
                run_id=run_id,
                reporter=reporter,
                principal_id=principal_id,
                idempotency_key=key
            )
        )

    request.app.state.runner.submit(job_id=job_id, work=work)

    job = to_job_view(
        job=await in_the_database(
            lambda connection: JobRepository(
                connection=connection
            ).get(job_id=job_id)
        )
    )

    await in_the_database(
        lambda connection: IdempotencyRepository(
            connection=connection
        ).complete(
            operation=JOB_KIND_SEND,
            key=key,
            status_code=status.HTTP_202_ACCEPTED,
            response=job.model_dump(by_alias=True, mode='json')
        )
    )

    return job


@router.post(
    '/runs/{run_id}/send',
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a run's shifts to Amplify",
    description=(
        "Creates each shift in the run's current revision that Amplify "
        'does not have. **Sending creates shifts in Amplify, and it may '
        'not be undone.**\n\n'
        'Set `expectedShiftCount` to `totals.willCreate` from the '
        'preview. If there are changes to the run or Amplify shifts after '
        'the preview, the send is refused. Read the preview again to see '
        'the current number of shifts.\n\n'
        'Requires an `Idempotency-Key` header. A retry with the same key '
        'and `expectedShiftCount` receives the original response. A '
        'request with the same key and a different `expectedShiftCount` '
        'is refused.\n\n'
        'Before it creates shifts for each opportunity, the service reads '
        'the opportunity from Amplify and skips the shifts it already '
        'has. The service sends one request for each opportunity. If a '
        'send stops after it creates some shifts, the run is '
        '`partly_sent`. Sending it again creates only the missing '
        'shifts.\n\n'
        'Returns the send job after it is created.\n\n'
        'You may not send a run while it has an active job or is '
        'collecting events, after its collection failed, or after it was '
        'fully sent. You also may not send a run while any of its events '
        'block the send.'
    ),
    response_model=JobView
)
async def send_run(
        request: Request,
        sending: SendRequest,
        run_id: str = Path(
            description="The run's ID."
        ),
        idempotency_key: str = Header(
            alias=IDEMPOTENCY_KEY_HEADER,
            min_length=1,
            description=(
                'A unique value for this send. To retry the send, use the '
                'same value. For a new send, use a new value.'
            )
        ),
        principal: Principal = requires(SCOPE_SEND_EXECUTE)
) -> JobView:
    """ Send a run's outstanding shifts to Amplify.

        Args:
            request (Request):
                The request, which has the job runner.

            sending (SendRequest):
                The number of shifts the caller confirmed.

            run_id (str):
                Identifier of the run to send.

            idempotency_key (str):
                What this attempt is claimed under.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such run, 409 when the run cannot
                be sent, and 422 when the key was used for a different
                request.

        Returns:
            job (JobView):
                The job sending the run, queued.
    """

    found = await in_the_database(
        lambda connection: sendable(
            connection=connection,
            run_id=run_id,
            expected=sending.expected_shift_count
        )
    )

    if found is None:
        raise missing_run(run_id=run_id)

    run, refusal = found

    if refusal is not None:
        raise conflict(detail=refusal)

    existing, job = await in_the_database(
        lambda connection: claim(
            connection=connection,
            run_id=run.id,
            key=idempotency_key,
            fingerprint=sending.fingerprint(),
            principal_id=principal.id
        )
    )

    if existing is not None:
        return JobView.model_validate(
            replayed(
                record=existing,
                run_id=run.id,
                fingerprint=sending.fingerprint(),
                refuse=unprocessable,
                conflict=conflict
            )
        )

    return await _handed_over(
        request=request,
        job_id=job.id,
        run_id=run.id,
        principal_id=principal.id,
        key=idempotency_key
    )
