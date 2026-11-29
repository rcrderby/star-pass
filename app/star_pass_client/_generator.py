#!/usr/bin/env python3
""" Writing the client's operations from the committed specification.

    Generates a method for each operation in the API specification, so
    the client has all of the API's operations.

    '_client.py' is not generated.

    The output has a consistent order and format.
"""

# Imports - Python Standard Library
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Constants
# The specification to read, and the file to write.  Use the committed
# specification, so that the API does not need to run.
PACKAGE_DIRECTORY = Path(__file__).parent
REPOSITORY_ROOT = PACKAGE_DIRECTORY.parent.parent
SPECIFICATION_FILE = REPOSITORY_ROOT / 'docs' / 'api' / 'openapi.json'
OPERATIONS_FILE = PACKAGE_DIRECTORY / '_operations.py'

FILE_ENCODING = 'utf-8'

# The content type of an operation that returns a stream.
STREAM_MEDIA_TYPE = 'text/event-stream'

# The Python type for each type of path parameter.
PATH_TYPES = {
    'boolean': 'bool',
    'integer': 'int',
    'number': 'float',
    'string': 'str'
}

# The command that updates the generated file.
REGENERATE_COMMAND = 'python scripts/generate_contract.py'

# The start of the generated file.  It tells readers not to edit the
# file.
HEADER = '''#!/usr/bin/env python3
""" The operations the star-pass API publishes.

    Generated from 'docs/api/openapi.json' by
    'app/star_pass_client/_generator.py'. Do not edit: run
    "{command}" and commit the result.

    One method per operation in the contract, which is what makes
    "the command line client can do anything the web interface can"
    a property of the build rather than a promise. What each
    method sends, and what it does with the answer, is in
    '_client.py'.
"""

# Imports - Python Standard Library
from typing import Any, Callable, Dict, Iterator

# Imports - Local
from ._stream import StreamEvent


# How many methods this class has is how many operations the contract
# publishes, so the usual cap is measuring the API rather than
# anything a person wrote here.
# pylint: disable=too-many-public-methods
class Operations:
    """ One method per operation the contract publishes.

        Mixed into 'Client', which supplies the '_call' and '_stream'
        these methods use.
    """

    # What the other half has to provide.  Declared rather than
    # assumed, so the contract between the generated methods and the
    # written ones is on the page and a checker reading this file
    # alone can see it.
    _call: Callable[..., Any]
    _stream: Callable[..., Iterator[StreamEvent]]
'''


def _summary(
        operation: Dict[str, Any]
) -> str:
    """ Return the one-line description of an operation.

        Args:
            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            summary (str):
                The operation's summary.
    """

    return operation.get('summary', 'Call the operation.').rstrip('.')


def _path_parameters(
        operation: Dict[str, Any]
) -> List[Tuple[str, str]]:
    """ Return an operation's path parameters, in order.

        Includes each parameter's Python type.

        Args:
            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            parameters (List[Tuple[str, str]]):
                The name and Python type of each path parameter.
    """

    return [
        (
            parameter['name'],
            PATH_TYPES.get(
                parameter.get('schema', {}).get('type'),
                'str'
            )
        )
        for parameter in operation.get('parameters', [])
        if parameter.get('in') == 'path'
    ]


def header_argument(
        name: str
) -> str:
    """ Return the argument name for a header.

        Converts the header's name to a Python name.

        Args:
            name (str):
                The header, as the contract publishes it.

        Returns:
            argument (str):
                The same name, as an identifier.
    """

    return name.lower().replace('-', '_')


def _header_parameters(
        operation: Dict[str, Any]
) -> List[str]:
    """ Return the headers an operation requires, in order.

        Includes only required headers.

        Args:
            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            names (List[str]):
                The header names, as the contract publishes them.
    """

    return [
        parameter['name']
        for parameter in operation.get('parameters', [])
        if parameter.get('in') == 'header' and parameter.get('required')
    ]


def _takes_body(
        operation: Dict[str, Any]
) -> bool:
    """ Return whether an operation has a request body.

        Args:
            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            sends (bool):
                Whether the operation has a request body.
    """

    return bool(operation.get('requestBody'))


def _is_stream(
        operation: Dict[str, Any]
) -> bool:
    """ Return whether an operation returns a stream.

        Args:
            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            streaming (bool):
                Whether its successful response is a stream.
    """

    responses = operation.get('responses', {})
    content = responses.get('200', {}).get('content', {})

    return STREAM_MEDIA_TYPE in content


def _method(
        path: str,
        verb: str,
        operation: Dict[str, Any]
) -> str:
    """ Return one operation as a method.

        Args:
            path (str):
                The templated path the operation is served at.

            verb (str):
                The HTTP method.

            operation (Dict[str, Any]):
                The operation from the specification.

        Returns:
            source (str):
                The method, indented to sit in a class body.
    """

    name = operation['operationId']
    parameters = _path_parameters(operation=operation)
    headers = _header_parameters(operation=operation)
    streaming = _is_stream(operation=operation)
    sends = _takes_body(operation=operation)

    # Put the body first and the headers last, so that a new path
    # parameter does not change the order of existing arguments.
    signature = (
        ',\n            body: Dict[str, Any]' if sends else ''
    ) + ''.join(
        f',\n            {parameter}: {kind}'
        for parameter, kind in parameters
    ) + ''.join(
        f',\n            {header_argument(name=header)}: str'
        for header in headers
    )
    sent = ', '.join(
        f"'{header}': {header_argument(name=header)}"
        for header in headers
    )
    arguments = (
        ',\n            body=body' if sends else ''
    ) + (
        f',\n            headers={{{sent}}}' if headers else ''
    ) + ''.join(
        f',\n            {parameter}={parameter}'
        for parameter, _ in parameters
    )
    documented = (
        '\n                body (Dict[str, Any]):'
        '\n                    What the operation is sent, shaped as '
        'the\n                    contract publishes it.\n'
        if sends
        else ''
    ) + ''.join(
        f'\n                {parameter} ({kind}):'
        f'\n                    Value for the path.\n'
        for parameter, kind in parameters
    ) + ''.join(
        f'\n                {header_argument(name=header)} (str):'
        f'\n                    Value for the {header} header.\n'
        for header in headers
    )
    answer = (
        """            event (StreamEvent):
                    One event, in the order they arrive."""
        if streaming
        else """            answer (Any):
                    What the service answered."""
    )

    return f'''
    def {name}(
            self{signature}
    ) -> {'Iterator[StreamEvent]' if streaming else 'Any'}:
        """ {_summary(operation=operation)}.

            Args:{documented or '\n                None.\n'}
            Raises:
                ApiProblem:
                    If the service reported a failure.

            {'Yields' if streaming else 'Returns'}:
    {answer}
        """

        return self.{'_stream' if streaming else '_call'}(
            method='{verb.upper()}',
            path='{path}'{arguments}
        )
'''


def _operations(
        document: Dict[str, Any]
) -> List[Tuple[str, str, Dict[str, Any]]]:
    """ Return every operation the contract publishes, in a fixed order.

        Sorted by method name.

        Args:
            document (Dict[str, Any]):
                The specification.

        Returns:
            operations (List[Tuple[str, str, Dict[str, Any]]]):
                The path, the verb and the operation, by method name.
    """

    found = [
        (path, verb, operation)
        for path, verbs in document.get('paths', {}).items()
        for verb, operation in verbs.items()
    ]

    return sorted(found, key=lambda item: item[2]['operationId'])


def specification() -> Dict[str, Any]:
    """ Return the committed contract.

        Args:
            None.

        Returns:
            document (Dict[str, Any]):
                The OpenAPI document as committed.
    """

    return json.loads(
        SPECIFICATION_FILE.read_text(encoding=FILE_ENCODING)
    )


def render(
        document: Dict[str, Any]
) -> str:
    """ Return the operations as they are written to the file.

        Args:
            document (Dict[str, Any]):
                The specification to generate from.

        Returns:
            rendered (str):
                The module's source.
    """

    return HEADER.format(command=REGENERATE_COMMAND) + ''.join(
        _method(path=path, verb=verb, operation=operation)
        for path, verb, operation in _operations(document=document)
    )


def committed() -> str:
    """ Return the generated file as it is on disk.

        Args:
            None.

        Returns:
            source (str):
                The file's content, or an empty string when there is no
                file.
    """

    if not OPERATIONS_FILE.is_file():
        return ''

    return OPERATIONS_FILE.read_text(encoding=FILE_ENCODING)


def write() -> Path:
    """ Write the generated operations over the committed copy.

        Args:
            None.

        Returns:
            path (Path):
                Where it was written.
    """

    OPERATIONS_FILE.write_text(
        data=render(document=specification()),
        encoding=FILE_ENCODING
    )

    return OPERATIONS_FILE
