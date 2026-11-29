#!/usr/bin/env python3
""" Building the front-end service.

    'create_app' is a factory, so a test can build an application with
    its own settings.

    The application opens one connection pool to the API, starts browser
    sessions, and serves the web UI.

    Add the proxy, then the web UI's paths, then the mount at the root.
    The mount matches every path, so anything added after it is
    unreachable.
"""

# Imports - Python Standard Library
from contextlib import asynccontextmanager
from typing import AsyncIterator, Awaitable, Callable

# Imports - Third-Party
import httpx2
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

# Imports - Local
from . import _defaults
from ._caching import add_cache_headers
from ._configuration import check_configuration
from ._headers import add_security_headers
from ._logging import send_server_logs_the_same_way
from ._problems import add_problem_handlers
from ._proxy import router as proxy_router
from ._sessions import session_of, started


@asynccontextmanager
async def _lifespan(
        api: FastAPI
) -> AsyncIterator[None]:
    """ Configure the server's loggers, and open one connection pool.

        The pool stays open until the application stops.

        Uvicorn configures its loggers after this module is imported, so
        this function replaces their handlers at startup.

        Args:
            api (FastAPI):
                The application being started.

        Yields:
            None:
                While the service is running.
    """

    send_server_logs_the_same_way()

    async with httpx2.AsyncClient(
        base_url=_defaults.API_URL,
        timeout=_defaults.REQUEST_TIMEOUT_SECONDS
    ) as client:
        api.state.api = client

        yield


def _answer_the_screens_with_the_page(
        api: FastAPI
) -> None:
    """ Answer each of the page's own paths with the page.

        Every path in 'SCREEN_PATHS' returns the same file.  The web UI
        selects the screen to show.

        Args:
            api (FastAPI):
                The application to add them to.

        Returns:
            None.
    """

    async def page() -> FileResponse:
        """ Answer with the page. """
        return FileResponse(_defaults.WEB_ROOT / _defaults.WEB_INDEX)

    for path in _defaults.SCREEN_PATHS:
        api.add_api_route(
            path=path,
            endpoint=page,
            methods=['GET'],
            # This service does not publish an API specification.
            include_in_schema=False
        )

        _send_the_slashed_form_to_this_one(api=api, path=path)


def _send_the_slashed_form_to_this_one(
        api: FastAPI,
        path: str
) -> None:
    """ Send a screen's trailing-slash address to the screen.

        Redirects a path such as '/runs/' to '/runs'.

        The mount at the root matches every path, so add this redirect
        before the mount.

        The redirect is temporary because browsers cache permanent
        redirects.

        Args:
            api (FastAPI):
                The application to add it to.

            path (str):
                The screen's own path.

        Returns:
            None.
    """

    # The root's slashed form is the root, and a route answering
    # itself with a redirect to itself is a loop.
    if path == '/':
        return

    async def to_the_screen(request: Request) -> RedirectResponse:
        """ Answer with the address without the slash. """

        # Uses the request's URL, which includes the run ID and any
        # query string.
        return RedirectResponse(
            url=str(
                request.url.replace(path=request.url.path.rstrip('/'))
            ),
            status_code=status.HTTP_307_TEMPORARY_REDIRECT
        )

    api.add_api_route(
        path=f'{path}/',
        endpoint=to_the_screen,
        methods=['GET'],
        include_in_schema=False
    )


def create_app() -> FastAPI:
    """ Return the front-end service, ready to serve.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the service was not given what it needs.

        Returns:
            api (FastAPI):
                The application.
    """

    check_configuration()

    api = FastAPI(
        title='star-pass front end',
        # This service does not publish an API specification.
        openapi_url=None,
        lifespan=_lifespan
    )

    add_problem_handlers(api=api)
    add_security_headers(api=api)
    add_cache_headers(api=api)
    api.include_router(proxy_router)
    _answer_the_screens_with_the_page(api=api)
    api.mount(
        '/',
        StaticFiles(
            directory=_defaults.WEB_ROOT,
            html=True
        ),
        name='web'
    )

    @api.middleware('http')
    async def _give_a_session(
            request: Request,
            call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """ Give a browser without a session one, on the way out. """
        response = await call_next(request)

        if session_of(request=request) is None:
            started(response=response)

        return response

    return api
