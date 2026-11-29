#!/usr/bin/env python3
""" Confirmation of actions that cannot be undone.

    Before a send, the user must review the shift count, dates, and
    opportunities.

    Before a deletion, the user must review the run.

    The user must answer 'y' or 'yes' to confirm.

    Never assume that the answer is yes.  The action is refused when
    there is no terminal, and no option can change this.
"""

# Imports - Python Standard Library
import sys

# Imports - Local
from ._output import write

# The answers that mean yes.  Every other answer, including an empty
# line, means no.
AFFIRMATIVE = frozenset({'y', 'yes'})

# The answers to show after the question, with 'N' as the default.
CHOICES = '[y/N]'

# The messages for each action when there is no terminal.
NO_TERMINAL_TO_SEND = (
    'This command writes to Amplify and requires confirmation. Run it '
    'in an interactive terminal.'
)
NO_TERMINAL_TO_DELETE = (
    'This command deletes a run and requires confirmation. Run it in '
    'an interactive terminal.'
)


class ConfirmationUnavailable(Exception):
    """ There is no terminal for the user's answer.

        This is different from an answer of no.
    """


def confirmed(
        question: str,
        unavailable: str
) -> bool:
    """ Ask a question, and return whether the answer is yes.

        Args:
            question (str):
                The question, without the answers.

            unavailable (str):
                The message for the action when there is no terminal.

        Raises:
            ConfirmationUnavailable:
                If there is no terminal for the user's answer.

        Returns:
            answered (bool):
                Whether the answer is in 'AFFIRMATIVE'.
    """

    if not sys.stdin.isatty():
        raise ConfirmationUnavailable(unavailable)

    write(f'{question} {CHOICES} ', end='')

    return input().strip().lower() in AFFIRMATIVE
