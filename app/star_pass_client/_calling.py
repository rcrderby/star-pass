#!/usr/bin/env python3
""" The shape of an operation call, written once.

    The generated operations call the remote client and the local client
    with the same arguments.

    The remote client sends a request.  The local client uses the
    database.
"""

# Imports - Python Standard Library
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional


@dataclass(frozen=True)
class Operation:
    """ One call of one operation, as a generated method makes it.

        Attributes:
            method (str):
                The operation's HTTP method.

            path (str):
                The operation's path template.

            body (Dict[str, Any], optional):
                The request body, or None.

            headers (Dict[str, str], optional):
                The required headers, such as an idempotency key, or
                None.

            parameters (Dict[str, Any]):
                The path values.  Use a mapping, so that their names do
                not conflict with other arguments.
    """

    method: str
    path: str
    body: Optional[Dict[str, Any]] = None
    headers: Optional[Dict[str, str]] = None
    parameters: Dict[str, Any] = field(default_factory=dict)


class OperationCaller:
    """ Calls a client's '_answer' or '_stream' method for each
        operation.

        The remote client and the local client both inherit from this
        class.
    """

    # Each client must define these methods.
    _answer: Callable[..., Any]

    def _call(
            self,
            method: str,
            path: str,
            body: Optional[Dict[str, Any]] = None,
            headers: Optional[Dict[str, str]] = None,
            **parameters: Any
    ) -> Any:
        """ Run an operation.

            Args:
                method (str):
                    The operation's HTTP method.

                path (str):
                    The operation's path template.

                body (Dict[str, Any], optional):
                    The request body.  Defaults to None.  Keep it
                    separate from the path values, which are added to
                    the path.

                headers (Dict[str, str], optional):
                    The required headers, such as an idempotency key.
                    Defaults to None.

                **parameters (Any):
                    Values the path names.

            Raises:
                ApiProblem:
                    If the operation fails.

            Returns:
                answer (Any):
                    The operation's response.
        """

        return self._answer(
            operation=Operation(
                method=method,
                path=path,
                body=body,
                headers=headers,
                parameters=parameters
            )
        )
