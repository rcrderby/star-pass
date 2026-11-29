#!/usr/bin/env python3
""" Logging configuration for the front-end service.

    One handler on the root logger writes JSON to standard error.

    Each refusal's log line includes its reason and its reference.
"""
# The formatter and the level lookup repeat the core's.  This package
# must not import the core, and 'tests/test_bff_configuration.py' checks
# that it does not.  'tests/test_bff_logging.py' checks that the two
# copies match, and '.github/linters/.jscpd.json' excludes this file.
# pylint: disable=duplicate-code

# Imports - Python Standard Library
from datetime import datetime, timezone
import json
import logging
import sys

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError

# Constants
PACKAGE_LOGGER_NAME = 'star_pass_bff'

# The valid log levels, by name.
LEVELS = {
    'CRITICAL': logging.CRITICAL,
    'ERROR': logging.ERROR,
    'WARNING': logging.WARNING,
    'INFO': logging.INFO,
    'DEBUG': logging.DEBUG
}

# The server's own loggers, which arrive with handlers of their own
# and with 'propagate' off.
SERVER_LOGGERS = (
    'uvicorn',
    'uvicorn.access',
    'uvicorn.error'
)


class JSONFormatter(logging.Formatter):
    """ Render a record as one line of JSON.

        Each record is one line of JSON.

        Do not log credentials.
    """

    def format(
            self,
            record: logging.LogRecord
    ) -> str:
        """ Return the record as a JSON object on one line.

            Args:
                record (logging.LogRecord):
                    The record to render.

            Returns:
                line (str):
                    The record as one line of JSON.  The encoder escapes
                    newlines.
        """

        written = {
            'time': datetime.fromtimestamp(
                record.created,
                tz=timezone.utc
            ).isoformat(),
            'level': record.levelname,
            'logger': record.name,
            'message': record.getMessage()
        }

        if record.exc_info is not None:
            written['exception'] = self.formatException(record.exc_info)

        return json.dumps(written)


def resolve_level(
        level_name: str
) -> int:
    """ Return the level a name asks for.

        Args:
            level_name (str):
                Case-insensitive level name, for example 'INFO'.

        Raises:
            ConfigurationError:
                When the name is not a level.

        Returns:
            level (int):
                The matching 'logging' level.
    """

    level = LEVELS.get(level_name.strip().upper())

    if level is None:
        raise ConfigurationError(
            f'LOG_LEVEL must be one of {", ".join(LEVELS)}, and is '
            f'{level_name!r}.'
        )

    return level


def configure_logging() -> logging.Logger:
    """ Put every log line on one stream in one format.

        The root logger's handler formats records from every package.

        Idempotent: repeated calls do not attach a second handler.

        Args:
            None.

        Raises:
            ConfigurationError:
                When LOG_LEVEL is not a level.

        Returns:
            logging.Logger:
                The package logger.
    """

    root = logging.getLogger()

    if not any(
        isinstance(handler.formatter, JSONFormatter)
        for handler in root.handlers
    ):
        handler = logging.StreamHandler(stream=sys.stderr)
        handler.setFormatter(JSONFormatter())
        root.addHandler(handler)

    logging.getLogger(PACKAGE_LOGGER_NAME).setLevel(
        resolve_level(_defaults.LOG_LEVEL)
    )

    return logging.getLogger(PACKAGE_LOGGER_NAME)


def send_server_logs_the_same_way() -> None:
    """ Put the server's own lines through the same handler.

        Uvicorn adds its own handlers and turns off propagation.

        Removes those handlers, so that the root logger's handler
        formats every record.

        Call this at startup, because Uvicorn configures its loggers
        after this module is imported.

        Args:
            None.

        Returns:
            None.
    """

    for name in SERVER_LOGGERS:
        logger = logging.getLogger(name)
        logger.handlers.clear()
        logger.propagate = True

    return None


def get_logger(
        name: str = PACKAGE_LOGGER_NAME
) -> logging.Logger:
    """ Return a configured logger.

        Args:
            name (str, optional):
                Logger name.  Defaults to the package logger name.
                Pass '__name__' from a module in this package to tag
                records with their source.

        Returns:
            logging.Logger:
                A configured logger for 'name'.
    """

    configure_logging()

    return logging.getLogger(name)
