#!/usr/bin/env python3
""" Send a browser's requests to the API, with the API token.

    Adds the API token to each request, after checking its session and
    the source of any write.

    Forwards only the request headers in 'FORWARDED_REQUEST_HEADERS'.

    Streams the API's event streams without buffering them.

    Every request requires a session. A write also requires the
    session's CSRF token in a header, and must come from the same site.
"""

# Imports - Python Standard Library
from typing import Optional
from urllib.parse import urlsplit

# Imports - Third-Party
import httpx2
from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import StreamingResponse

# Imports - Local
from . import _defaults
from ._sessions import carries_our_token, session_of

router = APIRouter()

# The methods this service forwards. Other methods are refused.
READ_METHODS = ('GET', 'HEAD')
WRITE_METHODS = ('POST', 'PATCH', 'PUT', 'DELETE')

# The request headers this service forwards. Keyed writes require
# 'Idempotency-Key'.
FORWARDED_REQUEST_HEADERS = (
    'accept',
    'content-type',
    'idempotency-key'
)

# The response headers this service returns. Clients need 'Retry-After'
# for rate limits, and 'Content-Type' to recognize event streams.
FORWARDED_RESPONSE_HEADERS = (
    'content-type',
    'retry-after',
    'cache-control'
)

# The content type of an event stream.
STREAM_MEDIA_TYPE = 'text/event-stream'

# The message for a write that fails the CSRF or origin check. It does
# not say which check failed.
NOT_OURS = (
    'This request did not come from the star-pass web UI in this browser '
    'session. Reload the page and try again.'
)

# The maximum size of a request body, in bytes.
MAX_BODY_BYTES = 1024 * 1024

TOO_LARGE = (
    'This request is larger than the frontend accepts.'
)

NO_SESSION = (
    'This browser does not have a star-pass session. Reload the page and '
    'try again.'
)


@router.api_route(
    f'{_defaults.API_PREFIX}/{{path:path}}',
    methods=list(READ_METHODS + WRITE_METHODS),
    include_in_schema=False
)
async def proxied(
        request: Request,
        path: str
) -> Response:
    """ Forward a request to the API, and return its response.

        Args:
            request (Request):
                The browser's request.

            path (str):
                The path below the API prefix.

        Raises:
            HTTPException:
                403 when the browser has no session or fails the write
                checks, 413 when the body is too large, and 502 when the
                API is not available.

        Returns:
            answer (Response):
                The API's response, streamed when the API streams it.
    """

    session = _session_or_refuse(request=request)

    if request.method in WRITE_METHODS:
        _check_the_write_is_ours(request=request, session=session)

    client: httpx2.AsyncClient = request.app.state.api

    upstream = client.build_request(
        method=request.method,
        url=f'/{path}',
        params=dict(request.query_params),
        headers=_headers_for(request=request),
        content=await _body_within_limit(request=request)
    )

    try:
        answer = await client.send(upstream, stream=True)

    except httpx2.HTTPError as error:
        # Do not include the API's address in the response.
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail='The frontend could not reach the star-pass API.'
        ) from error

    return await _answered(answer=answer)


async def _answered(
        answer: httpx2.Response
) -> Response:
    """ Return the API's response.

        Args:
            answer (httpx2.Response):
                The response from the API, before its body is read.

        Returns:
            response (Response):
                The same status, body, and allowed headers.
    """

    headers = {
        name: value
        for name, value in answer.headers.items()
        if name.lower() in FORWARDED_RESPONSE_HEADERS
    }

    if answer.headers.get('content-type', '').startswith(
        STREAM_MEDIA_TYPE
    ):
        return StreamingResponse(
            _streamed(answer=answer),
            status_code=answer.status_code,
            headers=headers
        )

    body = await answer.aread()
    await answer.aclose()

    return Response(
        content=body,
        status_code=answer.status_code,
        headers=headers
    )


async def _streamed(
        answer: httpx2.Response
) -> object:
    """ Yield the response's data, and then close the response.

        Args:
            answer (httpx2.Response):
                The response from the API, before its body is read.

        Yields:
            chunk (bytes):
                The response's data, without buffering.
    """

    try:
        async for chunk in answer.aiter_raw():
            yield chunk

    finally:
        await answer.aclose()


def _headers_for(
        request: Request
) -> dict:
    """ Return the headers to send to the API.

        Args:
            request (Request):
                The browser's request.

        Returns:
            headers (dict):
                The allowed headers and the API token.
    """

    headers = {
        name: value
        for name, value in request.headers.items()
        if name.lower() in FORWARDED_REQUEST_HEADERS
    }
    headers['Authorization'] = f'Bearer {_defaults.API_TOKEN}'

    return headers


async def _body_within_limit(
        request: Request
) -> bytes:
    """ Return the request body, or refuse it if it is too large.

        Measures the body while reading it, and stops at the limit. The
        'Content-Length' header may be wrong.

        Args:
            request (Request):
                The request to read.

        Raises:
            HTTPException:
                413, when the body is larger than MAX_BODY_BYTES.

        Returns:
            body (bytes):
                The browser's request.
    """

    declared = request.headers.get('content-length')

    if declared is not None and declared.isdigit():
        if int(declared) > MAX_BODY_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=TOO_LARGE
            )

    body = bytearray()

    async for chunk in request.stream():
        body.extend(chunk)

        if len(body) > MAX_BODY_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=TOO_LARGE
            )

    return bytes(body)


def _session_or_refuse(
        request: Request
) -> str:
    """ Return the request's session, or refuse the request.

        Required for every method, because this service adds the API
        token to every request it forwards.

        A browser gets its session when it loads the web UI.

        Args:
            request (Request):
                The request to check.

        Raises:
            HTTPException:
                A 403 error that explains what to do.

        Returns:
            session (str):
                The request's session.
    """

    session = session_of(request=request)

    if session is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=NO_SESSION
        )

    return session


def _check_the_write_is_ours(
        request: Request,
        session: str
) -> None:
    """ Refuse a write that did not come from the web UI.

        Checks the CSRF token and the origin. '_session_or_refuse'
        checks the session. A form on another site cannot set the CSRF
        header.

        Args:
            request (Request):
                The write to check.

            session (str):
                The request's session.

        Raises:
            HTTPException:
                A 403 error that explains what to do.

        Returns:
            None.
    """

    if not carries_our_token(request=request, session=session):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=NOT_OURS
        )

    if _from_elsewhere(request=request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=NOT_OURS
        )

    return None


def _from_elsewhere(
        request: Request
) -> bool:
    """ Return whether a write came from another site.

        Compares the host but not the scheme, because Caddy ends TLS and
        this service receives HTTP.

        Args:
            request (Request):
                The write to check.

        Returns:
            elsewhere (bool):
                Whether the write came from another site.
    """

    if request.headers.get('sec-fetch-site') not in (None, 'same-origin'):
        return True

    origin: Optional[str] = request.headers.get('origin')

    if origin is None:
        return False

    return urlsplit(origin).netloc != request.headers.get('host')
