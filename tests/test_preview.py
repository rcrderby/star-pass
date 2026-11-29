#!/usr/bin/env python3
""" Tests for the preview of a send. """

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Callable

# Imports - Local
from star_pass._preview import (
    BLOCKER_ENDS_BEFORE_START,
    BLOCKER_NO_OPPORTUNITY,
    BLOCKER_NO_SLOTS,
    blockers,
    preview
)
from star_pass._records import Event, EventRole, Opportunity

# Constants
# The default event's shift.
IDENTITY = ('905196', '2026-09-03', '19:15', '21:30')


class TestBlockers:
    def test_an_event_that_can_be_sent_blocks_nothing(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert blockers(event=make_event()) == ()

    def test_an_event_with_no_role_has_no_opportunity(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert blockers(
            event=make_event(category=None, roles=())
        ) == (BLOCKER_NO_OPPORTUNITY,)

    def test_a_shift_ending_before_it_starts_blocks(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert blockers(
            event=make_event(shift_start='21:30', shift_end='19:15')
        ) == (BLOCKER_ENDS_BEFORE_START,)

    def test_a_shift_ending_when_it_starts_blocks(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # Amplify rejects a shift with a length of 0.
        assert blockers(
            event=make_event(shift_start='19:15', shift_end='19:15')
        ) == (BLOCKER_ENDS_BEFORE_START,)

    def test_a_role_wanting_nobody_blocks(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert blockers(
            event=make_event(roles=(EventRole(need_id='905196', slots=0),))
        ) == (BLOCKER_NO_SLOTS,)

    def test_every_reason_is_reported_not_only_the_first(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert blockers(
            event=make_event(
                shift_start='21:30',
                shift_end='19:15',
                roles=(EventRole(need_id='905196', slots=0),)
            )
        ) == (BLOCKER_ENDS_BEFORE_START, BLOCKER_NO_SLOTS)


class TestWhatWouldBeCreated:
    def test_one_event_creates_one_shift(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        assert preview(
            events=[make_event()],
            opportunities={},
            existing=set()
        ).will_create == 1

    def test_an_event_creates_a_shift_per_role(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # Each role creates a shift.
        event = make_event(
            roles=(
                EventRole(need_id='905196', slots=4),
                EventRole(need_id='905197', slots=2)
            )
        )

        assert preview(
            events=[event],
            opportunities={},
            existing=set()
        ).will_create == 2

    def test_two_events_sending_the_same_row_create_one_shift(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(id='event-2')
            ],
            opportunities={},
            existing=set()
        )

        assert result.will_create == 1
        assert result.repeated_rows == 1

    def test_the_same_hour_under_another_opportunity_is_not_a_repeat(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(
                    id='event-2',
                    roles=(EventRole(need_id='905197', slots=2),)
                )
            ],
            opportunities={},
            existing=set()
        )

        assert result.will_create == 2
        assert result.repeated_rows == 0

    def test_the_same_start_with_another_end_is_not_a_repeat(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # Shifts with the same start and different lengths are not the
        # same.
        result = preview(
            events=[
                make_event(id='event-1', shift_end='21:30'),
                make_event(id='event-2', shift_end='22:30')
            ],
            opportunities={},
            existing=set()
        )

        assert result.will_create == 2
        assert result.repeated_rows == 0

    def test_an_event_repeating_on_one_role_still_creates_the_other(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # Compare each shift, and not each event.  Only one of the
        # second event's shifts is a repeat.
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(
                    id='event-2',
                    roles=(
                        EventRole(need_id='905196', slots=4),
                        EventRole(need_id='905197', slots=2)
                    )
                )
            ],
            opportunities={},
            existing=set()
        )

        assert result.will_create == 2
        assert result.repeated_rows == 1

    def test_a_blocked_event_creates_nothing(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(
                    id='event-2',
                    roles=(EventRole(need_id='905197', slots=0),)
                )
            ],
            opportunities={},
            existing=set()
        )

        assert result.will_create == 1
        assert result.blocking_events == 1

    def test_an_empty_revision_would_create_nothing(self) -> None:
        result = preview(events=[], opportunities={}, existing=set())

        assert result.will_create == 0
        assert result.rows == ()
        assert result.blockers == ()


class TestTheRowsAPreviewGroups:
    def test_rows_are_grouped_by_opportunity(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # Two categories can use the same opportunity.
        events = [
            make_event(id='event-1', category='adult_game'),
            make_event(
                id='event-2',
                date='2026-09-04',
                category='junior_game'
            )
        ]

        rows = preview(
            events=events,
            opportunities={},
            existing=set()
        ).rows

        assert [row.need_id for row in rows] == ['905196']
        assert rows[0].will_create == 2

    def test_a_row_is_labelled_with_its_amplify_title(
        self,
        make_event: Callable[..., Event],
        make_opportunity: Callable[..., Opportunity]
    ) -> None:
        opportunity = make_opportunity()

        rows = preview(
            events=[make_event()],
            opportunities={opportunity.need_id: opportunity},
            existing=set()
        ).rows

        assert rows[0].title == 'Adult Scrimmages: Skating Officials'

    def test_rows_come_back_in_the_order_a_reader_reads_them(
        self,
        make_event: Callable[..., Event],
        make_opportunity: Callable[..., Opportunity]
    ) -> None:
        # These titles and need IDs are in different orders, to check
        # that the rows are ordered by title.
        skating = make_opportunity(
            need_id='607934',
            title='Adult Scrimmages: Skating Officials'
        )
        non_skating = make_opportunity(
            need_id='628861',
            title='Adult Scrimmages: Non-Skating Officials'
        )

        rows = preview(
            events=[
                make_event(
                    roles=(
                        EventRole(need_id='607934', slots=4),
                        EventRole(need_id='628861', slots=6)
                    )
                )
            ],
            opportunities={
                skating.need_id: skating,
                non_skating.need_id: non_skating
            },
            existing=set()
        ).rows

        assert [row.title for row in rows] == [
            'Adult Scrimmages: Non-Skating Officials',
            'Adult Scrimmages: Skating Officials'
        ]

    def test_a_row_with_no_title_is_ordered_by_its_need_id(
        self,
        make_event: Callable[..., Event],
        make_opportunity: Callable[..., Opportunity]
    ) -> None:
        # A row with no title uses its need ID for the order.  This
        # title must be before the need ID, so that the test fails if an
        # empty string is used.
        titled = make_opportunity(
            need_id='628861',
            title='2026 Playoffs: Non-Skating Officials'
        )

        rows = preview(
            events=[
                make_event(
                    roles=(
                        EventRole(need_id='607934', slots=4),
                        EventRole(need_id='628861', slots=6)
                    )
                )
            ],
            opportunities={titled.need_id: titled},
            existing=set()
        ).rows

        assert [row.need_id for row in rows] == ['628861', '607934']
        assert rows[1].title is None

    def test_two_titles_are_ordered_regardless_of_their_capitals(
        self,
        make_event: Callable[..., Event],
        make_opportunity: Callable[..., Opportunity]
    ) -> None:
        # Ignore case, so that 'Zebra' is after 'adult'.
        upper = make_opportunity(need_id='607934', title='Zebra Duty')
        lower = make_opportunity(need_id='628861', title='adult warmup')

        rows = preview(
            events=[
                make_event(
                    roles=(
                        EventRole(need_id='607934', slots=4),
                        EventRole(need_id='628861', slots=6)
                    )
                )
            ],
            opportunities={
                upper.need_id: upper,
                lower.need_id: lower
            },
            existing=set()
        ).rows

        assert [row.title for row in rows] == ['adult warmup', 'Zebra Duty']

    def test_an_unresolved_opportunity_has_no_title(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        rows = preview(
            events=[make_event()],
            opportunities={},
            existing=set()
        ).rows

        assert rows[0].need_id == '905196'
        assert rows[0].title is None

    def test_a_row_counts_the_volunteers_wanted(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        events = [
            make_event(id='event-1'),
            make_event(
                id='event-2',
                date='2026-09-04',
                roles=(EventRole(need_id='905196', slots=6),)
            )
        ]

        rows = preview(
            events=events,
            opportunities={},
            existing=set()
        ).rows

        assert rows[0].slots == 10

    def test_a_row_names_the_days_its_shifts_fall_on(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        events = [
            make_event(id='event-1', date='2026-09-10'),
            make_event(id='event-2', date='2026-09-03'),
            make_event(id='event-3', date='2026-09-07')
        ]

        rows = preview(
            events=events,
            opportunities={},
            existing=set()
        ).rows

        assert rows[0].first_date == '2026-09-03'
        assert rows[0].last_date == '2026-09-10'

    def test_the_dates_cover_what_would_be_created_only(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # The later event is blocked, so its date is not included.
        events = [
            make_event(id='event-1', date='2026-09-03'),
            make_event(
                id='event-2',
                date='2026-09-30',
                roles=(EventRole(need_id='905196', slots=0),)
            )
        ]

        rows = preview(
            events=events,
            opportunities={},
            existing=set()
        ).rows

        assert rows[0].last_date == '2026-09-03'

    def test_an_opportunity_receiving_nothing_has_no_row(
        self,
        make_event: Callable[..., Event],
        make_opportunity: Callable[..., Opportunity]
    ) -> None:
        opportunities = {
            '905196': make_opportunity(need_id='905196'),
            '905197': make_opportunity(need_id='905197')
        }

        rows = preview(
            events=[make_event()],
            opportunities=opportunities,
            existing=set()
        ).rows

        assert [row.need_id for row in rows] == ['905196']


class TestWhatStopsASend:
    def test_a_blocked_event_is_named_with_its_reason(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[make_event(id='event-2', category=None, roles=())],
            opportunities={},
            existing=set()
        )

        assert [
            (item.event_id, item.reason) for item in result.blockers
        ] == [('event-2', BLOCKER_NO_OPPORTUNITY)]

    def test_an_event_with_two_things_wrong_is_named_twice(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(
                    shift_start='21:30',
                    shift_end='19:15',
                    roles=(EventRole(need_id='905196', slots=0),)
                )
            ],
            opportunities={},
            existing=set()
        )

        assert [item.reason for item in result.blockers] == [
            BLOCKER_ENDS_BEFORE_START,
            BLOCKER_NO_SLOTS
        ]
        assert result.blocking_events == 1

    def test_nothing_blocking_leaves_no_blockers(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[make_event()],
            opportunities={},
            existing=set()
        )

        assert result.blockers == ()
        assert result.blocking_events == 0


class TestWhatAmplifyAlreadyHas:
    def test_a_shift_amplify_has_is_not_counted_as_arriving(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[make_event()],
            opportunities={},
            existing={IDENTITY}
        )

        assert result.will_create == 0
        assert result.already_in_amplify == 1

    def test_a_shift_amplify_does_not_have_still_arrives(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(id='event-2', date='2026-09-10')
            ],
            opportunities={},
            existing={IDENTITY}
        )

        assert result.will_create == 1
        assert result.already_in_amplify == 1

    def test_a_shift_amplify_has_is_named_not_only_counted(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[make_event()],
            opportunities={},
            existing={IDENTITY}
        )

        assert [
            (
                shift.need_id,
                shift.date,
                shift.shift_start,
                shift.shift_end
            )
            for shift in result.skipped
        ] == [IDENTITY]

    def test_the_skipped_shifts_are_in_a_settled_order(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # The order must be the same each time.
        later = ('905196', '2026-09-10', '19:15', '21:30')
        result = preview(
            events=[
                make_event(id='event-1', date='2026-09-10'),
                make_event(id='event-2')
            ],
            opportunities={},
            existing={later, IDENTITY}
        )

        assert [shift.date for shift in result.skipped] == [
            '2026-09-03',
            '2026-09-10'
        ]

    def test_an_existing_shift_of_another_opportunity_is_no_match(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[make_event()],
            opportunities={},
            existing={('905197', '2026-09-03', '19:15', '21:30')}
        )

        assert result.will_create == 1
        assert result.already_in_amplify == 0

    def test_a_row_reports_what_it_would_create_and_what_exists(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        rows = preview(
            events=[
                make_event(id='event-1'),
                make_event(id='event-2', date='2026-09-10')
            ],
            opportunities={},
            existing={IDENTITY}
        ).rows

        assert rows[0].will_create == 1
        assert rows[0].already_in_amplify == 1

    def test_a_row_counts_only_the_volunteers_it_would_ask_for(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        rows = preview(
            events=[
                make_event(id='event-1'),
                make_event(
                    id='event-2',
                    date='2026-09-10',
                    roles=(EventRole(need_id='905196', slots=6),)
                )
            ],
            opportunities={},
            existing={IDENTITY}
        ).rows

        assert rows[0].slots == 6

    def test_an_opportunity_with_nothing_left_to_do_keeps_its_row(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        rows = preview(
            events=[make_event()],
            opportunities={},
            existing={IDENTITY}
        ).rows

        assert [row.need_id for row in rows] == ['905196']
        assert rows[0].will_create == 0
        assert rows[0].already_in_amplify == 1

    def test_a_row_creating_nothing_names_no_days(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        # There are no new shifts, so there are no dates.
        rows = preview(
            events=[make_event()],
            opportunities={},
            existing={IDENTITY}
        ).rows

        assert rows[0].first_date is None
        assert rows[0].last_date is None

    def test_a_repeat_of_a_shift_amplify_has_is_still_a_repeat(
        self,
        make_event: Callable[..., Event]
    ) -> None:
        result = preview(
            events=[
                make_event(id='event-1'),
                make_event(id='event-2')
            ],
            opportunities={},
            existing={IDENTITY}
        )

        assert result.repeated_rows == 1
        assert result.already_in_amplify == 1
        assert result.will_create == 0
