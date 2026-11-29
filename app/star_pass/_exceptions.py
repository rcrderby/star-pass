#!/usr/bin/env python3
""" star_pass exception types.

    The core raises these exceptions and does not exit. The command
    line converts them to an exit status, and the API converts them to a
    response.

    Catch 'StarPassError' to handle every type.
"""


class StarPassError(Exception):
    """ The base class for the core's errors.

        The message must describe the failure and how to fix it.
    """


class ConfigurationError(StarPassError):
    """ A setting is missing or invalid.

        To fix this error, change the environment or the data model.
    """


class ValidationError(StarPassError):
    """ The data cannot become a correct shift.

        The data is missing or invalid, or cannot create a correct
        shift. The message identifies the invalid data.
    """


class UpstreamError(StarPassError):
    """ An external service failed, or returned an invalid response.

        The message must not include the response, because it can
        include credentials or volunteers' data.
    """
