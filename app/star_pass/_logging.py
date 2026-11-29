#!/usr/bin/env python3
""" Logging configuration for the star_pass package.

    Configures the package loggers.  'LOG_LEVEL' sets their level, and
    defaults to 'INFO'.

    Use a logger for diagnostics.  Use a 'Reporter' for progress.
"""

# Imports - Python Standard Library
from datetime import datetime, timezone
import json
import logging
import sys

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError

# Constants
PACKAGE_LOGGER_NAME = 'star_pass'
LOG_LEVEL = _defaults.LOG_LEVEL

# The packages that use 'LOG_LEVEL'.  Add new packages to this list. The
# root logger formats the records from every package.
APPLICATION_LOGGERS = (
    'star_pass',
    'star_pass_api',
    'star_pass_bff',
    'star_pass_cli',
    'star_pass_client',
    'star_pass_contract'
)

# The valid log levels, by name.
LEVELS = {
    'CRITICAL': logging.CRITICAL,
    'ERROR': logging.ERROR,
    'WARNING': logging.WARNING,
    'INFO': logging.INFO,
    'DEBUG': logging.DEBUG
}

# Uvicorn's loggers, which have their own handlers and do not propagate.
SERVER_LOGGERS = (
    'uvicorn',
    'uvicorn.access',
    'uvicorn.error'
)


class JSONFormatter(logging.Formatter):
    """ Render a record as one line of JSON.

        Each record is one line of JSON.

        **Do not include extra attributes or arguments**, because they
        are not redacted.

        Redact each message before logging it.  This class does not
        redact messages, including those from Uvicorn.

        Includes exception text.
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


def _resolve_level(
        level_name: str
) -> int:
    """ Convert a level name to a 'logging' level value.

        Raises an error for an invalid level.

        Args:
            level_name (str):
                Case-insensitive level name (for example, 'INFO').

        Raises:
            ConfigurationError:
                When the name is not a level.

        Returns:
            int:
                The matching 'logging' level.
    """

    level = LEVELS.get(level_name.strip().upper())

    if level is None:
        raise ConfigurationError(
            f'LOG_LEVEL must be one of {", ".join(LEVELS)}, and is '
            f'{level_name!r}. It is read from the environment or the '
            '.env file at the repository root (see .env.example).'
        )

    return level


def configure_logging() -> logging.Logger:
    """ Put every log line on one stream in one format.

        **The root logger's handler** formats records from every
        package.

        **Each package in 'APPLICATION_LOGGERS' uses 'LOG_LEVEL'.**
        Other packages use the root logger's WARNING level.

        Idempotent: repeated calls do not attach a second handler.

        Args:
            None.

        Returns:
            logging.Logger:
                The 'star_pass' package logger.
    """

    root = logging.getLogger()

    if not any(
        isinstance(handler.formatter, JSONFormatter)
        for handler in root.handlers
    ):
        # Use standard error, because the command line writes its
        # results to standard output.
        handler = logging.StreamHandler(stream=sys.stderr)
        handler.setFormatter(JSONFormatter())
        root.addHandler(handler)

    for name in APPLICATION_LOGGERS:
        logging.getLogger(name).setLevel(_resolve_level(LOG_LEVEL))

    return logging.getLogger(PACKAGE_LOGGER_NAME)


def send_server_logs_the_same_way() -> None:
    """ Put the server's own lines through the same handler.

        Uvicorn adds its own handlers and turns off propagation.

        Removes those handlers, so that the root logger's handler
        formats every record.

        **Call this at startup**, because Uvicorn configures its loggers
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
                The logger's name.  Defaults to the package logger's
                name.  Use '__name__' to identify the module.

        Returns:
            logging.Logger:
                A configured logger for 'name'.
    """

    configure_logging()
    return logging.getLogger(name)
