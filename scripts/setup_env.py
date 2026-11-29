#!/usr/bin/env python3
""" Write the '.env' a deployment needs, without printing a secret.

        python scripts/setup_env.py

    A deployment needs six values.  The script asks for AMPLIFY_TOKEN
    and GCAL_TOKEN without showing them, and for GCAL_EVENTS_CAL_ID and
    GCAL_PRACTICES_CAL_ID.  It generates STAR_PASS_API_TOKEN and
    STAR_PASS_SESSION_SECRET.  It adds only the values that are missing,
    and never replaces a value.  The file's mode is 0640.

    To test the credentials, use the web UI's Settings screen.
"""

# Imports - Python Standard Library
import os
import secrets
import stat
import sys
from getpass import getpass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Constants
REPOSITORY_ROOT = Path(__file__).parent.parent
TEMPLATE = REPOSITORY_ROOT / '.env.example'
TARGET = REPOSITORY_ROOT / '.env'

# The minimum length of a generated value.  A test checks that it
# matches the minimum length in both services.
MINIMUM_LENGTH = 32

# The standard exit code for Ctrl+C, which is 128 plus SIGINT (2).
INTERRUPTED = 130

# The number of random bytes in a generated value.  Its text is longer
# than MINIMUM_LENGTH.
GENERATED_BYTES = 32

# The names to generate and the credentials to ask for.  A deployment
# does not start without these values and the calendar IDs below.
GENERATED = (
    'STAR_PASS_API_TOKEN',
    'STAR_PASS_SESSION_SECRET'
)
ASKED = (
    ('AMPLIFY_TOKEN', 'Amplify (Galaxy Digital) API bearer token'),
    ('GCAL_TOKEN', 'Google Calendar API key')
)

# A calendar ID is not a secret, so show it while the user types.
PUBLIC = (
    (
        'GCAL_EVENTS_CAL_ID',
        'Google Calendar ID for the events calendar'
    ),
    (
        'GCAL_PRACTICES_CAL_ID',
        'Google Calendar ID for the practices calendar'
    )
)

# The number of values in a complete '.env' file.
REQUIRED_COUNT = len(GENERATED) + len(ASKED) + len(PUBLIC)

# The template's placeholders, which do not count as values.
PLACEHOLDERS = (
    'your-amplify-api-token',
    'your-google-calendar-api-key'
)


def _setting(line: str) -> Optional[Tuple[str, str]]:
    """ Return the name and value a line sets, if it sets one.

        Ignore comments and placeholders.

        Args:
            line (str):
                One line of the file.

        Returns:
            setting (tuple | None):
                The name and its value, or None.
    """

    bare = line.strip()

    if not bare or bare.startswith('#') or '=' not in bare:
        return None

    name, _, value = bare.partition('=')
    value = value.strip()

    if not value or value in PLACEHOLDERS:
        return None

    return name.strip(), value


def already_set(lines: List[str]) -> Dict[str, str]:
    """ Return each name that has a value in the file.

        Args:
            lines (list):
                The file, as lines.

        Returns:
            settings (dict):
                Each name set, and what it is set to.
    """

    settings = {}

    for line in lines:
        found = _setting(line)

        if found is not None:
            settings[found[0]] = found[1]

    return settings


def short(name: str, value: str) -> Optional[str]:
    """ Return a message if a value is not valid.

        Args:
            name (str):
                The value's name.

            value (str):
                The value.

        Returns:
            complaint (str | None):
                What to say about it, or None when it is long enough.
    """

    if name in GENERATED and len(value) < MINIMUM_LENGTH:
        return (
            f'{name} is shorter than {MINIMUM_LENGTH} characters, '
            'which is what the service refuses to start under.'
        )

    if not value:
        return f'{name} is empty.'

    if name in dict(PUBLIC) and value.startswith('/'):
        return (
            f'{name} starts with "/". Give the calendar identifier '
            'alone; the address is built around it.'
        )

    return None


def without_the_template_block(lines: List[str]) -> List[str]:
    """ Return the template without its first block.

        The first block describes the template.  It ends at the first
        blank line.

        Args:
            lines (list):
                The template, as lines.

        Returns:
            lines (list):
                What to write from.
    """

    for position, line in enumerate(lines):
        if not line.strip():
            return lines[position + 1:]

    # Keep a template that has only one block.  Otherwise, the new file
    # would be empty.
    return lines


def written(lines: List[str], values: Dict[str, str]) -> List[str]:
    """ Return the file with each value written where it belongs.

        If the template has a name, even in a comment, its value
        replaces that line.  Other names are added to the end.

        Args:
            lines (list):
                The file, as lines.

            values (dict):
                What to set, by name.

        Returns:
            lines (list):
                The file, with them set.
    """

    remaining = dict(values)
    out = []

    for line in lines:
        bare = line.strip().lstrip('#').strip()
        name = bare.partition('=')[0].strip()

        if '=' in bare and name in remaining:
            out.append(f'{name}={remaining.pop(name)}\n')
        else:
            out.append(line)

    for name, value in remaining.items():
        out.append(f'{name}={value}\n')

    return out


def ask(prompt: str, secret: bool = True) -> str:
    """ Ask for a value and return it.

        Args:
            prompt (str):
                The text to show.

            secret (bool, optional):
                Whether to hide the value.  Defaults to True.

        Returns:
            answer (str):
                What they typed, stripped.
    """

    if secret:
        return getpass(f'{prompt}: ').strip()

    return input(f'{prompt}: ').strip()


def collect(missing: Dict[str, str]) -> Dict[str, str]:
    """ Return a value for every name still needing one.

        Args:
            missing (dict):
                Each name and its description.  If the description is
                empty, generate the value.

        Returns:
            values (dict):
                A value for each.
    """

    values = {}
    public = dict(PUBLIC)

    for name, described in missing.items():
        if not described:
            values[name] = secrets.token_urlsafe(GENERATED_BYTES)
            print(f'{name}: generated')

            continue

        while True:
            typed = ask(
                f'{described} ({name})',
                secret=name not in public
            )
            complaint = short(name, typed)

            if complaint is None:
                values[name] = typed
                print(f'{name}: set')

                break

            print(complaint, file=sys.stderr)

    return values


def main() -> int:
    """ Fill in what '.env' is missing, and say what happened.

        Returns:
            code (int):
                What to exit with.
    """

    if not TEMPLATE.is_file():
        print(f'No {TEMPLATE.name} to write from.', file=sys.stderr)

        return 1

    source = TARGET if TARGET.is_file() else TEMPLATE
    lines = source.read_text(encoding='utf-8').splitlines(keepends=True)

    # The template's first block describes the template, so do not copy
    # it.  Keep the first block of an existing '.env'.
    if source is TEMPLATE:
        lines = without_the_template_block(lines)

    settings = already_set(lines)

    missing = {}

    for name in GENERATED:
        if name not in settings:
            missing[name] = ''

    for name, described in ASKED + PUBLIC:
        if name not in settings:
            missing[name] = described

    for name in sorted(set(GENERATED) & set(settings)):
        print(f'{name}: already set, left alone')

    for name, _ in ASKED + PUBLIC:
        if name in settings:
            print(f'{name}: already set, left alone')

    if not missing:
        print(f'{TARGET.name} has all {REQUIRED_COUNT} values. Nothing to do.')

        return 0

    values = collect(missing)

    TARGET.write_text(
        ''.join(written(lines, values)),
        encoding='utf-8'
    )
    # The API container uses the group permission to read this file. The
    # mounted file keeps its mode, and the image runs as UID 1000.
    os.chmod(TARGET, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP)

    print(f'Wrote {TARGET.name}, readable by you and your group.')

    return 0


def run() -> int:
    """ Run the script, and handle Ctrl+C.

        The file is written after every value is known, so Ctrl+C does
        not change it.

        Returns:
            code (int):
                The exit code, which is 130 for Ctrl+C.
    """

    try:
        return main()

    except KeyboardInterrupt:
        print(
            f'\nStopped. {TARGET.name} was not written.',
            file=sys.stderr
        )

        return INTERRUPTED


if __name__ == '__main__':
    sys.exit(run())
