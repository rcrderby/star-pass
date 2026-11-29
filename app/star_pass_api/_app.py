#!/usr/bin/env python3
""" The service, assembled.

    'create_app' is a factory, so a test can build its own application.

    Routes call the core or the contract package, and return the result.

    At startup, the service ends jobs that did not finish, starts the
    job runner, and applies the retention policy.
"""

# Imports - Python Standard Library
import asyncio
from contextlib import asynccontextmanager, suppress
from typing import AsyncIterator

# Imports - Third-Party
from fastapi import FastAPI
from fastapi.routing import APIRoute

# Imports - Local
from star_pass._defaults import RETENTION_SWEEP_HOURS
from star_pass._helpers import require_env_vars
from star_pass._job_runner import JobRunner
from star_pass._logging import get_logger, send_server_logs_the_same_way
from star_pass._repository import JobRepository
from star_pass._retention import sweep
from . import _defaults
from ._configuration import router as config_router
from ._credentials import router as credentials_router
from ._editing import router as editing_router
from ._health import router as health_router
from ._jobs import router as jobs_router
from ._problems import add_problem_handlers, PROBLEM_MEDIA_TYPE
from ._revisions import router as revisions_router
from ._runs import router as runs_router
from ._sending import router as sending_router
from ._security import check_configuration
from ._unmatched import router as unmatched_router
from ._storage import in_database, open_connection
from ._version import router as version_router

# Module logger
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(
        api: FastAPI
) -> AsyncIterator[None]:
    """ End unfinished jobs, and start the job runner.

        Ends queued and running jobs from an earlier process before the
        service accepts requests.

        Do not resume jobs automatically.  A resumed send writes to
        Amplify, so a user must request it.

        Applies the retention policy at startup, and then at a regular
        interval.

        Args:
            api (FastAPI):
                The application starting up.

        Yields:
            None:
                While the service is running.
    """

    # Uvicorn configures its loggers before this point.
    send_server_logs_the_same_way()

    interrupted = in_database(
        lambda connection: JobRepository(
            connection=connection
        ).interrupt_unfinished()
    )

    if interrupted:
        jobs, them = ('job', 'it') if interrupted == 1 else ('jobs', 'them')
        message = (
            f'Ended {interrupted} interrupted {jobs} at startup. You may '
            f'resume {them} from the web interface.'
        )
        logger.warning(message)

    await _sweep_once()

    api.state.runner = JobRunner(connect=open_connection)
    # Stored on the application, so that shutdown can stop it.
    api.state.sweeping = asyncio.create_task(_sweeping())

    try:
        yield

    finally:
        api.state.sweeping.cancel()

        # Wait for the sweep to stop.
        with suppress(asyncio.CancelledError):
            await api.state.sweeping

        # Wait for the active job to record its result.
        api.state.runner.shutdown()


async def _sweep_once() -> None:
    """ Apply the retention policy, and log any failure.

        Uses a worker thread, because SQLite calls block the event loop.

        A failure does not stop the service.

        Args:
            None.

        Returns:
            None.
    """

    try:
        await asyncio.to_thread(lambda: in_database(sweep))

    except Exception:  # pylint: disable=broad-except
        logger.exception('The retention sweep failed.')

    return None


async def _sweeping() -> None:
    """ Apply the retention policy again, on the interval.

        Waits before each sweep, because the first sweep runs at
        startup.

        Args:
            None.

        Returns:
            None.
    """

    while True:
        await asyncio.sleep(RETENTION_SWEEP_HOURS * 3600)
        await _sweep_once()


def operation_id(
        route: APIRoute
) -> str:
    """ Return the name an operation is published under.

        Uses the route's function name.  Generated clients use the
        operation ID as a method name.

        Args:
            route (APIRoute):
                The route being published.

        Returns:
            identifier (str):
                What to call the operation in the specification.
    """

    return route.name


def create_app() -> FastAPI:
    """ Build the service.

        Args:
            None.

        Raises:
            ConfigurationError:
                If a required setting is missing or invalid.

        Returns:
            api (FastAPI):
                The application, with its routes and error handlers.
    """

    check_configuration()

    # Check the upstream credentials at startup.  A missing credential
    # can stop a send after it creates some shifts.
    require_env_vars(
        'AMPLIFY_TOKEN',
        'GCAL_TOKEN',

        # The calendar IDs have no default values.
        'GCAL_EVENTS_CAL_ID',
        'GCAL_PRACTICES_CAL_ID'
    )

    api = FastAPI(
        lifespan=lifespan,
        title=_defaults.API_TITLE,
        version=_defaults.API_VERSION,
        summary=_defaults.API_SUMMARY,
        description=_defaults.API_DESCRIPTION,
        docs_url=_defaults.API_DOCS_PATH,
        redoc_url=_defaults.API_REDOC_PATH,
        openapi_url=_defaults.API_OPENAPI_PATH,
        generate_unique_id_function=operation_id,
        # All errors are problem documents.
        responses={
            'default': {
                'description': 'A problem document (RFC 9457).',
                'content': {PROBLEM_MEDIA_TYPE: {}}
            }
        }
    )

    add_problem_handlers(api=api)

    for router in (
        health_router,
        version_router,
        config_router,
        credentials_router,
        unmatched_router,
        runs_router,
        revisions_router,
        editing_router,
        sending_router,
        jobs_router
    ):
        api.include_router(
            router,
            prefix=_defaults.API_VERSION_PREFIX
        )

    return api
