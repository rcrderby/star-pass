#!/usr/bin/env python3
""" Send a revision's shifts to Amplify.

    A send cannot be undone, so these tests also check what is not sent.
    'amplify_holds' replaces 'Helpers.send_api_request', so there are no
    live requests. It returns a list of the requests.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from typing import Any, Callable, Dict, List

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._exceptions import UpstreamError, ValidationError
from star_pass._records import (
    EventRole,
    RUN_STATUS_PARTLY_SENT,
    RUN_STATUS_SENT,
    RUN_STATUS_UNSENT
)
from star_pass._reporting import (
    Reporter,
    ShiftBatch,
    STEP_READ_OPPORTUNITY
)
from star_pass._repository import RunRepository, SentShiftRepository
from star_pass._send import (
    blocked_message,
    finished_message,
    send,
    shifts_url
)

# Constants
# The default event's opportunity and shift, and a second opportunity.
NEED_ID = '905196'
OTHER_NEED_ID = '905197'
IDENTITY = (NEED_ID, '2026-09-03', '19:15', '21:30')

# The user who sends, and the idempotency key. Gitleaks flags names
# that look like credentials.
PRINCIPAL_ID = 'test-principal'
SEND_ATTEMPT = 'send-attempt-one'

# The end of a create request's URL.
CREATE_SUFFIX = '/shifts'


def creates(sent: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """ Return only the create requests. """
    return [
        request for request in sent
        if request['url'].endswith(CREATE_SUFFIX)
    ]


@pytest.fixture(name='already_there')
def fixture_already_there(
    amplify_holds: Callable[..., list],
    make_amplify_shift: Callable[..., dict]
) -> list:
    """ Return the requests to an Amplify that already has the default
        shift.
    """
    return amplify_holds({NEED_ID: [make_amplify_shift()]})


@pytest.fixture(name='half_sent')
def fixture_half_sent(
    answer_requests: Callable[..., list],
    sending: Callable[..., Any],
    collected: str,
    add_second_event: Callable[..., None]
) -> str:
    """ Return a run with a second batch that Amplify refused.

        There are two opportunities. The first is created, and the
        second fails.
    """
    add_second_event(
        date='2026-09-10',
        roles=(EventRole(need_id=OTHER_NEED_ID, slots=2),)
    )
    answer_requests(_refusing_the_second_create())

    with pytest.raises(UpstreamError):
        sending(collected)

    return collected


@pytest.fixture(name='sending')
def fixture_sending(
    connection: sqlite3.Connection
) -> Callable[..., Any]:
    """ Return a function that sends a run with the test database. """

    def run(
        run_id: str,
        key: str = SEND_ATTEMPT,
        reporter: Reporter = None
    ) -> Any:
        """ Send the run. """
        return send(
            connection=connection,
            run_id=run_id,
            reporter=reporter or Reporter(),
            principal_id=PRINCIPAL_ID,
            idempotency_key=key
        )

    return run


class Recording(Reporter):
    """ A reporter that records each event.

        The sending screen uses these events to show its progress.
    """

    def __init__(self) -> None:
        """ Start with no events. """
        self.started: List[int] = []
        self.steps: List[tuple] = []
        self.opportunities: List[ShiftBatch] = []

    def sending_started(self, opportunities: int) -> None:
        """ Record the number of opportunities. """
        self.started.append(opportunities)

    def step_started(self, step: str, subject: str = '') -> None:
        """ Record a step and its subject. """
        self.steps.append((step, subject))

    def opportunity_sent(self, batch: ShiftBatch) -> None:
        """ Record an opportunity's result. """
        self.opportunities.append(batch)


@pytest.fixture(name='recording')
def fixture_recording(
    amplify_holds: Callable[..., list]
) -> Recording:
    """ Return a recorder, with no shifts in Amplify. """
    amplify_holds()

    return Recording()


class TestWhatReachesAmplify:
    def test_one_request_is_sent_per_opportunity(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        # One request can create many shifts.
        add_second_event(date='2026-09-10')
        sent = amplify_holds()

        sending(collected)

        assert [request['url'] for request in creates(sent)] == [
            f'https://api.galaxydigital.com/api/needs/{NEED_ID}/shifts'
        ]

    def test_each_opportunity_gets_its_own_request(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        add_second_event(
            date='2026-09-10',
            roles=(EventRole(need_id=OTHER_NEED_ID, slots=2),)
        )
        sent = amplify_holds()

        sending(collected)

        assert len(creates(sent)) == 2

    def test_a_shift_carries_its_start_length_and_slots(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str
    ) -> None:
        # Amplify uses a start and a length, with no end.
        sent = amplify_holds()

        sending(collected)

        assert creates(sent)[0]['json'] == {
            'shifts': [
                {
                    'start': '2026-09-03 19:15',
                    'duration': '135',
                    'slots': '4'
                }
            ]
        }

    def test_the_opportunity_is_read_before_it_is_written_to(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str
    ) -> None:
        # Read first, to find the missing shifts.
        sent = amplify_holds()

        sending(collected)

        assert [request['method'] for request in sent] == ['GET', 'POST']

    def test_a_shift_amplify_already_has_is_not_sent(
        self,
        already_there: list,
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        add_second_event(date='2026-09-10')
        sent = already_there

        sending(collected)

        assert creates(sent)[0]['json']['shifts'] == [
            {
                'start': '2026-09-10 19:15',
                'duration': '135',
                'slots': '4'
            }
        ]

    def test_an_opportunity_missing_nothing_is_not_written_to(
        self,
        already_there: list,
        sending: Callable[..., Any],
        collected: str
    ) -> None:
        # Do not send an empty create request.
        sent = already_there

        sending(collected)

        assert creates(sent) == []

    def test_two_events_asking_for_one_row_send_it_once(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        add_second_event()
        sent = amplify_holds()

        sending(collected)

        assert len(creates(sent)[0]['json']['shifts']) == 1


class TestWhatASendReports:
    def test_the_send_announces_how_many_opportunities(
        self,
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None],
        recording: Recording
    ) -> None:
        # The sending screen needs this total, because it does not read
        # a preview during a send.
        add_second_event(
            date='2026-09-10',
            roles=(EventRole(need_id=OTHER_NEED_ID, slots=2),)
        )

        sending(collected, reporter=recording)

        assert recording.started == [2]

    def test_two_events_under_one_opportunity_are_one(
        self,
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None],
        recording: Recording
    ) -> None:
        # Count the opportunities, and not the events.
        add_second_event(date='2026-09-10')

        sending(collected, reporter=recording)

        assert recording.started == [1]

    def test_the_read_before_a_write_names_its_opportunity(
        self,
        sending: Callable[..., Any],
        collected: str,
        recording: Recording
    ) -> None:
        # The opportunity's ID is a separate value, so the screen can
        # find its row.
        sending(collected, reporter=recording)

        assert recording.steps == [(STEP_READ_OPPORTUNITY, NEED_ID)]

    def test_an_opportunity_reports_what_it_created(
        self,
        sending: Callable[..., Any],
        collected: str,
        recording: Recording
    ) -> None:
        sending(collected, reporter=recording)
        batch = recording.opportunities[0]

        assert len(batch.shifts) == 1
        assert batch.skipped == 0

    def test_an_opportunity_that_needed_nothing_still_reports(
        self,
        already_there: list,
        sending: Callable[..., Any],
        collected: str
    ) -> None:
        # Report each opportunity, even if it has no new shifts.
        # Otherwise, its row would not finish.
        del already_there
        watching = Recording()

        sending(collected, reporter=watching)
        batch = watching.opportunities[0]

        assert batch.shifts == []
        assert batch.skipped == 1


class TestWhatIsWrittenDown:
    def test_the_shifts_created_are_recorded(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        amplify_holds()

        sending(collected)

        assert sent.already_sent(run_id=collected) == {IDENTITY}

    def test_the_record_says_how_many_slots_each_shift_asked_for(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        amplify_holds()

        sending(collected)

        assert sent.list_for_run(run_id=collected)[0].slots == 4

    def test_the_record_says_who_sent_it_and_under_which_key(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        amplify_holds()

        sending(collected)
        recorded = sent.list_for_run(run_id=collected)[0]

        assert recorded.principal_id == PRINCIPAL_ID
        assert recorded.idempotency_key == SEND_ATTEMPT

    def test_a_shift_that_was_skipped_is_not_recorded(
        self,
        already_there: list,
        sending: Callable[..., Any],
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        # Record only the shifts this run creates.
        del already_there

        sending(collected)

        assert sent.already_sent(run_id=collected) == set()

    def test_only_the_shifts_this_batch_created_are_recorded(
        self,
        already_there: list,
        sending: Callable[..., Any],
        sent: SentShiftRepository,
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        # Only one of the two shifts is new.
        del already_there
        add_second_event(date='2026-09-10')

        sending(collected)

        assert sent.already_sent(run_id=collected) == {
            (NEED_ID, '2026-09-10', '19:15', '21:30')
        }

    def test_the_run_is_sent_and_says_when_it_reached_amplify(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        runs: RunRepository,
        collected: str
    ) -> None:
        # The status and the time are saved together.
        amplify_holds()

        sending(collected)
        run = runs.get(run_id=collected)

        assert run.status == RUN_STATUS_SENT
        assert run.sent_at is not None

    def test_a_run_that_found_everything_already_there_is_sent(
        self,
        already_there: list,
        sending: Callable[..., Any],
        runs: RunRepository,
        collected: str
    ) -> None:
        # There is nothing left to send.
        del already_there

        sending(collected)

        assert runs.get(run_id=collected).status == RUN_STATUS_SENT

    def test_a_run_asking_for_nothing_is_left_where_it_was(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        runs: RunRepository,
        run_id: str,
        revision: int
    ) -> None:
        # A run that did not send any shifts can still be collected
        # again.
        del revision
        amplify_holds()
        runs.set_status(run_id=run_id, status=RUN_STATUS_UNSENT)

        sending(run_id)

        assert runs.get(run_id=run_id).status == RUN_STATUS_UNSENT
        assert runs.get(run_id=run_id).sent_at is None

    def test_a_send_that_failed_part_way_leaves_the_run_partly_sent(
        self,
        half_sent: str,
        runs: RunRepository
    ) -> None:
        assert runs.get(run_id=half_sent).status == RUN_STATUS_PARTLY_SENT

    def test_the_batch_that_succeeded_stays_recorded(
        self,
        half_sent: str,
        sent: SentShiftRepository
    ) -> None:
        # These shifts are already in Amplify.
        assert sent.already_sent(run_id=half_sent) == {IDENTITY}

    def test_nothing_is_recorded_for_a_request_that_failed(
        self,
        half_sent: str,
        sent: SentShiftRepository
    ) -> None:
        # It is not known whether this request created any shifts.
        assert not [
            shift for shift in sent.list_for_run(run_id=half_sent)
            if shift.need_id == OTHER_NEED_ID
        ]


def _refusing_the_second_create() -> Callable[[dict], dict]:
    """ Return responses that fail the second create request. """
    created: List[str] = []

    def body_for(request: Dict[str, Any]) -> dict:
        """ Answer a read, and reject the second create request. """
        url = request['url']

        if not url.endswith(CREATE_SUFFIX):
            return {'data': {'need_title': 'Need'}}

        created.append(url)

        if len(created) > 1:
            raise UpstreamError('Amplify refused the request.')

        return {}

    return body_for


class TestWhatStopsASend:
    def test_a_blocked_event_stops_the_whole_send(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any],
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        # One blocked event stops the whole send, so that no shifts are
        # missed.
        add_second_event(category=None, roles=())
        sent = amplify_holds()

        with pytest.raises(ValidationError) as refused:
            sending(collected)

        assert str(refused.value) == (
            'The run was not sent because 1 event cannot become a shift. '
            'Correct the event, then send the run again.'
        )
        assert sent == []

    def test_an_unknown_run_is_refused(
        self,
        amplify_holds: Callable[..., list],
        sending: Callable[..., Any]
    ) -> None:
        amplify_holds()

        with pytest.raises(ValidationError) as refused:
            sending('no-such-run')

        assert 'no-such-run' in str(refused.value)

    def test_more_than_one_blocked_event_is_counted_in_the_plural(
        self
    ) -> None:
        assert blocked_message(blocking=3) == (
            'The run was not sent because 3 events cannot become shifts. '
            'Correct the events, then send the run again.'
        )

    def test_a_run_whose_send_finished_is_refused(
        self,
        amplify_holds: Callable[..., list],
        runs: RunRepository,
        sending: Callable[..., Any],
        collected: str
    ) -> None:
        # The run is refused before the service reads Amplify.
        sent = amplify_holds()
        runs.mark_sent(run_id=collected, status=RUN_STATUS_SENT)

        with pytest.raises(ValidationError) as refused:
            sending(collected)

        assert str(refused.value) == finished_message(run_id=collected)
        assert sent == []

    def test_a_partly_sent_run_is_finished(
        self,
        half_sent: str,
        already_there: list,
        runs: RunRepository,
        sent: SentShiftRepository,
        sending: Callable[..., Any]
    ) -> None:
        # Amplify has the first shift, so the send creates the second.
        sending(half_sent, key='send-attempt-two')

        assert [
            request['url'] for request in creates(already_there)
        ] == [shifts_url(need_id=OTHER_NEED_ID)]

        assert runs.get(run_id=half_sent).status == RUN_STATUS_SENT
        assert {
            shift.need_id for shift in sent.list_for_run(run_id=half_sent)
        } == {NEED_ID, OTHER_NEED_ID}
