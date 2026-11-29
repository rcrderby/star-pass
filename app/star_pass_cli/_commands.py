#!/usr/bin/env python3
""" The commands for API operations, in local or remote mode.

    Each command calls an API operation and prints the response.  The
    responses are the same in local and remote mode.

    'COMMANDS' has each command's operation and print function, and is
    also used to build the parser.

    Prints a client's error and exits with a nonzero status.  Does not
    print a core exception, because the core already logged its cause.

    A write command's 'COMMANDS' entry has a function that converts its
    options to a request.
"""

# Imports - Python Standard Library
import argparse
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple
from uuid import uuid4

# Imports - Local
from star_pass._exceptions import StarPassError
from star_pass_client import ApiProblem, LocalOperationUnavailable
from ._confirm import (
    confirmed,
    ConfirmationUnavailable,
    NO_TERMINAL_TO_DELETE,
    NO_TERMINAL_TO_SEND
)
from ._configuration import (
    calendar_credential_text,
    config_text,
    credential_text,
    unmatched_text
)
from ._mode import API_URL_VARIABLE, client_for
from ._output import write
from ._render import (
    after,
    revisions_table,
    run_detail,
    delete_restatement,
    deleted_text,
    runs_table,
    uncollected_text
)
from ._sending import (
    event_line,
    job_text,
    preview_text,
    send_restatement,
    sent_text
)

# Constants
# The exit status for a command that fails.  A canceled send is not a
# failure.
FAILURE = 1
SUCCESS = 0

# The question to confirm a send.
SEND_QUESTION = 'Create these shifts in Amplify? This cannot be undone.'

# The messages for a send with no new shifts, and for a canceled send.
NOTHING_TO_SEND = (
    'Every shift in this run is already in Amplify. No shifts were '
    'created.'
)
NOT_SENT = 'Send canceled.'
DELETE_QUESTION = (
    'Delete this run and everything in it? This cannot be undone.'
)
NOT_DELETED = 'Delete canceled.'

# The word each group of commands is selected by, and what it covers.
GROUPS = {
    'runs': 'Collect, read and send runs.',
    'jobs': 'Watch and resume the jobs long operations run as.',
    'config': (
        'Read what the deployment was configured with, test the '
        'credential it runs on, and see what its data model has not '
        'matched.'
    )
}


@dataclass(frozen=True)
class Option:
    """ A command line option.

        Attributes:
            flag (str):
                The option's name.

            summary (str):
                The option's help text.

            reads (Callable[[str], Any]):
                A function that converts the option's text.  Defaults to
                keeping the text.

            example (str, optional):
                A value to show in the help, or None.
    """

    flag: str
    summary: str
    reads: Callable[[str], Any] = str
    example: Optional[str] = None

    @property
    def name(self) -> str:
        """ Return what the parsed value is called.

            Args:
                None.

            Returns:
                name (str):
                    The flag as an identifier.
        """

        return self.flag.lstrip('-').replace('-', '_')


@dataclass(frozen=True)
class Command:  # pylint: disable=too-many-instance-attributes
    """ A command and its settings.

        Attributes:
            group (str):
                The command's group, a key of 'GROUPS'.

            word (str):
                The word selecting it within that group.

            summary (str):
                The command's help text.

            operation (str):
                The operation's name in the generated client.

            render (Callable[..., str]):
                The function that formats the response.

            argument (str, optional):
                The operation's path parameter.  Defaults to None.

            options (Tuple[Option, ...]):
                The command's options.  Defaults to none.

            body (Callable[..., Dict[str, Any]], optional):
                The function that converts the options to a request.
                Defaults to None, for an operation with no request body.

            streams (bool):
                Whether the operation returns a stream.  Each event is
                printed when it is received.

            answer (Callable[..., None], optional):
                A function that runs the command, for a command that
                needs more than one operation.  Defaults to None.
    """

    group: str
    word: str
    summary: str
    operation: str
    render: Callable[..., str]
    argument: Optional[str] = None
    options: Tuple[Option, ...] = ()
    body: Optional[Callable[..., Dict[str, Any]]] = None
    streams: bool = False
    answer: Optional[Callable[..., None]] = None


def _collection(
        args: argparse.Namespace
) -> Dict[str, Any]:
    """ Return the request for a collection.

        The command line uses the window's last day.  The API uses the
        day after it.

        Args:
            args (argparse.Namespace):
                The parsed command line.

        Raises:
            ValueError:
                If a date is not a date.

        Returns:
            body (Dict[str, Any]):
                The request the contract publishes.
    """

    return {
        'calendar': args.calendar,
        'window': {
            'start': args.start,
            'end': after(last_day_covered=args.last_day)
        }
    }


def _recollection(
        args: argparse.Namespace
) -> Dict[str, Any]:
    """ Return the request to collect a run again.

        Args:
            args (argparse.Namespace):
                The parsed command line.

        Returns:
            body (Dict[str, Any]):
                The request the contract publishes.
    """

    return {'expectedChangeCount': args.expected_changes}


# Every command, in the order the help lists them.
COMMANDS = (
    Command(
        group='runs',
        word='list',
        summary='List the runs, newest first.',
        operation='list_runs',
        render=runs_table
    ),
    Command(
        group='runs',
        word='show',
        summary=(
            'Show one run, its events, its Amplify opportunities, '
            'and its changes.'
        ),
        operation='get_run',
        render=run_detail,
        argument='run_id'
    ),
    Command(
        group='runs',
        word='revisions',
        summary='List a run\'s revisions, oldest first.',
        operation='list_revisions',
        render=revisions_table,
        argument='run_id'
    ),
    Command(
        group='runs',
        word='uncollected',
        summary=(
            'Show the uncollected events in a run\'s date range.'
        ),
        operation='list_uncollected',
        render=uncollected_text,
        argument='run_id'
    ),
    Command(
        group='runs',
        word='sent',
        summary='Show the shifts a run created in Amplify.',
        operation='list_sent',
        render=sent_text,
        argument='run_id'
    ),
    Command(
        group='runs',
        word='delete',
        summary='Delete a run that has not sent shifts to Amplify.',
        operation='delete_run',
        render=deleted_text,
        argument='run_id',
        answer=lambda command, args: _delete(command=command, args=args)
    ),
    Command(
        group='runs',
        word='preview',
        summary='Show what sending a run would create.',
        operation='get_preview',
        render=preview_text,
        argument='run_id'
    ),
    Command(
        group='runs',
        word='collect',
        summary=(
            'Collect a calendar\'s events within a date range into '
            'a new run.'
        ),
        operation='collect_run',
        render=job_text,
        options=(
            Option(
                flag='--calendar',
                summary='Which configured calendar to read.',
                example='events'
            ),
            Option(
                flag='--start',
                summary='First day to cover, as an ISO date.',
                example='2026-09-01'
            ),
            Option(
                flag='--last-day',
                summary=(
                    'Last day to cover, as an ISO date. The day '
                    'itself, not the day after it.'
                ),
                example='2026-09-30'
            )
        ),
        body=_collection
    ),
    Command(
        group='runs',
        word='recollect',
        summary=(
            'Collect a run again, replacing its events with the '
            'current League Calendar events.'
        ),
        operation='recollect_run',
        render=job_text,
        argument='run_id',
        options=(
            Option(
                flag='--expected-changes',
                summary=(
                    'How many changes this would discard, which '
                    '"runs revisions" reports for the current '
                    'revision. The service refuses a number that no '
                    'longer matches, which is what stops a run that '
                    'has moved on being replaced from a stale reading '
                    'of it.'
                ),
                reads=int,
                example='0'
            ),
        ),
        body=_recollection
    ),
    Command(
        group='runs',
        word='send',
        summary='Create this run\'s shifts in Amplify.',
        operation='send_run',
        render=job_text,
        argument='run_id',
        answer=lambda command, args: _send(command=command, args=args)
    ),
    Command(
        group='jobs',
        word='show',
        summary='Show where a job has got to.',
        operation='get_job',
        render=job_text,
        argument='job_id'
    ),
    Command(
        group='jobs',
        word='watch',
        summary='Follow a job as it reports, until it is over.',
        operation='stream_job_events',
        render=event_line,
        argument='job_id',
        streams=True
    ),
    Command(
        group='jobs',
        word='resume',
        summary='Run an interrupted job again.',
        operation='resume_job',
        render=job_text,
        argument='job_id'
    ),
    Command(
        group='config',
        word='show',
        summary=(
            'Show the settings a collection is carried out under.'
        ),
        operation='get_config',
        render=config_text
    ),
    Command(
        group='config',
        word='credential',
        summary=(
            'Test the Amplify credential and show its last four '
            'characters.'
        ),
        operation='test_credential',
        render=credential_text
    ),
    Command(
        group='config',
        word='calendar-credential',
        summary=(
            'Test the League Calendar key against each calendar and '
            'show its last four characters.'
        ),
        operation='test_calendar_credential',
        render=calendar_credential_text
    ),
    Command(
        group='config',
        word='unmatched',
        summary=(
            'List the titles the shift data model has not matched.'
        ),
        operation='list_unmatched_titles',
        render=unmatched_text
    )
)

# Which command the words on the command line select.
BY_WORDS: Dict[Tuple[str, Optional[str]], Command] = {
    (command.group, command.word): command
    for command in COMMANDS
}


def remote_options() -> argparse.ArgumentParser:
    """ Return the options every command shares.

        Commands use this as a parent parser, so that each one has the
        options for remote mode.

        Args:
            None.

        Returns:
            parser (argparse.ArgumentParser):
                A parser with the shared options.
    """

    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        '--api-url',
        default=None,
        metavar='URL',
        help=(
            'Read from a star-pass service instead of the local '
            f'database. Falls back to {API_URL_VARIABLE}.'
        )
    )

    return shared


def _add_argument(
        parser: argparse.ArgumentParser,
        argument: str
) -> None:
    """ Add a command's path parameter.

        Uses the operation's name for the parameter.

        Args:
            parser (argparse.ArgumentParser):
                The command's own parser.

            argument (str):
                The operation's name for the value.

        Returns:
            None.
    """

    named = argument.split('_')[0]

    parser.add_argument(
        argument,
        metavar=named.upper(),
        help=f'Identifier of the {named} to read.'
    )

    return None


def _add_option(
        parser: argparse.ArgumentParser,
        option: Option
) -> None:
    """ Add a command's option.

        Every option is required.  Do not add default values, because
        the user must choose what to collect or discard.

        Args:
            parser (argparse.ArgumentParser):
                The command's own parser.

            option (Option):
                What to add.

        Returns:
            None.
    """

    parser.add_argument(
        option.flag,
        required=True,
        type=option.reads,
        metavar=option.name.split('_')[-1].upper(),
        help=(
            option.summary
            if option.example is None
            else f'{option.summary} For example: {option.example}.'
        )
    )

    return None


def add_commands(
        parser: argparse.ArgumentParser
) -> Any:
    """ Add the reading commands to a parser.

        Adds a command for each entry in 'COMMANDS'.

        Returns the subparsers, because argparse allows only one set and
        '_maintenance' must add its command to them.

        Args:
            parser (argparse.ArgumentParser):
                The parser to add them to.

        Returns:
            commands (Any):
                The subparsers.
    """

    shared = remote_options()
    commands = parser.add_subparsers(
        dest='command',
        metavar='COMMAND',
        title='commands'
    )
    groups: Dict[str, Any] = {}

    for command in COMMANDS:
        if command.group not in groups:
            groups[command.group] = commands.add_parser(
                command.group,
                help=GROUPS[command.group]
            ).add_subparsers(
                dest='subcommand',
                metavar='SUBCOMMAND'
            )

        added = groups[command.group].add_parser(
            command.word,
            parents=[shared],
            help=command.summary
        )

        if command.argument is not None:
            _add_argument(parser=added, argument=command.argument)

        for option in command.options:
            _add_option(parser=added, option=option)

    return commands


def _send(
        command: Command,
        args: argparse.Namespace
) -> None:
    """ Preview a send, ask the user to confirm it, and send.

        Reads a new preview for the user to confirm, and sends the
        confirmed shift count.  The send is refused if the count
        changes.

        Creates an idempotency key for each attempt, which stops the
        request from running twice.  The send also reads Amplify, so
        that it does not create a shift twice.

        Args:
            command (Command):
                The selected command.

            args (argparse.Namespace):
                The parsed command line.

        Raises:
            ApiProblem:
                If there is no such run, or it cannot be sent.

            ConfirmationUnavailable:
                If there is no terminal for the user's answer.

            StarPassError:
                If the client's settings are invalid.

        Returns:
            None.
    """

    client = client_for(api_url=args.api_url)
    run_id = getattr(args, command.argument)
    run = client.get_run(run_id=run_id)
    preview = client.get_preview(run_id=run_id)
    creating = preview['totals']['willCreate']

    write(send_restatement(run=run, preview=preview))

    if not creating:
        write(NOTHING_TO_SEND)

        return None

    if not confirmed(
        question=SEND_QUESTION,
        unavailable=NO_TERMINAL_TO_SEND
    ):
        write(NOT_SENT)

        return None

    write(
        command.render(
            answer=client.send_run(
                run_id=run_id,
                body={'expectedShiftCount': creating},
                idempotency_key=uuid4().hex
            )
        )
    )

    return None


def _delete(
        command: Command,
        args: argparse.Namespace
) -> None:
    """ Ask whether to delete a run, and delete it if the answer is yes.

        Shows the run's details for the user to confirm.  The client's
        operation checks whether the run can be deleted.

        Args:
            command (Command):
                The selected command.

            args (argparse.Namespace):
                The parsed command line.

        Raises:
            ApiProblem:
                If there is no such run, or it cannot be deleted.

            ConfirmationUnavailable:
                If there is no terminal for the user's answer.

            StarPassError:
                If the client's settings are invalid.

        Returns:
            None.
    """

    client = client_for(api_url=args.api_url)
    run_id = getattr(args, command.argument)

    write(delete_restatement(run=client.get_run(run_id=run_id)))

    if not confirmed(
        question=DELETE_QUESTION,
        unavailable=NO_TERMINAL_TO_DELETE
    ):
        write(NOT_DELETED)

        return None

    write(command.render(answer=client.delete_run(run_id=run_id)))

    return None


def _answer(
        command: Command,
        args: argparse.Namespace
) -> None:
    """ Run a command's operation, and print the response.

        Args:
            command (Command):
                The selected command.

            args (argparse.Namespace):
                The parsed command line.

        Raises:
            ApiProblem:
                If the service reported a failure.

            LocalOperationUnavailable:
                If the operation is not available in local mode.

            StarPassError:
                If the client's settings are invalid.

        Returns:
            None.
    """

    if command.answer is not None:
        return command.answer(command=command, args=args)

    client = client_for(api_url=args.api_url)
    answer = getattr(client, command.operation)(
        **_asked(command=command, args=args)
    )

    if command.streams:
        # Print each event when it is received.
        for event in answer:
            write(command.render(answer=event))

        return None

    write(command.render(answer=answer))

    return None


def _asked(
        command: Command,
        args: argparse.Namespace
) -> Dict[str, Any]:
    """ Return what one command gives its operation.

        Args:
            command (Command):
                The selected command.

            args (argparse.Namespace):
                The parsed command line.

        Raises:
            ValueError:
                If a value the body is built from cannot be read.

        Returns:
            asked (Dict[str, Any]):
                What to call the operation with.
    """

    asked: Dict[str, Any] = {}

    if command.argument is not None:
        asked[command.argument] = getattr(args, command.argument)

    if command.body is not None:
        asked['body'] = command.body(args=args)

    return asked


def selected(
        args: argparse.Namespace
) -> Optional[Tuple[str, Optional[str]]]:
    """ Return the selected command, if there is one.

        Args:
            args (argparse.Namespace):
                The parsed command line.

        Returns:
            command (Tuple[str, str | None] | None):
                The command and subcommand, or None when there is no
                command.
    """

    command = getattr(args, 'command', None)

    if command is None:
        return None

    return (command, getattr(args, 'subcommand', None))


def run_command(
        args: argparse.Namespace
) -> int:
    """ Run the selected command and report how it went.

        Args:
            args (argparse.Namespace):
                The parsed command line.

        Returns:
            status (int):
                0 when the command succeeds, or 1 when it fails.
    """

    command = selected(args=args)

    if command is None or command not in BY_WORDS:
        # argparse accepts a command with no subcommand.
        named = ' '.join(part for part in command or () if part)
        write(
            f'"{named}" is not a complete command. '
            'Use --help for the list.'
        )

        return FAILURE

    try:
        _answer(command=BY_WORDS[command], args=args)

    except (
        ApiProblem,
        ConfirmationUnavailable,
        LocalOperationUnavailable
    ) as error:
        # The clients and the confirmation do not print these errors.
        write(str(error))

        return FAILURE

    except ValueError as error:
        # An option has an invalid value, such as a date.
        write(str(error))

        return FAILURE

    except StarPassError:
        # The core already logged this error.
        return FAILURE

    return SUCCESS
