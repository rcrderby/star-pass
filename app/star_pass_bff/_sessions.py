#!/usr/bin/env python3
""" The browser's session, and the token that proves a request is ours.

    Creates sessions, and checks session cookies and CSRF tokens.

    A session is a random ID with no user data.  The CSRF token is an
    HMAC of that ID, so neither value is stored, and a restart does not
    end sessions.

    Three checks protect writes: the session cookie is
    'SameSite=Strict', the CSRF token must be in a header, and the
    origin must match.
"""

# Imports - Python Standard Library
import hmac
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from typing import Optional

# Imports - Third-Party
from fastapi import Request, Response

# Imports - Local
from . import _defaults

# The number of random bytes in a session ID, before encoding.
SESSION_BYTES = 32


def csrf_token(
        session: str
) -> str:
    """ Return the token that goes with one session.

        Args:
            session (str):
                The session identifier.

        Returns:
            token (str):
                What a write has to carry to be this session's.
    """

    return hmac.new(
        key=_defaults.SESSION_SECRET.encode('utf-8'),
        msg=session.encode('utf-8'),
        digestmod=sha256
    ).hexdigest()


def session_of(
        request: Request
) -> Optional[str]:
    """ Return the session a request arrived with, if it has one.

        Args:
            request (Request):
                The request.

        Returns:
            session (str | None):
                The identifier, or None when the browser has no
                session yet.
    """

    return request.cookies.get(_defaults.SESSION_COOKIE)


def started(
        response: Response
) -> str:
    """ Give a response a new session, and return it.

        Sets both cookies, because a write requires both.

        Args:
            response (Response):
                The response to set them on.

        Returns:
            session (str):
                The identifier the browser will now carry.
    """

    session = token_urlsafe(SESSION_BYTES)

    # HttpOnly: script never needs to read this, and what script
    # cannot read, injected script cannot send anywhere.
    _set_cookie(
        response=response,
        name=_defaults.SESSION_COOKIE,
        value=session,
        readable_by_script=False
    )
    # Readable, deliberately: the page has to put this in a header on
    # every write, which is the half an off-site page cannot do.
    _set_cookie(
        response=response,
        name=_defaults.CSRF_COOKIE,
        value=csrf_token(session=session),
        readable_by_script=True
    )

    return session


def carries_our_token(
        request: Request,
        session: str
) -> bool:
    """ Return whether a request carries this session's token.

        Uses a constant-time comparison to protect the token.  Compares
        bytes, because the string comparison does not accept non-ASCII
        characters.

        Args:
            request (Request):
                The request to check.

            session (str):
                The session it arrived with.

        Returns:
            carried (bool):
                Whether the header has the correct token.
    """

    presented = request.headers.get(_defaults.CSRF_HEADER)

    if not presented:
        return False

    return compare_digest(
        presented.encode('utf-8'),
        csrf_token(session=session).encode('utf-8')
    )


def _set_cookie(
        response: Response,
        name: str,
        value: str,
        readable_by_script: bool
) -> None:
    """ Set one of the pair, with the flags both of them share.

        Args:
            response (Response):
                The response to set it on.

            name (str):
                Cookie name.

            value (str):
                Cookie value.

            readable_by_script (bool):
                Whether script may read it.  The session may not; the
                token has to be.

        Returns:
            None.
    """

    response.set_cookie(
        key=name,
        value=value,
        max_age=_defaults.SESSION_MAX_AGE_SECONDS,
        httponly=not readable_by_script,
        secure=_defaults.COOKIES_ARE_SECURE,
        samesite='strict',
        path='/'
    )

    return None
