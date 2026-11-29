#!/usr/bin/env python3
""" Creates a preview of the shifts in a send.

    Groups shifts by opportunity.  Counts two events with the same need
    ID, date, start time, and end time as one shift.

    Does not count shifts that are already in Amplify.  Read those
    shifts from Amplify, and use them as an argument.

    A send also uses 'asked_for' and 'split_by_existing', so that it
    creates the shifts in the preview.
"""

# Imports - Python Standard Library
from dataclasses import dataclass
from typing import (
    AbstractSet,
    Dict,
    Iterable,
    List,
    Mapping,
    Optional,
    Sequence,
    Set,
    Tuple
)

# Imports - Local
from ._derived import shift_identity, shift_length
from ._records import Event, Opportunity, ShiftIdentity

# The reasons an event cannot create a shift.  Any of these blocks the
# send.
BLOCKER_NO_OPPORTUNITY = 'no_opportunity'
BLOCKER_ENDS_BEFORE_START = 'ends_before_start'
BLOCKER_NO_SLOTS = 'no_slots'
BLOCKER_REASONS = (
    BLOCKER_NO_OPPORTUNITY,
    BLOCKER_ENDS_BEFORE_START,
    BLOCKER_NO_SLOTS
)


@dataclass(frozen=True)
class Blocker:
    """ One reason one event cannot become a shift.

        Attributes:
            event_id (str):
                Event that cannot be sent.

            reason (str):
                One of 'BLOCKER_REASONS'.
    """

    event_id: str
    reason: str


@dataclass(frozen=True)
class SkippedShift:
    """ A shift that is already in Amplify.

        Attributes:
            need_id (str):
                The shift's need ID.

            date (str):
                Day it falls on, as an ISO date.

            shift_start (str):
                Time of day it starts.

            shift_end (str):
                Time of day it ends.
    """

    need_id: str
    date: str
    shift_start: str
    shift_end: str


@dataclass(frozen=True)
class PlannedShift:
    """ A shift to send to Amplify.

        'identity' uses every field except 'slots' to check whether the
        shift is already in Amplify.

        Attributes:
            need_id, date, shift_start, shift_end (str):
                The row, as '_derived.shift_identity' builds one.

            slots (int):
                The volunteer count.
    """

    need_id: str
    date: str
    shift_start: str
    shift_end: str
    slots: int

    @property
    def identity(self) -> ShiftIdentity:
        """ Return the row this shift is, for comparing with another.

            Args:
                None.

            Returns:
                identity (ShiftIdentity):
                    Need ID, date, start and end.
        """

        return (
            self.need_id,
            self.date,
            self.shift_start,
            self.shift_end
        )


@dataclass(frozen=True)
class Asked:
    """ A revision's shifts, before checking for existing shifts.

        Attributes:
            by_opportunity (Dict[str, Tuple[PlannedShift, ...]]):
                The shifts for each need ID, without duplicates and in
                order.  Includes only opportunities with shifts.

            blockers (Tuple[Blocker, ...]):
                The reasons events cannot be sent, in the order of the
                events.

            blocking_events (int):
                The number of events that cannot be sent.  An event can
                have more than one reason in 'blockers'.

            repeated_rows (int):
                The number of repeated shifts.
    """

    by_opportunity: Dict[str, Tuple[PlannedShift, ...]]
    blockers: Tuple[Blocker, ...]
    blocking_events: int
    repeated_rows: int


@dataclass(frozen=True)
class PreviewRow:
    """ The preview for one opportunity.

        Attributes:
            need_id (str):
                The opportunity's need ID.

            title (str, optional):
                The opportunity's title, or None if the run does not
                have the opportunity.

            will_create (int):
                The number of new shifts, without duplicates or shifts
                already in Amplify.

            already_in_amplify (int):
                The number of shifts already in Amplify.

            slots (int):
                The total volunteer count for the new shifts.

            first_date (str, optional):
                The date of the first new shift, or None.

            last_date (str, optional):
                The date of the last new shift, or None.
    """

    need_id: str
    title: Optional[str]
    will_create: int
    already_in_amplify: int
    slots: int
    first_date: Optional[str]
    last_date: Optional[str]


@dataclass(frozen=True)
class Preview:
    """ A preview of a send.

        Attributes:
            will_create (int):
                The number of new shifts, without the shifts already in
                Amplify.

            already_in_amplify (int):
                The number of shifts already in Amplify.  'skipped'
                lists them.

            repeated_rows (int):
                The number of repeated shifts.  Each group of repeats
                creates one shift.

            blocking_events (int):
                The number of events that cannot be sent.  If this is
                more than 0, nothing can be sent.

            rows (Tuple[PreviewRow, ...]):
                A row for each opportunity, including opportunities
                whose shifts are all in Amplify.

            skipped (Tuple[SkippedShift, ...]):
                The shifts already in Amplify, ordered by need ID and
                time.

            blockers (Tuple[Blocker, ...]):
                The reasons events cannot be sent, in the order of the
                events.  An event can have more than one reason.
    """

    will_create: int
    already_in_amplify: int
    repeated_rows: int
    blocking_events: int
    rows: Tuple[PreviewRow, ...]
    skipped: Tuple[SkippedShift, ...]
    blockers: Tuple[Blocker, ...]


def blockers(
        event: Event
) -> Tuple[str, ...]:
    """ Return every reason an event cannot become a shift.

        Returns every reason.

        Args:
            event (Event):
                The event to examine.

        Raises:
            ValueError:
                If the event's shift times are not times.

        Returns:
            reasons (Tuple[str, ...]):
                Values from 'BLOCKER_REASONS'.  Empty for an event that
                can be sent.
    """

    found = []

    if not event.roles:
        found.append(BLOCKER_NO_OPPORTUNITY)

    if shift_length(event=event) <= 0:
        # A shift must end after it starts.
        found.append(BLOCKER_ENDS_BEFORE_START)

    if any(role.slots <= 0 for role in event.roles):
        found.append(BLOCKER_NO_SLOTS)

    return tuple(found)


def _dates(
        shifts: Iterable[PlannedShift]
) -> Tuple[Optional[str], Optional[str]]:
    """ Return the first and last day a set of shifts falls on.

        Args:
            shifts (Iterable[PlannedShift]):
                The shifts to bound.

        Returns:
            bounds (Tuple[str | None, str | None]):
                The first and last dates, or two None values if there
                are no shifts.
    """

    dates = sorted(shift.date for shift in shifts)

    return (dates[0], dates[-1]) if dates else (None, None)


def _row(
        need_id: str,
        opportunity: Optional[Opportunity],
        creating: Sequence[PlannedShift],
        already: Sequence[PlannedShift]
) -> PreviewRow:
    """ Return the preview row for an opportunity.

        Args:
            need_id (str):
                The opportunity's need ID.

            opportunity (Opportunity, optional):
                The opportunity, or None if the run does not have it.

            creating (Sequence[PlannedShift]):
                The new shifts, without duplicates.

            already (Sequence[PlannedShift]):
                The shifts already in Amplify.

        Returns:
            row (PreviewRow):
                The preview row.
    """

    first_date, last_date = _dates(shifts=creating)

    return PreviewRow(
        need_id=need_id,
        title=opportunity.title if opportunity is not None else None,
        will_create=len(creating),
        already_in_amplify=len(already),
        slots=sum(shift.slots for shift in creating),
        first_date=first_date,
        last_date=last_date
    )


def _ordered(rows: Iterable[PreviewRow]) -> Tuple[PreviewRow, ...]:
    """ Return the rows, ordered by title.

        Clients show the titles.

        Ignores case, and uses the same text as clients for a row with
        no title.

        Rows with the same title are in need ID order.  The skipped
        shifts are also in need ID order.

        Args:
            rows (Iterable[PreviewRow]):
                The rows, in whatever order they were built.

        Returns:
            ordered (Tuple[PreviewRow, ...]):
                Them, by title.
    """

    return tuple(
        sorted(
            rows,
            key=lambda row: (row.title or row.need_id).casefold()
        )
    )


def _skipped(
        shifts: Iterable[PlannedShift]
) -> Tuple[SkippedShift, ...]:
    """ Return the shifts already in Amplify, in a consistent order.

        Does not include volunteer counts, because the counts in Amplify
        can be different.

        Args:
            shifts (Iterable[PlannedShift]):
                The shifts already in Amplify.

        Returns:
            skipped (Tuple[SkippedShift, ...]):
                One per shift, by need ID and then by when it falls.
    """

    return tuple(
        SkippedShift(
            need_id=shift.need_id,
            date=shift.date,
            shift_start=shift.shift_start,
            shift_end=shift.shift_end
        )
        for shift in sorted(shifts, key=lambda shift: shift.identity)
    )


def asked_for(
        events: Iterable[Event]
) -> Asked:
    """ Return a revision's shifts, before checking for existing shifts.

        Previews and sends must both use this function, so that a send
        creates the shifts in the preview.

        Args:
            events (Iterable[Event]):
                The revision's events, in order.

        Raises:
            ValueError:
                If an event's shift times are not times.

        Returns:
            asked (Asked):
                The shifts and the reasons events cannot be sent.
    """

    by_opportunity: Dict[str, List[PlannedShift]] = {}
    found: List[Blocker] = []
    seen: Set[ShiftIdentity] = set()
    blocked = 0
    repeats = 0

    for event in events:
        reasons = blockers(event=event)

        if reasons:
            # An event with a blocker does not create shifts.
            blocked += 1
            found.extend(
                Blocker(event_id=event.id, reason=reason)
                for reason in reasons
            )
            continue

        for role in event.roles:
            identity = shift_identity(event=event, role=role)

            if identity in seen:
                repeats += 1
                continue

            seen.add(identity)
            by_opportunity.setdefault(role.need_id, []).append(
                PlannedShift(
                    need_id=role.need_id,
                    date=event.date,
                    shift_start=event.shift_start,
                    shift_end=event.shift_end,
                    slots=role.slots
                )
            )

    return Asked(
        by_opportunity={
            need_id: tuple(shifts)
            for need_id, shifts in by_opportunity.items()
        },
        blockers=tuple(found),
        blocking_events=blocked,
        repeated_rows=repeats
    )


def split_by_existing(
        shifts: Iterable[PlannedShift],
        existing: AbstractSet[ShiftIdentity]
) -> Tuple[Tuple[PlannedShift, ...], Tuple[PlannedShift, ...]]:
    """ Separate the new shifts from the shifts already in Amplify.

        Previews and sends must both use this function, so that a send
        creates the shifts in the preview.

        Args:
            shifts (Iterable[PlannedShift]):
                The shifts to split, as 'asked_for' groups them.

            existing (AbstractSet[ShiftIdentity]):
                The existing shifts, from Amplify.  Do not use an empty
                set unless Amplify has no shifts.

        Returns:
            split (Tuple[Tuple[PlannedShift, ...], ...]):
                The new shifts, and then the shifts already in Amplify.
    """

    creating = []
    already = []

    for shift in shifts:
        if shift.identity in existing:
            already.append(shift)
        else:
            creating.append(shift)

    return tuple(creating), tuple(already)


def preview(
        events: Iterable[Event],
        opportunities: Mapping[str, Opportunity],
        existing: AbstractSet[ShiftIdentity]
) -> Preview:
    """ Return a preview of sending a revision.

        Args:
            events (Iterable[Event]):
                The revision's events, in order.

            opportunities (Mapping[str, Opportunity]):
                The run's opportunities, by need ID.

            existing (AbstractSet[ShiftIdentity]):
                The existing shifts, from
                '_opportunities.shifts_in_amplify'.

        Raises:
            ValueError:
                If an event's shift times are not times.

        Returns:
            preview (Preview):
                The preview.
    """

    asked = asked_for(events=events)
    split = {
        need_id: split_by_existing(shifts=shifts, existing=existing)
        for need_id, shifts in sorted(asked.by_opportunity.items())
    }
    skipping = [
        shift
        for _creating, already in split.values()
        for shift in already
    ]

    return Preview(
        will_create=sum(
            len(creating) for creating, _already in split.values()
        ),
        already_in_amplify=len(skipping),
        repeated_rows=asked.repeated_rows,
        blocking_events=asked.blocking_events,
        rows=_ordered(
            _row(
                need_id=need_id,
                opportunity=opportunities.get(need_id),
                creating=creating,
                already=already
            )
            for need_id, (creating, already) in split.items()
        ),
        skipped=_skipped(shifts=skipping),
        blockers=asked.blockers
    )
