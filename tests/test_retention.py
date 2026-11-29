#!/usr/bin/env python3
""" Forgetting what a run leaves behind, and keeping what matters.

    Each type of data has its own retention period.  These tests check
    what is deleted and what is kept.

    Sent shifts must never be deleted, because they prevent duplicate
    shifts.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, List

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass import _defaults
from star_pass._records import (
    JOB_KIND_SEND,
    JOB_STATUS_SUCCEEDED,
    LogEntry,
    OP_NUDGE,
    OPERATION_EDIT,
    ShiftIdentity
)
from star_pass._repository import (
    IdempotencyRepository,
    ChangeLogRepository,
    JobRepository,
    RevisionRepository,
    RunRepository,
    SentShiftRepository,
    UnmatchedTitleRepository
)
from star_pass._retention import Swept, sweep

# Constants
# A principal ID.
SOMEBODY = 'a-principal'

# One title that does not match the 'practices' data model, and one that
# does.  Use both, to check that only a matched title is deleted.
UNMATCHED_TITLE = 'Bake Sale Fundraiser'
MATCHED_TITLE = 'Adult Scrimmage'
CALENDAR = 'practices'


def hours_later(hours: int) -> datetime:
    """ Return a moment that many hours from now.

        Changes the current time, and not the stored times.
    """
    return datetime.now(timezone.utc) + timedelta(hours=hours)


def later(days: int) -> datetime:
    """ Return a moment that many days from now.

        Changes the current time, and not the stored times.
    """
    return datetime.now(timezone.utc) + timedelta(days=days)


@pytest.fixture(name='sealed')
def fixture_sealed(
    revisions: RevisionRepository,
    run_id: str
) -> List[int]:
    """ Return a run with four revisions, the last one current. """
    return [
        revisions.create(run_id=run_id).number
        for _number in range(1, 5)
    ]


class TestWhatAJobLogLoses:
    def test_the_log_of_a_job_that_finished_long_ago(
        self,
        connection: sqlite3.Connection,
        finished_job: str,
        jobs: JobRepository
    ) -> None:
        sweep(connection=connection, now=later(days=200))

        assert jobs.events(job_id=finished_job) == []

    def test_but_not_the_job_itself(
        self,
        connection: sqlite3.Connection,
        finished_job: str,
        jobs: JobRepository
    ) -> None:
        # Keep the job, and delete its log.
        sweep(connection=connection, now=later(days=200))

        assert jobs.get(job_id=finished_job).status == (
            JOB_STATUS_SUCCEEDED
        )

    def test_nothing_while_the_window_still_covers_it(
        self,
        connection: sqlite3.Connection,
        finished_job: str,
        jobs: JobRepository
    ) -> None:
        sweep(connection=connection, now=later(days=1))

        assert len(jobs.events(job_id=finished_job)) == 1

    def test_nothing_from_a_job_that_has_not_finished(
        self,
        connection: sqlite3.Connection,
        jobs: JobRepository,
        run_id: str
    ) -> None:
        # Do not delete the log of an unfinished job.
        job = jobs.create(
            run_id=run_id,
            kind=JOB_KIND_SEND,
            principal_id=SOMEBODY
        )
        jobs.start(job_id=job.id)
        jobs.add_event(job_id=job.id, kind='step')

        sweep(connection=connection, now=later(days=2000))

        assert len(jobs.events(job_id=job.id)) == 1


class TestWhichRevisionsAreKept:
    def test_the_middle_ones_go_once_the_run_is_old(
        self,
        connection: sqlite3.Connection,
        revisions: RevisionRepository,
        run_id: str,
        sealed: List[int]
    ) -> None:
        del sealed

        sweep(connection=connection, now=later(days=200))

        kept = [
            revision.number
            for revision in revisions.list_all(run_id=run_id)
        ]
        assert kept == [1, 4]

    def test_the_first_is_never_one_of_them(
        self,
        connection: sqlite3.Connection,
        revisions: RevisionRepository,
        run_id: str,
        sealed: List[int]
    ) -> None:
        # A user can revert to the first revision.
        del sealed

        sweep(connection=connection, now=later(days=2000))

        assert revisions.get(run_id=run_id, number=1) is not None

    def test_nor_is_the_current_one(
        self,
        connection: sqlite3.Connection,
        revisions: RevisionRepository,
        run_id: str,
        sealed: List[int]
    ) -> None:
        del sealed

        sweep(connection=connection, now=later(days=2000))

        assert revisions.get(run_id=run_id, number=4) is not None

    def test_none_of_them_while_the_run_is_recent(
        self,
        connection: sqlite3.Connection,
        revisions: RevisionRepository,
        run_id: str,
        sealed: List[int]
    ) -> None:
        sweep(connection=connection, now=later(days=1))

        assert len(revisions.list_all(run_id=run_id)) == len(sealed)

    def test_a_run_changed_recently_counts_as_recent(
        self,
        change_log: ChangeLogRepository,
        connection: sqlite3.Connection,
        monkeypatch: pytest.MonkeyPatch,
        revisions: RevisionRepository,
        run_id: str
    ) -> None:
        # Use the run's latest activity, and not the revision's time,
        # because an edit does not change that time.
        long_ago = (
            datetime.now(timezone.utc) - timedelta(days=400)
        ).isoformat(timespec='seconds')
        monkeypatch.setattr(
            'star_pass._repository._revisions.utc_now',
            lambda: long_ago
        )
        monkeypatch.setattr(
            'star_pass._repository._change_log.utc_now',
            lambda: long_ago
        )
        for _number in range(1, 4):
            revisions.create(run_id=run_id)
        # Use an old and a recent entry, to check that the latest one is
        # used.
        change_log.add(
            run_id=run_id,
            revision=3,
            principal_id=SOMEBODY,
            recorded=LogEntry(action=OP_NUDGE, minutes=30)
        )
        monkeypatch.undo()
        change_log.add(
            run_id=run_id,
            revision=3,
            principal_id=SOMEBODY,
            recorded=LogEntry(action=OP_NUDGE, minutes=-30)
        )

        sweep(connection=connection)

        assert len(revisions.list_all(run_id=run_id)) == 3

    def test_a_run_sealed_recently_counts_as_recent(
        self,
        connection: sqlite3.Connection,
        monkeypatch: pytest.MonkeyPatch,
        revisions: RevisionRepository,
        runs: RunRepository
    ) -> None:
        # Sealing does not add a change log entry, so check the
        # revision's time too.
        #
        # Use an old collection time, so that only the seal is recent.
        long_ago = (
            datetime.now(timezone.utc) - timedelta(days=400)
        ).isoformat(timespec='seconds')
        monkeypatch.setattr(
            'star_pass._repository._runs.utc_now',
            lambda: long_ago
        )
        monkeypatch.setattr(
            'star_pass._repository._revisions.utc_now',
            lambda: long_ago
        )
        run_id = runs.create(
            calendar=CALENDAR,
            window_start='2026-09-01',
            window_end='2026-10-01'
        ).id
        for _number in range(1, 4):
            revisions.create(run_id=run_id)
        monkeypatch.undo()
        revisions.create(run_id=run_id)

        sweep(connection=connection)

        assert len(revisions.list_all(run_id=run_id)) == 4

    def test_the_events_in_one_go_with_it(
        self,
        collected: Any,
        connection: sqlite3.Connection,
        events: Any,
        revisions: RevisionRepository,
        run_id: str
    ) -> None:
        # The database must also delete the revision's events, because
        # they can include private data.
        del collected
        revisions.create(run_id=run_id)
        revisions.create(run_id=run_id)

        sweep(connection=connection, now=later(days=200))

        assert events.list_all(run_id=run_id, revision=2) == []


class TestWhichUnmatchedTitlesAreKept:
    def test_one_the_model_now_matches_is_forgotten(
        self,
        connection: sqlite3.Connection,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # A title can include a person's name.
        unmatched.record(
            calendar=CALENDAR,
            title=MATCHED_TITLE,
            principal_id=SOMEBODY
        )

        sweep(connection=connection)

        assert unmatched.list_all() == []

    def test_one_it_still_does_not_match_is_kept(
        self,
        connection: sqlite3.Connection,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        unmatched.record(
            calendar=CALENDAR,
            title=UNMATCHED_TITLE,
            principal_id=SOMEBODY
        )

        sweep(connection=connection)

        assert len(unmatched.list_all()) == 1

    def test_until_nothing_has_seen_it_for_a_year(
        self,
        connection: sqlite3.Connection,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        unmatched.record(
            calendar=CALENDAR,
            title=UNMATCHED_TITLE,
            principal_id=SOMEBODY
        )

        sweep(connection=connection, now=later(days=400))

        assert unmatched.list_all() == []

    def test_a_title_is_forgotten_whole(
        self,
        connection: sqlite3.Connection,
        other_run_id: str,
        run_id: str,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # Delete all of a title's sightings together, so that its count
        # is correct.
        for each in (run_id, other_run_id):
            unmatched.record(
                calendar=CALENDAR,
                title=MATCHED_TITLE,
                run_id=each,
                principal_id=SOMEBODY
            )

        swept = sweep(connection=connection)

        assert swept.unmatched_titles == 2
        assert unmatched.list_all() == []

    def test_the_backstop_reads_the_most_recent_sighting(
        self,
        connection: sqlite3.Connection,
        monkeypatch: pytest.MonkeyPatch,
        other_run_id: str,
        run_id: str,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # Use the latest sighting, and not each row's time, so that the
        # title's count is correct.
        long_ago = (
            datetime.now(timezone.utc) - timedelta(days=400)
        ).isoformat(timespec='seconds')
        monkeypatch.setattr(
            'star_pass._repository._unmatched.utc_now',
            lambda: long_ago
        )
        unmatched.record(
            calendar=CALENDAR,
            title=UNMATCHED_TITLE,
            run_id=run_id,
            principal_id=SOMEBODY
        )
        monkeypatch.undo()
        unmatched.record(
            calendar=CALENDAR,
            title=UNMATCHED_TITLE,
            run_id=other_run_id,
            principal_id=SOMEBODY
        )

        sweep(connection=connection)

        assert unmatched.list_all()[0].times_seen == 2


class TestWhichReservationsAreKept:
    def test_a_reservation_with_no_response_is_forgotten(
        self,
        connection: sqlite3.Connection,
        run_id: str
    ) -> None:
        # The process stopped before recording a response, so the key
        # cannot be used.
        keys = IdempotencyRepository(connection=connection)
        keys.reserve(
            operation=OPERATION_EDIT,
            key='abandoned',
            run_id=run_id,
            fingerprint='op=nudge',
            principal_id=SOMEBODY
        )

        sweep(
            connection=connection,
            now=hours_later(
                _defaults.RETENTION_ABANDONED_KEY_HOURS + 1
            )
        )

        assert keys.get(
            operation=OPERATION_EDIT, key='abandoned'
        ) is None

    def test_a_reservation_that_answered_is_kept(
        self,
        connection: sqlite3.Connection,
        run_id: str
    ) -> None:
        keys = IdempotencyRepository(connection=connection)
        keys.reserve(
            operation=OPERATION_EDIT,
            key='answered',
            run_id=run_id,
            fingerprint='op=nudge',
            principal_id=SOMEBODY
        )
        keys.complete(
            operation=OPERATION_EDIT,
            key='answered',
            status_code=200,
            response={'ok': True}
        )

        sweep(
            connection=connection,
            now=hours_later(
                _defaults.RETENTION_ABANDONED_KEY_HOURS + 1
            )
        )

        assert keys.get(
            operation=OPERATION_EDIT, key='answered'
        ) is not None

    def test_a_reservation_inside_the_window_is_kept(
        self,
        connection: sqlite3.Connection,
        run_id: str
    ) -> None:
        # A recent key with no response may be for an active write.
        keys = IdempotencyRepository(connection=connection)
        keys.reserve(
            operation=OPERATION_EDIT,
            key='running',
            run_id=run_id,
            fingerprint='op=nudge',
            principal_id=SOMEBODY
        )

        sweep(connection=connection, now=hours_later(1))

        assert keys.get(
            operation=OPERATION_EDIT, key='running'
        ) is not None


class TestWhatIsNeverForgotten:
    def test_the_record_of_what_a_send_created(
        self,
        connection: sqlite3.Connection,
        run_id: str,
        sent: SentShiftRepository,
        shift_identity: ShiftIdentity
    ) -> None:
        # Sent shifts prevent duplicate shifts.
        sent.record(
            run_id=run_id,
            identities=[shift_identity],
            principal_id=SOMEBODY,
            idempotency_key='a-send-request'
        )

        sweep(connection=connection, now=later(days=4000))

        assert len(sent.list_for_run(run_id=run_id)) == 1


class TestWhatASweepReports:
    def test_nothing_removed_is_falsy(
        self,
        connection: sqlite3.Connection
    ) -> None:
        assert not sweep(connection=connection)

    def test_something_removed_is_truthy(
        self,
        connection: sqlite3.Connection,
        finished_job: str
    ) -> None:
        del finished_job

        assert sweep(connection=connection, now=later(days=200))

    def test_forgetting_only_a_title_still_counts_as_something(
        self,
        connection: sqlite3.Connection,
        unmatched: UnmatchedTitleRepository
    ) -> None:
        # Each count must be included in the result.
        unmatched.record(
            calendar=CALENDAR,
            title=MATCHED_TITLE,
            principal_id=SOMEBODY
        )

        assert sweep(connection=connection)

    def test_the_counts_are_what_was_removed(
        self,
        connection: sqlite3.Connection,
        finished_job: str,
        sealed: List[int]
    ) -> None:
        del finished_job, sealed

        swept = sweep(connection=connection, now=later(days=200))

        assert swept == Swept(
            job_events=1,
            revisions=2,
            unmatched_titles=0
        )


class TestTheWindowsAreConfigurable:
    def test_a_shorter_job_log_window_takes_effect(
        self,
        connection: sqlite3.Connection,
        finished_job: str,
        jobs: JobRepository,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(_defaults, 'RETENTION_JOB_LOG_DAYS', 1)

        sweep(connection=connection, now=later(days=2))

        assert jobs.events(job_id=finished_job) == []
