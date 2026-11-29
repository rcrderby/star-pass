#!/usr/bin/env python3
""" Tests for applying the retention policy in the command line
    interface.

    The command must apply the same retention policy as the API service
    to the local database, and print the results.

    It must **not** be in 'COMMANDS' or have '--api-url', because the
    API does not provide this operation.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass import _defaults
from star_pass._repository import JobRepository, RevisionRepository
from star_pass._retention import Swept
from star_pass_cli._commands import COMMANDS
from star_pass_cli._maintenance import (
    JOB_EVENTS_LABEL,
    NOTHING_REMOVED,
    REVISIONS_LABEL,
    SENT_UNTOUCHED,
    swept_text,
    UNMATCHED_LABEL
)

# Constants
# The command's arguments.
SWEEP = ('retention', 'sweep')


@pytest.fixture(name='sweeping')
def fixture_sweeping(
    build_parser: Callable[[], Any],
    entry_point: Any,
    service_database: Any
) -> Callable[[], None]:
    """ Return a function that runs a command from the entry point.

        Uses 'main', to check that it runs the command.
    """
    del build_parser, service_database

    def run() -> None:
        """ Run 'retention sweep'. """
        return entry_point.main(argv=list(SWEEP))

    return run


class TestWhatItDoes:
    def test_it_applies_the_policy_to_the_local_database(
        self,
        finished_job: str,
        jobs: JobRepository,
        monkeypatch: pytest.MonkeyPatch,
        sweeping: Callable[[], None]
    ) -> None:
        monkeypatch.setattr(_defaults, 'RETENTION_JOB_LOG_DAYS', -1)

        sweeping()

        assert jobs.events(job_id=finished_job) == []

    def test_it_says_what_it_removed(
        self,
        capsys: pytest.CaptureFixture,
        monkeypatch: pytest.MonkeyPatch,
        revisions: RevisionRepository,
        run_id: str,
        sweeping: Callable[[], None]
    ) -> None:
        monkeypatch.setattr(_defaults, 'RETENTION_REVISION_DAYS', -1)
        for _number in range(1, 4):
            revisions.create(run_id=run_id)

        sweeping()

        shown = capsys.readouterr().out
        assert 'Revisions' in shown
        assert '1' in shown

    def test_it_says_so_when_there_was_nothing_to_remove(
        self,
        capsys: pytest.CaptureFixture,
        sweeping: Callable[[], None]
    ) -> None:
        sweeping()

        assert NOTHING_REMOVED in capsys.readouterr().out


class TestWhatItIsNot:
    def test_it_is_not_one_of_the_reading_commands(self) -> None:
        # Every command in 'COMMANDS' must use an API operation.
        assert SWEEP not in {
            (command.group, command.word) for command in COMMANDS
        }

    def test_it_offers_no_service_to_ask(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # The API does not provide this operation.
        with pytest.raises(SystemExit):
            build_parser().parse_args(
                list(SWEEP) + ['--api-url', 'https://star-pass.test']
            )

    def test_it_is_still_reachable_from_the_command_line(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # Check that the command is valid without '--api-url'.
        args = build_parser().parse_args(list(SWEEP))

        assert (args.command, args.subcommand) == SWEEP


class TestWhatItReports:
    def test_a_sweep_that_removed_nothing(self) -> None:
        assert swept_text(swept=Swept()) == NOTHING_REMOVED

    def test_a_sweep_that_removed_something_counts_each_kind(
        self
    ) -> None:
        # Compare each label and its value. Do not check only for the
        # numbers, or for the space between columns.
        counted = _counts(
            text=swept_text(
                swept=Swept(
                    job_events=4,
                    revisions=2,
                    unmatched_titles=7
                )
            )
        )

        assert counted == {
            JOB_EVENTS_LABEL: '4',
            REVISIONS_LABEL: '2',
            UNMATCHED_LABEL: '7'
        }

    def test_it_says_the_sent_record_was_not_touched(self) -> None:
        assert SENT_UNTOUCHED in swept_text(swept=Swept(revisions=1))


def _counts(
    text: str
) -> dict:
    """ Return each label and its count from a report. """
    return {
        label: value
        for label, _, value in (
            line.rpartition('  ')
            for line in text.splitlines()
            if '  ' in line
        )
        for label, value in ((label.strip(), value.strip()),)
    }
