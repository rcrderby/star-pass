#!/usr/bin/env python3
""" The frontend service's exceptions.

    Separate from the core's exceptions, because this package must not
    import the core.
"""


class ConfigurationError(Exception):
    """ A required setting is missing or invalid. """
