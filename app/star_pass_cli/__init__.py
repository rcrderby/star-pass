#!/usr/bin/env python3
""" The commands for the command line interface.

    '__main__.py' has the Slack sign-up summary, which the API does not
    provide. '_commands' has the commands for API operations.

    '_maintenance' applies the retention policy to the local database,
    which the API does not provide.
"""

# Imports - Local
from ._commands import add_commands, run_command, selected
from ._maintenance import (
    add_maintenance,
    maintenance_selected,
    run_maintenance
)
from ._mode import client_for, service_url
from ._output import write
from ._sending import step_text

__all__ = [
    'add_commands',
    'add_maintenance',
    'client_for',
    'maintenance_selected',
    'run_maintenance',
    'run_command',
    'selected',
    'service_url',
    'step_text',
    'write'
]
