#!/usr/bin/env python3
""" Read the YAML data models.

    Separate from '_defaults', because '_logging' imports '_defaults'
    and this module uses a logger.

    Reads each model when it is first used, so that callers can handle
    errors.
"""

# Imports - Python Standard Library
from functools import cache
from pathlib import Path
from typing import Any

# Imports - Third-Party
from yaml import safe_load, YAMLError

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError
from ._logging import get_logger

# Constants
FILE_ENCODING = _defaults.FILE_ENCODING

# Module logger
logger = get_logger(__name__)


def _read_model(
        path: Path,
        description: str
) -> Any:
    """ Read one YAML data model.

        Args:
            path (Path):
                Full path to the model file.

            description (str):
                How to name the file in an error message.

        Raises:
            ConfigurationError:
                If the file cannot be read or is not valid YAML.

        Returns:
            model (Any):
                The parsed YAML content.
    """

    try:
        with open(
            file=path,
            mode='rt',
            encoding=FILE_ENCODING
        ) as yaml_data:
            return safe_load(
                stream=yaml_data.read()
            )

    except OSError as error:
        message = f'Cannot read the {description} "{path}": {error}'
        logger.error(message)
        raise ConfigurationError(message) from error

    except YAMLError as error:
        message = f'The {description} "{path}" is not valid YAML: {error}'
        logger.error(message)
        raise ConfigurationError(message) from error


@cache
def get_shifts_info() -> Any:
    """ Return the Amplify shift data model.

        Reads the model once.  Raises an error if the file is missing.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the model cannot be read or is not valid YAML.

        Returns:
            shifts_info (Any):
                The parsed shift data model.
    """

    return _read_model(
        path=_defaults.SHIFTS_INFO_FILE,
        description='shift data model'
    )


@cache
def _get_role_label_model() -> dict:
    """ Return the Slack role label model.

        The file is optional.  Without it, the summary uses the full
        role text.  An invalid file raises an error.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the file exists but cannot be read or parsed.

        Returns:
            model (dict):
                The parsed model, or an empty dict when absent.
    """

    if not _defaults.SLACK_ROLE_LABELS_FILE.is_file():
        return {}

    return _read_model(
        path=_defaults.SLACK_ROLE_LABELS_FILE,
        description='role label model'
    ) or {}


def get_slack_role_labels() -> dict:
    """ Return the short label for each role, keyed on the role.

        A role without a label uses its full text.

        Args:
            None.

        Returns:
            labels (dict):
                Role text mapped to its short form.
    """

    return _get_role_label_model().get('labels') or {}


def get_slack_default_role_label() -> str:
    """ Return the label for an opportunity with no role in its title.

        Args:
            None.

        Returns:
            label (str):
                The configured default, or 'Officials'.
    """

    return _get_role_label_model().get('default') or 'Officials'
