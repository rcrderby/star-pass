#!/usr/bin/env python3
""" Running an interrupted job again.

    Never resume a job automatically.  A resumed send writes to Amplify,
    so a user must request it.

    A resumed collection reads the window again.  A resumed send reads
    each opportunity and creates only its missing shifts.

    The API and the command line resume jobs in the same way.
"""

# Imports - Python Standard Library
import sqlite3
from typing import Callable

# Imports - Local
from ._collect import collect
from ._logging import get_logger
from ._records import Job, JOB_KIND_SEND
from ._reporting import Reporter
from ._send import send

# The start of a resumed send's idempotency key.  The rest is from the
# job, so sent shifts show which job was resumed.
RESUME_KEY_PREFIX = 'resume'

# Module logger
logger = get_logger(__name__)


def resume_key(
        job: Job
) -> str:
    """ Return what a resumed send records its rows under.

        Args:
            job (Job):
                The job being resumed.

        Returns:
            key (str):
                The idempotency key for the sent shifts.
    """

    return f'{RESUME_KEY_PREFIX}-{job.id}'


def work_for(
        job: Job,
        principal_id: str
) -> Callable[[sqlite3.Connection, Reporter], None]:
    """ Return what resuming one job runs.

        Args:
            job (Job):
                The job to resume, which has its run and kind.

            principal_id (str):
                Who requested the resume, to record with its changes.

        Returns:
            work (Callable[[sqlite3.Connection, Reporter], None]):
                What to run, on a connection of its own.
    """

    message = f'Resuming the {job.kind} job for run ID {job.run_id}'
    logger.info(message)

    if job.kind == JOB_KIND_SEND:
        key = resume_key(job=job)

        def sending(
                connection: sqlite3.Connection,
                reporter: Reporter
        ) -> None:
            """ Send what the interrupted attempt did not. """
            send(
                connection=connection,
                run_id=job.run_id,
                reporter=reporter,
                principal_id=principal_id,
                idempotency_key=key
            )

        return sending

    def collecting(
            connection: sqlite3.Connection,
            reporter: Reporter
    ) -> None:
        """ Collect the run's window again. """
        collect(
            connection=connection,
            run_id=job.run_id,
            reporter=reporter,
            principal_id=principal_id
        )

    return collecting
