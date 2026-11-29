#!/usr/bin/env python3
""" Problem documents and log entries for refused requests.

    Problem documents (RFC 9457) from this service and the API have the
    same format.  This service does not change the API's problem
    documents.

    Each refusal's log entry includes the reference in its problem
    document.

    The handler is for Starlette's HTTPException, because the mount at
    the root raises it for a missing file.  FastAPI's subclass does not
    include it.
"""

# Imports - Python Standard Library
from uuid import uuid4

# Imports - Third-Party
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

# Imports - Local
from ._logging import get_logger

# What a problem document is sent as.
PROBLEM_MEDIA_TYPE = 'application/problem+json'

# The problem type for a refusal described by its status code.
PROBLEM_TYPE_BLANK = 'about:blank'

# Module logger
logger = get_logger(__name__)


def add_problem_handlers(
        api: FastAPI
) -> None:
    """ Shape this service's own refusals as problem documents.

        Args:
            api (FastAPI):
                The application to add them to.

        Returns:
            None.
    """

    @api.exception_handler(HTTPException)
    async def _handle(
            request: Request,
            exc: HTTPException
    ) -> JSONResponse:
        """ Return one refusal as a document, and record it. """
        reference = uuid4().hex

        _log_refusal(
            request=request,
            status_code=exc.status_code,
            reference=reference,
            detail=str(exc.detail)
        )

        return JSONResponse(
            status_code=exc.status_code,
            media_type=PROBLEM_MEDIA_TYPE,
            content={
                'type': PROBLEM_TYPE_BLANK,
                'title': 'Request refused',
                'status': exc.status_code,
                'detail': exc.detail,
                'reference': reference
            }
        )

    return None


def _log_refusal(
        request: Request,
        status_code: int,
        reference: str,
        detail: str
) -> None:
    """ Record one refusal against the reference the caller was given.

        Logs only the request's method and path.  Do not log the query
        string.

        Args:
            request (Request):
                What was refused.

            status_code (int):
                The status it was refused with.

            reference (str):
                What the caller may quote.

            detail (str):
                Why, as the caller was told.

        Returns:
            None.
    """

    message = (
        f'{status_code} Request refused [{reference}] '
        f'{request.method} {request.url.path}: {detail}'
    )

    logger.warning(message)

    return None
