#!/usr/bin/env python3
""" The stream to write to.

    Use this function for all command line output.
"""

# Imports - Python Standard Library
import sys


def write(
        message: str,
        end: str = '\n'
) -> None:
    """ Write text to the output.

        Args:
            message (str):
                The text to write.

            end (str, optional):
                The text after the message. Defaults to a newline. Use
                an empty string to continue on the same line.

        Returns:
            None.
    """

    # Use 'sys.stdout' at the time of the call, so that redirected
    # output works.
    print(message, end=end, file=sys.stdout)

    return None
