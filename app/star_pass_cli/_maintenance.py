#!/usr/bin/env python3
""" Applying the retention policy by hand, to the local database.

    Applies the retention policy to the local database.  The API does
    not provide this operation, so the command is not in 'COMMANDS' and
    does not have '--api-url'.

    The API service applies the policy automatically.  Use this command
    when the service is not running, because the database can include
    volunteers' names.
"""

# Imports - Python Standard Library
import argparse
from typing import Any

# Imports - Local
from star_pass._database import connect
from star_pass._retention import sweep, Swept
from ._output import write
from ._render import labelled

# Constants
# The command's group and name.
MAINTENANCE_GROUP = 'retention'
SWEEP_WORD = 'sweep'

GROUP_SUMMARY = 'Apply the retention policy to the local database.'
SWEEP_SUMMARY = 'Apply the retention policy to the local database.'

# The message when there is nothing to remove.
NOTHING_REMOVED = (
    'No data was past its retention period.'
)

# The heading for the counts.
REMOVED_HEADING = 'Removed'

# The label for each count.
JOB_EVENTS_LABEL = 'Job log entries'
REVISIONS_LABEL = 'Revisions'
UNMATCHED_LABEL = 'Unmatched title sightings'

# The message about sent shifts, which are not removed.
SENT_UNTOUCHED = (
    'Shift data sent to Amplify is retained to prevent duplicate shifts.'
)


def add_maintenance(
        commands: Any
) -> None:
    """ Add the maintenance group to the parser's commands.

        Adds the command to the existing subparsers, because argparse
        allows only one set.

        Args:
            commands (Any):
                The subparsers action 'add_commands' returned.

        Returns:
            None.
    """

    group = commands.add_parser(
        MAINTENANCE_GROUP,
        help=GROUP_SUMMARY
    ).add_subparsers(
        dest='subcommand',
        metavar='SUBCOMMAND'
    )
    # This command uses only the local database, so it does not have
    # '--api-url'.
    group.add_parser(
        SWEEP_WORD,
        help=SWEEP_SUMMARY
    )

    return None


def maintenance_selected(
        args: argparse.Namespace
) -> bool:
    """ Return whether the maintenance command is selected.

        Args:
            args (argparse.Namespace):
                The parsed command line.

        Returns:
            selected (bool):
                Whether to sweep.
    """

    return (
        getattr(args, 'command', None) == MAINTENANCE_GROUP
        and getattr(args, 'subcommand', None) == SWEEP_WORD
    )


def run_maintenance() -> None:
    """ Apply the retention policy and say what it removed.

        Opens and closes its own database connection.

        Args:
            None.

        Raises:
            ConfigurationError:
                If the database cannot be opened.

            UpstreamError:
                If a removal fails.

        Returns:
            None.
    """

    connection = connect()

    try:
        write(swept_text(swept=sweep(connection=connection)))

    finally:
        connection.close()

    return None


def swept_text(
        swept: Swept
) -> str:
    """ Return the number of items that were removed.

        Args:
            swept (Swept):
                The result of applying the retention policy.

        Returns:
            text (str):
                The counts, or a message when they are all 0.
    """

    if not swept:
        return NOTHING_REMOVED

    return '\n\n'.join(
        (
            REMOVED_HEADING,
            labelled(
                pairs=(
                    (JOB_EVENTS_LABEL, str(swept.job_events)),
                    (REVISIONS_LABEL, str(swept.revisions)),
                    (UNMATCHED_LABEL, str(swept.unmatched_titles))
                )
            ),
            SENT_UNTOUCHED
        )
    )
