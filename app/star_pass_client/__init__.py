#!/usr/bin/env python3
""" A client for the star-pass API, generated from its specification.

    The operations are generated from 'docs/api/openapi.json'.
"""

# Imports - Local
from ._client import ApiProblem, Client
from ._local import LocalClient, LocalOperationUnavailable
from ._stream import StreamEvent, StreamProtocolError

__all__ = [
    'ApiProblem',
    'Client',
    'LocalClient',
    'LocalOperationUnavailable',
    'StreamEvent',
    'StreamProtocolError'
]
