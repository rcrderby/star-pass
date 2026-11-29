#!/usr/bin/env python3
""" Tests for commands that make changes.

    The collections, sends, and resumed jobs are replaced, because other
    tests cover them.  These tests check the commands' arguments and
    output.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict, List, Tuple

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._records import (
    JOB_HOLDER_LOCAL,
    JOB_KIND_COLLECT,
    JOB_STATUS_INTERRUPTED
)
from star_pass._reporting import (
    STEP_READ_CALENDAR,
    STEP_READ_OPPORTUNITIES,
    STEP_READ_OPPORTUNITY,
    STEP_STORE_EVENTS,
    STEPS
)
from star_pass._repository import JobRepository, RunRepository
from star_pass_cli import _sending
from star_pass_cli._commands import run_command
from star_pass_client._stream import StreamEvent

# Constants
# The opportunity every fixture's events send to.
NEED_ID = '905196'


@pytest.fixture(name='collecting_locally')
def fixture_collecting_locally(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """ Replace a local collection.

        'test_collect.py' tests collections.
    """

    def nothing(
        connection: Any,
        run_id: str,
        reporter: Any,
        principal_id: str
    ) -> None:
        """ Stand in for the collection. """
        del connection, run_id, reporter, principal_id

    monkeypatch.setattr('star_pass_client._local_writes.collect', nothing)

    return None


@pytest.fixture(name='resuming_locally')
def fixture_resuming_locally(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """ Replace the work a locally resumed job runs. """

    def nothing(job: Any, principal_id: str) -> Callable[..., None]:
        """ Stand in for the work. """
        del job, principal_id

        return lambda _connection, _reporter: None

    monkeypatch.setattr(
        'star_pass_client._local_writes.work_for',
        nothing
    )

    return None


@pytest.fixture(name='interrupted_locally')
def fixture_interrupted_locally(
    jobs: JobRepository,
    collected: str
) -> str:
    """ Return a job an earlier command left interrupted. """
    job = jobs.create(
        run_id=collected,
        kind=JOB_KIND_COLLECT,
        principal_id='local-cli',
        held_by=JOB_HOLDER_LOCAL
    )
    jobs.start(job_id=job.id)
    jobs.finish(job_id=job.id, status=JOB_STATUS_INTERRUPTED)

    return job.id


@pytest.fixture(name='watching')
def fixture_watching(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """ Return two events from a job, without the API service.

        'test_stream_events.py' tests the stream.
    """

    class Watched:
        """ A client that reports twice and stops. """

        @staticmethod
        def stream_job_events(job_id: str) -> Any:
            """ Yield what a job reported. """
            del job_id

            yield StreamEvent(
                kind='step_started',
                payload={'step': STEP_READ_CALENDAR, 'subject': ''}
            )
            yield StreamEvent(
                kind='job_finished',
                payload={'status': 'succeeded'}
            )

    monkeypatch.setattr(
        'star_pass_cli._commands.client_for',
        lambda api_url: Watched()
    )

    return None


class TestCollectingFromTheCommandLine:
    def test_a_collection_answers_with_the_job_that_did_it(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collecting_locally: None
    ) -> None:
        del collecting_locally

        status = cli(
            'runs', 'collect',
            '--calendar', 'events',
            '--start', '2026-09-01',
            '--last-day', '2026-09-30'
        )
        shown = capsys.readouterr().out

        assert status == 0
        assert 'collect' in shown
        assert 'succeeded' in shown

    @pytest.mark.parametrize('calendar', ('events', 'practices'))
    def test_the_run_collects_the_calendar_it_was_given(
        self,
        cli: Callable[..., int],
        collecting_locally: None,
        runs: RunRepository,
        calendar: str
    ) -> None:
        # Use two calendars, to check that the command uses its
        # argument.
        del collecting_locally

        cli(
            'runs', 'collect',
            '--calendar', calendar,
            '--start', '2026-09-01',
            '--last-day', '2026-09-30'
        )

        assert runs.list_all()[0].calendar == calendar

    def test_a_flag_the_command_needs_is_not_optional(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # Every option is required, because the user must choose what to
        # collect.
        with pytest.raises(SystemExit):
            build_parser().parse_args(
                [
                    'runs', 'collect',
                    '--calendar', 'events',
                    '--start', '2026-09-01'
                ]
            )

    def test_the_window_covers_the_last_day_it_was_given(
        self,
        cli: Callable[..., int],
        collecting_locally: None,
        runs: RunRepository
    ) -> None:
        # The command uses the window's last day, and the API uses the
        # day after it.
        del collecting_locally

        cli(
            'runs', 'collect',
            '--calendar', 'events',
            '--start', '2026-09-01',
            '--last-day', '2026-09-30'
        )
        collected_run = runs.list_all()[0]

        assert collected_run.window_start == '2026-09-01'
        assert collected_run.window_end == '2026-10-01'

    def test_a_date_that_is_not_one_is_reported_and_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collecting_locally: None
    ) -> None:
        del collecting_locally

        status = cli(
            'runs', 'collect',
            '--calendar', 'events',
            '--start', '2026-09-01',
            '--last-day', 'the end of September'
        )

        assert status == 1
        assert 'September' in capsys.readouterr().out


class TestCollectingARunAgain:
    def test_a_recollection_answers_with_the_job_that_did_it(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collecting_locally: None,
        collected: str
    ) -> None:
        del collecting_locally

        status = cli(
            'runs', 'recollect', collected,
            '--expected-changes', '0'
        )

        assert status == 0
        assert 'recollect' in capsys.readouterr().out

    def test_a_change_count_that_has_moved_is_reported_and_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        collecting_locally: None,
        collected: str
    ) -> None:
        # The local client must use the same message as the API.
        del collecting_locally

        status = cli(
            'runs', 'recollect', collected,
            '--expected-changes', '4'
        )

        assert status == 1
        assert '4' in capsys.readouterr().out


class TestReadingWhatAFlagCarries:
    def test_a_count_arrives_as_a_number(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        # This option must be a number.
        with pytest.raises(SystemExit):
            build_parser().parse_args(
                ['runs', 'recollect', 'a-run', '--expected-changes', 'lots']
            )

    def test_a_count_that_is_a_number_is_read_as_one(
        self,
        build_parser: Callable[[], Any]
    ) -> None:
        args = build_parser().parse_args(
            ['runs', 'recollect', 'a-run', '--expected-changes', '3']
        )

        assert args.expected_changes == 3


class TestFollowingAJob:
    def test_each_report_is_written_as_it_arrives(
        self,
        capsys: pytest.CaptureFixture,
        build_parser: Callable[[], Any],
        watching: None
    ) -> None:
        # Print each event when it is received, and not at the end.
        del watching

        status = run_command(
            args=build_parser().parse_args(['jobs', 'watch', 'a-job'])
        )
        shown = capsys.readouterr().out

        assert status == 0
        assert shown.splitlines() == [
            f'Started: {_sending.step_text(step=STEP_READ_CALENDAR)}',
            'The job is over: succeeded'
        ]


class TestHowAJobsReportsAreShown:
    def test_a_report_is_worded_for_a_reader(self) -> None:
        line = _sending.event_line(
            answer=StreamEvent(
                kind='step_started',
                payload={
                    'step': STEP_READ_OPPORTUNITIES,
                    'subject': ''
                }
            )
        )

        assert line == (
            'Started: Reading the Amplify opportunities'
        )

    def test_a_step_is_worded_with_what_it_is_working_on(self) -> None:
        # The step's subject is the opportunity's need ID.
        line = _sending.event_line(
            answer=StreamEvent(
                kind='step_started',
                payload={
                    'step': STEP_READ_OPPORTUNITY,
                    'subject': '905196'
                }
            )
        )

        assert line == (
            'Started: Reading existing shifts for opportunity 905196'
        )

    def test_a_finished_opportunity_names_itself(self) -> None:
        # A send reports every opportunity, including one with no new
        # shifts.
        line = _sending.event_line(
            answer=StreamEvent(
                kind='opportunity_sent',
                payload={
                    'needId': '905196',
                    'title': 'Adult Scrimmages: Skating Officials',
                    'shifts': [],
                    'skipped': 2
                }
            )
        )

        assert line == (
            'Sent to: Adult Scrimmages: Skating Officials'
        )

    def test_a_report_with_no_wording_names_itself(self) -> None:
        # Use the event's kind if it has no text.
        line = _sending.event_line(
            answer=StreamEvent(kind='something_new', payload={})
        )

        assert line == 'something_new'


class TestWhatEachStepIsCalled:
    def test_every_step_the_core_publishes_is_worded(self) -> None:
        assert set(_sending.STEP_PHRASES) == set(STEPS)

    def test_no_wording_is_for_a_step_that_does_not_exist(self) -> None:
        # There must not be any text for a step that does not exist.
        for step in _sending.STEP_PHRASES:
            assert step in STEPS

    def test_a_step_with_no_wording_shows_as_itself(self) -> None:
        assert _sending.step_text(step='invented_later') == (
            'invented_later'
        )

    def test_a_step_says_what_it_is_working_on(self) -> None:
        # The step's subject is the opportunity's need ID.
        assert '106280' in _sending.step_text(
            step=STEP_READ_OPPORTUNITY,
            subject='106280'
        )

    def test_a_step_that_asks_for_nothing_is_left_alone(self) -> None:
        # This step's text does not use a subject.
        assert _sending.step_text(
            step=STEP_STORE_EVENTS,
            subject='106280'
        ) == _sending.STEP_PHRASES[STEP_STORE_EVENTS]


class TestWatchingAndResumingAJob:
    def test_watching_says_why_it_has_no_local_answer(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        job_id: str
    ) -> None:
        # Local mode does not have streams.
        status = cli('jobs', 'watch', job_id)

        assert status == 1
        assert 'local mode' in capsys.readouterr().out

    def test_an_interrupted_job_is_resumed(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        resuming_locally: None,
        interrupted_locally: str
    ) -> None:
        del resuming_locally

        status = cli('jobs', 'resume', interrupted_locally)
        shown = capsys.readouterr().out

        assert status == 0
        assert interrupted_locally in shown
        assert 'succeeded' in shown

    def test_a_job_that_ended_is_reported_and_fails(
        self,
        capsys: pytest.CaptureFixture,
        cli: Callable[..., int],
        resuming_locally: None,
        job_id: str
    ) -> None:
        del resuming_locally

        status = cli('jobs', 'resume', job_id)

        assert status == 1
        assert 'resume an interrupted job' in capsys.readouterr().out


@pytest.fixture(name='sending_locally')
def fixture_sending_locally(
    monkeypatch: pytest.MonkeyPatch,
    amplify_holds: Callable[..., list]
) -> None:
    """ Replace a local send.

        'test_send.py' tests sends.  Amplify still returns the existing
        shifts, because the command uses them for the number of shifts.
    """
    amplify_holds()

    def nothing(**parameters: Any) -> None:
        """ Stand in for the send. """
        del parameters

    monkeypatch.setattr('star_pass_client._local_writes.send', nothing)

    return None


@pytest.fixture(name='asking_to_send')
def fixture_asking_to_send(
    capsys: pytest.CaptureFixture,
    cli: Callable[..., int],
    sending_locally: None,
    collected: str
) -> Callable[[], Tuple[int, str]]:
    """ Return a function that sends the collected run.

        The send does not change Amplify.  Each test sets the user's
        answer.
    """
    del sending_locally

    def ask() -> Tuple[int, str]:
        """ Send the run, and return the exit status and output. """
        return cli('runs', 'send', collected), capsys.readouterr().out

    return ask


@pytest.fixture(name='asked_to_send')
def fixture_asked_to_send(
    monkeypatch: pytest.MonkeyPatch,
    window_document: dict
) -> List[Dict[str, Any]]:
    """ Replace the API for a send, and record its request.

        'test_send.py' tests sends.
    """
    asked: List[Dict[str, Any]] = []

    class Sending:
        """ A client with one run, three shifts to create, and a memory. """

        @staticmethod
        def get_run(run_id: str) -> Dict[str, Any]:
            """ Return the run being sent. """
            return {
                'id': run_id,
                'calendar': 'events',
                'window': dict(window_document)
            }

        @staticmethod
        def get_preview(run_id: str) -> Dict[str, Any]:
            """ Return a preview. """
            del run_id

            return {
                'totals': {
                    'willCreate': 3,
                    'alreadyInAmplify': 1,
                    'repeatedRows': 0,
                    'blockingEvents': 0
                },
                'rows': [],
                'skipped': [],
                'blockers': []
            }

        @staticmethod
        def send_run(**parameters: Any) -> Dict[str, Any]:
            """ Record the send's arguments. """
            asked.append(parameters)

            return {
                'id': 'a-job',
                'runId': parameters['run_id'],
                'kind': 'send',
                'status': 'queued',
                'createdAt': '2026-09-01T00:00:00+00:00',
                'startedAt': None,
                'finishedAt': None,
                'detail': None
            }

    monkeypatch.setattr(
        'star_pass_cli._commands.client_for',
        lambda api_url: Sending()
    )

    return asked


@pytest.fixture(name='answering')
def fixture_answering(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[[str], None]:
    """ Return a function that sets the user's answer. """

    def sits(answer: str) -> None:
        """ Set the answer to the next question. """
        monkeypatch.setattr(
            'star_pass_cli._confirm.sys.stdin.isatty',
            lambda: True
        )
        monkeypatch.setattr('builtins.input', lambda: answer)

    return sits


class TestConfirmingASend:
    def test_what_is_about_to_happen_is_restated(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None]
    ) -> None:
        answering('n')

        _status, shown = asking_to_send()

        assert 'Would create' in shown
        assert '2026-09-01' in shown
        assert NEED_ID in shown

    def test_an_answer_of_yes_sends(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None]
    ) -> None:
        answering('y')

        status, shown = asking_to_send()

        assert status == 0
        assert 'send' in shown
        assert 'succeeded' in shown

    def test_an_answer_of_no_sends_nothing(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        jobs: JobRepository,
        collected: str
    ) -> None:
        answering('n')

        status, shown = asking_to_send()

        assert status == 0
        assert 'Send canceled.' in shown
        assert jobs.list_for_run(run_id=collected) == []

    def test_pressing_return_sends_nothing(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        jobs: JobRepository,
        collected: str
    ) -> None:
        answering('')

        _status, shown = asking_to_send()

        assert 'Send canceled.' in shown
        assert jobs.list_for_run(run_id=collected) == []

    def test_no_terminal_is_not_a_yes(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        jobs: JobRepository,
        collected: str
    ) -> None:
        # There must be no way to send without confirmation.
        status, shown = asking_to_send()

        assert status == 1
        assert 'interactive terminal' in shown
        assert jobs.list_for_run(run_id=collected) == []

    def test_a_run_with_nothing_left_to_send_is_not_asked_about(
        self,
        asking_to_send: Callable[[], Tuple[int, str]],
        amplify_holds: Callable[..., list],
        make_amplify_shift: Callable[..., dict]
    ) -> None:
        amplify_holds({NEED_ID: [make_amplify_shift()]})

        status, shown = asking_to_send()

        assert status == 0
        assert 'already in Amplify. No shifts were created.' in shown

    def test_the_count_restated_is_the_count_that_would_arrive(
        self,
        capsys: pytest.CaptureFixture,
        build_parser: Callable[[], Any],
        asked_to_send: List[Dict[str, Any]],
        answering: Callable[[str], None]
    ) -> None:
        # The number of shifts must not include those already in
        # Amplify.
        del asked_to_send
        answering('n')

        run_command(
            args=build_parser().parse_args(['runs', 'send', 'a-run'])
        )
        said = [
            line.split()[-1]
            for line in capsys.readouterr().out.splitlines()
            if line.startswith(('Would create', 'Already in Amplify'))
        ]

        assert said == ['3', '1']

    def test_the_count_confirmed_is_the_count_sent(
        self,
        build_parser: Callable[[], Any],
        asked_to_send: List[Dict[str, Any]],
        answering: Callable[[str], None]
    ) -> None:
        # The service refuses the send if the number of shifts changed.
        answering('y')

        run_command(
            args=build_parser().parse_args(['runs', 'send', 'a-run'])
        )

        assert asked_to_send[0]['body'] == {'expectedShiftCount': 3}

    def test_each_attempt_is_claimed_under_a_key_of_its_own(
        self,
        build_parser: Callable[[], Any],
        asked_to_send: List[Dict[str, Any]],
        answering: Callable[[str], None]
    ) -> None:
        # Each attempt must use a new key.
        answering('y')
        words = ['runs', 'send', 'a-run']

        run_command(args=build_parser().parse_args(words))
        run_command(args=build_parser().parse_args(words))

        keys = [asked['idempotency_key'] for asked in asked_to_send]

        assert all(keys)
        assert len(set(keys)) == 2


@pytest.fixture(name='asking_to_delete')
def fixture_asking_to_delete(
    capsys: pytest.CaptureFixture,
    cli: Callable[..., int],
    collected: str
) -> Callable[[], Tuple[int, str]]:
    """ Return a function that deletes the collected run.

        Each test sets the user's answer.
    """

    def ask() -> Tuple[int, str]:
        """ Delete the run, and return the exit status and output. """
        return cli('runs', 'delete', collected), capsys.readouterr().out

    return ask


class TestConfirmingADeletion:
    def test_what_is_about_to_go_is_restated(
        self,
        asking_to_delete: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        collected: str
    ) -> None:
        answering('n')

        _status, shown = asking_to_delete()

        assert collected in shown
        assert 'Events' in shown
        assert 'cannot be undone' in shown

    def test_an_answer_of_no_deletes_nothing(
        self,
        asking_to_delete: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        runs: RunRepository,
        collected: str
    ) -> None:
        answering('n')

        status, shown = asking_to_delete()

        assert status == 0
        assert 'Delete canceled.' in shown
        assert runs.get(run_id=collected) is not None

    def test_an_answer_of_yes_deletes(
        self,
        asking_to_delete: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        runs: RunRepository,
        collected: str
    ) -> None:
        answering('y')

        status, shown = asking_to_delete()

        assert status == 0
        assert 'The run was deleted.' in shown
        assert runs.get(run_id=collected) is None

    @pytest.mark.parametrize('answer', ['', 'no', 'later', 'Y E S'])
    def test_anything_but_yes_deletes_nothing(
        self,
        asking_to_delete: Callable[[], Tuple[int, str]],
        answering: Callable[[str], None],
        runs: RunRepository,
        collected: str,
        answer: str
    ) -> None:
        answering(answer)

        asking_to_delete()

        assert runs.get(run_id=collected) is not None

    def test_no_terminal_to_ask_deletes_nothing(
        self,
        asking_to_delete: Callable[[], Tuple[int, str]],
        runs: RunRepository,
        collected: str
    ) -> None:
        # There must be no way to delete a run without confirmation.
        # The message must be about a deletion, and not a send.
        status, shown = asking_to_delete()

        assert status == 1
        assert 'deletes a run' in shown
        assert runs.get(run_id=collected) is not None
