#!/usr/bin/env python3
""" The generated specification, and where the committed copy lives.

    Generates the API specification from the application.  Do not edit
    the committed copy.  The API client is generated from that copy.

    'tests/test_api_spec.py' checks that the committed copy is current.

    Sorted keys and a fixed indent give the file a consistent format.
"""

# Imports - Python Standard Library
import json
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator

# Imports - Local
from . import _defaults
from ._app import create_app

# Constants
# The directory of the committed specification.
SPECIFICATION_DIRECTORY = Path(__file__).parent.parent.parent / 'docs' / 'api'
SPECIFICATION_FILE = SPECIFICATION_DIRECTORY / 'openapi.json'

# The specification file's indent.
SPECIFICATION_INDENT = 2

# Replaces the API token when generating the specification.  The
# specification does not include it.  Bandit reports names that look
# like credentials.
PLACEHOLDER_CREDENTIAL = 'generated-specification-placeholder-value'

# The command that updates the committed specification.
REGENERATE_COMMAND = 'python scripts/generate_contract.py'


@contextmanager
def _configured() -> Iterator[None]:
    """ Supply a token for the duration of the block, if none is set.

        Args:
            None.

        Yields:
            None.
    """

    original = _defaults.API_TOKEN

    if not original:
        _defaults.API_TOKEN = PLACEHOLDER_CREDENTIAL

    try:
        yield

    finally:
        _defaults.API_TOKEN = original


def specification() -> Dict[str, Any]:
    """ Return the specification the service generates.

        Args:
            None.

        Returns:
            document (Dict[str, Any]):
                The OpenAPI document.
    """

    with _configured():
        return create_app().openapi()


def render(
        document: Dict[str, Any]
) -> str:
    """ Return the document as it is written to the committed file.

        Args:
            document (Dict[str, Any]):
                The document to render.

        Returns:
            rendered (str):
                The specification as sorted, indented JSON, with a
                newline at the end.
    """

    return json.dumps(
        document,
        indent=SPECIFICATION_INDENT,
        sort_keys=True
    ) + '\n'


def committed() -> str:
    """ Return the committed copy as it is on disk.

        Args:
            None.

        Returns:
            rendered (str):
                The file's content, or an empty string when there is no
                file.
    """

    if not SPECIFICATION_FILE.is_file():
        return ''

    return SPECIFICATION_FILE.read_text(encoding=_defaults.FILE_ENCODING)


def write() -> Path:
    """ Write the generated specification over the committed copy.

        Args:
            None.

        Returns:
            path (Path):
                Where it was written.
    """

    SPECIFICATION_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True
    )
    SPECIFICATION_FILE.write_text(
        data=render(document=specification()),
        encoding=_defaults.FILE_ENCODING
    )

    return SPECIFICATION_FILE
