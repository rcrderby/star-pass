#!/usr/bin/env python3
""" The reading commands, and which mode they run in.

    These tests check the output of each command.  The tests in
    'tests/two_modes' compare the local and remote clients.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=too-many-arguments,too-many-positional-arguments

# Imports - Python Standard Library
from typing import Any, Callable, List, Tuple

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._exceptions import ConfigurationError
from star_pass._preview import BLOCKER_NO_OPPORTUNITY, BLOCKER_REASONS
from star_pass._records import (
    JOB_KIND_SEND,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_REASONS,
    UNCOLLECTED_SEARCH
)
from star_pass._repository import JobRepository
from star_pass_cli import _mode, _render, _sending
from star_pass_cli._commands import COMMANDS, GROUPS, selected
from star_pass_client import Client, LocalClient
from star_pass_contract import EventView

# Constants
# The opportunity for every event, which is used to find rows in the
# output.
NEED_ID = '905196'

# The labels for an interrupted job and the number of uncollected
# events.
INTERRUPTED_LABEL = 'Interrupted job'
UNCOLLECTED_LABEL = 'Not collected'

# A value for each command's required options.
EXAMPLE_VALUES = {
    'calendar': 'events',
    'start': '2026-09-01',
    'last_day': '2026-09-30',
    'expected_changes': '0'
}


@pytest.fixture(name='previewed')
def fixture_previewed(
    capsys: pytest.CaptureFixture,
    cli: Callable[..., int]
) -> Callable[[str], Tuple[str, list]]:
    """ Return a function that previews a run, and returns an
        opportunity's rows.

        Splits each line into columns.  The opportunity's row is first,
        followed by any existing shifts.
    """

    def read(run_id: str) -> Tuple[str, list]:
        """ Preview the run and return the output and those rows. """
        cli('runs', 'preview', run_id)
        shown = capsys.readouterr().out

        return shown, [
            line.split()
            for line in shown.splitlines()
            if line.startswith(NEED_ID)
        ]

    return read


@pytest.fixture(name='holding_nothing')
def fixture_holding_nothing(
    amplify_holds: Callable[..., None]
) -> None:
    """ Return opportunities that have no shifts.

        There are no live requests.
    """
    amplify_holds()

    return None


class TestChoosingAMode:
    def test_no_address_reads_the_local_database(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Local mode is the default, and does not need the API service.
        monkeypatch.delenv(_mode.API_URL_VARIABLE, raising=False)

        assert isinstance(_mode.client_for(), LocalClient)

    def test_an_address_reaches_a_service(
        self,
        monkeypatch: pytest.MonkeyPatch,
        api_credential: str
    ) -> None:
        monkeypatch.setenv(_mode.API_TOKEN_VARIABLE, api_credential)

        client = _mode.client_for(api_url='https://star-pass.test')

        assert isinstance(client, Client)

    def test_the_environment_supplies_an_address(
        self,
        monkeypatch: pytest.MonkeyPatch,
        api_credential: str
    ) -> None:
        monkeypatch.setenv(_mode.API_TOKEN_VARIABLE, api_credential)
        monkeypatch.setenv(
            _mode.API_URL_VARIABLE,
            'https://star-pass.test'
        )

        assert isinstance(_mode.client_for(), Client)

    def test_the_flag_beats_the_environment(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The command line option overrides the environment variable.
        monkeypatch.setenv(_mode.API_URL_VARIABLE, 'https://from-env.test')

        assert _mode.service_url(
            supplied='https://from-flag.test'
        ) == 'https://from-flag.test'

    def test_an_address_without_a_credential_is_refused(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The client must refuse this before it sends a request.
        monkeypatch.delenv(_mode.API_TOKEN_VARIABLE, raising=False)

        with pytest.raises(ConfigurationError) as error:
            _mode.client_for(api_url='https://star-pass.test')

        assert _mode.API_TOKEN_VARIABLE in str(error.value)


class TestListingRuns:
    def test_a_run_is_listed(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collected: str
    ) -> None:
        status = cli('runs', 'list')

        assert status == 0
        assert collected in capsys.readouterr().out

    def test_the_table_has_a_header(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collected: str
    ) -> None:
        del collected

        cli('runs', 'list')

        assert 'CALENDAR' in capsys.readouterr().out

    def test_no_runs_says_so_rather_than_showing_a_header(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int]
    ) -> None:
        status = cli('runs', 'list')

        assert status == 0
        assert capsys.readouterr().out.strip() == 'There are no runs.'

    def test_a_command_word_without_a_subcommand_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int]
    ) -> None:
        status = cli('runs')

        assert status == 1
        assert 'not a complete command' in capsys.readouterr().out


def labelled_value(
        shown: str,
        label: str
) -> str:
    """ Return the value for a label.

        Checks only the label's line, because other lines can have
        similar IDs.  Ignores spaces, because the space between columns
        can change.
    """
    for row in shown.splitlines():
        if row.startswith(label):
            return row.split()[-1]

    raise AssertionError(f'No "{label}" line was shown')


class TestShowingARun:
    def test_a_run_shows_what_it_is(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        status = cli('runs', 'show', populated)

        assert status == 0
        assert populated in capsys.readouterr().out

    def test_a_run_shows_its_events(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        cli('runs', 'show', populated)
        shown = capsys.readouterr().out

        assert 'EVENTS' in shown
        assert 'Adult Scrimmages' in shown

    def test_a_run_shows_its_opportunities_and_change_log(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        cli('runs', 'show', populated)
        shown = capsys.readouterr().out

        assert 'OPPORTUNITIES' in shown
        assert 'Adult Scrimmages: Skating Officials' in shown
        assert 'CHANGE LOG' in shown

    def test_a_run_shows_the_job_a_stopped_service_left_behind(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        jobs: JobRepository,
        job_principal: str,
        populated: str
    ) -> None:
        # 'jobs resume' needs this ID.  An interrupted job is not the
        # active job.
        job = jobs.create(
            run_id=populated,
            kind=JOB_KIND_SEND,
            principal_id=job_principal
        )
        jobs.interrupt_unfinished()

        cli('runs', 'show', populated)

        assert labelled_value(
            capsys.readouterr().out,
            label=INTERRUPTED_LABEL
        ) == job.id

    def test_a_run_with_nothing_left_behind_shows_no_such_job(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        cli('runs', 'show', populated)

        assert labelled_value(
            capsys.readouterr().out,
            label=INTERRUPTED_LABEL
        ) == _render.NOTHING

    def test_an_unknown_run_says_so_and_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int]
    ) -> None:
        status = cli('runs', 'show', 'no-such-run')

        assert status == 1
        assert 'no-such-run' in capsys.readouterr().out


class TestPreviewingARun:
    def test_a_preview_shows_what_each_opportunity_receives(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        holding_nothing: None,
        populated: str
    ) -> None:
        del holding_nothing

        status = cli('runs', 'preview', populated)
        shown = capsys.readouterr().out

        assert status == 0
        assert 'Would create' in shown
        assert 'Adult Scrimmages: Skating Officials' in shown

    def test_a_blocked_event_is_named_with_its_reason(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        holding_nothing: None,
        populated: str
    ) -> None:
        del holding_nothing

        cli('runs', 'preview', populated)
        shown = capsys.readouterr().out

        assert 'event-3' in shown
        assert _sending.BLOCKER_PHRASES[BLOCKER_NO_OPPORTUNITY] in shown

    def test_a_blocked_run_says_nothing_can_be_sent(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        holding_nothing: None,
        populated: str
    ) -> None:
        del holding_nothing

        cli('runs', 'preview', populated)

        assert _sending.NOTHING_SENDABLE in capsys.readouterr().out

    def test_a_shift_amplify_already_has_is_shown_as_skipped(
        self,
        previewed: Callable[[str], Tuple[str, list]],
        amplify_holds: Callable[..., None],
        make_amplify_shift: Callable[..., dict],
        populated: str
    ) -> None:
        amplify_holds({NEED_ID: [make_amplify_shift()]})

        shown, (opportunity, skipped) = previewed(populated)

        assert 'Already in Amplify' in shown
        # The last five columns are the new shifts, existing shifts,
        # volunteer count, first date, and last date.
        assert opportunity[-5:] == [
            '1',
            '1',
            '4',
            '2026-09-03',
            '2026-09-03'
        ]
        assert skipped == [NEED_ID, '2026-09-03', '19:15', '21:30']

    def test_a_row_names_the_first_and_last_day_in_that_order(
        self,
        previewed: Callable[[str], Tuple[str, list]],
        holding_nothing: None,
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        del holding_nothing

        add_second_event(date='2026-09-10')
        _shown, (row,) = previewed(collected)

        assert row[-2:] == ['2026-09-03', '2026-09-10']

    def test_a_row_creating_nothing_shows_no_days(
        self,
        previewed: Callable[[str], Tuple[str, list]],
        amplify_holds: Callable[..., None],
        make_amplify_shift: Callable[..., dict],
        collected: str
    ) -> None:
        # There are no new shifts, so there are no dates.
        amplify_holds({NEED_ID: [make_amplify_shift()]})

        _shown, (row, _skipped) = previewed(collected)

        assert row[-2:] == [_render.NOTHING, _render.NOTHING]


class TestShowingAJob:
    def test_a_job_shows_where_it_has_got_to(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        job_id: str
    ) -> None:
        status = cli('jobs', 'show', job_id)
        shown = capsys.readouterr().out

        assert status == 0
        assert job_id in shown
        assert 'queued' in shown

    def test_an_unknown_job_says_so_and_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int]
    ) -> None:
        status = cli('jobs', 'show', 'no-such-job')

        assert status == 1
        assert 'no-such-job' in capsys.readouterr().out


class TestWhatACommandShows:
    def test_the_window_is_shown_by_the_last_day_it_covers(self) -> None:
        # The output must use the last day.  Other tests check that the
        # date is correct.
        assert _render.window_text(
            window={
                'start': '2026-09-01',
                'end': '2026-10-01',
                'lastDay': '2026-09-30'
            }
        ) == '2026-09-01 to 2026-09-30'

    def test_the_exclusive_end_is_never_what_is_shown(self) -> None:
        # Do not use 'end', which is the day after the last day.
        assert _render.window_text(
            window={
                'start': '2026-09-01',
                'end': '2026-09-02',
                'lastDay': '2026-09-01'
            }
        ) == '2026-09-01 to 2026-09-01'

    def test_columns_are_aligned_under_their_headers(self) -> None:
        rendered = _render.table(
            headers=('SHORT', 'NAME'),
            rows=[('a', 'first'), ('bbbbbbb', 'second')]
        )
        header, first, second = rendered.split('\n')

        assert header.index('NAME') == first.index('first')
        assert first.index('first') == second.index('second')

    def test_a_run_with_nothing_unmatched_shows_a_dash(
        self,
        make_run_document: Callable[..., Any]
    ) -> None:
        row = _render.run_row(run=make_run_document(unmatched=0))

        assert row[_render.RUN_HEADERS.index('UNMATCHED')] == '-'

    def test_a_run_with_something_unmatched_shows_the_count(
        self,
        make_run_document: Callable[..., Any]
    ) -> None:
        row = _render.run_row(run=make_run_document(unmatched=3))

        assert row[_render.RUN_HEADERS.index('UNMATCHED')] == '3'

    def test_a_value_an_answer_did_not_carry_shows_a_dash(self) -> None:
        assert _render.shown(value=None) == _render.NOTHING

    def test_a_value_an_answer_carried_shows_itself(self) -> None:
        # Including zero, which is a value and not an absence.
        assert _render.shown(value=0) == '0'

    def test_named_values_are_aligned_on_their_names(self) -> None:
        first, second = _render.labelled(
            pairs=(('Job', 'j-1'), ('Status', 'queued'))
        ).split('\n')

        assert first.index('j-1') == second.index('queued')

    def test_a_section_with_no_rows_says_so(self) -> None:
        rendered = _render.section(
            heading='EVENTS',
            headers=('ID',),
            rows=[],
            empty='Nothing here.'
        )

        assert rendered == 'EVENTS\nNothing here.'

    def test_a_section_with_rows_shows_them_under_the_heading(
        self
    ) -> None:
        rendered = _render.section(
            heading='EVENTS',
            headers=('ID',),
            rows=[('event-1',)],
            empty='Nothing here.'
        )

        assert rendered == 'EVENTS\nID\nevent-1'


class TestWhatAnEventShows:
    def test_the_written_event_holds_what_the_contract_publishes(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        # The sample event must have the same fields as a real response.
        assert set(make_event_document()) == set(
            EventView.model_json_schema(by_alias=True)['properties']
        )

    def test_an_ordinary_event_is_not_noted(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert _render.event_notes(
            event=make_event_document()
        ) == _render.NOTHING

    def test_an_event_with_no_opportunity_is_noted(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert 'blocks the send' in _render.event_notes(
            event=make_event_document(blocking=True)
        )

    def test_an_event_repeating_another_names_it(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert 'repeats event-1' in _render.event_notes(
            event=make_event_document(duplicateOf='event-1')
        )

    def test_a_shortened_shift_names_the_maximum(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert 'capped at 120' in _render.event_notes(
            event=make_event_document(cappedAt=120)
        )

    def test_a_fuzzy_match_is_noted_with_its_score(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert 'a score of 71' in _render.event_notes(
            event=make_event_document(
                match={'kind': 'fuzzy', 'keyword': None, 'score': 71}
            )
        )

    def test_a_keyword_match_is_not_noted(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert _render.event_notes(
            event=make_event_document(
                match={
                    'kind': 'keyword',
                    'keyword': 'scrimmage',
                    'score': None
                }
            )
        ) == _render.NOTHING

    def test_an_event_pulled_in_by_hand_is_noted(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert 'manually added' in _render.event_notes(
            event=make_event_document(addedByHand=True)
        )

    def test_an_event_with_no_role_shows_a_dash(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        assert _render.roles_text(
            event=make_event_document(roles=[])
        ) == _render.NOTHING

    def test_a_role_shows_the_volunteers_it_wants_and_its_timing(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        # Two events can use the same opportunity with different
        # offsets.
        assert _render.roles_text(
            event=make_event_document()
        ) == '905196 (4) +15/+30'


class TestWhatAnEventShowsAboutItsTiming:
    def test_the_offsets_are_signed(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        event = make_event_document()
        event['roles'][0]['offsetEnd'] = -30

        assert _render.roles_text(event=event).endswith('+15/-30')

    def test_two_roles_show_their_own_timings(
        self,
        make_event_document: Callable[..., Any]
    ) -> None:
        # The categories use the same opportunity with different
        # offsets.
        event = make_event_document()
        first = event['roles'][0]
        event['roles'] = [
            first,
            {**first, 'offsetStart': -15, 'offsetEnd': 15}
        ]

        assert _render.roles_text(event=event) == (
            '905196 (4) +15/+30, 905196 (4) -15/+15'
        )


class TestWhatAnOpportunityShows:
    def test_an_opportunity_shows_what_amplify_says_and_no_timing(
        self
    ) -> None:
        # Each role has its own timing, so it is not shown here.
        assert _render.OPPORTUNITY_HEADERS == ('NEED ID', 'TITLE')
        assert _render.opportunity_row(
            opportunity={
                'needId': '905196',
                'title': 'Adult Scrimmages'
            }
        ) == ['905196', 'Adult Scrimmages']


class TestShowingWhatARunLeftOut:
    @pytest.fixture(name='listed')
    def fixture_listed(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        not_collected: Callable[[str], list],
        populated: str
    ) -> str:
        """ Return the output for a run with uncollected events. """
        not_collected(populated)

        assert cli('runs', 'uncollected', populated) == 0

        return capsys.readouterr().out

    @pytest.fixture(name='rows')
    def fixture_rows(
        self,
        listed: str
    ) -> List[List[str]]:
        """ Return the displayed event rows, split into their columns. """
        return [
            line.split()
            for line in listed.splitlines()
            if line.startswith('gcal-')
        ]

    def test_the_groups_are_headed_by_what_the_reason_means(
        self,
        listed: str
    ) -> None:
        assert _render.UNCOLLECTED_PHRASES[UNCOLLECTED_SEARCH] in listed
        assert _render.UNCOLLECTED_PHRASES[UNCOLLECTED_EXCLUDED] in listed

    def test_an_event_shows_what_the_calendar_said_about_it(
        self,
        listed: str
    ) -> None:
        assert 'Junior Bout' in listed
        assert '2026-09-11' in listed
        assert '18:00-20:00' in listed

    def test_an_all_day_event_shows_no_times_rather_than_empty_ones(
        self,
        rows: List[List[str]]
    ) -> None:
        when = _render.UNCOLLECTED_HEADERS.index('TIME')

        assert [row[when] for row in rows] == [
            '18:00-20:00',
            '19:00-21:00',
            _render.NOTHING,
            '08:00-09:00'
        ]

    def test_only_an_event_that_may_be_pulled_in_is_marked(
        self,
        rows: List[List[str]]
    ) -> None:
        assert [row[-1] for row in rows] == [
            _render.ADDABLE,
            _render.NOTHING,
            _render.NOTHING,
            _render.NOTHING
        ]

    def test_a_run_that_left_nothing_out_says_so(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        status = cli('runs', 'uncollected', populated)

        assert status == 0
        assert 'collected all events' in capsys.readouterr().out

    def test_every_reason_the_core_publishes_is_worded(self) -> None:
        assert set(_render.UNCOLLECTED_PHRASES) == set(UNCOLLECTED_REASONS)

    def test_a_run_showing_one_counts_what_it_left_out(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        not_collected: Callable[[str], list],
        populated: str
    ) -> None:
        left_out = not_collected(populated)

        cli('runs', 'show', populated)

        assert labelled_value(
            capsys.readouterr().out,
            label=UNCOLLECTED_LABEL
        ) == str(len(left_out))


class TestShowingWhatARunSent:
    @pytest.fixture(name='show_sent')
    def fixture_show_sent(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        sent: Any,
        populated: str
    ) -> Callable[..., Tuple[str, List[str]]]:
        """ Return a way to show one sent shift. """

        def show(**recorded: Any) -> Tuple[str, List[str]]:
            """ Return the command's output, and the shift's columns. """
            sent.record(
                run_id=populated,
                identities=[('905196', '2026-09-03', '19:15', '21:30')],
                principal_id='someone',
                idempotency_key='attempt',
                **recorded
            )

            assert cli('runs', 'sent', populated) == 0

            shown = capsys.readouterr().out

            return shown, next(
                line.split()
                for line in shown.splitlines()
                if line.startswith('2026-09-03')
            )

        return show

    def test_each_opportunity_is_headed_and_each_shift_listed(
        self,
        show_sent: Callable[..., Tuple[str, List[str]]]
    ) -> None:
        shown, row = show_sent(slots=[4])

        assert 'Adult Scrimmages: Skating Officials (905196)' in shown
        assert row[:4] == ['2026-09-03', '19:15-21:30', '135', '4']
        assert row[-1] == 'someone'

    def test_a_shift_with_no_recorded_slots_shows_none(
        self,
        show_sent: Callable[..., Tuple[str, List[str]]]
    ) -> None:
        _shown, row = show_sent()

        assert row[3] == _render.NOTHING

    def test_a_run_that_sent_nothing_says_so(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        populated: str
    ) -> None:
        assert cli('runs', 'sent', populated) == 0
        assert 'not created any shifts' in capsys.readouterr().out


class TestWhyAnEventCannotBeSent:
    def test_every_reason_the_core_publishes_is_worded(self) -> None:
        assert set(_sending.BLOCKER_PHRASES) == set(BLOCKER_REASONS)

    def test_a_reason_with_no_wording_shows_as_itself(self) -> None:
        row = _sending.blocker_row(
            blocker={'eventId': 'event-1', 'reason': 'invented_later'}
        )

        assert row[_sending.BLOCKER_HEADERS.index('REASON')] == (
            'invented_later'
        )


def words_for(command: Any) -> List[str]:
    """ Return the shortest command line that selects one command.

        Includes only the required options.
    """
    words = [command.group, command.word]

    if command.argument is not None:
        words.append('a-value')

    for option in command.options:
        words += [option.flag, EXAMPLE_VALUES[option.name]]

    return words


class TestTheCommandsOnOffer:
    def test_every_command_asks_an_operation_both_clients_offer(
        self
    ) -> None:
        # The generated client must have each command's operation.
        for command in COMMANDS:
            assert callable(getattr(LocalClient, command.operation))
            assert callable(getattr(Client, command.operation))

    def test_every_command_belongs_to_a_described_group(self) -> None:
        for command in COMMANDS:
            assert command.group in GROUPS

    def test_every_command_is_reachable_from_the_command_line(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        for command in COMMANDS:
            args = build_parser().parse_args(words_for(command=command))

            assert selected(args=args) == (command.group, command.word)

    def test_every_command_takes_the_address_of_a_service(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        for command in COMMANDS:
            args = build_parser().parse_args(
                words_for(command=command)
                + ['--api-url', 'https://star-pass.test']
            )

            assert args.api_url == 'https://star-pass.test'

    def test_a_command_addresses_what_its_operation_addresses(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # The argument must have the same name as the operation's path
        # parameter.
        for command in COMMANDS:
            if command.argument is None:
                continue

            args = build_parser().parse_args(
                words_for(command=command)
            )

            assert getattr(args, command.argument) == 'a-value'


class TestSelectingACommand:
    def test_a_mode_flag_selects_no_command(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # The Slack summary is a run mode, and not a command.
        args = build_parser().parse_args(['-s', '-N', '5'])

        assert selected(args=args) is None

    def test_a_command_word_selects_a_command(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        args = build_parser().parse_args(['runs', 'list'])

        assert selected(args=args) == ('runs', 'list')


class TestWhatEveryCommandDeclares:
    def test_every_flag_a_command_takes_has_an_example_value(
        self
    ) -> None:
        # EXAMPLE_VALUES must include every required option, so that the
        # other tests check every command.
        assert {
            option.name
            for command in COMMANDS
            for option in command.options
        } <= set(EXAMPLE_VALUES)

    def test_a_command_that_is_sent_something_says_what(self) -> None:
        # A command with options must have a function to create its
        # request, and a command with that function must have options.
        for command in COMMANDS:
            assert bool(command.options) == bool(command.body)
