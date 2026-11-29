#!/usr/bin/env python3
""" Main application script. """

# Imports - Python Standard Library
import argparse
import sys
from json import dumps
from typing import Any, Dict, List, Optional, Sequence, TextIO

# Imports - Third-Party
from slack_sdk.errors import SlackApiError

# Imports - Local
from star_pass.amplify_responses import AmplifyResponses
from star_pass.slack_notify import SlackNotifier
from star_pass._exceptions import StarPassError
from star_pass._helpers import Helpers, require_env_vars
from star_pass._logging import get_logger
from star_pass._reporting import Reporter, ShiftBatch
from star_pass import _defaults
from star_pass_cli import (
    add_commands,
    add_maintenance,
    maintenance_selected,
    run_command,
    run_maintenance,
    selected,
    step_text,
    write
)

# Constants
VERBOSITY_LEVELS = _defaults.VERBOSITY_LEVELS
# Slack destination channels (deployment config; may be None).
SLACK_CHANNEL_ID = _defaults.SLACK_CHANNEL_ID
SLACK_DEV_CHANNEL_ID = _defaults.SLACK_DEV_CHANNEL_ID
# Need IDs summarized when -N is omitted (non-secret deployment config).
SLACK_SUMMARY_NEED_IDS = _defaults.SLACK_SUMMARY_NEED_IDS

# The usage text shows the required options for each run mode without
# brackets.
USAGE = (
    'star-pass runs list [--api-url URL]\n'
    '       star-pass runs {show,revisions,preview,send,delete} RUN '
    '[--api-url URL]\n'
    '       star-pass runs collect --calendar {events,practices} '
    '--start DATE --last-day DATE\n'
    '       star-pass runs recollect RUN --expected-changes N\n'
    '       star-pass jobs {show,watch,resume} JOB [--api-url URL]\n'
    '       star-pass retention sweep\n'
    '       star-pass -s [-N NEED_ID ...] [-C {true,false}] '
    '[-d DAYS] [-D START_IN_DAYS] [-t TITLE] [-k CHANNEL_ID]'
)

# Initialize helper methods
helpers = Helpers()

# Application logger
logger = get_logger('star_pass.main')


class TerminalReporter(Reporter):
    """ Render core progress and results as terminal text.

        Controls the format of progress messages and the amount of
        detail about each sent batch.
    """

    def __init__(
            self,
            verbosity: str = VERBOSITY_LEVELS[0]
    ) -> None:
        """ TerminalReporter initialization method.

            Args:
                verbosity (str, optional):
                    One of 'VERBOSITY_LEVELS'.  Any other value uses the
                    simplest level.

            Returns:
                None.
        """

        if verbosity in VERBOSITY_LEVELS:
            self.verbosity = verbosity
        else:
            self.verbosity = VERBOSITY_LEVELS[0]

        # Print a blank line before the first step.
        self._started = False

        return None

    def step_started(
            self,
            step: str,
            subject: str = ''
    ) -> None:
        """ Open a status line, leaving it for 'step_finished'.

            Uses the same step names as 'jobs watch'.

            Args:
                step (str):
                    Which one, from 'STEPS'.

                subject (str, optional):
                    The item for the step's message, if it needs one.
                    Defaults to an empty string.

            Returns:
                None.
        """

        prefix = '' if self._started else '\n'
        self._started = True
        write(
            f'{prefix}{step_text(step=step, subject=subject)}...',
            end=''
        )

        return None

    def step_finished(self) -> None:
        """ Close an open status line.

            Args:
                None.

            Returns:
                None.
        """

        write('done.')

        return None

    def step_failed(self) -> None:
        """ End an open status line without a result.

            Args:
                None.

            Returns:
                None.
        """

        write('')

        return None

    def sending_started(
            self,
            opportunities: int
    ) -> None:
        """ Print the number of opportunities in the send.

            Args:
                opportunities (int):
                    How many opportunities the send will work through.

            Returns:
                None.
        """

        noun = 'opportunity' if opportunities == 1 else 'opportunities'
        write(
            f'\nSending shift data to Amplify, across '
            f'{opportunities} {noun}...'
        )

        return None

    def slack_dry_run(
            self,
            payload: List[Dict[str, Any]]
    ) -> None:
        """ Print the Block Kit payload for a Slack message.

            Args:
                payload (List[Dict[str, Any]]):
                    The message's blocks.

            Returns:
                None.
        """

        write(_defaults.SLACK_CHECK_MODE_MESSAGE)
        write(dumps(payload, indent=2))

        return None

    def summary_skipped(self) -> None:
        """ Print a message when there are no shifts to post.

            Args:
                None.

            Returns:
                None.
        """

        write(
            'No shifts fall in the summary\'s dates. The summary was '
            'not posted to Slack.'
        )

        return None

    def opportunity_sent(
            self,
            batch: ShiftBatch
    ) -> None:
        """ Render one opportunity's turn at the chosen verbosity.

            Prints the opportunity's title, and not its need ID.

            Prints the number of shifts Amplify already had, if any.

            Args:
                batch (ShiftBatch):
                    The opportunity, its created shifts, and the shifts
                    it already had.

            Returns:
                None.
        """

        index = batch.index
        title = batch.title
        url = batch.url
        shifts = batch.shifts
        payload = batch.payload

        shift_count = len(shifts)
        shift_noun = 'shift' if shift_count == 1 else 'shifts'
        already = (
            f', {batch.skipped} already in Amplify'
            if batch.skipped
            else ''
        )

        if self.verbosity == VERBOSITY_LEVELS[0]:
            message = (
                f'{index}. {title} - '
                f'{shift_count} new {shift_noun}{already}'
            )

        elif self.verbosity == VERBOSITY_LEVELS[1]:
            message = (
                f'Opportunity Title: {title}\n'
                f'URL: {url}\n'
                f'Shift Count: {shift_count}{already}\n'
            )

            for shift in shifts:
                date_time_string = shift.get('start')
                simple_date = helpers.format_shift_date_simple(
                    date_time_string=date_time_string
                )
                simple_time = helpers.format_shift_time_simple(
                    date_time_string=date_time_string,
                    shift_duration=shift.get('duration')
                )
                message += f'{simple_date}: {simple_time}\n'

        else:
            message = (
                f'URL: {url}\n'
                f'Opportunity Title: {title}\n'
                f'Shift Count: {shift_count}{already}\n'
                f'Payload:\n{dumps(payload, indent=2)}'
            )

        write(message)

        return None


# argparse boolean type converter
def _bool_arg(
        value: str
) -> bool:
    """ Parse a boolean CLI value, reusing the shared converter.

        Raises 'argparse.ArgumentTypeError' for an invalid value, so
        that argparse prints the message with the valid values.

        Args:
            value (str):
                Raw argument value.

        Raises:
            argparse.ArgumentTypeError:
                If 'value' is not a recognized boolean string.

        Returns:
            bool:
                The parsed boolean value.
    """

    try:
        return helpers.convert_to_bool(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _split_need_ids(
        values: Sequence[str]
) -> list:
    """ Expand comma-separated need IDs into a de-duplicated list.

        Args:
            values (Sequence[str]):
                Raw '-N' values, each possibly comma-separated.

        Returns:
            need_ids (list):
                The IDs, in order, without duplicates or blanks.
    """

    need_ids = []
    for value in values:
        for need_id in value.split(','):
            need_id = need_id.strip()
            if need_id and need_id not in need_ids:
                need_ids.append(need_id)

    return need_ids


def resolve_need_ids(
        values: Optional[Sequence[str]],
        stdin: Optional[TextIO] = None
) -> list:
    """ Resolve the need IDs to summarize from the available sources.

        Uses the '-N' values.  '-N -' also reads IDs from stdin.
        Without '-N', uses 'SLACK_SUMMARY_NEED_IDS'.

        Args:
            values (Sequence[str], optional):
                Raw '-N' values, or None when the option was omitted.

            stdin (TextIO, optional):
                Stream read for a '-' value.  Defaults to 'sys.stdin'.

        Returns:
            need_ids (list):
                The resolved IDs, in order and without duplicates.
    """

    if not values:
        return _split_need_ids(values=SLACK_SUMMARY_NEED_IDS)

    # '-' reads the IDs from stdin.
    explicit = [value for value in values if value != '-']
    if '-' in values:
        stream = stdin if stdin is not None else sys.stdin
        explicit.extend(stream.read().split())

    return _split_need_ids(values=explicit)


# Build the command-line argument parser
def build_parser() -> argparse.ArgumentParser:
    """ Build the command-line argument parser.

        Select a command, such as "runs collect" or "jobs watch", or use
        '-s/--post-slack-summary' for the Slack sign-up summary.  The
        API does not provide the summary.

        'main' checks for the options that a run mode requires.

        Args:
            None.

        Returns:
            parser (argparse.ArgumentParser):
                The configured argument parser.
    """

    parser = argparse.ArgumentParser(
        prog='star-pass',
        usage=USAGE,
        description=(
            'Automate volunteer-shift management in Galaxy Digital '
            'Amplify.'
        )
    )

    # Do not make this option required, because commands do not use it.
    # 'main' checks for a command or a run mode.
    mode_group = parser.add_argument_group('run mode')
    mode_group.add_argument(
        '-s', '--post-slack-summary',
        action='store_true',
        help='Post a shift sign-up summary to Slack.'
    )

    # Options for 'post-slack-summary' mode
    slack_group = parser.add_argument_group('post-slack-summary options')
    slack_group.add_argument(
        '-N', '--need-id',
        action='append',
        default=None,
        help=(
            'The need ID to summarize. Separate multiple need IDs with '
            'commas, or pass "-" to read IDs from standard input. '
            'Defaults to SLACK_SUMMARY_NEED_IDS.'
        )
    )
    slack_group.add_argument(
        '-d', '--days',
        type=int,
        default=None,
        help=(
            'Calendar days to summarize, counting today as day one; '
            '1 is today only (default: SLACK_SUMMARY_DAYS, else 1).'
        )
    )
    slack_group.add_argument(
        '-D', '--start-in-days',
        type=int,
        default=None,
        help=(
            'Days from today to the first day covered; 0 starts today, '
            '1 starts tomorrow (default: SLACK_SUMMARY_START_IN_DAYS, '
            'else 0).'
        )
    )
    slack_group.add_argument(
        '-t', '--slack-title',
        default=None,
        help='The message title. Defaults to the summary\'s dates.'
    )
    slack_group.add_argument(
        '-k', '--slack-channel',
        default=None,
        metavar='CHANNEL_ID',
        help=(
            'Slack channel ID to post to (default: SLACK_CHANNEL_ID, '
            'else SLACK_DEV_CHANNEL_ID).'
        )
    )

    slack_group.add_argument(
        '-C', '--check-mode',
        type=_bool_arg,
        default=None,
        metavar='{true,false}',
        help='Dry run without posting the message (default: true).'
    )

    # Add the commands last, so that they are after the run modes in the
    # help text.
    #
    # argparse allows only one set of subparsers.  The maintenance
    # command does not have '--api-url', because the API does not
    # provide it.
    add_maintenance(commands=add_commands(parser=parser))

    return parser


def _command_answered(
        parser: argparse.ArgumentParser,
        args: argparse.Namespace
) -> bool:
    """ Run a command word, if one selected this run.

        Runs the selected command, if there is one.  Exits with an error
        if there is no command and no run mode.

        Args:
            parser (argparse.ArgumentParser):
                The parser, which prints the error for a missing
                selection.

            args (argparse.Namespace):
                The parsed command line.

        Raises:
            SystemExit:
                With a nonzero status when the command fails, or when
                there is no command and no run mode.

        Returns:
            answered (bool):
                Whether a command ran.
    """

    # Check for this command first.  'selected' does not include it,
    # because it is not an API operation.
    if maintenance_selected(args=args):
        run_maintenance()

        return True

    if selected(args=args) is None:
        if not args.post_slack_summary:
            parser.error(
                '-s/--post-slack-summary is required, or a command '
                'such as "runs list"'
            )

        return False

    status = run_command(args=args)

    if status:
        sys.exit(status)

    return True


# Main application function definition
def main(
        argv: Optional[Sequence[str]] = None
) -> None:
    """ Main application.

        Runs the selected run mode, and exits with a nonzero status if
        it raises 'StarPassError'.

        The code that raises 'StarPassError' logs the cause.  Other
        exceptions are not handled.

        Args:
            argv (Optional[Sequence[str]]):
                The arguments to parse.  Defaults to None, which uses
                'sys.argv'.  Tests supply their own arguments.

        Raises:
            SystemExit:
                With status 1 when a run mode reports a failure.

        Returns:
            None.
    """

    try:
        _run(argv=argv)
    except (StarPassError, ValueError, SlackApiError) as error:
        # Format the message first.  Pylint requires brace-style
        # logging, but the 'logging' module uses '%' formatting.
        message = f'The run mode reported a failure: {error!r}'
        logger.debug(message)
        sys.exit(1)

    return None


def _run(
        argv: Optional[Sequence[str]] = None
) -> None:
    """ Parse arguments and run the selected run mode.

        Args:
            argv (Optional[Sequence[str]]):
                The arguments to parse.  Defaults to None, which uses
                'sys.argv'.

        Returns:
            None.
    """

    # Parse CLI arguments (argparse exits non-zero on invalid input)
    parser = build_parser()
    args = parser.parse_args(argv)

    if _command_answered(parser=parser, args=args):
        return None

    # The Slack sign-up summary.
    #
    # Reads from Amplify and posts to Slack.  Do not use a database
    # here, because the scheduled runner does not keep files.
    need_ids = resolve_need_ids(values=args.need_id)
    if not need_ids:
        parser.error(
            '-s/--post-slack-summary requires -N/--need-id or '
            'SLACK_SUMMARY_NEED_IDS'
        )
    if args.days is not None and args.days < 1:
        parser.error(
            '-d/--days must be 1 or greater (1 is today only)'
        )
    if args.start_in_days is not None and args.start_in_days < 0:
        parser.error(
            '-D/--start-in-days must be 0 or greater '
            '(0 starts today)'
        )
    # Apply the check-mode default (dry run) and resolve the channel
    check_mode = (
        True if args.check_mode is None else args.check_mode
    )
    channel = (
        args.slack_channel
        or SLACK_CHANNEL_ID
        or SLACK_DEV_CHANNEL_ID
    )

    # Both modes read from Amplify.  Only a live post needs the Slack
    # token.
    require_env_vars('AMPLIFY_TOKEN')
    if check_mode is False:
        require_env_vars('SLACK_BOT_TOKEN')

    # Announce the run mode
    logger.info(
        'Run mode is "Post Slack Summary"'
    )
    # Build the sign-up summary and post it to Slack
    summary = AmplifyResponses().build_summary(
        need_ids=need_ids,
        title=args.slack_title,
        days=args.days,
        start_in_days=args.start_in_days
    )
    SlackNotifier(
        channel=channel,
        check_mode=check_mode,
        reporter=TerminalReporter()
    ).post_summary(
        summary=summary
    )

    return None


# Run main application function
if __name__ == '__main__':
    main()
