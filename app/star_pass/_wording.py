#!/usr/bin/env python3
""" Text that the package's messages share. """


def counted(
        count: int,
        noun: str,
        plural: str = ''
) -> str:
    """ Return a number and its noun, such as '1 shift'.

        Args:
            count (int):
                How many.

            noun (str):
                The singular noun.

            plural (str):
                The plural noun, if it is not the noun and an 's'.

        Returns:
            text (str):
                Such as '1 shift' or '3 opportunities'.
    """

    many = plural or f'{noun}s'

    return f'{count} {noun if count == 1 else many}'
