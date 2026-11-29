#!/usr/bin/env python3
""" Every error the service returns, as a problem document.

    Every error is a problem document (RFC 9457), with a reference for
    the error's log entry.

    A client error includes its reason.  A server error includes only a
    fixed message and the reference.  Do not include the reason for a
    server error, because it can include credentials or volunteers'
    names.

    Each core exception type has its own status code.  Use this module
    for every error response.
"""

# Imports - Python Standard Library
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Dict, Optional
from uuid import uuid4

# Imports - Third-Party
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

# Imports - Local
from star_pass._exceptions import (
    ConfigurationError,
    StarPassError,
    UpstreamError,
    ValidationError
)
from star_pass._logging import get_logger

# Constants
PROBLEM_MEDIA_TYPE = 'application/problem+json'

# The problem types.  Each is a URN, or 'about:blank' for a problem
# described by its status code.
PROBLEM_TYPE_BLANK = 'about:blank'
PROBLEM_TYPE_PREFIX = 'urn:star-pass:problem'
PROBLEM_TYPE_CONFIGURATION = f'{PROBLEM_TYPE_PREFIX}:configuration'
PROBLEM_TYPE_VALIDATION = f'{PROBLEM_TYPE_PREFIX}:validation'
PROBLEM_TYPE_UPSTREAM = f'{PROBLEM_TYPE_PREFIX}:upstream'
PROBLEM_TYPE_UNEXPECTED = f'{PROBLEM_TYPE_PREFIX}:unexpected'

# The header for the number of seconds to wait before a retry.
RETRY_AFTER_HEADER = 'Retry-After'

INTERNAL_DETAIL = 'The service could not complete the request.'


@dataclass(frozen=True)
class ProblemKind:
    """ What kind of problem occurred, independent of the occasion.

        Attributes:
            status_code (int):
                The HTTP status code.

            problem_type (str):
                URI identifying the problem type.

            title (str):
                Short summary of the type, stable across occurrences.
    """

    status_code: int
    problem_type: str
    title: str


# The kinds that are not tied to one of the core's exceptions.
VALIDATION_KIND = ProblemKind(
    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
    problem_type=PROBLEM_TYPE_VALIDATION,
    title='Unprocessable request'
)
UNEXPECTED_KIND = ProblemKind(
    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
    problem_type=PROBLEM_TYPE_UNEXPECTED,
    title='Internal server error'
)

# The problem for each core exception.
#
# Routes raise their own 404 errors, because the repositories raise
# 'ValidationError' for both invalid values and missing rows.
CORE_EXCEPTION_PROBLEMS = {
    ConfigurationError: ProblemKind(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        problem_type=PROBLEM_TYPE_CONFIGURATION,
        title='Service configuration error'
    ),
    ValidationError: VALIDATION_KIND,
    UpstreamError: ProblemKind(
        status_code=status.HTTP_502_BAD_GATEWAY,
        problem_type=PROBLEM_TYPE_UPSTREAM,
        title='Upstream service error'
    )
}

# Module logger
logger = get_logger(__name__)


def refusal(
        status_code: int,
        detail: str,
        headers: Optional[Dict[str, str]] = None
) -> HTTPException:
    """ Return an error for a route to raise.

        Args:
            status_code (int):
                The HTTP status code.

            detail (str):
                The reason to show the caller.

            headers (Dict[str, str], optional):
                Headers for the response.  Defaults to None.

        Returns:
            error (HTTPException):
                The error.  The handlers convert it to a problem
                document.
    """

    return HTTPException(
        status_code=status_code,
        detail=detail,
        headers=headers
    )


def not_found(
        detail: str
) -> HTTPException:
    """ Return the error for a missing item.

        Routes must raise this error, because the repositories raise
        'ValidationError' for both invalid values and missing rows.

        Args:
            detail (str):
                The message.

        Returns:
            error (HTTPException):
                A 404 error with the reason.
    """

    return refusal(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=detail
    )


def conflict(
        detail: str
) -> HTTPException:
    """ Return the error for a request that conflicts with an item's
        state.

        Args:
            detail (str):
                The message.

        Returns:
            error (HTTPException):
                A 409 error with the reason.
    """

    return refusal(
        status_code=status.HTTP_409_CONFLICT,
        detail=detail
    )


def unprocessable(
        detail: str
) -> HTTPException:
    """ Return the error for an invalid request.

        Args:
            detail (str):
                The message.

        Returns:
            error (HTTPException):
                A 422 error with the reason.
    """

    return refusal(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=detail
    )


def too_many(
        detail: str,
        retry_after: int
) -> HTTPException:
    """ Return the error for a caller who exceeds a rate limit.

        Args:
            detail (str):
                The message.

            retry_after (int):
                The number of seconds to wait before a retry.

        Returns:
            error (HTTPException):
                A 429 error with the reason and the time to wait.
    """

    return refusal(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail=detail,
        headers={RETRY_AFTER_HEADER: str(retry_after)}
    )


def problem_document(
        *,
        status_code: int,
        title: str,
        detail: str,
        problem_type: str = PROBLEM_TYPE_BLANK,
        extra: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """ Build a problem document.

        Args:
            status_code (int):
                The HTTP status code.

            title (str):
                A short summary of the problem type.  Each type always
                has the same title.

            detail (str):
                What went wrong this time, written for the caller.

            problem_type (str, optional):
                The problem type's URI.  Defaults to 'about:blank', for
                a problem described by its status code.

            extra (Dict[str, Any], optional):
                Further members to include.  Defaults to None.

        Returns:
            document (Dict[str, Any]):
                The document's members, reference included.
    """

    document: Dict[str, Any] = {
        'type': problem_type,
        'title': title,
        'status': status_code,
        'detail': detail,
        'reference': uuid4().hex
    }
    document.update(extra or {})

    return document


def problem_response(
        document: Dict[str, Any],
        headers: Optional[Dict[str, str]] = None
) -> JSONResponse:
    """ Return a problem document as a response.

        Args:
            document (Dict[str, Any]):
                The document to send.

            headers (Dict[str, str], optional):
                Headers for the response.  Defaults to None.  A 401
                response requires a challenge header.

        Returns:
            response (JSONResponse):
                The document, as 'application/problem+json'.
    """

    return JSONResponse(
        status_code=document['status'],
        content=document,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers
    )


def _log_problem(
        request: Request,
        document: Dict[str, Any],
        reason: str
) -> None:
    """ Log a problem and its reference.

        Logs the reason, even if the response does not include it.

        Args:
            request (Request):
                The request that failed.

            document (Dict[str, Any]):
                The problem document that was returned.

            reason (str):
                What actually went wrong, including what was withheld.

        Returns:
            None.
    """

    message = (
        f'{document["status"]} {document["title"]} '
        f'[{document["reference"]}] '
        f'{request.method} {request.url.path}: {reason}'
    )

    if document['status'] >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.error(message)
    else:
        logger.warning(message)

    return None


def _answer(
        request: Request,
        kind: ProblemKind,
        reason: str,
        *,
        extra: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None
) -> JSONResponse:
    """ Return a problem document, and log its reason.

        A server error's response has a fixed message.  Do not include
        the reason.

        Args:
            request (Request):
                The request that failed.

            kind (ProblemKind):
                What kind of problem it is.

            reason (str):
                The reason to log.

            extra (Dict[str, Any], optional):
                Further members to include.  Defaults to None.

            headers (Dict[str, str], optional):
                Headers the status requires.  Defaults to None.

        Returns:
            response (JSONResponse):
                The problem document.
    """

    internal = kind.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR

    document = problem_document(
        status_code=kind.status_code,
        title=kind.title,
        detail=INTERNAL_DETAIL if internal else reason,
        problem_type=kind.problem_type,
        extra=extra
    )
    _log_problem(
        request=request,
        document=document,
        reason=reason
    )

    return problem_response(
        document=document,
        headers=headers
    )


async def _handle_core_error(
        request: Request,
        exc: StarPassError
) -> JSONResponse:
    """ Return the response for a core exception.

        Args:
            request (Request):
                The request that failed.

            exc (StarPassError):
                The exception the core raised.

        Returns:
            response (JSONResponse):
                The problem document.
    """

    return _answer(
        request=request,
        kind=CORE_EXCEPTION_PROBLEMS.get(type(exc), UNEXPECTED_KIND),
        reason=str(exc)
    )


async def _handle_http_error(
        request: Request,
        exc: HTTPException
) -> JSONResponse:
    """ Return the response for an HTTP error.

        Args:
            request (Request):
                The request that failed.

            exc (HTTPException):
                The status and detail that were raised.

        Returns:
            response (JSONResponse):
                The problem document.
    """

    return _answer(
        request=request,
        kind=ProblemKind(
            status_code=exc.status_code,
            problem_type=PROBLEM_TYPE_BLANK,
            title=_status_phrase(status_code=exc.status_code)
        ),
        reason=str(exc.detail),
        headers=getattr(exc, 'headers', None)
    )


async def _handle_request_validation_error(
        request: Request,
        exc: RequestValidationError
) -> JSONResponse:
    """ Return the response for a request that fails validation.

        Includes the error for each invalid field.

        Args:
            request (Request):
                The request that failed.

            exc (RequestValidationError):
                What did not validate.

        Returns:
            response (JSONResponse):
                The problem document.
    """

    errors = [
        {
            'location': [str(part) for part in error.get('loc', ())],
            'message': error.get('msg', ''),
            'type': error.get('type', '')
        }
        for error in exc.errors()
    ]

    return _answer(
        request=request,
        kind=VALIDATION_KIND,
        reason='The request did not match the endpoint.',
        extra={'errors': errors}
    )


async def _handle_unexpected_error(
        request: Request,
        exc: Exception
) -> JSONResponse:
    """ Return the response for an unexpected exception.

        Do not include the exception's message in the response.

        Args:
            request (Request):
                The request that failed.

            exc (Exception):
                The exception that escaped.

        Returns:
            response (JSONResponse):
                The problem document.
    """

    return _answer(
        request=request,
        kind=UNEXPECTED_KIND,
        reason=f'{type(exc).__name__}: {exc}'
    )


def _status_phrase(
        status_code: int
) -> str:
    """ Return the status phrase for a status code.

        RFC 9457 uses the status phrase as the title of an 'about:blank'
        problem.

        Args:
            status_code (int):
                The HTTP status.

        Returns:
            phrase (str):
                The phrase, or the code as text when it has no name.
    """

    try:
        return HTTPStatus(status_code).phrase

    except ValueError:
        return str(status_code)


def add_problem_handlers(
        api: FastAPI
) -> None:
    """ Route every failure through a problem document.

        The handler for the core's base exception also handles its
        subclasses.

        Args:
            api (FastAPI):
                The application to register the handlers on.

        Returns:
            None.
    """

    api.add_exception_handler(StarPassError, _handle_core_error)
    api.add_exception_handler(HTTPException, _handle_http_error)
    api.add_exception_handler(
        RequestValidationError,
        _handle_request_validation_error
    )
    api.add_exception_handler(Exception, _handle_unexpected_error)

    return None
