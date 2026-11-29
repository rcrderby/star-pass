#!/usr/bin/env python3
""" Finds the modules that a package imports.

    Uses a new process, because the test process has already imported
    most modules.
"""

# Imports - Python Standard Library
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import List

# Constants
REPOSITORY_ROOT = Path(__file__).parent.parent
IMPORT_ROOT = REPOSITORY_ROOT / 'app'


def imported_modules(
        statement: str
) -> List[str]:
    """ Run a statement in a new process, and return the modules it
        imports.

        Args:
            statement (str):
                The Python statement to run. 'app' is on the import
                path.

        Returns:
            loaded (List[str]):
                The names of the imported packages.
    """

    program = (
        'import sys\n'
        f'sys.path.insert(0, {str(IMPORT_ROOT)!r})\n'
        f'{statement}\n'
        "print('\\n'.join(sorted({name.split('.')[0] "
        'for name in sys.modules})))'
    )
    finished = subprocess.run(  # nosec B603
        [sys.executable, '-c', program],
        capture_output=True,
        text=True,
        check=True
    )

    return finished.stdout.split()
