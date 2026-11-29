#!/usr/bin/env python3
""" What the API allows on a run that sent shifts to Amplify.

    A sent or partly sent run may not be changed, and a sent run may
    not be sent again.  These tests also cover 'mayChange', 'maySend',
    and the list of shifts a run sent.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from pathlib import Path
from typing import Any, Callable

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._records import (
    OPERATION_EDIT,
    OPERATION_REVERT,
    OPERATION_SEAL,
    Opportunity,
    RUN_STATUS_PARTLY_SENT,
    RUN_STATUS_SENT
)
from star_pass._repository import (
    ChangeLogRepository,
    IdempotencyRepository,
    RunRepository,
    SentShiftRepository
)
from star_pass_api import _defaults
from star_pass_contract import (
    IDEMPOTENCY_KEY_HEADER,
    run_is_sent,
    run_was_sent
)

# Constants
RUNS_PATH = f'{_defaults.API_VERSION_PREFIX}/runs'

# An idempotency key.  Gitleaks flags names that look like credentials.
ATTEMPT = 'sent-run-attempt'

# The statuses that mean shifts of a run are in Amplify.
SENT_STATUSES = (RUN_STATUS_PARTLY_SENT, RUN_STATUS_SENT)

# The default event's shift.
SHIFT = ('905196', '2026-09-03', '19:15', '21:30')

# The three keyed writes, as the operation each claims a key under and
# the request that asks for it.  Every one changes the current revision.
NUDGE = {'operations': [
    {'op': 'nudge', 'eventIds': ['event-1'], 'minutes': 15}
]}
KEYED_WRITES = [
    pytest.param(
        (OPERATION_EDIT, 'patch', 'events', NUDGE),
        id='edit'
    ),
    pytest.param(
        (OPERATION_SEAL, 'post', 'revisions', None),
        id='seal'
    ),
    pytest.param(
        (OPERATION_REVERT, 'post', 'revisions/1/revert', None),
        id='revert'
    )
]


def run_path(run_id: str) -> str:
    """ Return the address of one run. """
    return f'{RUNS_PATH}/{run_id}'


def record_sent(
    sent: SentShiftRepository,
    run_id: str,
    identities: Any = (SHIFT,),
    slots: Any = None
) -> None:
    """ Write a run's sent record as a send would. """
    sent.record(
        run_id=run_id,
        identities=list(identities),
        principal_id='someone',
        idempotency_key=ATTEMPT,
        slots=slots
    )


@pytest.fixture(name='client')
def fixture_client(
    authenticated_client: TestClient,
    service_database: Path
) -> TestClient:
    """ Return a client whose service reads the test's database. """
    del service_database

    return authenticated_client


@pytest.fixture(name='sent_as', params=SENT_STATUSES)
def fixture_sent_as(
    request: pytest.FixtureRequest,
    runs: RunRepository,
    collected: str
) -> str:
    """ Return a collected run, marked as having sent, once per status.

        Sets the status without a send.
    """
    runs.mark_sent(run_id=collected, status=request.param)

    return collected


class TestASentRunMayNotChange:
    @pytest.mark.parametrize('write', KEYED_WRITES)
    def test_a_keyed_write_is_refused_and_claims_no_key(
        self,
        client: TestClient,
        idempotency: IdempotencyRepository,
        sent_as: str,
        write: tuple
    ) -> None:
        operation, method, tail, body = write
        answer = getattr(client, method)(
            f'{run_path(run_id=sent_as)}/{tail}',
            json=body,
            headers={IDEMPOTENCY_KEY_HEADER: ATTEMPT}
        )

        assert answer.status_code == 409
        assert answer.json()['detail'] == run_is_sent(run_id=sent_as)

        # The refusal does not use the key.
        assert idempotency.get(operation=operation, key=ATTEMPT) is None

    def test_pulling_an_event_in_is_refused(
        self,
        client: TestClient,
        not_collected: Callable[[str], list],
        sent_as: str
    ) -> None:
        not_collected(sent_as)

        answer = client.post(
            f'{run_path(run_id=sent_as)}/events',
            json={'uncollectedId': 'gcal-11'}
        )

        assert answer.status_code == 409
        assert answer.json()['detail'] == run_is_sent(run_id=sent_as)

    def test_nothing_is_written(
        self,
        client: TestClient,
        change_log: ChangeLogRepository,
        runs: RunRepository,
        sent_as: str
    ) -> None:
        client.patch(
            f'{run_path(run_id=sent_as)}/events',
            json={'operations': [
                {'op': 'remove', 'eventIds': ['event-1']}
            ]},
            headers={IDEMPOTENCY_KEY_HEADER: ATTEMPT}
        )

        assert change_log.list_all(run_id=sent_as) == []
        assert runs.get(run_id=sent_as).event_count == 1

    def test_nothing_may_be_pulled_in(
        self,
        client: TestClient,
        not_collected: Callable[[str], list],
        sent_as: str
    ) -> None:
        not_collected(sent_as)

        groups = client.get(f'{run_path(run_id=sent_as)}/uncollected').json()

        assert [
            event['addable']
            for group in groups
            for event in group['events']
        ] == [False, False, False, False]


class TestAnUnsentRunMayStillChange:
    def test_an_edit_is_applied(
        self,
        client: TestClient,
        collected: str
    ) -> None:
        answer = client.patch(
            f'{run_path(run_id=collected)}/events',
            json=NUDGE,
            headers={IDEMPOTENCY_KEY_HEADER: ATTEMPT}
        )

        assert answer.status_code == 200

    def test_an_event_may_be_pulled_in(
        self,
        client: TestClient,
        not_collected: Callable[[str], list],
        collected: str
    ) -> None:
        not_collected(collected)

        groups = client.get(
            f'{run_path(run_id=collected)}/uncollected'
        ).json()

        assert groups[0]['reason'] == 'search'
        assert groups[0]['events'][0]['addable'] is True


class TestSendingAgain:
    def test_a_finished_send_is_refused(
        self,
        client: TestClient,
        amplify_holds: Callable[..., list],
        runs: RunRepository,
        collected: str
    ) -> None:
        requests = amplify_holds()
        runs.mark_sent(run_id=collected, status=RUN_STATUS_SENT)

        answer = client.post(
            f'{run_path(run_id=collected)}/send',
            json={'expectedShiftCount': 0},
            headers={IDEMPOTENCY_KEY_HEADER: ATTEMPT}
        )

        assert answer.status_code == 409
        assert answer.json()['detail'] == run_was_sent(run_id=collected)

        # Refused before reading Amplify.
        assert requests == []

    def test_a_partly_sent_run_is_not_refused_for_its_status(
        self,
        client: TestClient,
        amplify_holds: Callable[..., list],
        runs: RunRepository,
        collected: str
    ) -> None:
        # The expected count is wrong, so the refusal is for the count
        # and not for the status.
        amplify_holds()
        runs.mark_sent(run_id=collected, status=RUN_STATUS_PARTLY_SENT)

        answer = client.post(
            f'{run_path(run_id=collected)}/send',
            json={'expectedShiftCount': 99},
            headers={IDEMPOTENCY_KEY_HEADER: ATTEMPT}
        )

        assert answer.status_code == 409
        assert answer.json()['detail'] != run_was_sent(run_id=collected)


class TestWhatARunSaysItMayDo:
    @pytest.mark.parametrize(
        ('status', 'expected'),
        [
            pytest.param(None, (True, True), id='unsent'),
            pytest.param(RUN_STATUS_PARTLY_SENT, (False, True), id='partly'),
            pytest.param(RUN_STATUS_SENT, (False, False), id='sent')
        ]
    )
    def test_the_run_publishes_both_answers(
        self,
        client: TestClient,
        runs: RunRepository,
        collected: str,
        status: Any,
        expected: tuple
    ) -> None:
        # 'expected' is 'mayChange', then 'maySend'.
        if status is not None:
            runs.mark_sent(run_id=collected, status=status)

        listed = client.get(RUNS_PATH).json()[0]
        one = client.get(run_path(run_id=collected)).json()

        assert (listed['mayChange'], listed['maySend']) == expected
        assert (one['mayChange'], one['maySend']) == expected


class TestWhatARunSent:
    def test_an_unknown_run_is_not_found(self, client: TestClient) -> None:
        assert client.get(f'{RUNS_PATH}/no-such-run/sent').status_code == 404

    def test_a_run_that_sent_nothing_lists_nothing(
        self,
        client: TestClient,
        collected: str
    ) -> None:
        answer = client.get(f'{run_path(run_id=collected)}/sent')

        assert answer.status_code == 200
        assert answer.json() == []

    def test_the_record_is_listed_by_opportunity(
        self,
        client: TestClient,
        runs: RunRepository,
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        runs.set_opportunities(
            run_id=collected,
            opportunities=[
                Opportunity(
                    need_id='905196',
                    title='Adult Scrimmages: Skating Officials',
                    url='https://example.test/need/detail/905196'
                )
            ]
        )
        record_sent(
            sent=sent,
            run_id=collected,
            identities=(
                ('905197', '2026-09-04', '18:00', '20:00'),
                ('905196', '2026-09-10', '19:15', '21:30'),
                SHIFT
            ),
            slots=[2, 5, 4]
        )

        groups = client.get(f'{run_path(run_id=collected)}/sent').json()

        assert [group['needId'] for group in groups] == ['905196', '905197']
        assert groups[0]['title'] == 'Adult Scrimmages: Skating Officials'
        # The run has no title for this opportunity.
        assert groups[1]['title'] is None
        assert [shift['date'] for shift in groups[0]['shifts']] == [
            '2026-09-03',
            '2026-09-10'
        ]
        assert groups[0]['shifts'][0] == {
            'date': '2026-09-03',
            'shiftStart': '19:15',
            'shiftEnd': '21:30',
            'lengthMinutes': 135,
            'slots': 4,
            'sentAt': groups[0]['shifts'][0]['sentAt'],
            'sentBy': 'someone'
        }

    def test_a_shift_sent_before_slots_were_kept_says_so(
        self,
        client: TestClient,
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        record_sent(sent=sent, run_id=collected)

        groups = client.get(f'{run_path(run_id=collected)}/sent').json()

        assert groups[0]['shifts'][0]['slots'] is None

    def test_it_is_the_record_and_not_the_revision(
        self,
        client: TestClient,
        events: Any,
        sent: SentShiftRepository,
        collected: str
    ) -> None:
        # The list includes a sent shift with no event in the revision.
        record_sent(sent=sent, run_id=collected, slots=[4])
        events.remove(run_id=collected, revision=1, event_id='event-1')

        groups = client.get(f'{run_path(run_id=collected)}/sent').json()

        assert len(groups) == 1
        assert groups[0]['shifts'][0]['shiftStart'] == '19:15'
