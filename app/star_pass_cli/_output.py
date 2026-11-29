#!/usr/bin/env python3
""" Where rendered output goes.

    Use this function for all command line output.
"""

# Imports - Python Standard Library
import sys


def write(
        message: str,
        end: str = '\n'
) -> None:
    """ Write one piece of rendered output.

        Args:
            message (str):
                Text to write.

            end (str, optional):
                The text after the message.  Defaults to a newline.  Use
                an empty string to continue on the same line.

        Returns:
            None.
    """

    # Use 'sys.stdout' at the time of the call, so that redirected
    # output works.
    print(message, end=end, file=sys.stdout)

    return None
