#!/usr/bin/env python3
""" Rewrite the committed contract and the client generated from it.

    Run this after changing the API's routes, models, scopes or version,
    and commit the files that it writes:

        python scripts/generate_contract.py

    The specification is written from the application.  The client is
    then generated from the specification, so the order is important.

    'tests/test_api_spec.py' and 'tests/test_api_client.py' fail if a
    committed file is out of date.
"""

# Imports - Python Standard Library
import sys
from pathlib import Path

# Add 'app' to the import path before the imports below.  Pytest and the
# container image use the same directory.
sys.path.insert(
    0,
    str(Path(__file__).parent.parent / 'app')
)

# Imports below intentionally follow the path setup above.
# pylint: disable=wrong-import-position

# Imports - Local
from star_pass_api._spec import write as write_specification  # noqa: E402
from star_pass_client._generator import write as write_client  # noqa: E402


def main() -> int:
    """ Write both artifacts and report where they went.

        Args:
            None.

        Returns:
            status (int):
                Zero, for a process that succeeded.
    """

    for write in (write_specification, write_client):
        print(f'Wrote {write()}')

    return 0


if __name__ == '__main__':
    sys.exit(main())
