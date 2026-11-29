#!/usr/bin/env python3
""" The policy the page is served under, set by the service itself.

    The Caddyfile sets the same three headers.  This module also sets
    them so that they apply when the service runs without Caddy.

    The Content-Security-Policy protects the 'href' values in
    'web/js/review/table.js' from 'javascript:' URLs.

    'tests/test_bff_headers.py' checks that the two copies match.
"""

# Imports - Python Standard Library
from typing import Awaitable, Callable, Dict

# Imports - Third-Party
from fastapi import FastAPI, Request, Response

# Allows scripts, styles, fonts, and connections from this origin only.
# Does not allow inline scripts or styles.
#
# 'form-action' does not use the 'default-src' value, so it must be set
# here.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "connect-src 'self'; "
    "img-src 'self' data:; "
    "base-uri 'none'; "
    "form-action 'none'; "
    "frame-ancestors 'none'"
)

# The security headers.  The Caddyfile must set the same values.
SECURITY_HEADERS: Dict[str, str] = {
    'Content-Security-Policy': CONTENT_SECURITY_POLICY,
    # Stops a browser from guessing a response's content type.
    'X-Content-Type-Options': 'nosniff',
    # Stops a browser from sending run paths to other sites.
    'Referrer-Policy': 'same-origin'
}


def add_security_headers(
        api: FastAPI
) -> None:
    """ Set the policy on every response the service makes.

        Args:
            api (FastAPI):
                The application to set them on.

        Returns:
            None.
    """

    @api.middleware('http')
    async def _set_security_headers(
            _request: Request,
            call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """ Answer, then say what the answer may do. """
        response = await call_next(_request)

        for name, value in SECURITY_HEADERS.items():
            response.headers[name] = value

        return response

    return None
