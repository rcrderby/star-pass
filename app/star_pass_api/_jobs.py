#!/usr/bin/env python3
""" Reading a job, and following what it reports.

    Returns a job's progress, or streams its events.
"""

# Imports - Python Standard Library
import json
import sqlite3
from asyncio import sleep
from typing import Any, AsyncIterator, Dict, Optional

# Imports - Third-Party
from fastapi import APIRouter, HTTPException, Path, Request, status
from fastapi.responses import StreamingResponse

# Imports - Local
from star_pass._records import Job, JOB_STATUSES_FINISHED
from star_pass._repository import JobRepository
from star_pass._reporting import Reporter
from star_pass._resume import work_for
from star_pass_contract import (
    JobView,
    no_such_job,
    resumable,
    to_job_view
)
from . import _defaults
from ._problems import conflict, not_found
from ._security import (
    Principal,
    requires,
    SCOPE_RUNS_READ,
    SCOPE_RUNS_WRITE
)
from ._storage import in_database, in_the_database

# Constants
SSE_MEDIA_TYPE = 'text/event-stream'

# The ID of the last event a reconnecting client received.  Browsers
# send this header automatically.
LAST_EVENT_ID_HEADER = 'Last-Event-ID'

# The last event in a stream.  Do not use this name for a job's events.
JOB_FINISHED_EVENT = 'job_finished'

# A comment that keeps the connection open.
KEEP_ALIVE = ': keep-alive\n\n'

POLL_SECONDS = _defaults.JOB_EVENT_POLL_SECONDS
HEARTBEAT_SECONDS = _defaults.JOB_EVENT_HEARTBEAT_SECONDS

router = APIRouter(tags=[_defaults.API_TAG_JOBS])


def missing_job(
        job_id: str
) -> HTTPException:
    """ Return the error for a missing job.

        Args:
            job_id (str):
                The ID in the request.

        Returns:
            error (HTTPException):
                A 404 naming the job.
    """

    return not_found(detail=no_such_job(job_id=job_id))


def _find(
        connection: sqlite3.Connection,
        job_id: str
) -> Optional[Job]:
    """ Read one job.

        Args:
            connection (sqlite3.Connection):
                Connection to read on.

            job_id (str):
                Job to read.

        Returns:
            job (Job | None):
                The job, or None when there is no such job.
    """

    return JobRepository(connection=connection).get(job_id=job_id)


@router.get(
    '/jobs/{job_id}',
    summary='Report where a job has got to',
    description=(
        'Answers for a job whether it is queued, running or over. A '
        'caller watching one polls this, or reads the event stream '
        'for the same job to be told as it happens.'
    ),
    response_model=JobView
)
async def get_job(
        job_id: str = Path(
            description='Identifier the job was created with.'
        ),
        principal: Principal = requires(SCOPE_RUNS_READ)
) -> JobView:
    """ Return one job.

        Args:
            job_id (str):
                Identifier of the job to read.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such job.

        Returns:
            job (JobView):
                The job as a caller sees it.
    """

    del principal

    job = await in_the_database(
        lambda connection: _find(
            connection=connection,
            job_id=job_id
        )
    )

    if job is None:
        raise missing_job(job_id=job_id)

    return to_job_view(job=job)


def _frame(
        event: str,
        data: Dict[str, Any],
        identifier: Optional[int] = None
) -> str:
    """ Return one server-sent event.

        Args:
            event (str):
                The event's name.

            data (Dict[str, Any]):
                The event's data.

            identifier (int, optional):
                The event's ID.  Defaults to None, for a frame that is
                not a job event.

        Returns:
            frame (str):
                The event, ready to send.
    """

    lines = []

    if identifier is not None:
        lines.append(f'id: {identifier}')

    lines.append(f'event: {event}')
    lines.append(f'data: {json.dumps(data, sort_keys=True)}')

    # A blank line ends a frame.
    return '\n'.join(lines) + '\n\n'


def _resume_from(
        request: Request
) -> int:
    """ Return the ID of the last event a client received.

        Args:
            request (Request):
                The request, with a 'Last-Event-ID' header if the client
                is reconnecting.

        Returns:
            after (int):
                The event's ID, or 0 when the header is missing or
                invalid.
    """

    try:
        return int(request.headers.get(LAST_EVENT_ID_HEADER, 0))

    except ValueError:
        return 0


async def _events(
        request: Request,
        job_id: str,
        after: int
) -> AsyncIterator[str]:
    """ Send what a job reports, until it is over.

        **Read the status before the events.**  Otherwise, the stream
        can miss events that the job writes between the two reads, just
        before it finishes.

        Args:
            request (Request):
                The request, so the loop stops when the client goes.

            job_id (str):
                Job to follow.

            after (int):
                Send only events after this ID.

        Yields:
            frame (str):
                A server-sent event, or a comment that keeps the
                connection open.
    """

    silent_for = 0.0

    while not await request.is_disconnected():
        job = await in_the_database(
            lambda connection: _find(
                connection=connection,
                job_id=job_id
            )
        )

        if job is None:
            # The job was deleted, so end the stream.
            return

        reported = await in_the_database(
            lambda connection: JobRepository(
                connection=connection
            ).events(job_id=job_id, after=after)
        )

        for event in reported:
            after = event.id
            yield _frame(
                event=event.kind,
                data=event.payload,
                identifier=event.id
            )

        if job.status in JOB_STATUSES_FINISHED:
            yield _frame(
                event=JOB_FINISHED_EVENT,
                data={
                    'id': job.id,
                    'status': job.status,
                    'detail': job.detail
                }
            )
            return

        silent_for = 0.0 if reported else silent_for + POLL_SECONDS

        if silent_for >= HEARTBEAT_SECONDS:
            silent_for = 0.0
            yield KEEP_ALIVE

        await sleep(POLL_SECONDS)


@router.get(
    '/jobs/{job_id}/events',
    summary='Follow what a job reports, as it reports it',
    description=(
        'A server-sent event stream. Each frame is named for what the '
        'job reported, and contains that report. The stream ends with '
        'a `job_finished` frame.\n\nTo reconnect, send the identifier '
        'of the last frame received in `Last-Event-ID`. The stream '
        'continues after that frame. A browser sends this header '
        'automatically.'
    ),
    response_class=StreamingResponse,
    responses={
        200: {
            'description': 'The job\'s events, as they happen.',
            'content': {SSE_MEDIA_TYPE: {}}
        }
    }
)
async def stream_job_events(
        request: Request,
        job_id: str = Path(
            description='Identifier the job was created with.'
        ),
        principal: Principal = requires(SCOPE_RUNS_READ)
) -> StreamingResponse:
    """ Stream one job's events until it is over.

        Args:
            request (Request):
                The request, with any 'Last-Event-ID' header.  Also used
                to check whether the client disconnected.

            job_id (str):
                Identifier of the job to follow.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such job.  The stream does not
                start.

        Returns:
            response (StreamingResponse):
                The event stream.
    """

    del principal

    job = await in_the_database(
        lambda connection: _find(
            connection=connection,
            job_id=job_id
        )
    )

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=no_such_job(job_id=job_id)
        )

    return StreamingResponse(
        _events(
            request=request,
            job_id=job_id,
            after=_resume_from(request=request)
        ),
        media_type=SSE_MEDIA_TYPE,
        # Stops caches from buffering the stream.
        headers={'Cache-Control': 'no-cache'}
    )


@router.post(
    '/jobs/{job_id}/resume',
    status_code=status.HTTP_202_ACCEPTED,
    summary='Run an interrupted job again',
    description=(
        'Runs an interrupted job again. A job is interrupted when the '
        'process running it stops before the job ends. When the '
        'service starts, it marks any queued or running job as '
        'interrupted.\n\nYou may only resume an interrupted job, and '
        'only while no other job is working on the same run.\n\nA '
        'resumed send creates only the shifts Amplify does not have. '
        'The job keeps its identifier. Its start time, end time, and '
        'failure reason are cleared.'
    ),
    response_model=JobView
)
async def resume_job(
        request: Request,
        job_id: str = Path(
            description='Identifier of the job to run again.'
        ),
        principal: Principal = requires(SCOPE_RUNS_WRITE)
) -> JobView:
    """ Queue an interrupted job again and hand it to the runner.

        Args:
            request (Request):
                The request, which has the job runner.

            job_id (str):
                Identifier of the job to resume.

            principal (Principal):
                The authenticated caller.

        Raises:
            HTTPException:
                404 when there is no such job, and 409 when the job
                cannot be resumed.

        Returns:
            job (JobView):
                The job, queued again.
    """

    found = await in_the_database(
        lambda connection: resumable(
            connection=connection,
            job_id=job_id
        )
    )

    if found is None:
        raise missing_job(job_id=job_id)

    job, refusal = found

    if refusal is not None:
        raise conflict(detail=refusal)

    await in_the_database(
        lambda connection: JobRepository(connection=connection).requeue(
            job_id=job.id
        )
    )

    work = work_for(job=job, principal_id=principal.id)

    def resumed(reporter: Reporter) -> None:
        """ Run the work on a connection belonging to the job's thread. """
        in_database(
            lambda connection: work(connection, reporter)
        )

    request.app.state.runner.submit(job_id=job.id, work=resumed)

    return to_job_view(
        job=await in_the_database(
            lambda connection: _find(connection=connection, job_id=job.id)
        )
    )
