#!/usr/bin/env python3
""" Tests for collected events.

    'test_uncollected.py' tests the events that were not collected.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import sqlite3
from pathlib import Path
from re import findall
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from collecting._arranging import (
    an_item,
    CALENDAR,
    NEED_ID,
    OTHER_NEED_ID,
    REPEATING_CALENDAR
)
from conftest import a_category, a_need
from star_pass import _defaults
from star_pass._collect import collect
from star_pass._exceptions import ValidationError
from star_pass._reading import changes_in_current, read_run_history
from star_pass._records import (
    RUN_STATUS_FAILED,
    MATCH_KIND_KEYWORD,
    REVISION_COLLECTED,
    REVISION_RECOLLECTED,
    RUN_STATUS_COLLECTING,
    RUN_STATUS_UNSENT
)
from star_pass._reporting import (
    Reporter,
    STEP_FILTER_EVENTS,
    STEP_MATCH_EVENTS,
    STEP_READ_CALENDAR,
    STEP_READ_OPPORTUNITIES,
    STEP_STORE_EVENTS
)
from star_pass._repository import (
    EventRepository,
    RevisionRepository,
    RunRepository
)

# The collection screen's list of steps, which is read as text.
COLLECT_STEPS_JS = (
    Path(__file__).parent.parent.parent / 'web' / 'js' / 'collect'
    / 'steps.js'
)
COLLECT_STEPS_PATTERN = r'COLLECT_STEPS = \[([^\]]*)\]'


class TestWhatACollectedRunHolds:
    def test_a_calendar_item_becomes_an_event(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        stored = events.list_all(run_id=collecting, revision=1)

        assert [event.title for event in stored] == [
            'Wheels of Justice vs Rose City'
        ]

    def test_the_run_is_no_longer_being_collected(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        assert runs.get(
            run_id=collecting
        ).status == RUN_STATUS_COLLECTING

        collected = collect_run(
            items=[an_item()]
        )

        assert collected.status == RUN_STATUS_UNSENT

    def test_the_events_land_in_a_first_revision(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        revisions: RevisionRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        stored = revisions.list_all(run_id=collecting)

        assert [revision.number for revision in stored] == [1]
        assert stored[0].kind == REVISION_COLLECTED
        assert stored[0].source_revision is None

    def test_an_event_carries_a_role_for_every_need_it_serves(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item()],
            categories={
                'adult_game': a_category(
                    need_ids=[
                        a_need(),
                        a_need(identifier=OTHER_NEED_ID, slots=8)
                    ]
                )
            }
        )

        roles = events.list_all(run_id=collecting, revision=1)[0].roles

        assert [(role.need_id, role.slots) for role in roles] == [
            (NEED_ID, 12),
            (OTHER_NEED_ID, 8)
        ]

    def test_an_event_records_how_its_title_matched(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.category == 'adult_game'
        assert event.match.kind == MATCH_KIND_KEYWORD
        assert event.match.keyword == 'wheels'


class TestTheTimesAnEventIsStoredWith:
    def test_the_calendar_times_are_read_in_the_league_zone(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        # This is the same time, with a different UTC offset.
        collect_run(
            items=[
                an_item(
                    start='2026-09-04T02:00:00+00:00',
                    end='2026-09-04T04:00:00+00:00'
                )
            ]
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.date == '2026-09-03'
        assert (event.calendar_start, event.calendar_end) == (
            '19:00',
            '21:00'
        )

    # The offsets change the event (19:00-21:00) to a 135-minute shift
    # (19:15-21:30).
    @pytest.mark.parametrize(
        'max_length, shift_end',
        [
            (None, '21:30'),
            (165, '21:30'),
            (60, '20:15')
        ]
    )
    def test_the_offsets_move_the_times_until_a_maximum_binds(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository,
        max_length: Any,
        shift_end: str
    ) -> None:
        collect_run(
            items=[an_item()],
            categories={
                'adult_game': a_category(
                    need_ids=[a_need(max_length=max_length)]
                )
            }
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert (event.shift_start, event.shift_end) == (
            '19:15',
            shift_end
        )

    def test_the_smallest_maximum_is_the_one_that_binds(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item()],
            categories={
                'adult_game': a_category(
                    need_ids=[
                        a_need(max_length=90),
                        a_need(
                            identifier=OTHER_NEED_ID,
                            max_length=60
                        )
                    ]
                )
            }
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.shift_end == '20:15'


class TestTheOpportunitiesARunResolves:
    def test_an_opportunity_is_named_by_amplify(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        stored = runs.get_opportunities(run_id=collecting)

        assert [(one.need_id, one.title) for one in stored] == [
            (NEED_ID, f'Need {NEED_ID}')
        ]

    def test_an_opportunity_amplify_does_not_name_says_so(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        collect_run(items=[an_item()], titled=False)

        assert runs.get_opportunities(
            run_id=collecting
        )[0].title == 'Unknown'

    def test_an_opportunity_carries_where_it_is_published(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        assert runs.get_opportunities(
            run_id=collecting
        )[0].url.endswith(NEED_ID)

    def test_a_role_carries_the_timing_the_model_gives_it(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        # The event's category sets these values.
        collect_run(
            items=[an_item()]
        )

        stored = events.list_all(
            run_id=collecting,
            revision=1
        )[0].roles[0]

        assert (
            stored.offset_start,
            stored.offset_end,
            stored.max_length,
            stored.default_slots
        ) == (15, 30, 165, 12)

    def test_an_opportunity_carries_what_amplify_says_and_no_timing(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        collect_run(
            items=[an_item()]
        )

        stored = runs.get_opportunities(run_id=collecting)[0]

        assert (stored.need_id, stored.title) == (
            NEED_ID,
            f'Need {NEED_ID}'
        )
        assert not hasattr(stored, 'offset_start')

    def test_one_opportunity_is_stored_however_many_events_name_it(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        collect_run(
            items=[an_item(), an_item(identifier='gcal-2')]
        )

        assert len(runs.get_opportunities(run_id=collecting)) == 1


class TestWhatTheCalendarSaidAboutTheEvent:
    @pytest.mark.parametrize(
        'description, expected',
        [
            # The description can be text or an HTML table.
            (
                'G2: Doors at 1 PM, Game at 1:30 PM',
                'G2: Doors at 1 PM, Game at 1:30 PM'
            ),
            (
                '<br><table><tbody><tr><td>Doors at 6 PM, Game at 7 PM'
                '</td></tr></tbody></table>',
                'Doors at 6 PM, Game at 7 PM'
            ),
            (None, None),
        ]
    )
    def test_the_description_is_stored_as_text(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository,
        description: str,
        expected: str
    ) -> None:
        collect_run(items=[an_item(description=description)])

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.calendar_note == expected

    def test_a_calendar_that_carries_no_notes_stores_none(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The calendar's settings turn off notes, so this note is not
        # stored.
        monkeypatch.setitem(
            _defaults.GCAL_CALENDARS[CALENDAR], 'notes', False
        )

        collect_run(
            items=[an_item(description='Doors at 6 PM, Game at 7 PM')]
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.calendar_note is None


class TestAnEventThatCannotBecomeAShift:
    def test_an_unmatched_title_is_stored_with_no_role(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        # An event with no roles blocks the run.
        collect_run(
            items=[an_item(summary='Quilting Circle Meetup')]
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert event.roles == ()
        assert event.category is None
        assert event.match is None

    def test_an_unmatched_event_keeps_the_calendar_times(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item(summary='Quilting Circle Meetup')]
        )

        event = events.list_all(run_id=collecting, revision=1)[0]

        assert (event.shift_start, event.shift_end) == (
            event.calendar_start,
            event.calendar_end
        )


class TestOneListingTimedTwoWays:
    @pytest.fixture(name='timed_two_ways')
    def fixture_timed_two_ways(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        """ Collect events from two categories with the same need ID and
            different times.

            These categories use the same opportunity with different
            offsets.
        """
        collect_run(
            items=[
                an_item(),
                an_item(identifier='gcal-2', summary='Axles of Evil')
            ],
            categories={
                'adult_game': a_category(need_ids=[a_need()]),
                'other_game': a_category(
                    need_ids=[a_need(offset_start=45)],
                    aliases=('axles',)
                )
            }
        )

        return None

    def test_each_event_keeps_the_timing_its_category_gave_it(
        self,
        collecting: str,
        events: EventRepository,
        timed_two_ways: None
    ) -> None:
        del timed_two_ways

        timings = {
            event.id: (
                event.roles[0].need_id,
                event.roles[0].offset_start
            )
            for event in events.list_all(run_id=collecting, revision=1)
        }

        assert timings == {
            'gcal-1': (NEED_ID, 15),
            'gcal-2': (NEED_ID, 45)
        }

    def test_the_run_holds_one_opportunity_for_the_listing(
        self,
        collecting: str,
        runs: RunRepository,
        timed_two_ways: None
    ) -> None:
        # The run stores each opportunity once.
        del timed_two_ways

        assert [
            opportunity.need_id
            for opportunity in runs.get_opportunities(run_id=collecting)
        ] == [NEED_ID]


class TestWhatStopsTheRun:
    def test_a_shift_ending_before_it_starts_stops_the_run(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        with pytest.raises(ValidationError) as error:
            collect_run(
                items=[an_item()],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_start=0, offset_end=-180)
                        ]
                    )
                }
            )

        assert 'Wheels of Justice' in str(error.value)

    def test_a_category_whose_needs_disagree_stops_the_run(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        # All of an event's roles must have the same offsets.
        with pytest.raises(ValidationError) as error:
            collect_run(
                items=[an_item()],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(),
                            a_need(
                                identifier=OTHER_NEED_ID,
                                offset_start=45
                            )
                        ]
                    )
                }
            )

        assert 'adult_game' in str(error.value)

    def test_a_shift_crossing_midnight_stops_the_run(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        # A shift must end on the same day.
        with pytest.raises(ValidationError) as error:
            collect_run(
                items=[
                    an_item(
                        start='2026-09-03T22:00:00-07:00',
                        end='2026-09-03T23:30:00-07:00'
                    )
                ],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_end=60, max_length=None)
                        ]
                    )
                }
            )

        assert 'midnight' in str(error.value)

    def test_a_run_that_stopped_stores_nothing(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository,
        revisions: RevisionRepository
    ) -> None:
        with pytest.raises(ValidationError):
            collect_run(
                items=[an_item()],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_start=0, offset_end=-180)
                        ]
                    )
                }
            )

        assert revisions.list_all(run_id=collecting) == []
        assert runs.get(
            run_id=collecting
        ).status == RUN_STATUS_FAILED

    def test_a_first_collection_that_stopped_can_be_tried_again(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository
    ) -> None:
        # A failed run can be collected again.
        with pytest.raises(ValidationError):
            collect_run(
                items=[an_item()],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_start=0, offset_end=-180)
                        ]
                    )
                }
            )

        collect_run(items=[an_item()])

        assert runs.get(run_id=collecting).status == RUN_STATUS_UNSENT

    def test_a_recollection_that_stopped_goes_back_to_its_revision(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        runs: RunRepository,
        revisions: RevisionRepository
    ) -> None:
        # The run has an earlier revision, so it can still be sent.
        collect_run(items=[an_item()])

        with pytest.raises(ValidationError):
            collect_run(
                items=[an_item()],
                categories={
                    'adult_game': a_category(
                        need_ids=[
                            a_need(offset_start=0, offset_end=-180)
                        ]
                    )
                }
            )

        assert runs.get(run_id=collecting).status == RUN_STATUS_UNSENT
        assert len(revisions.list_all(run_id=collecting)) == 1

    def test_a_failure_part_way_through_the_write_stores_nothing(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        revisions: RevisionRepository,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # The events are saved before the opportunities, in the same
        # transaction.
        def refuse(*_: Any, **__: Any) -> None:
            raise ValidationError('Amplify went away mid-write.')

        monkeypatch.setattr(
            RunRepository,
            'set_opportunities',
            refuse
        )

        with pytest.raises(ValidationError):
            collect_run(items=[an_item()])

        assert revisions.list_all(run_id=collecting) == []

    def test_collecting_into_a_run_that_is_not_there_is_refused(
        self,
        connection: sqlite3.Connection
    ) -> None:
        with pytest.raises(ValidationError) as error:
            collect(
                connection=connection,
                run_id='no-such-run',
                reporter=Reporter(),
                principal_id='static-token'
            )

        assert 'no-such-run' in str(error.value)


class Steps(Reporter):
    """ Records the steps of a collection. """

    def __init__(self) -> None:
        """ Create an empty list of steps. """
        self.reported: list = []

    def step_started(self, step: str, subject: str = '') -> None:
        """ Record the start of a step. """
        del subject
        self.reported.append(step)

    def step_finished(self) -> None:
        """ Record the end of a step. """
        self.reported.append('finished')


class TestWhatACollectionReports:
    def test_it_reports_five_steps_in_the_order_it_does_them(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        # The calendar and Amplify have separate steps.
        steps = Steps()

        collect_run(items=[an_item()], reporter=steps)

        assert [
            reported for reported in steps.reported
            if reported != 'finished'
        ] == [
            STEP_READ_CALENDAR,
            STEP_FILTER_EVENTS,
            STEP_MATCH_EVENTS,
            STEP_READ_OPPORTUNITIES,
            STEP_STORE_EVENTS
        ]

    def test_the_browser_draws_exactly_the_steps_it_reports(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        # The collection screen must list the same steps as the core.
        steps = Steps()

        collect_run(items=[an_item()], reporter=steps)

        listed = findall(
            r"'([^']+)'",
            findall(
                COLLECT_STEPS_PATTERN,
                COLLECT_STEPS_JS.read_text(encoding='utf-8')
            )[0]
        )

        assert listed == [
            reported for reported in steps.reported
            if reported != 'finished'
        ]

    def test_every_step_it_starts_is_one_it_finishes(
        self,
        collect_run: Callable[..., Any]
    ) -> None:
        # Every step must end.
        steps = Steps()

        collect_run(items=[an_item()], reporter=steps)

        assert steps.reported[1::2] == ['finished'] * 5


class TestReadingTheCalendarTwice:
    def test_an_item_arriving_twice_is_stored_once(
        self,
        collect_run: Callable[..., Any],
        runs: RunRepository,
        events: EventRepository
    ) -> None:
        # An event that matches both search terms is returned twice, but
        # is collected once.
        run_id = runs.create(
            calendar=REPEATING_CALENDAR,
            window_start='2026-09-01',
            window_end='2026-10-01'
        ).id

        collect_run(items=[an_item()], run_id=run_id)

        assert len(events.list_all(run_id=run_id, revision=1)) == 1


class TestCollectingARunAgain:
    def test_a_second_collection_adds_a_revision(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        revisions: RevisionRepository
    ) -> None:
        collect_run(items=[an_item()])
        collect_run(items=[an_item()])

        assert [
            revision.number
            for revision in revisions.list_all(run_id=collecting)
        ] == [1, 2]

    def test_a_second_collection_says_it_is_one(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        revisions: RevisionRepository
    ) -> None:
        # A second collection has a different kind from the first.
        collect_run(items=[an_item()])
        collect_run(items=[an_item()])

        assert [
            revision.kind
            for revision in revisions.list_all(run_id=collecting)
        ] == [REVISION_COLLECTED, REVISION_RECOLLECTED]

    def test_a_second_collection_holds_only_what_the_calendar_has_now(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        # The new revision must not include events that are no longer in
        # the calendar.
        collect_run(
            items=[an_item(), an_item(identifier='gcal-2')]
        )
        collect_run(items=[an_item()])

        assert [
            event.id
            for event in events.list_all(run_id=collecting, revision=2)
        ] == ['gcal-1']

    def test_the_revision_that_was_replaced_is_still_readable(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        events: EventRepository
    ) -> None:
        collect_run(
            items=[an_item(), an_item(identifier='gcal-2')]
        )
        collect_run(items=[an_item()])

        assert len(
            events.list_all(run_id=collecting, revision=1)
        ) == 2

    def test_the_change_count_read_is_the_current_revision_s(
        self,
        collect_run: Callable[..., Any],
        collecting: str,
        connection: sqlite3.Connection,
        add_log_entry: Callable[..., Any]
    ) -> None:
        # The two revisions have different numbers of events.
        collect_run(items=[an_item()])
        add_log_entry(
            run_id=collecting,
            revision=1,
            minutes=15
        )
        add_log_entry(
            run_id=collecting,
            revision=1,
            minutes=-15
        )
        collect_run(items=[an_item()])
        add_log_entry(
            run_id=collecting,
            revision=2,
            minutes=30
        )

        run, listed = read_run_history(
            connection=connection,
            run_id=collecting
        )

        assert changes_in_current(run=run, revisions=listed) == 1
