#!/usr/bin/env python3
""" Check the style of comments and docstrings.

        python scripts/check_prose.py <path> [<path> ...]
        python scripts/check_prose.py --changed origin/main

    A comment is short and describes the code as it is now. It does not
    include history, rejected alternatives, or long explanations.

    This checks the length of comments and docstrings, and looks for
    phrases that describe history. It cannot find every problem, so
    reviewers must also check the style.

    Use '--changed <ref>' to check only the files that a branch changes.
"""

# Imports - Python Standard Library
import ast
import re
import subprocess  # nosec B404
import sys
from pathlib import Path
from typing import List, Set

# The maximum number of lines in a module docstring.
MODULE_LIMIT = 20

# The maximum number of lines in a class or function docstring. 'Args:'
# and the other sections are not included.
DOCSTRING_LIMIT = 12

# The maximum number of lines in a comment.
COMMENT_LIMIT = 10

# The sections that end a docstring's description.
FIELDS = ('Args:', 'Returns:', 'Raises:', 'Attributes:', 'Yields:')

# The start of a JSDoc tag, such as '@param'. Like 'Args:', tags are
# not included.
TAG = '@'

# Phrases that describe history. They are specific, so that other text
# is not reported. For example, 'the previous revision' and 'the
# calendar no longer has' can describe a run, so 'the previous' is
# reported only before one of these nouns.
HISTORY = r'(?:approach|version|implementation|behaviou?r|code|' \
          r'comment|sentence|docstring|one|rule|design|' \
          r'return|call|name|value|column|test|line|file)'
NARRATION = (
    # 'used to be', not 'used to': the latter also means  prose-ok
    # 'employed to', as in 'the separator used to group titles'.
    (r'\bused to be\b', 'says what the code used to be'),
    (r'\bpreviously\b', 'says what was previously true'),
    (rf'\bthe previous {HISTORY}\b', 'refers to a previous version'),
    (rf'\bthe old {HISTORY}\b', 'refers to an old version'),
    (r'\bbefore D\d+\b', 'dates itself against a decision'),
    (r'\bwas written (?:before|when)\b', 'dates itself'),
    (r'\blessons? learned\b', 'records a lesson rather than a fact'),
)

# A decision number, which refers to a document outside the repository.
DECISION = re.compile(r'\(D\d+[^)]*\)|\bD\d+\b')

# The characters that can start a line of a comment.
MARKS = ('#', '*', '//', '/*', '"""')

# The text that skips the check for a line.
ESCAPE = 'prose-ok'

# The types of nodes that can have a docstring.
DOCUMENTED = (
    ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef
)

# The file types to check. Skip the generated client, because its
# generator contains the text.
SUFFIXES = ('.py', '.js')
SKIP = ('app/star_pass_client/_operations.py',)


def _module_docstring_lines(text: str) -> int:
    """ Return the number of lines in a module's docstring.

        Args:
            text (str):
                The file.

        Returns:
            lines (int):
                The number of lines, or 0 if there is no docstring.
    """

    doc = ast.get_docstring(ast.parse(text), clean=False)

    return doc.count('\n') + 1 if doc else 0


def _prose_of(docstring: str) -> int:
    """ Return the number of lines before a docstring's sections.

        Args:
            docstring (str):
                The docstring.

        Returns:
            lines (int):
                The number of lines before the first section.
    """

    head = docstring

    for field in FIELDS:
        if field in head:
            head = head[:head.index(field)]

    return len([line for line in head.strip().splitlines() if line.strip()])


def _docstrings_too_long(path: Path, text: str) -> List[str]:
    """ Return the Python docstrings that are too long.

        Args:
            path (Path):
                The file's path.

            text (str):
                The file's contents.

        Returns:
            problems (List[str]):
                A line for each problem.
    """

    if path.suffix != '.py':
        return []

    problems = []
    module = _module_docstring_lines(text)

    if module > MODULE_LIMIT:
        problems.append(
            f'{path}:1: module docstring is {module} lines, over '
            f'{MODULE_LIMIT}'
        )

    for node in ast.walk(ast.parse(text)):
        if not isinstance(
            node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            continue

        doc = ast.get_docstring(node, clean=False)

        if doc and _prose_of(doc) > DOCSTRING_LIMIT:
            problems.append(
                f'{path}:{node.lineno}: {node.name} opens with '
                f'{_prose_of(doc)} lines of prose, over '
                f'{DOCSTRING_LIMIT}'
            )

    return problems


def _limit_for(path: Path, start: int, first: bool, documents: bool) -> int:
    """ Return the maximum number of lines for a comment.

        The first comment in a JavaScript module has the same limit as a
        module docstring. A '/**' comment has the same limit as a
        function docstring.

        Args:
            path (Path):
                The comment's file.

            start (int):
                The comment's first line.

            first (bool):
                True until the first comment ends.

            documents (bool):
                True if the comment starts with '/**'.

        Returns:
            limit (int):
                The maximum number of lines.
    """

    if path.suffix == '.js' and first and start == 1:
        return MODULE_LIMIT

    return DOCSTRING_LIMIT if documents else COMMENT_LIMIT


def _comments_too_long(path: Path, text: str) -> List[str]:
    """ Return the comments that are too long.

        Args:
            path (Path):
                The file's path.

            text (str):
                The file's contents.

        Returns:
            problems (List[str]):
                A line for each problem.
    """

    problems = []
    run = 0
    start = 0
    first = True
    documents = False

    for number, line in enumerate(text.splitlines(), 1):
        bare = line.lstrip()

        if bare.startswith('/**'):
            documents = True

        opens = (
            bare.startswith('#') or bare.startswith('*')
            or bare.startswith('//') or bare.startswith('/*')
        )

        if opens and not bare.lstrip('*/ ').startswith(TAG):
            run += 1
            start = start or number
            continue

        limit = _limit_for(path, start, first, documents)

        if run:
            first = False

        if run > limit:
            problems.append(
                f'{path}:{start}: comment runs {run} lines, over {limit}'
            )

        run = 0
        start = 0
        documents = False

    return problems


def _docstring_lines(text: str) -> Set[int]:
    """ Return the line numbers of a file's docstrings.

        Docstring lines do not start with a comment character, so find
        them with the 'ast' module.

        Args:
            text (str):
                The file.

        Returns:
            numbers (Set[int]):
                The line numbers.
    """

    numbers: Set[int] = set()

    for node in ast.walk(ast.parse(text)):
        body = getattr(node, 'body', None)

        if not isinstance(node, DOCUMENTED) or not body:
            continue

        first = body[0]

        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            numbers.update(range(first.lineno, first.end_lineno + 1))

    return numbers


def _narrates(path: Path, text: str) -> List[str]:
    """ Return the lines that describe history.

        Args:
            path (Path):
                The file's path.

            text (str):
                The file's contents.

        Returns:
            problems (List[str]):
                A line for each problem.
    """

    problems = []
    inside = _docstring_lines(text) if path.suffix == '.py' else set()

    for number, line in enumerate(text.splitlines(), 1):
        bare = line.lstrip()

        if not (number in inside or bare.startswith(MARKS)):
            continue

        # Skip a line that has the escape text.
        if ESCAPE in line:
            continue

        for pattern, why in NARRATION:
            if re.search(pattern, line, flags=re.IGNORECASE):
                problems.append(f'{path}:{number}: {why}')

        if DECISION.search(line):
            problems.append(
                f'{path}:{number}: cites a decision by number; '
                'state the fact instead'
            )

    return problems


def check(path: Path) -> List[str]:
    """ Return the problems in a file's comments and docstrings.

        Args:
            path (Path):
                The file to check.

        Returns:
            problems (List[str]):
                One line for each problem, or an empty list.
    """

    text = path.read_text(encoding='utf-8')

    return (
        _docstrings_too_long(path, text)
        + _comments_too_long(path, text)
        + _narrates(path, text)
    )


def changed(ref: str) -> List[Path]:
    """ Return the files that a branch changes.

        Args:
            ref (str):
                The ref to compare with, such as 'origin/main'.

        Returns:
            paths (List[Path]):
                The files to check.
    """

    # Find 'git' on the PATH, like the rest of this repository.
    finished = subprocess.run(  # nosec B603 B607
        ['git', 'diff', '--name-only', '--diff-filter=d', f'{ref}...HEAD'],
        capture_output=True,
        text=True,
        check=True
    )

    return [
        Path(name) for name in finished.stdout.split()
        if name.endswith(SUFFIXES) and name not in SKIP
    ]


def main(argv: List[str]) -> int:
    """ Check the files, and print any problems.

        Args:
            argv (List[str]):
                The paths, or '--changed' and a ref.

        Returns:
            code (int):
                0 if there are no problems.
    """

    if not argv:
        print(__doc__)
        return 2

    if argv[0] == '--changed':
        paths = changed(argv[1] if len(argv) > 1 else 'origin/main')
    else:
        paths = [
            Path(name) for name in argv
            if name.endswith(SUFFIXES) and name not in SKIP
        ]

    problems: List[str] = []

    for path in paths:
        if path.exists():
            problems.extend(check(path))

    for problem in problems:
        print(problem)

    if problems:
        print(f'\n{len(problems)} problem(s) in {len(paths)} file(s).')
        print('Comments must be short and describe')
        print('the code as it is now.')
        return 1

    print(f'{len(paths)} file(s) within the style.')

    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
