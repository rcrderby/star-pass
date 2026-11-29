#!/usr/bin/env python3
""" Formats previews, sends, and jobs for the terminal.

    '_render' formats runs and revisions.

    Uses the table and label functions in '_render'.

    The functions for commands have an 'answer' argument, for use in
    'COMMANDS'.
"""

# Imports - Python Standard Library
from typing import Any, Dict, List, Sequence

# Imports - Local
from star_pass._preview import (
    BLOCKER_ENDS_BEFORE_START,
    BLOCKER_NO_OPPORTUNITY,
    BLOCKER_NO_SLOTS
)
from star_pass._reporting import (
    STEP_FILTER_EVENTS,
    STEP_MATCH_EVENTS,
    STEP_READ_CALENDAR,
    STEP_READ_OPPORTUNITIES,
    STEP_READ_OPPORTUNITY,
    STEP_STORE_EVENTS
)
from ._render import (
    labelled,
    NOTHING,
    section,
    shown,
    table,
    window_text
)

# Constants
# The columns for a sent shift.
SENT_HEADERS = (
    'DATE',
    'WHEN',
    'MINUTES',
    'SLOTS',
    'SENT',
    'BY'
)

# The columns for an opportunity in a preview.  'SHIFTS' is the number
# of new shifts, and 'EXISTS' is the number of shifts already in
# Amplify.
PREVIEW_HEADERS = (
    'NEED',
    'TITLE',
    'SHIFTS',
    'EXISTS',
    'SLOTS',
    'FIRST',
    'LAST'
)

# The columns for a shift that is already in Amplify.
SKIPPED_HEADERS = (
    'NEED',
    'DATE',
    'START',
    'END'
)

# The columns for an event that blocks a send.
BLOCKER_HEADERS = (
    'EVENT',
    'REASON'
)

# The message when an event blocks the send.
NOTHING_SENDABLE = (
    'The run cannot send shifts to Amplify while there are blocking '
    'events.'
)

# The text for each kind of job event.
EVENT_PHRASES = {
    'step_started': 'Started:',
    'step_finished': 'Done.',
    'step_failed': 'Failed.',
    'sending_started': 'Sending to Amplify.',
    'opportunity_sent': 'Sent to:',
    'job_finished': 'The job is over:'
}

# The text for each step, for local runs and job events.  A test checks
# that every step has text.
STEP_PHRASES = {
    STEP_READ_CALENDAR: 'Reading League Calendar events',
    STEP_FILTER_EVENTS: 'Filtering event data',
    STEP_MATCH_EVENTS: 'Matching events to opportunities',
    STEP_READ_OPPORTUNITIES: 'Reading the Amplify opportunities',
    STEP_STORE_EVENTS: 'Storing the collected events',
    STEP_READ_OPPORTUNITY: (
        'Reading existing shifts for opportunity {subject}'
    )
}

# The fields that can have an event's text.  The first field in the
# event is used.
EVENT_DETAIL_FIELDS = (
    'title',
    'status',
    'path',
    'detail'
)

BLOCKER_PHRASES = {
    BLOCKER_NO_OPPORTUNITY: 'No opportunity assigned.',
    BLOCKER_ENDS_BEFORE_START: (
        'Shift end time is before the shift start time.'
    ),
    BLOCKER_NO_SLOTS: 'Volunteer count is 0.'
}


def preview_row(
        row: Dict[str, Any]
) -> List[str]:
    """ Return an opportunity in a preview as a row.

        Args:
            row (Dict[str, Any]):
                A preview row from a response.

        Returns:
            row (List[str]):
                One value per column in 'PREVIEW_HEADERS'.
    """

    return [
        row['needId'],
        shown(row['title']),
        str(row['willCreate']),
        str(row['alreadyInAmplify']),
        str(row['slots']),
        shown(row['firstDate']),
        shown(row['lastDate'])
    ]


def skipped_row(
        shift: Dict[str, Any]
) -> List[str]:
    """ Return a shift that is already in Amplify as a row.

        Args:
            shift (Dict[str, Any]):
                A skipped shift from a response.

        Returns:
            row (List[str]):
                One value per column in 'SKIPPED_HEADERS'.
    """

    return [
        shift['needId'],
        shift['date'],
        shift['shiftStart'],
        shift['shiftEnd']
    ]


def blocker_row(
        blocker: Dict[str, Any]
) -> List[str]:
    """ Return one reason an event cannot be sent, as a row.

        Uses the text for the reason.

        Args:
            blocker (Dict[str, Any]):
                A blocker from a response.

        Returns:
            row (List[str]):
                One value per column in 'BLOCKER_HEADERS'.
    """

    reason = blocker['reason']

    return [
        blocker['eventId'],
        BLOCKER_PHRASES.get(reason, reason)
    ]


def preview_totals(
        totals: Dict[str, Any]
) -> str:
    """ Return a preview's totals.

        Args:
            totals (Dict[str, Any]):
                The totals from a preview.

        Returns:
            text (str):
                The totals, one to a line.
    """

    return labelled(
        pairs=(
            ('Would create', str(totals['willCreate'])),
            ('Already in Amplify', str(totals['alreadyInAmplify'])),
            ('Repeated rows', str(totals['repeatedRows'])),
            ('Blocking events', str(totals['blockingEvents']))
        )
    )


def preview_text(
        answer: Dict[str, Any]
) -> str:
    """ Return the text for a preview of a send.

        Args:
            answer (Dict[str, Any]):
                The preview from a response.

        Returns:
            text (str):
                The totals, each opportunity's new shifts, the shifts
                already in Amplify, and the events that block the send.
    """

    parts = [preview_totals(totals=answer['totals'])]

    if answer['totals']['blockingEvents']:
        parts.append(NOTHING_SENDABLE)

    parts.append(
        section(
            heading='OPPORTUNITIES',
            headers=PREVIEW_HEADERS,
            rows=[preview_row(row=row) for row in answer['rows']],
            empty='This run will create no shifts.'
        )
    )
    parts.append(
        section(
            heading='ALREADY IN AMPLIFY',
            headers=SKIPPED_HEADERS,
            rows=[
                skipped_row(shift=shift)
                for shift in answer['skipped']
            ],
            empty='Amplify has none of these shifts yet.'
        )
    )
    parts.append(
        section(
            heading='BLOCKED',
            headers=BLOCKER_HEADERS,
            rows=[
                blocker_row(blocker=blocker)
                for blocker in answer['blockers']
            ],
            empty='No blocking events.'
        )
    )

    return '\n\n'.join(parts)


def job_text(
        answer: Dict[str, Any]
) -> str:
    """ Return a job's progress.

        Args:
            answer (Dict[str, Any]):
                The job from a response.

        Returns:
            text (str):
                The job's values, one to a line.
    """

    return labelled(
        pairs=(
            ('Job', answer['id']),
            ('Run', answer['runId']),
            ('Kind', answer['kind']),
            ('Status', answer['status']),
            ('Created', answer['createdAt']),
            ('Started', shown(answer['startedAt'])),
            ('Finished', shown(answer['finishedAt'])),
            ('Detail', shown(answer['detail']))
        )
    )


def step_text(
        step: str,
        subject: str = ''
) -> str:
    """ Return what to call one step, in the present participle.

        Used for local runs and job events.  A step with no text uses
        its name.

        Args:
            step (str):
                The identifier the core reported, from 'STEPS'.

            subject (str, optional):
                The item for the step's message, if it needs one.
                Defaults to an empty string.

        Returns:
            text (str):
                What to call it.
    """

    return STEP_PHRASES.get(step, step).replace('{subject}', subject)


def event_detail(
        payload: Dict[str, Any]
) -> str:
    """ Return the readable part of one event's payload.

        Args:
            payload (Dict[str, Any]):
                The event's data.

        Returns:
            detail (str):
                The event's text, or an empty string when it has none.
    """

    if 'step' in payload:
        return step_text(
            step=payload['step'],
            subject=str(payload.get('subject', ''))
        )

    return next(
        (
            str(payload[field])
            for field in EVENT_DETAIL_FIELDS
            if field in payload
        ),
        ''
    )


def event_line(
        answer: Any
) -> str:
    """ Return the text for a job event.

        An event with no text uses its kind.

        Args:
            answer (Any):
                One 'StreamEvent' from a job's stream.

        Returns:
            line (str):
                What happened, and what it was about.
    """

    said = EVENT_PHRASES.get(answer.kind, answer.kind)

    return f'{said} {event_detail(payload=answer.payload)}'.rstrip()


def send_restatement(
        run: Dict[str, Any],
        preview: Dict[str, Any]
) -> str:
    """ Return the description of a send, for the user to confirm.

        Includes the number of shifts, the dates, and the opportunities.
        Uses the same rows as 'runs preview'.

        Args:
            run (Dict[str, Any]):
                The run, which names the calendar and the window.

            preview (Dict[str, Any]):
                The preview of the send.

        Returns:
            text (str):
                The restatement.
    """

    totals = preview['totals']

    return '\n\n'.join(
        (
            labelled(
                pairs=(
                    ('Run', run['id']),
                    ('Calendar', run['calendar']),
                    ('Date range', window_text(window=run['window'])),
                    ('Would create', str(totals['willCreate'])),
                    (
                        'Already in Amplify',
                        str(totals['alreadyInAmplify'])
                    )
                )
            ),
            section(
                heading='OPPORTUNITIES',
                headers=PREVIEW_HEADERS,
                rows=[
                    preview_row(row=row) for row in preview['rows']
                ],
                empty='This run will create no shifts.'
            )
        )
    )


def sent_row(
        shift: Dict[str, Any]
) -> List[str]:
    """ Return one shift a run created in Amplify, as a row.

        Args:
            shift (Dict[str, Any]):
                A sent shift from a response.

        Returns:
            row (List[str]):
                One value per column in 'SENT_HEADERS'.
    """

    return [
        shift['date'],
        f'{shift["shiftStart"]}-{shift["shiftEnd"]}',
        str(shift['lengthMinutes']),
        NOTHING if shift['slots'] is None else str(shift['slots']),
        shift['sentAt'],
        shift['sentBy']
    ]


def sent_text(
        answer: Sequence[Dict[str, Any]]
) -> str:
    """ Return the shifts a run created in Amplify.

        One table per opportunity, under its title and need ID.

        Args:
            answer (Sequence[Dict[str, Any]]):
                The groups from a response.

        Returns:
            text (str):
                A table for each opportunity, or a message when the run
                has not created any shifts in Amplify.
    """

    if not answer:
        return 'This run has not created any shifts in Amplify.'

    return '\n\n'.join(
        '\n'.join(
            (
                f'{shown(group["title"])} ({group["needId"]})',
                table(
                    headers=SENT_HEADERS,
                    rows=[
                        sent_row(shift=shift)
                        for shift in group['shifts']
                    ]
                )
            )
        )
        for group in answer
    )
