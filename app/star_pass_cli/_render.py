#!/usr/bin/env python3
""" Formats runs and revisions for the terminal.

    These functions convert a response to text.

    The API's date range has an exclusive end. The text shows the last
    day.

    A list is a table. One item is a column of labels and values.

    The functions for commands have an 'answer' argument, for use in
    'COMMANDS'.

    '_sending' formats previews, sends, and jobs.
"""

# Imports - Python Standard Library
from datetime import date, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Imports - Local
from star_pass._records import (
    LOG_ADDED,
    MATCH_KIND_FUZZY,
    OP_NUDGE,
    OP_REMOVE,
    OP_RESET_SLOTS,
    OP_SET_CATEGORY,
    OP_SET_END,
    OP_SET_SLOTS,
    OP_SET_START,
    OP_UNASSIGN,
    OP_UNDO,
    REVISION_COLLECTED,
    REVISION_CONTINUED,
    REVISION_RECOLLECTED,
    REVISION_REVERTED,
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_SEARCH,
    UNCOLLECTED_UNTITLED
)

# Constants
# The space between columns.
COLUMN_GAP = '  '

# The columns for a run.
RUN_HEADERS = (
    'ID',
    'CALENDAR',
    'DATE RANGE',
    'STATUS',
    'EVENTS',
    'SHIFTS',
    'UNMATCHED',
    'REVISED'
)

# The columns for an event. The notes do not include keyword matches.
EVENT_HEADERS = (
    'ID',
    'DATE',
    'SHIFT',
    'MINUTES',
    'TITLE',
    'CATEGORY',
    'OPPORTUNITIES',
    'NOTES'
)

# The columns for an opportunity. Events show the timing of their
# shifts.
OPPORTUNITY_HEADERS = (
    'NEED ID',
    'TITLE'
)

# The columns for a change log entry.
LOG_HEADERS = (
    'TIME',
    'REVISION',
    'USER',
    'CHANGE'
)

# The columns for a revision.
REVISION_HEADERS = (
    'NUMBER',
    'CREATED',
    'KIND',
    'CHANGES',
    'CURRENT'
)

# The columns for an uncollected event. The API sets 'addable'.
UNCOLLECTED_HEADERS = (
    'ID',
    'DATE',
    'TIME',
    'TITLE',
    'ADDABLE'
)

# The text for an empty value.
NOTHING = '-'

# Marks the current revision.
CURRENT = 'current'

# Marks an event that can be added to the run.
ADDABLE = 'yes'

# The text for each kind of revision.
REVISION_PHRASES = {
    REVISION_COLLECTED: 'Collected',
    REVISION_RECOLLECTED: 'Collected again',
    REVISION_CONTINUED: 'Continued from revision {number}',
    REVISION_REVERTED: 'Reverted to revision {number}'
}

# The text for each change log action. A test checks that every action
# has text.
#
# Categories and opportunities are shown by their IDs. '{slots}' and
# '{minutes}' include a noun, such as '1 volunteer slot' or '1 minute'.
LOG_ACTION_PHRASES = {
    OP_SET_CATEGORY: 'Set the opportunity for {subject} to {category}.',
    OP_UNASSIGN: 'Set {subject} back to unassigned.',
    OP_SET_START: 'Set the shift start time for {subject} to {time}.',
    OP_SET_END: 'Set the shift end time for {subject} to {time}.',
    OP_SET_SLOTS:
        'Set {slots} for {subject} in opportunity {needId}.',
    OP_NUDGE: 'Moved the shift times for {subject} {minutes} {direction}.',
    OP_RESET_SLOTS:
        'Reset the volunteer slots for {subject} to the defaults.',
    OP_REMOVE: 'Removed {subject}.',
    OP_UNDO: 'Undid the changes to {subject}.',
    LOG_ADDED: 'Added {subject} from the Not Collected tab.'
}

# The text for a change log entry's events. Shows the title of one
# event, or the number of events.
LOG_SUBJECT_ONE = '"{title}"'
LOG_SUBJECT_MANY = '{count} events'

# The direction of a nudge. Positive minutes move a shift later.
LOG_LATER = 'later'
LOG_EARLIER = 'earlier'

# The heading for each reason an event was not collected. A test checks
# that every reason has a heading.
UNCOLLECTED_PHRASES = {
    UNCOLLECTED_SEARCH:
        'Outside the calendar search. These events did not match a '
        'search term.',
    UNCOLLECTED_EXCLUDED:
        'Excluded by title. These titles contain a filtered term.',
    UNCOLLECTED_ALL_DAY:
        'All-day. These events have no start and end times.',
    UNCOLLECTED_UNTITLED:
        'Untitled. Events with no title cannot be matched to an '
        'opportunity.'
}


def last_day(
        window: Dict[str, Any]
) -> str:
    """ Return the last day of a date range.

        Uses the last day in the response.

        Args:
            window (Dict[str, Any]):
                A date range from a response.

        Returns:
            day (str):
                The last day of the date range, as an ISO date.
    """

    return window['lastDay']


def after(
        last_day_covered: str
) -> str:
    """ Return the day after the last day of a date range.

        Converts the last day to the API's exclusive end.

        Args:
            last_day_covered (str):
                The last day of the date range, as an ISO date.

        Raises:
            ValueError:
                If the value is not a date.

        Returns:
            end (str):
                The next day, as an ISO date.
    """

    return str(
        date.fromisoformat(last_day_covered) + timedelta(days=1)
    )


def window_text(
        window: Dict[str, Any]
) -> str:
    """ Return the text for a date range.

        Args:
            window (Dict[str, Any]):
                A date range from a response.

        Returns:
            text (str):
                The first and last days of the date range.
    """

    return f'{window["start"]} to {last_day(window=window)}'


def shown(
        value: Any
) -> str:
    """ Return a value as text, or a dash when it is null.

        Args:
            value (Any):
                A value from a response, which may be null.

        Returns:
            text (str):
                The value, or 'NOTHING' when it is null.
    """

    return NOTHING if value is None else str(value)


def counted(
        count: Optional[int],
        noun: str
) -> str:
    """ Return a number and its noun, such as '1 shift'.

        Args:
            count (Optional[int]):
                The number, which may be None.

            noun (str):
                The singular noun. The plural adds an 's'.

        Returns:
            text (str):
                The count and noun, such as '3 minutes'. Uses 'NOTHING'
                for a null count.
    """

    many = noun if count == 1 else f'{noun}s'

    return f'{shown(value=count)} {many}'


def table(
        headers: Sequence[str],
        rows: Sequence[Sequence[str]]
) -> str:
    """ Return rows in aligned columns, with their headers.

        Args:
            headers (Sequence[str]):
                The name of each column.

            rows (Sequence[Sequence[str]]):
                The rows, with a value for each column.

        Returns:
            text (str):
                The table, with no newline at the end.
    """

    widths = [
        max(
            len(str(header)),
            *(len(str(row[column])) for row in rows)
        ) if rows else len(str(header))
        for column, header in enumerate(headers)
    ]

    return '\n'.join(
        COLUMN_GAP.join(
            str(value).ljust(width)
            for value, width in zip(line, widths)
        ).rstrip()
        for line in (headers, *rows)
    )


def labelled(
        pairs: Sequence[Tuple[str, str]]
) -> str:
    """ Return names and values, with one pair on each line.

        Use this for one item, such as a run or a job.

        Args:
            pairs (Sequence[Tuple[str, str]]):
                The names and values, in order.

        Returns:
            text (str):
                The lines, with no newline at the end.
    """

    width = max(len(name) for name, _ in pairs)

    return '\n'.join(
        f'{name.ljust(width)}{COLUMN_GAP}{value}'
        for name, value in pairs
    )


def section(
        heading: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[str]],
        empty: str
) -> str:
    """ Return a table with a heading, or a message if there are no
        rows.

        Shows a message when there are no rows.

        Args:
            heading (str):
                The section's heading.

            headers (Sequence[str]):
                The name of each column.

            rows (Sequence[Sequence[str]]):
                The rows, if any.

            empty (str):
                The message when there are no rows.

        Returns:
            text (str):
                The heading, and the table or message.
    """

    return '\n'.join(
        (
            heading,
            table(headers=headers, rows=rows) if rows else empty
        )
    )


def run_row(
        run: Dict[str, Any]
) -> List[str]:
    """ Return a run as a row.

        Args:
            run (Dict[str, Any]):
                A run from a response.

        Returns:
            row (List[str]):
                A value for each column in 'RUN_HEADERS'.
    """

    counts = run['counts']

    return [
        run['id'],
        run['calendar'],
        window_text(window=run['window']),
        run['status'],
        str(counts['events']),
        str(counts['shifts']),
        str(counts['unmatched']) if counts['unmatched'] else NOTHING,
        run['revisedAt']
    ]


def runs_table(
        answer: Sequence[Dict[str, Any]]
) -> str:
    """ Return all runs as a table.

        Args:
            answer (Sequence[Dict[str, Any]]):
                The runs from a response.

        Returns:
            text (str):
                The table, or a message when there are no runs.
    """

    if not answer:
        return 'There are no runs.'

    return table(
        headers=RUN_HEADERS,
        rows=[run_row(run=run) for run in answer]
    )


def roles_text(
        event: Dict[str, Any]
) -> str:
    """ Return the opportunities for an event's shifts.

        Includes the sign of each offset.

        Args:
            event (Dict[str, Any]):
                An event from a response.

        Returns:
            text (str):
                Each role's need ID, volunteer slots, and offsets, or a
                dash for an event with no opportunity.
    """

    return ', '.join(
        f'{role["needId"]} ({role["slots"]}) '
        f'{role["offsetStart"]:+d}/{role["offsetEnd"]:+d}'
        for role in event['roles']
    ) or NOTHING


def event_notes(
        event: Dict[str, Any]
) -> str:
    """ Return an event's notes.

        Does not include keyword matches.

        Args:
            event (Dict[str, Any]):
                An event from a response.

        Returns:
            text (str):
                The notes, or a dash if there are none.
    """

    match = event['match']
    notes = []

    if event['blocking']:
        notes.append('blocks the send')

    if event['duplicateOf'] is not None:
        notes.append(f'repeats {event["duplicateOf"]}')

    if event['cappedAt'] is not None:
        capped = counted(count=event['cappedAt'], noun='minute')
        notes.append(f'capped at {capped}')

    if match is not None and match['kind'] == MATCH_KIND_FUZZY:
        notes.append((
            f"matched by similarity, with a score of {match['score']} of "
            '100'
        ))

    if event['addedByHand']:
        notes.append('manually added')

    return ', '.join(notes) or NOTHING


def event_row(
        event: Dict[str, Any]
) -> List[str]:
    """ Return an event as a row.

        Args:
            event (Dict[str, Any]):
                An event from a response.

        Returns:
            row (List[str]):
                A value for each column in 'EVENT_HEADERS'.
    """

    return [
        event['id'],
        event['date'],
        f'{event["shiftStart"]}-{event["shiftEnd"]}',
        str(event['lengthMinutes']),
        event['title'],
        shown(event['category']),
        roles_text(event=event),
        event_notes(event=event)
    ]


def opportunity_row(
        opportunity: Dict[str, Any]
) -> List[str]:
    """ Return an opportunity as a row.

        Args:
            opportunity (Dict[str, Any]):
                An opportunity from a response.

        Returns:
            row (List[str]):
                A value for each column in 'OPPORTUNITY_HEADERS'.
    """

    return [
        opportunity['needId'],
        opportunity['title']
    ]


def log_subject(
        entry: Dict[str, Any]
) -> str:
    """ Return the text for a change log entry's events.

        Args:
            entry (Dict[str, Any]):
                A log entry from a response.

        Returns:
            subject (str):
                The event's title in quotes, or the number of events.
                Only an entry for one event has a title.
    """

    if entry['subject'] is not None:
        return LOG_SUBJECT_ONE.format(title=entry['subject'])

    return LOG_SUBJECT_MANY.format(count=entry['subjectCount'])


def log_words(
        entry: Dict[str, Any]
) -> str:
    """ Return a change log entry's text.

        Args:
            entry (Dict[str, Any]):
                A log entry from a response.

        Returns:
            words (str):
                The text, or the action's name when it has no text.
    """

    wording = LOG_ACTION_PHRASES.get(entry['action'], entry['action'])
    minutes = entry['minutes']

    return wording.format(
        subject=log_subject(entry=entry),
        category=shown(entry['category']),
        time=shown(entry['shiftTime']),
        slots=counted(count=entry['slots'], noun='volunteer slot'),
        needId=shown(entry['needId']),
        minutes=counted(
            count=abs(minutes) if minutes is not None else None,
            noun='minute'
        ),
        direction=LOG_LATER if (minutes or 0) > 0 else LOG_EARLIER
    )


def log_row(
        entry: Dict[str, Any]
) -> List[str]:
    """ Return a change log entry as a row.

        Args:
            entry (Dict[str, Any]):
                A log entry from a response.

        Returns:
            row (List[str]):
                A value for each column in 'LOG_HEADERS'.
    """

    return [
        entry['loggedAt'],
        str(entry['revision']),
        entry['principalId'],
        log_words(entry=entry)
    ]


def run_summary(
        run: Dict[str, Any]
) -> str:
    """ Return a run's summary.

        Includes the date range's time zone.

        Includes the ID of an interrupted job, for use with 'jobs
        resume'.

        Args:
            run (Dict[str, Any]):
                A run from a response.

        Returns:
            text (str):
                The run's values, with one on each line.
    """

    counts = run['counts']

    return labelled(
        pairs=(
            ('Run', run['id']),
            ('Calendar', run['calendar']),
            ('Date range', window_text(window=run['window'])),
            ('Time zone', run['window']['timezone']),
            ('Status', run['status']),
            ('Collected', run['collectedAt']),
            ('Sent', shown(run['sentAt'])),
            ('Revised', run['revisedAt']),
            ('Revision', str(run['currentRevision'])),
            ('Events', str(counts['events'])),
            ('Shifts', str(counts['shifts'])),
            ('Unmatched', str(counts['unmatched'])),
            ('Not collected', str(counts['uncollected'])),
            ('Active job', shown(run['activeJobId'])),
            ('Interrupted job', shown(run['interruptedJobId']))
        )
    )


def run_detail(
        answer: Dict[str, Any]
) -> str:
    """ Return a run with its events, opportunities, and change log.

        Args:
            answer (Dict[str, Any]):
                The run from a response.

        Returns:
            text (str):
                The run and its details.
    """

    return '\n\n'.join(
        (
            run_summary(run=answer),
            section(
                heading='EVENTS',
                headers=EVENT_HEADERS,
                rows=[
                    event_row(event=event)
                    for event in answer['events']
                ],
                empty='This revision has no events.'
            ),
            section(
                heading='OPPORTUNITIES',
                headers=OPPORTUNITY_HEADERS,
                rows=[
                    opportunity_row(opportunity=opportunity)
                    for opportunity in answer['opportunities']
                ],
                empty='This run has no opportunities.'
            ),
            section(
                heading='CHANGE LOG',
                headers=LOG_HEADERS,
                rows=[
                    log_row(entry=entry)
                    for entry in answer['log']
                ],
                empty='This run has no changes.'
            )
        )
    )


def revision_words(
        revision: Dict[str, Any]
) -> str:
    """ Return the text for a revision's kind.

        Revisions from a collection do not have a source revision.

        Args:
            revision (Dict[str, Any]):
                A revision from a response.

        Returns:
            words (str):
                The text for the kind of revision, with its source
                revision if it has one.
    """

    wording = REVISION_PHRASES.get(revision['kind'], revision['kind'])

    return wording.format(number=revision['sourceRevision'])


def revision_row(
        revision: Dict[str, Any]
) -> List[str]:
    """ Return a revision as a row.

        Shows the number of changes, including 0.

        Args:
            revision (Dict[str, Any]):
                A revision from a response.

        Returns:
            row (List[str]):
                A value for each column in 'REVISION_HEADERS'.
    """

    return [
        str(revision['number']),
        revision['createdAt'],
        revision_words(revision=revision),
        str(revision['changes']),
        CURRENT if revision['current'] else NOTHING
    ]


def delete_restatement(
        run: Dict[str, Any]
) -> str:
    """ Return the description of a run to delete.

        Includes the counts of the run's events and shifts.

        Includes the status, because a run that sent shifts cannot be
        deleted.

        Args:
            run (Dict[str, Any]):
                The run from a response.

        Returns:
            text (str):
                The restatement.
    """

    counts = run['counts']

    return labelled(
        pairs=(
            ('Run', run['id']),
            ('Calendar', run['calendar']),
            ('Date range', window_text(window=run['window'])),
            ('Status', run['status']),
            ('Revisions', str(run['currentRevision'])),
            ('Events', str(counts['events'])),
            ('Shifts', str(counts['shifts']))
        )
    )


def deleted_text(
        answer: None
) -> str:
    """ Return the message for a deleted run.

        The API's response has no body.

        Args:
            answer (None):
                The response, which is None.

        Returns:
            text (str):
                The message.
    """

    del answer

    return (
        'The run was deleted. Its revisions, events, opportunities, '
        'change log, and jobs were also deleted. Its unmatched titles '
        'remain in the unmatched title log.'
    )


def revisions_table(
        answer: Sequence[Dict[str, Any]]
) -> str:
    """ Return a run's revisions as a table.

        Args:
            answer (Sequence[Dict[str, Any]]):
                The revisions from a response.

        Returns:
            text (str):
                The table, or a message when there are no revisions.
    """

    if not answer:
        return 'This run has no revisions.'

    return table(
        headers=REVISION_HEADERS,
        rows=[revision_row(revision=revision) for revision in answer]
    )


def uncollected_row(
        event: Dict[str, Any]
) -> List[str]:
    """ Return an uncollected event as a row.

        Args:
            event (Dict[str, Any]):
                An uncollected event from a response.

        Returns:
            row (List[str]):
                A value for each column in 'UNCOLLECTED_HEADERS'.
    """

    times = (
        f'{event["calendarStart"]}-{event["calendarEnd"]}'
        if event['calendarStart'] and event['calendarEnd']
        else NOTHING
    )

    return [
        event['id'],
        shown(event['date']),
        times,
        shown(event['title']),
        ADDABLE if event['addable'] else NOTHING
    ]


def uncollected_text(
        answer: Sequence[Dict[str, Any]]
) -> str:
    """ Return the events in a run's date range that the run did not
        collect.

        One table for each reason.

        Args:
            answer (Sequence[Dict[str, Any]]):
                The groups from a response.

        Returns:
            text (str):
                A table with a heading for each reason, or a message
                when the run collected every event.
    """

    if not answer:
        return 'The run collected all events in its date range.'

    return '\n\n'.join(
        '\n'.join(
            (
                UNCOLLECTED_PHRASES.get(group['reason'], group['reason']),
                table(
                    headers=UNCOLLECTED_HEADERS,
                    rows=[
                        uncollected_row(event=event)
                        for event in group['events']
                    ]
                )
            )
        )
        for group in answer
    )
