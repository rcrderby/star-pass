#!/usr/bin/env python3
""" Tests that both modes write the same data.

    These tests run each write in both modes. They compare the results,
    the recorded users, the runs, and the error messages.

    These tests replace the collection, send, and resume work, which
    other tests check.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# These tests need many fixtures.
# pylint: disable=too-many-arguments,too-many-positional-arguments

# Imports - Python Standard Library
import sqlite3
from typing import Any, Callable, Tuple

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._exceptions import ValidationError as CoreValidationError
from star_pass._records import (
    JOB_HOLDER_LOCAL,
    JOB_HOLDER_SERVICE,
    JOB_KIND_COLLECT,
    JOB_KIND_SEND,
    JOB_STATUS_INTERRUPTED,
    JOB_STATUS_RUNNING,
    JOB_STATUS_SUCCEEDED,
    RUN_STATUS_SENT,
    RUN_STATUS_UNSENT
)
from star_pass._repository import JobRepository, RunRepository
from star_pass_api._defaults import API_PRINCIPAL_ID
from star_pass_client import ApiProblem, Client, LocalClient
from two_modes._asked import (
    A_COLLECTION,
    NO_CHANGES,
    NOTHING_TO_SEND
)


class TestTheTwoModesCollectTheSame:
    def test_a_collection_answers_with_the_same_kind_of_job(
        self,
        both: Callable[..., Tuple[Any, Any]],
        collecting_service: None
    ) -> None:
        del collecting_service
        local, remote = both('collect_run', body=A_COLLECTION)

        assert local['kind'] == remote['kind'] == 'collect'
        assert local['runId'] != remote['runId']

    def test_each_collection_produces_a_run_of_its_own(
        self,
        both: Callable[..., Tuple[Any, Any]],
        collecting_service: None,
        local_client: LocalClient
    ) -> None:
        del collecting_service
        both('collect_run', body=A_COLLECTION)

        assert len(local_client.list_runs()) == 2

    def test_a_local_collection_records_who_asked(
        self,
        local_client: LocalClient,
        collecting_service: None,
        connection: sqlite3.Connection
    ) -> None:
        # Local runs and the service must record different users.
        del collecting_service
        answered = local_client.collect_run(body=A_COLLECTION)

        recorded = JobRepository(connection=connection).get(
            job_id=answered['id']
        ).principal_id

        assert recorded == 'local-cli'
        assert recorded != API_PRINCIPAL_ID

    def test_a_local_collection_is_over_when_it_answers(
        self,
        local_client: LocalClient,
        collecting_service: None
    ) -> None:
        # The local client runs the job before it returns.
        del collecting_service
        answered = local_client.collect_run(body=A_COLLECTION)

        assert answered['status'] == 'succeeded'
        assert answered['finishedAt'] is not None

    def test_a_local_run_whose_job_cannot_be_written_is_not_created(
        self,
        local_client: LocalClient,
        collecting_service: None,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        del collecting_service

        def refuse(*_: Any, **__: Any) -> None:
            raise CoreValidationError('The job could not be written.')

        monkeypatch.setattr(JobRepository, 'create', refuse)

        with pytest.raises(CoreValidationError):
            local_client.collect_run(body=A_COLLECTION)

        assert local_client.list_runs() == []

    def test_a_calendar_neither_mode_reads_fails_the_same(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem],
    ) -> None:
        asked = {**A_COLLECTION, 'calendar': 'knitting'}
        local = problem_from(local_client, 'collect_run', body=asked)
        remote = problem_from(remote_client, 'collect_run', body=asked)

        assert local.status == remote.status == 422
        assert local.detail == remote.detail
        assert 'knitting' in local.detail

    def test_a_window_neither_mode_accepts_fails_the_same(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem],
    ) -> None:
        asked = {
            **A_COLLECTION,
            'window': {'start': '2026-10-01', 'end': '2026-09-01'}
        }
        local = problem_from(local_client, 'collect_run', body=asked)
        remote = problem_from(remote_client, 'collect_run', body=asked)

        assert local.status == remote.status == 422
        assert local.detail == remote.detail

    def test_a_refused_collection_creates_no_run_in_either_mode(
        self,
        local_client: LocalClient,
        remote_client: Client
    ) -> None:
        asked = {**A_COLLECTION, 'calendar': 'knitting'}

        for client in (local_client, remote_client):
            with pytest.raises(ApiProblem):
                client.collect_run(body=asked)

        assert local_client.list_runs() == []


class TestTheTwoModesCollectAgainTheSame:
    def test_a_recollection_answers_with_a_job_on_the_same_run(
        self,
        both: Callable[..., Tuple[Any, Any]],
        collecting_service: None,
        collected_in_both: Tuple[str, str]
    ) -> None:
        # Check both the job's kind and its run.
        del collecting_service
        local_run, remote_run = collected_in_both

        local, remote = both.asked(
            operation='recollect_run',
            local={'run_id': local_run, 'body': NO_CHANGES},
            remote={'run_id': remote_run, 'body': NO_CHANGES}
        )

        assert local['kind'] == remote['kind'] == 'recollect'
        assert local['runId'] == local_run
        assert remote['runId'] == remote_run

    def test_a_run_neither_mode_has_fails_the_same(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem],
    ) -> None:
        local = problem_from(
            local_client,
            'recollect_run',
            run_id='no-such-run',
            body=NO_CHANGES
        )
        remote = problem_from(
            remote_client,
            'recollect_run',
            run_id='no-such-run',
            body=NO_CHANGES
        )

        assert local.status == remote.status == 404
        assert local.detail == remote.detail

    def test_a_change_count_that_has_moved_fails_the_same(
        self,
        both_refuse: Callable[..., int],
        collecting_service: None,
        collected_in_both: Tuple[str, str]
    ) -> None:
        del collecting_service
        moved = {'expectedChangeCount': 3}

        assert both_refuse(
            collected=collected_in_both,
            body=moved
        ) == 409

    def test_a_sent_run_fails_the_same(
        self,
        both_refuse: Callable[..., int],
        collecting_service: None,
        collected_in_both: Tuple[str, str],
        runs: RunRepository
    ) -> None:
        del collecting_service

        for run_id in collected_in_both:
            runs.set_status(run_id=run_id, status=RUN_STATUS_SENT)

        assert both_refuse(
            collected=collected_in_both,
            body=NO_CHANGES
        ) == 409


@pytest.fixture(name='sending_service')
def fixture_sending_service(
    monkeypatch: pytest.MonkeyPatch,
    amplify_holds: Callable[..., list]
) -> None:
    """ Replace the send in both modes.

        'test_send.py' tests sends. These tests compare the idempotency
        keys, the errors, and the jobs. Both modes still read from
        Amplify, to check the expected number of shifts.
    """
    amplify_holds()

    def nothing(**parameters: Any) -> None:
        """ Replace the send. """
        del parameters

    monkeypatch.setattr('star_pass_api._sending.send', nothing)
    monkeypatch.setattr('star_pass_client._local_writes.send', nothing)

    return None


@pytest.fixture(name='send_asked_of_both')
def fixture_send_asked_of_both(
    sendable_in_both: Tuple[str, str]
) -> dict:
    """ Return each mode's parameters for sending its run.

        Both modes use the same database, so each send needs its own
        key.
    """
    local_run, remote_run = sendable_in_both

    return {
        'operation': 'send_run',
        'local': {
            'run_id': local_run,
            'body': NOTHING_TO_SEND,
            'idempotency_key': 'local-attempt'
        },
        'remote': {
            'run_id': remote_run,
            'body': NOTHING_TO_SEND,
            'idempotency_key': 'remote-attempt'
        }
    }


@pytest.fixture(name='resuming_service')
def fixture_resuming_service(
    monkeypatch: pytest.MonkeyPatch
) -> None:
    """ Replace the function for a resumed job, in both modes.

        These tests compare how the two modes queue, run, and refuse a
        resumed job.
    """

    def nothing(job: Any, principal_id: str) -> Callable[..., None]:
        """ Replace the resumed job's function. """
        del job, principal_id

        return lambda _connection, _reporter: None

    monkeypatch.setattr('star_pass_api._jobs.work_for', nothing)
    monkeypatch.setattr('star_pass_client._local_writes.work_for', nothing)

    return None


@pytest.fixture(name='ended_job')
def fixture_ended_job(
    resuming_service: None,
    jobs: JobRepository,
    collected: str
) -> str:
    """ Return a job that succeeded, which may not be resumed. """
    del resuming_service

    job = jobs.create(
        run_id=collected,
        kind=JOB_KIND_SEND,
        principal_id=API_PRINCIPAL_ID
    )
    jobs.start(job_id=job.id)
    jobs.finish(job_id=job.id, status=JOB_STATUS_SUCCEEDED)

    return job.id


@pytest.fixture(name='interrupted_in_both')
def fixture_interrupted_in_both(
    jobs: JobRepository,
    collected: str,
    other_run_id: str
) -> Tuple[str, str]:
    """ Return an interrupted job for each mode.

        Each mode needs its own job, because a job can be resumed only
        once.
    """
    made = []

    for run_id, holder in (
        (collected, JOB_HOLDER_LOCAL),
        (other_run_id, JOB_HOLDER_SERVICE)
    ):
        job = jobs.create(
            run_id=run_id,
            kind=JOB_KIND_COLLECT,
            principal_id=API_PRINCIPAL_ID,
            held_by=holder
        )
        jobs.start(job_id=job.id)
        jobs.finish(job_id=job.id, status=JOB_STATUS_INTERRUPTED)
        made.append(job.id)

    return made[0], made[1]


@pytest.fixture(name='sendable_in_both')
def fixture_sendable_in_both(
    collecting_service: None,
    runs: RunRepository,
    collected_in_both: Tuple[str, str]
) -> Tuple[str, str]:
    """ Return a run for each mode that can be sent and has no shifts.

        The runs have no events, so the expected number of shifts is 0.
        The collection is also replaced.
    """
    del collecting_service

    for run_id in collected_in_both:
        runs.set_status(run_id=run_id, status=RUN_STATUS_UNSENT)

    return collected_in_both


class TestSendingInEitherMode:
    def test_a_send_answers_with_the_same_job(
        self,
        both: Callable[..., Tuple[Any, Any]],
        sending_service: None,
        send_asked_of_both: dict,
        sendable_in_both: Tuple[str, str]
    ) -> None:
        del sending_service
        local_run, remote_run = sendable_in_both

        local, remote = both.asked(**send_asked_of_both)

        assert local['kind'] == remote['kind'] == JOB_KIND_SEND
        assert local['runId'] == local_run
        assert remote['runId'] == remote_run

    def test_a_local_collection_is_held_by_the_command_line(
        self,
        both: Callable[..., Tuple[Any, Any]],
        collecting_service: None,
        jobs: JobRepository
    ) -> None:
        # Each mode must interrupt only its own jobs.
        del collecting_service

        local, remote = both('collect_run', body=A_COLLECTION)

        assert jobs.get(job_id=local['id']).held_by == JOB_HOLDER_LOCAL
        assert jobs.get(
            job_id=remote['id']
        ).held_by == JOB_HOLDER_SERVICE

    def test_a_local_send_is_recorded_as_the_command_line(
        self,
        both: Callable[..., Tuple[Any, Any]],
        sending_service: None,
        jobs: JobRepository,
        send_asked_of_both: dict
    ) -> None:
        # The local client and the service are different users.
        del sending_service

        local, remote = both.asked(**send_asked_of_both)

        assert jobs.get(job_id=local['id']).principal_id == 'local-cli'
        assert jobs.get(
            job_id=remote['id']
        ).principal_id != 'local-cli'

    def test_both_refuse_a_count_that_has_moved_the_same_way(
        self,
        both_refuse: Callable[..., int],
        sending_service: None,
        sendable_in_both: Tuple[str, str]
    ) -> None:
        del sending_service

        assert both_refuse(
            collected=sendable_in_both,
            operation='send_run',
            body={'expectedShiftCount': 5},
            idempotency_key='a-key'
        ) == 409

    def test_both_answer_a_replay_with_the_job_they_started(
        self,
        both: Callable[..., Tuple[Any, Any]],
        sending_service: None,
        send_asked_of_both: dict
    ) -> None:
        del sending_service
        first = both.asked(**send_asked_of_both)

        again = both.asked(**send_asked_of_both)

        assert again == first


class TestSweepingUpAfterACommandThatStopped:
    def test_a_write_ends_what_an_earlier_command_left_unfinished(
        self,
        local_client: LocalClient,
        collecting_service: None,
        jobs: JobRepository,
        collected: str
    ) -> None:
        # An unfinished job would prevent any other work on the run.
        del collecting_service
        stranded = jobs.create(
            run_id=collected,
            kind=JOB_KIND_SEND,
            principal_id='local-cli',
            held_by=JOB_HOLDER_LOCAL
        )
        jobs.start(job_id=stranded.id)

        local_client.recollect_run(run_id=collected, body=NO_CHANGES)

        assert jobs.get(
            job_id=stranded.id
        ).status == JOB_STATUS_INTERRUPTED

    def test_a_write_leaves_alone_what_the_service_is_holding(
        self,
        local_client: LocalClient,
        collecting_service: None,
        jobs: JobRepository,
        collected: str,
        other_run_id: str
    ) -> None:
        # Do not interrupt the service's jobs. Otherwise, a second send
        # could start while the first is still running.
        del collecting_service
        theirs = jobs.create(
            run_id=other_run_id,
            kind=JOB_KIND_SEND,
            principal_id=API_PRINCIPAL_ID,
            held_by=JOB_HOLDER_SERVICE
        )
        jobs.start(job_id=theirs.id)

        local_client.recollect_run(run_id=collected, body=NO_CHANGES)

        assert jobs.get(job_id=theirs.id).status == JOB_STATUS_RUNNING

    def test_a_read_sweeps_nothing(
        self,
        local_client: LocalClient,
        jobs: JobRepository,
        collected: str
    ) -> None:
        stranded = jobs.create(
            run_id=collected,
            kind=JOB_KIND_SEND,
            principal_id='local-cli',
            held_by=JOB_HOLDER_LOCAL
        )
        jobs.start(job_id=stranded.id)

        local_client.get_run(run_id=collected)

        assert jobs.get(job_id=stranded.id).status == JOB_STATUS_RUNNING


class TestResumingInEitherMode:
    def test_an_interrupted_job_is_resumed_the_same_way(
        self,
        both: Callable[..., Tuple[Any, Any]],
        resuming_service: None,
        interrupted_in_both: Tuple[str, str]
    ) -> None:
        del resuming_service
        local_job, remote_job = interrupted_in_both

        local, remote = both.asked(
            operation='resume_job',
            local={'job_id': local_job},
            remote={'job_id': remote_job}
        )

        assert local['id'] == local_job
        assert remote['id'] == remote_job
        assert local['kind'] == remote['kind']

    def test_a_resumed_job_passes_into_the_hands_running_it(
        self,
        both: Callable[..., Tuple[Any, Any]],
        resuming_service: None,
        jobs: JobRepository,
        interrupted_in_both: Tuple[str, str]
    ) -> None:
        # The new process must be recorded, so that it can mark the job
        # as interrupted.
        del resuming_service
        local_job, remote_job = interrupted_in_both

        both.asked(
            operation='resume_job',
            local={'job_id': local_job},
            remote={'job_id': remote_job}
        )

        assert jobs.get(job_id=local_job).held_by == JOB_HOLDER_LOCAL
        assert jobs.get(job_id=remote_job).held_by == JOB_HOLDER_SERVICE

    def test_both_refuse_a_job_that_ended_the_same_way(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem],
        ended_job: str
    ) -> None:
        local = problem_from(local_client, 'resume_job', job_id=ended_job)
        remote = problem_from(
            remote_client,
            'resume_job',
            job_id=ended_job
        )

        assert local.status == remote.status == 409
        assert local.detail == remote.detail


class TestDeletingInEitherMode:
    def test_a_deletion_answers_with_nothing_in_both(
        self,
        both: Callable[..., Tuple[Any, Any]],
        collecting_service: None,
        collected_in_both: Tuple[str, str],
        runs: RunRepository
    ) -> None:
        # The service returns a 204 response, so both clients return
        # None.
        del collecting_service
        local_run, remote_run = collected_in_both

        local, remote = both.asked(
            operation='delete_run',
            local={'run_id': local_run},
            remote={'run_id': remote_run}
        )

        assert local is None and remote is None
        assert runs.get(run_id=local_run) is None
        assert runs.get(run_id=remote_run) is None

    def test_a_run_neither_mode_has_fails_the_same(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem]
    ) -> None:
        local = problem_from(
            local_client, 'delete_run', run_id='no-such-run'
        )
        remote = problem_from(
            remote_client, 'delete_run', run_id='no-such-run'
        )

        assert local.status == remote.status == 404
        assert local.detail == remote.detail

    def test_a_sent_run_fails_the_same(
        self,
        both_refuse: Callable[..., int],
        collecting_service: None,
        collected_in_both: Tuple[str, str],
        runs: RunRepository
    ) -> None:
        # This uses 'sent_at', which 'mark_sent' sets for both sent
        # statuses.
        del collecting_service

        for run_id in collected_in_both:
            runs.mark_sent(run_id=run_id, status=RUN_STATUS_SENT)

        assert both_refuse(
            collected=collected_in_both,
            operation='delete_run'
        ) == 409

    def test_a_run_with_a_job_in_hand_fails_the_same(
        self,
        local_client: LocalClient,
        remote_client: Client,
        problem_from: Callable[..., ApiProblem],
        collecting_service: None,
        collected_in_both: Tuple[str, str],
        jobs: JobRepository
    ) -> None:
        # The run can be deleted after its job finishes.
        #
        # Do not use 'both_refuse', because each message includes a
        # different job ID.
        del collecting_service
        local_run, remote_run = collected_in_both
        held = {
            run_id: jobs.create(
                run_id=run_id,
                kind=JOB_KIND_SEND,
                principal_id=API_PRINCIPAL_ID
            ).id
            for run_id in collected_in_both
        }

        local = problem_from(
            local_client, 'delete_run', run_id=local_run
        )
        remote = problem_from(
            remote_client, 'delete_run', run_id=remote_run
        )

        assert local.status == remote.status == 409
        assert held[local_run] in local.detail
        assert held[remote_run] in remote.detail

    def test_a_sent_run_is_refused_for_the_send_and_not_a_job(
        self,
        local_client: LocalClient,
        problem_from: Callable[..., ApiProblem],
        collecting_service: None,
        collected_in_both: Tuple[str, str],
        runs: RunRepository
    ) -> None:
        # These errors need different messages. A user can wait for a
        # job to finish, but a sent run can never be deleted.
        del collecting_service
        sent_run, _ = collected_in_both

        runs.mark_sent(run_id=sent_run, status=RUN_STATUS_SENT)

        refusal = problem_from(
            local_client, 'delete_run', run_id=sent_run
        )

        assert refusal.status == 409
        assert 'sent' in refusal.detail
        assert 'working on it' not in refusal.detail
