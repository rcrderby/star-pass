#!/usr/bin/env python3
""" Sealing the revision a run is working in, and going back to one.

    Sealing saves a revision, and reverting adds a copy of an earlier
    one.

    A revert must add only one revision.  Reverting to revision 1 must
    remove the events a user added.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._exceptions import ValidationError
from star_pass._records import (
    Event,
    REVISION_CONTINUED,
    REVISION_REVERTED
)
from star_pass._repository import EventRepository, RevisionRepository
from star_pass._editing import edit, Operation
from star_pass._revising import revert, seal


@pytest.fixture(name='sealing')
def fixture_sealing(
    connection: sqlite3.Connection
) -> Callable[..., Any]:
    """ Return a way to seal one run's current revision. """

    def apply(run_id: str) -> Any:
        """ Seal it and return the revision that was opened. """
        return seal(connection=connection, run_id=run_id)

    return apply


@pytest.fixture(name='reverting')
def fixture_reverting(
    connection: sqlite3.Connection
) -> Callable[..., Any]:
    """ Return a function that reverts a run. """

    def apply(run_id: str, number: int) -> Any:
        """ Go back to it and return the revision that was opened. """
        return revert(
            connection=connection,
            run_id=run_id,
            number=number
        )

    return apply


@pytest.fixture(name='pulled_in')
def fixture_pulled_in(
    events: EventRepository,
    make_event: Callable[..., Event]
) -> Callable[..., None]:
    """ Return a way to put a hand-added event into a revision.

        Adds the event directly, without using the calendar.
    """

    def add(run_id: str, revision: int) -> None:
        """ Add an event, and mark it as added by a user. """
        events.add(
            run_id=run_id,
            revision=revision,
            event=make_event(id='event-2', added_by_hand=True)
        )

    return add


@pytest.fixture(name='numbers')
def fixture_numbers(
    revisions: RevisionRepository
) -> Callable[[str], Any]:
    """ Return a way to read the revisions a run has been through. """

    def listed(run_id: str) -> Any:
        """ Return their numbers, oldest first. """
        return [
            revision.number
            for revision in revisions.list_all(run_id=run_id)
        ]

    return listed


class TestWhatSealingOpens:
    def test_the_next_revision_becomes_the_current_one(
        self,
        collected: str,
        runs: Any,
        sealing: Callable[..., Any]
    ) -> None:
        opened = sealing(collected)

        assert opened.number == 2
        assert runs.get(run_id=collected).current_revision == 2

    def test_it_holds_a_copy_of_what_was_sealed(
        self,
        collected: str,
        events: EventRepository,
        sealing: Callable[..., Any]
    ) -> None:
        # The new revision starts as a copy of the sealed one.
        opened = sealing(collected)

        assert [
            event.id
            for event in events.list_all(
                run_id=collected,
                revision=opened.number
            )
        ] == ['event-1']

    def test_it_says_which_revision_it_continues_from(
        self,
        collected: str,
        sealing: Callable[..., Any]
    ) -> None:
        opened = sealing(collected)

        assert opened.kind == REVISION_CONTINUED
        assert opened.source_revision == 1


class TestWhatSealingLeavesAlone:
    def test_the_sealed_revision_keeps_its_events(
        self,
        collected: str,
        events: EventRepository,
        make_event: Callable[..., Event],
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)
        events.add(
            run_id=collected,
            revision=2,
            event=make_event(id='event-2')
        )

        assert [
            event.id
            for event in events.list_all(run_id=collected, revision=1)
        ] == ['event-1']

    def test_nothing_is_written_to_the_change_log(
        self,
        change_log: Any,
        collected: str,
        sealing: Callable[..., Any]
    ) -> None:
        # A change log entry would count as a change in the new
        # revision.  The idempotency key's record includes who sealed
        # the revision.
        sealing(collected)

        assert change_log.list_all(run_id=collected) == []

    def test_the_revisions_before_it_are_all_still_there(
        self,
        collected: str,
        revisions: RevisionRepository,
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)
        sealing(collected)

        assert [
            revision.number
            for revision in revisions.list_all(run_id=collected)
        ] == [1, 2, 3]


class TestWhatCannotBeSealed:
    def test_a_run_that_has_collected_nothing_is_refused(
        self,
        run_id: str,
        sealing: Callable[..., Any]
    ) -> None:
        # Only a collection can add the first revision.
        with pytest.raises(ValidationError) as error:
            sealing(run_id)

        assert 'has no revision to save' in str(error.value)

    def test_a_refused_run_gains_no_revision(
        self,
        revisions: RevisionRepository,
        run_id: str,
        sealing: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError):
            sealing(run_id)

        assert revisions.list_all(run_id=run_id) == []

    def test_an_unknown_run_is_reported_as_nothing(
        self,
        sealing: Callable[..., Any]
    ) -> None:
        assert sealing('no-such-run') is None


class TestWhatIsLogged:
    def test_the_seal_reaches_the_log(
        self,
        caplog: pytest.LogCaptureFixture,
        collected: str,
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)

        assert collected in caplog.text

    def test_a_refusal_reaches_the_log(
        self,
        caplog: pytest.LogCaptureFixture,
        run_id: str,
        sealing: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError):
            sealing(run_id)

        assert 'has no revision to save' in caplog.text


class TestWhatTheCollectionsRevisionHolds:
    def test_it_holds_the_edits_made_before_the_first_seal(
        self,
        collected: str,
        connection: sqlite3.Connection,
        events: EventRepository,
        reverting: Callable[..., Any]
    ) -> None:
        # Revision 1 includes edits made before the first seal.
        # 'web/phrases.json' also explains this.
        #
        # Reverting to revision 1 keeps those edits.
        row = events.list_all(run_id=collected, revision=1)[0]
        role = row.roles[0]

        assert role.slots != 99

        edit(
            connection=connection,
            run_id=collected,
            operations=[
                Operation(
                    op='set_slots',
                    event_ids=(row.id,),
                    need_id=role.need_id,
                    slots=99
                )
            ],
            principal_id='test-principal'
        )

        edited = events.list_all(run_id=collected, revision=1)[0]

        assert edited.roles[0].slots == 99

        opened = reverting(collected, 1)
        restored = events.list_all(
            run_id=collected,
            revision=opened.number
        )[0]

        assert restored.roles[0].slots == 99


class TestWhatRevertingOpens:
    def test_it_holds_what_the_revision_reverted_to_held(
        self,
        collected: str,
        events: EventRepository,
        pulled_in: Callable[..., None],
        reverting: Callable[..., Any],
        sealing: Callable[..., Any]
    ) -> None:
        # The second event was added in revision 2.
        sealing(collected)
        pulled_in(collected, 2)

        opened = reverting(collected, 1)

        assert [
            event.id
            for event in events.list_all(
                run_id=collected,
                revision=opened.number
            )
        ] == ['event-1']

    def test_it_becomes_the_revision_the_run_is_working_in(
        self,
        collected: str,
        reverting: Callable[..., Any],
        runs: Any,
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)

        opened = reverting(collected, 1)

        assert opened.number == 3
        assert runs.get(run_id=collected).current_revision == 3

    def test_it_says_which_revision_it_went_back_to(
        self,
        collected: str,
        reverting: Callable[..., Any],
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)
        sealing(collected)

        opened = reverting(collected, 2)

        assert opened.kind == REVISION_REVERTED
        assert opened.source_revision == 2


class TestHowManyRevisionsARevertAdds:
    def test_one(
        self,
        collected: str,
        numbers: Callable[[str], Any],
        reverting: Callable[..., Any],
        sealing: Callable[..., Any]
    ) -> None:
        # A revert must not also seal the current revision, because that
        # would add another copy.
        sealing(collected)

        reverting(collected, 1)

        assert numbers(collected) == [1, 2, 3]

    def test_the_revision_it_left_keeps_its_events(
        self,
        collected: str,
        events: EventRepository,
        pulled_in: Callable[..., None],
        reverting: Callable[..., Any]
    ) -> None:
        pulled_in(collected, 1)

        reverting(collected, 1)

        assert [
            event.id
            for event in events.list_all(run_id=collected, revision=1)
        ] == ['event-1', 'event-2']

    def test_nothing_is_written_to_the_change_log(
        self,
        change_log: Any,
        collected: str,
        reverting: Callable[..., Any]
    ) -> None:
        # A change log entry would count as a change in the new
        # revision.
        reverting(collected, 1)

        assert change_log.list_all(run_id=collected) == []


class TestTheEventsSomebodyPulledIn:
    def test_going_back_to_the_collection_drops_them(
        self,
        collected: str,
        events: EventRepository,
        pulled_in: Callable[..., None],
        reverting: Callable[..., Any]
    ) -> None:
        # Reverting to revision 1 removes the events a user added.  They
        # are still in the list of uncollected events, so they can be
        # added again.
        pulled_in(collected, 1)

        opened = reverting(collected, 1)

        assert [
            event.id
            for event in events.list_all(
                run_id=collected,
                revision=opened.number
            )
        ] == ['event-1']

    def test_going_back_to_a_later_revision_keeps_them(
        self,
        collected: str,
        events: EventRepository,
        pulled_in: Callable[..., None],
        reverting: Callable[..., Any],
        sealing: Callable[..., Any]
    ) -> None:
        # Reverting to a later revision keeps the events a user added.
        sealing(collected)
        pulled_in(collected, 2)
        sealing(collected)

        opened = reverting(collected, 2)

        assert [
            event.id
            for event in events.list_all(
                run_id=collected,
                revision=opened.number
            )
        ] == ['event-1', 'event-2']

    def test_their_roles_go_with_them(
        self,
        collected: str,
        events: EventRepository,
        pulled_in: Callable[..., None],
        reverting: Callable[..., Any]
    ) -> None:
        # Removing an event must also remove its roles.
        pulled_in(collected, 1)

        opened = reverting(collected, 1)

        assert [
            role.need_id
            for event in events.list_all(
                run_id=collected,
                revision=opened.number
            )
            for role in event.roles
        ] == ['905196']


class TestWhatCannotBeRevertedTo:
    def test_a_revision_the_run_has_never_had_is_refused(
        self,
        collected: str,
        reverting: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError) as error:
            reverting(collected, 4)

        assert 'no revision 4' in str(error.value)

    def test_a_refused_run_gains_no_revision(
        self,
        collected: str,
        numbers: Callable[[str], Any],
        reverting: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError):
            reverting(collected, 4)

        assert numbers(collected) == [1]

    def test_a_run_that_has_collected_nothing_has_nowhere_to_go_back_to(
        self,
        reverting: Callable[..., Any],
        run_id: str
    ) -> None:
        with pytest.raises(ValidationError) as error:
            reverting(run_id, 1)

        assert 'no revision 1' in str(error.value)

    def test_an_unknown_run_is_reported_as_nothing(
        self,
        reverting: Callable[..., Any]
    ) -> None:
        assert reverting('no-such-run', 1) is None


class TestWhatARevertLogs:
    def test_the_revision_it_went_back_to_reaches_the_log(
        self,
        caplog: pytest.LogCaptureFixture,
        collected: str,
        reverting: Callable[..., Any],
        sealing: Callable[..., Any]
    ) -> None:
        sealing(collected)

        reverting(collected, 1)

        assert 'to revision 1' in caplog.text

    def test_a_refusal_reaches_the_log(
        self,
        caplog: pytest.LogCaptureFixture,
        collected: str,
        reverting: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError):
            reverting(collected, 4)

        assert 'no revision 4' in caplog.text
