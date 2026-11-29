#!/usr/bin/env python3
""" What the front-end service raises when it cannot run.

    Separate from the core's exceptions, because this package must not
    import the core.
"""


class ConfigurationError(Exception):
    """ The service cannot run on what it was given. """
