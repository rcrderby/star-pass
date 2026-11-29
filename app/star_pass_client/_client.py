#!/usr/bin/env python3
""" The client that uses the API service.

    The operations in '_operations.py' are generated from the API
    specification.  Do not edit that file.
"""

# Imports - Python Standard Library
from typing import Any, Dict, Iterator, Optional
from urllib.parse import quote

# Imports - Third-Party
from requests import Response, Session

# Imports - Local
from ._calling import Operation, OperationCaller
from ._operations import Operations
from ._stream import events, StreamEvent

# Constants
# The content type of an error (RFC 9457).
PROBLEM_MEDIA_TYPE = 'application/problem+json'

# The status code for a response with no body.
NO_CONTENT = 204

# The timeout for a response.  Streams have a separate timeout, because
# a job can be idle for several minutes.
REQUEST_TIMEOUT_SECONDS = 30
STREAM_TIMEOUT_SECONDS = 300

# The encoding for event streams, which are always UTF-8.
STREAM_ENCODING = 'utf-8'


class ApiProblem(Exception):
    """ A failure the service described.

        Includes the problem document, because its reference identifies
        the error in the service's log.

        Attributes:
            status (int):
                The response status.

            title (str):
                What went wrong, in a few words.

            detail (str, optional):
                The reason, if the response has one.  A server error
                does not include its reason.

            reference (str, optional):
                The identifier the same failure is logged against.

            document (Dict[str, Any]):
                The problem document.
    """

    def __init__(
            self,
            status: int,
            document: Dict[str, Any]
    ) -> None:
        """ Build the failure from the document the service returned.

            Args:
                status (int):
                    The response status.

                document (Dict[str, Any]):
                    The problem document, or what could be read of it.

            Returns:
                None.
        """

        self.status = status
        self.title = document.get('title', 'The request failed.')
        self.detail = document.get('detail')
        self.reference = document.get('reference')
        self.document = document

        super().__init__(
            f'{status} {self.title}'
            + (f': {self.detail}' if self.detail else '')
            + (f' (reference ID {self.reference})' if self.reference else '')
        )


class Client(OperationCaller, Operations):
    """ A client for the star-pass API.

        Sends requests for the generated operations.
    """

    def __init__(
            self,
            base_url: str,
            token: str,
            session: Optional[Session] = None
    ) -> None:
        """ Point the client at a service and give it a credential.

            Args:
                base_url (str):
                    Where the service is, without a trailing path.

                token (str):
                    The bearer token.  Send it only in the Authorization
                    header, because access logs can include query
                    strings.

                session (Session, optional):
                    The HTTP session.  Defaults to None, which creates
                    one.

            Returns:
                None.
        """

        self._base_url = base_url.rstrip('/')
        self._session = session if session is not None else Session()
        self._session.headers['Authorization'] = f'Bearer {token}'

    def _url(
            self,
            path: str,
            **parameters: Any
    ) -> str:
        """ Return the address of one operation.

            Escapes the path values, so that they cannot change the
            request's path.

            Args:
                path (str):
                    The templated path from the specification.

                **parameters (Any):
                    Values for the template's placeholders.

            Returns:
                url (str):
                    The full address.
        """

        filled = path.format(
            **{
                name: quote(str(value), safe='')
                for name, value in parameters.items()
            }
        )

        return f'{self._base_url}{filled}'

    def _raise_for_problem(
            self,
            response: Response
    ) -> None:
        """ Turn a failed response into a failure a caller can catch.

            Args:
                response (Response):
                    The response to check.

            Raises:
                ApiProblem:
                    If the service reported a failure.

            Returns:
                None.
        """

        if response.ok:
            return None

        try:
            document = response.json()

        except ValueError:
            # The response is not a problem document, so it may be from
            # a proxy.
            document = {}

        raise ApiProblem(
            status=response.status_code,
            document=document if isinstance(document, dict) else {}
        )

    def _answer(
            self,
            operation: Operation
    ) -> Any:
        """ Send a request, and return the response.

            Sends the headers only with this request, so that a later
            request does not reuse an idempotency key.

            Args:
                operation (Operation):
                    The call a generated method made.

            Raises:
                ApiProblem:
                    If the service reported a failure.

            Returns:
                answer (Any):
                    The decoded response, or None for a response with no
                    body.
        """

        response = self._session.request(
            method=operation.method,
            url=self._url(
                path=operation.path,
                **operation.parameters
            ),
            json=operation.body,
            headers=operation.headers,
            timeout=REQUEST_TIMEOUT_SECONDS
        )

        self._raise_for_problem(response=response)

        # A response with no body cannot be decoded.
        if response.status_code == NO_CONTENT:
            return None

        return response.json()

    def _stream(
            self,
            method: str,
            path: str,
            **parameters: Any
    ) -> Iterator[StreamEvent]:
        """ Open a stream, and yield its events.

            Returns parsed events, to match the local client.

            Args:
                method (str):
                    The HTTP method.

                path (str):
                    The templated path from the specification.

                **parameters (Any):
                    Values for the template's placeholders.

            Raises:
                ApiProblem:
                    If the service reported a failure.

                StreamProtocolError:
                    If an event's format is invalid.

            Yields:
                event (StreamEvent):
                    The events, in order.
        """

        with self._session.request(
            method=method,
            url=self._url(path=path, **parameters),
            timeout=STREAM_TIMEOUT_SECONDS,
            stream=True
        ) as response:
            self._raise_for_problem(response=response)

            response.encoding = STREAM_ENCODING

            yield from events(
                lines=response.iter_lines(decode_unicode=True)
            )
