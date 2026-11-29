#!/usr/bin/env python3
""" Formats the settings, credential tests, and unmatched titles.

    Uses the table and label functions in '_render'.

    A calendar with an empty search term includes all of its events. The
    API returns the empty term.

    Shows only the last four characters of a credential.
"""

# Imports - Python Standard Library
from typing import Any, Dict, List, Sequence

# Imports - Local
from ._render import counted, labelled, NOTHING, table

# Constants
# The columns for a calendar.
CALENDAR_HEADERS = (
    'CALENDAR',
    'SEARCH TERMS'
)

# The text for a calendar with an empty search term.
EVERYTHING = 'all events'

# How the terms a calendar is searched for are joined.
TERM_GAP = ', '

# The heading for the calendars.
CALENDARS_HEADING = 'CALENDARS'

# The heading for the retention policy.
RETENTION_HEADING = 'RETENTION'

# The text for each retention period.  Each period starts at a different
# event.
JOB_LOG_RETENTION = '{days} after a job finishes'
REVISION_RETENTION = '{days} after a run is last changed'
UNMATCHED_RETENTION = (
    '{days} after a title was last seen, or after the data model '
    'matches it'
)

# The text for sent shifts, which do not expire.
SENT_RETENTION = 'retained to prevent duplicate shifts'

# The results of a credential test.
WORKING = 'working'
NOT_WORKING = 'not working'

# How each calendar is named in a League Calendar credential test.
CALENDAR_LABEL = '{calendar} calendar'

# The text for a credential's last four characters.
ENDING = 'ending in {last_four}'

# The columns for an unmatched title.
UNMATCHED_HEADERS = (
    'CALENDAR',
    'TITLE',
    'SEEN',
    'LAST SEEN'
)

# The message when there are no unmatched titles.
NOTHING_UNMATCHED = (
    'There are no unmatched titles.'
)


def searched_for(
        calendar: Dict[str, Any]
) -> str:
    """ Return what a calendar's window is searched for.

        Args:
            calendar (Dict[str, Any]):
                A calendar from a response.

        Returns:
            text (str):
                The terms, or what an empty one means.
    """

    terms = [term for term in calendar['searchTerms'] if term]

    if not terms:
        return EVERYTHING

    return TERM_GAP.join(terms)


def calendar_row(
        calendar: Dict[str, Any]
) -> List[str]:
    """ Return one calendar as a row.

        Args:
            calendar (Dict[str, Any]):
                A calendar from a response.

        Returns:
            row (List[str]):
                One value per column in 'CALENDAR_HEADERS'.
    """

    return [
        calendar['key'],
        searched_for(calendar=calendar)
    ]


def excluded_text(
        terms: Sequence[str]
) -> str:
    """ Return the terms that exclude titles from a collection.

        Args:
            terms (Sequence[str]):
                The terms, as the contract publishes them.

        Returns:
            text (str):
                The terms, or a dash when there are none.
    """

    return TERM_GAP.join(terms) or NOTHING


def config_text(
        answer: Dict[str, Any]
) -> str:
    """ Return the settings the service is running on.

        Args:
            answer (Dict[str, Any]):
                The configuration from a response.

        Returns:
            text (str):
                The settings, followed by the calendars.
    """

    return '\n\n'.join(
        (
            labelled(
                pairs=(
                    ('Time zone', answer['timezone']),
                    ('Match threshold', str(answer['matchThreshold'])),
                    (
                        'Filtered event titles',
                        excluded_text(terms=answer['excludedTitleTerms'])
                    )
                )
            ),
            CALENDARS_HEADING,
            table(
                headers=CALENDAR_HEADERS,
                rows=[
                    calendar_row(calendar=calendar)
                    for calendar in answer['calendars']
                ]
            ),
            RETENTION_HEADING,
            retention_text(retention=answer['retention'])
        )
    )


def retention_text(
        retention: Dict[str, Any]
) -> str:
    """ Return the retention periods.

        Args:
            retention (Dict[str, Any]):
                The retention periods from a response.

        Returns:
            text (str):
                One line each, including the store that has no window.
    """

    return labelled(
        pairs=(
            (
                'Job logs',
                JOB_LOG_RETENTION.format(
                    days=counted(count=retention['jobLogDays'], noun='day')
                )
            ),
            (
                'Revisions',
                REVISION_RETENTION.format(
                    days=counted(count=retention['revisionDays'], noun='day')
                )
            ),
            (
                'Unmatched titles',
                UNMATCHED_RETENTION.format(
                    days=counted(
                        count=retention['unmatchedTitleDays'],
                        noun='day'
                    )
                )
            ),
            ('Sent shifts', SENT_RETENTION)
        )
    )


def credential_text(
        answer: Dict[str, Any]
) -> str:
    """ Return whether the Amplify credential works.

        Args:
            answer (Dict[str, Any]):
                The result of a credential test.

        Returns:
            text (str):
                The result and the last four characters, and the reason
                for a failure.
    """

    lines = labelled(
        pairs=(
            (
                'Amplify credential',
                WORKING if answer['working'] else NOT_WORKING
            ),
            (
                'Ends with',
                answer['lastFour'] or NOTHING
            )
        )
    )

    if answer['reason'] is None:
        return lines

    return f'{lines}\n\n{answer["reason"]}'


def calendar_credential_text(
        answer: Dict[str, Any]
) -> str:
    """ Return whether the League Calendar key works for each calendar.

        Args:
            answer (Dict[str, Any]):
                The results of a League Calendar credential test.

        Returns:
            text (str):
                The result and the last four characters, a line for each
                calendar, and the reason for each failure.
    """

    parts = [
        labelled(
            pairs=(
                (
                    'League Calendar credential',
                    WORKING if answer['working'] else NOT_WORKING
                ),
                (
                    'Ends with',
                    answer['lastFour'] or NOTHING
                )
            )
        )
    ]

    if answer['reason'] is not None:
        parts.append(answer['reason'])

    if answer['calendars']:
        parts.append(
            labelled(
                pairs=tuple(
                    (
                        CALENDAR_LABEL.format(calendar=access['calendar']),
                        WORKING if access['working'] else NOT_WORKING
                    )
                    for access in answer['calendars']
                )
            )
        )

    parts.extend(
        f'{CALENDAR_LABEL.format(calendar=access["calendar"])}: '
        f'{access["reason"]}'
        for access in answer['calendars']
        if access['reason'] is not None
    )

    return '\n\n'.join(parts)


def unmatched_row(
        unmatched: Dict[str, Any]
) -> List[str]:
    """ Return one unmatched title as a row.

        Args:
            unmatched (Dict[str, Any]):
                An entry from a response.

        Returns:
            row (List[str]):
                One value per column in 'UNMATCHED_HEADERS'.
    """

    return [
        unmatched['calendar'],
        unmatched['title'],
        str(unmatched['timesSeen']),
        unmatched['lastSeen']
    ]


def unmatched_text(
        answer: Sequence[Dict[str, Any]]
) -> str:
    """ Return the titles the data model has not matched.

        Args:
            answer (Sequence[Dict[str, Any]]):
                The entries from a response.

        Returns:
            text (str):
                A table, or a message when there are no entries.
    """

    if not answer:
        return NOTHING_UNMATCHED

    return table(
        headers=UNMATCHED_HEADERS,
        rows=[
            unmatched_row(unmatched=unmatched)
            for unmatched in answer
        ]
    )
