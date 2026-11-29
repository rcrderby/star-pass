#!/usr/bin/env python3
""" Tests for the figures a run's own row cannot state.

    Each value is calculated from other tables, so these tests read it
    through the repository.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=too-many-arguments,too-many-positional-arguments

# Imports - Python Standard Library
from typing import Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._records import (
    Event,
    EventRole,
    JOB_KIND_SEND,
    JOB_STATUS_FAILED,
    JOB_STATUS_SUCCEEDED,
    UncollectedEvent,
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_SEARCH
)
from star_pass._repository import (
    EventRepository,
    JobRepository,
    RunRepository,
    UncollectedRepository
)


@pytest.fixture(name='job_that_succeeded')
def fixture_job_that_succeeded(
    jobs: JobRepository,
    job_id: str
) -> str:
    """ Return the run's job, run to completion. """
    jobs.start(job_id=job_id)
    jobs.finish(job_id=job_id, status=JOB_STATUS_SUCCEEDED)

    return job_id


class TestRunFigures:
    def test_a_run_with_no_revision_counts_nothing(
        self,
        runs: RunRepository,
        run_id: str
    ) -> None:
        run = runs.get(run_id=run_id)

        assert run.event_count == 0
        assert run.shift_count == 0
        assert run.unmatched_count == 0
        assert run.uncollected_count == 0

    def test_what_the_window_held_and_the_run_left_out_is_counted(
        self,
        runs: RunRepository,
        uncollected: UncollectedRepository,
        run_id: str
    ) -> None:
        uncollected.replace(
            run_id=run_id,
            uncollected=[
                UncollectedEvent(id='gcal-1', reason=UNCOLLECTED_SEARCH),
                UncollectedEvent(id='gcal-2', reason=UNCOLLECTED_ALL_DAY)
            ]
        )

        assert runs.get(run_id=run_id).uncollected_count == 2

    def test_that_count_does_not_follow_the_current_revision(
        self,
        events: EventRepository,
        runs: RunRepository,
        uncollected: UncollectedRepository,
        edited: str,
        make_event: Callable[..., Event]
    ) -> None:
        # Editing events does not change the uncollected events.
        uncollected.replace(
            run_id=edited,
            uncollected=[
                UncollectedEvent(id='gcal-1', reason=UNCOLLECTED_SEARCH)
            ]
        )
        events.add(
            run_id=edited,
            revision=2,
            event=make_event(id='event-2')
        )

        assert runs.get(run_id=edited).uncollected_count == 1

    def test_another_runs_window_is_not_counted_against_this_one(
        self,
        runs: RunRepository,
        uncollected: UncollectedRepository,
        run_id: str,
        other_run_id: str
    ) -> None:
        uncollected.replace(
            run_id=other_run_id,
            uncollected=[
                UncollectedEvent(id='gcal-1', reason=UNCOLLECTED_SEARCH)
            ]
        )

        assert runs.get(run_id=run_id).uncollected_count == 0

    def test_the_events_of_the_current_revision_are_counted(
        self,
        runs: RunRepository,
        collected: str
    ) -> None:
        run = runs.get(run_id=collected)

        assert run.event_count == 1

    def test_a_shift_is_counted_per_role_and_not_per_event(
        self,
        runs: RunRepository,
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        # Each role creates a shift, so count the roles and not the
        # events.
        add_second_event(
            roles=(
                EventRole(need_id='905196', slots=4),
                EventRole(need_id='905197', slots=2)
            )
        )

        run = runs.get(run_id=collected)

        assert run.event_count == 2
        assert run.shift_count == 3

    def test_an_event_with_no_role_counts_as_unmatched(
        self,
        runs: RunRepository,
        collected: str,
        add_second_event: Callable[..., None]
    ) -> None:
        add_second_event(category=None, roles=())

        run = runs.get(run_id=collected)

        assert run.event_count == 2
        assert run.shift_count == 1
        assert run.unmatched_count == 1

    def test_an_event_with_a_role_is_not_unmatched(
        self,
        runs: RunRepository,
        collected: str
    ) -> None:
        run = runs.get(run_id=collected)

        assert run.unmatched_count == 0

    def test_the_figures_follow_the_current_revision(
        self,
        events: EventRepository,
        runs: RunRepository,
        edited: str,
        make_event: Callable[..., Event]
    ) -> None:
        # Only revision 2 has the second event.
        events.add(
            run_id=edited,
            revision=2,
            event=make_event(id='event-2')
        )

        run = runs.get(run_id=edited)

        assert run.current_revision == 2
        assert run.event_count == 2
        assert run.shift_count == 2

    def test_a_run_reports_the_job_still_working_on_it(
        self,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        assert runs.get(run_id=run_id).active_job_id == job_id

    def test_a_running_job_is_still_the_active_one(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        jobs.start(job_id=job_id)

        assert runs.get(run_id=run_id).active_job_id == job_id

    def test_a_finished_job_leaves_the_run_with_none(
        self,
        runs: RunRepository,
        run_id: str,
        job_that_succeeded: str
    ) -> None:
        del job_that_succeeded

        assert runs.get(run_id=run_id).active_job_id is None

    def test_an_interrupted_job_leaves_the_run_with_none(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        # An interrupted job is not active, because its stream has
        # ended.
        assert runs.get(run_id=run_id).active_job_id == job_id

        jobs.interrupt_unfinished()

        assert runs.get(run_id=run_id).active_job_id is None

    def test_the_newest_unfinished_job_is_the_active_one(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str,
        job_principal: str
    ) -> None:
        # Both jobs can have the same time, and their IDs are random.
        newer = jobs.create(
            run_id=run_id,
            kind=JOB_KIND_SEND,
            principal_id=job_principal
        )

        assert newer.id != job_id
        assert runs.get(run_id=run_id).active_job_id == newer.id

    def test_another_runs_job_is_not_this_runs_active_one(
        self,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        other = runs.create(
            calendar='events',
            window_start='2026-09-01',
            window_end='2026-10-01'
        )

        assert runs.get(run_id=run_id).active_job_id == job_id
        assert runs.get(run_id=other.id).active_job_id is None


class TestTheInterruptedJob:
    def test_a_run_nothing_has_happened_to_reports_none(
        self,
        runs: RunRepository,
        run_id: str
    ) -> None:
        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_a_queued_job_is_not_reported(
        self,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        # A queued job is the 'activeJobId'.  Resuming it would run it
        # twice.
        del job_id

        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_a_running_job_is_not_reported(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        jobs.start(job_id=job_id)

        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_an_interrupted_job_is_reported(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        # An interrupted job is never the active job.
        jobs.interrupt_unfinished()

        assert runs.get(run_id=run_id).interrupted_job_id == job_id

    def test_a_job_that_succeeded_is_not_reported(
        self,
        runs: RunRepository,
        run_id: str,
        job_that_succeeded: str
    ) -> None:
        del job_that_succeeded

        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_a_job_that_failed_is_not_reported(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        # A failed job cannot be resumed.  To try again, send the run
        # again.
        jobs.start(job_id=job_id)
        jobs.finish(job_id=job_id, status=JOB_STATUS_FAILED)

        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_a_later_job_takes_the_interrupted_one_off_the_run(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str,
        job_principal: str
    ) -> None:
        # Check only the run's latest job.  A later send replaces an
        # interrupted one.
        del job_id

        jobs.interrupt_unfinished()
        later = jobs.create(
            run_id=run_id,
            kind=JOB_KIND_SEND,
            principal_id=job_principal
        )
        jobs.start(job_id=later.id)
        jobs.finish(job_id=later.id, status=JOB_STATUS_SUCCEEDED)

        assert runs.get(run_id=run_id).interrupted_job_id is None

    def test_the_newer_of_two_interrupted_jobs_is_the_one_reported(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str,
        job_principal: str
    ) -> None:
        # Both jobs can have the same time.
        newer = jobs.create(
            run_id=run_id,
            kind=JOB_KIND_SEND,
            principal_id=job_principal
        )
        jobs.interrupt_unfinished()

        assert newer.id != job_id
        assert runs.get(run_id=run_id).interrupted_job_id == newer.id

    def test_another_runs_interrupted_job_is_not_this_runs(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        run_id: str,
        job_id: str
    ) -> None:
        del job_id

        other = runs.create(
            calendar='events',
            window_start='2026-09-01',
            window_end='2026-10-01'
        )
        jobs.interrupt_unfinished()

        assert runs.get(run_id=run_id).interrupted_job_id is not None
        assert runs.get(run_id=other.id).interrupted_job_id is None


class TestOneStatementForBoth:
    def test_the_list_reports_what_a_single_read_reports(
        self,
        jobs: JobRepository,
        runs: RunRepository,
        collected: str,
        job_principal: str
    ) -> None:
        # The list and the single run must have the same values.
        jobs.create(
            run_id=collected,
            kind=JOB_KIND_SEND,
            principal_id=job_principal
        )

        listed = runs.list_all()

        assert listed == [runs.get(run_id=collected)]
