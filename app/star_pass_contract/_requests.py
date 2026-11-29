#!/usr/bin/env python3
""" The shapes a caller sends.

    The response models are in '_schemas'.

    Every request model inherits from 'RequestModel', which accepts
    camel case or snake case field names and refuses unknown fields.
"""

# Imports - Python Standard Library
from typing import Annotated, List, Optional

# Imports - Third-Party
from pydantic import ConfigDict, Field, StringConstraints

# Imports - Local
from ._schemas import ApiModel


class RequestModel(ApiModel):
    """ The base every shape a caller sends is built on.

        Refuses unknown fields, so that a misspelled field returns an
        error.

        Response models allow unknown fields, because an API version may
        add fields to a response.
    """

    model_config = ConfigDict(extra='forbid')


# The maximum lengths and counts in a request.
MAX_NAME_LENGTH = 64
MAX_IDENTIFIER_LENGTH = 128
MAX_TIME_LENGTH = 16
MAX_DATE_LENGTH = 32
MAX_TITLE_LENGTH = 1024
MAX_EVENT_IDS = 1000
MAX_OPERATIONS = 100

# An identifier, bounded wherever one appears in a list.
Identifier = Annotated[
    str,
    StringConstraints(max_length=MAX_IDENTIFIER_LENGTH)
]


class WindowRequest(RequestModel):
    """ The days a collection covers. The service reads the dates in its
        own time zone.
    """

    start: str = Field(
        max_length=MAX_DATE_LENGTH,
        description=(
            'The first day of the date range, as an ISO date, in the '
            "service's time zone."
        ),
        examples=['2026-09-01']
    )
    end: str = Field(
        max_length=MAX_DATE_LENGTH,
        description=(
            'The day after the last day of the date range, as an ISO '
            'date. A one-day date range is two consecutive dates. The '
            'date range has no length limit.'
        ),
        examples=['2026-10-01']
    )


class CollectRequest(RequestModel):
    """ The calendar and date range to collect. """

    calendar: str = Field(
        max_length=MAX_NAME_LENGTH,
        description=(
            'The configured calendar to read. `GET /v1/config` lists the '
            'configured calendars. Other calendars are refused, and the '
            'error lists the configured calendars.'
        ),
        examples=['events']
    )
    window: WindowRequest = Field(
        description='The date range to collect.'
    )


class RecollectRequest(RequestModel):
    """ The number of changes in the current revision. """

    expected_change_count: int = Field(
        ge=0,
        description=(
            'The number of changes `GET /v1/runs/{run_id}/revisions` '
            'reports for the current revision. Collecting a run again '
            'adds a new revision that does not include these changes. '
            'Earlier revisions do not change, and you may revert to one.\n'
            '\n'
            'If the number does not match, the run is not collected '
            'again. Read the revisions again, then send the current '
            'number.'
        ),
        examples=[0]
    )


class UnmatchedTitleRequest(RequestModel):
    """ A title the data model did not match, to record in the unmatched
        title log.
    """

    calendar: str = Field(
        max_length=MAX_NAME_LENGTH,
        description=(
            'The configured calendar the title was seen in. A title '
            'may match in one calendar and not in another.'
        ),
        examples=['events']
    )
    title: str = Field(
        min_length=1,
        max_length=MAX_TITLE_LENGTH,
        description='The title, exactly as it is in the League Calendar.',
        examples=['Jet City vs Cherry City']
    )
    run_id: Optional[str] = Field(
        default=None,
        max_length=MAX_IDENTIFIER_LENGTH,
        description=(
            'The run the title was found in, if any. Any unmatched '
            'titles from a run remain in the log after the run is '
            'deleted.'
        ),
        examples=['3f2b1c...']
    )


class SendRequest(RequestModel):
    """ The number of shifts the preview reported a send would create. """

    expected_shift_count: int = Field(
        ge=0,
        description=(
            'The number of shifts the preview reports a send would '
            'create: `totals.willCreate`. It does not include shifts '
            'already in Amplify.\n\nIf there are changes to the run or '
            'Amplify shifts after the preview, the send is refused. '
            'Read the preview again, then send the current number.'
        ),
        examples=[12]
    )

    def fingerprint(self) -> str:
        """ Return a fingerprint of the request.

            Used to check whether a request that reuses an idempotency
            key matches the first request.

            Args:
                None.

            Returns:
                fingerprint (str):
                    The fingerprint.
        """

        return f'expected_shift_count={self.expected_shift_count}'


class EventOperationRequest(RequestModel):
    """ One operation, applied to one or more events. """

    op: str = Field(
        max_length=MAX_NAME_LENGTH,
        description=(
            'The operation. One of: `set_category`, `unassign`, '
            '`set_start`, `set_end`, `set_slots`, `nudge`, '
            '`reset_slots`, `remove`, `undo`.\n\n`set_start` and '
            '`set_end` set the **shift** times sent to Amplify. `undo` '
            'restores an event\'s collected opportunity, shift times, '
            'and volunteer count.\n\n`unassign` removes an event\'s '
            'opportunity, and is refused for an event whose '
            '`mayUnassign` is false. To create no shift for a matched '
            'event, use `remove`.'
        ),
        examples=['nudge']
    )
    event_ids: List[Identifier] = Field(
        min_length=1,
        max_length=MAX_EVENT_IDS,
        description=(
            'The events this operation applies to. An operation on '
            'several events is one change log entry.'
        ),
        examples=[['gcal-1', 'gcal-2']]
    )
    category: Optional[str] = Field(
        default=None,
        max_length=MAX_NAME_LENGTH,
        description='The category to set, for `set_category`.',
        examples=['adult_game']
    )
    time: Optional[str] = Field(
        default=None,
        max_length=MAX_TIME_LENGTH,
        description=(
            'The time to set, for `set_start` and `set_end`, as `HH:MM` '
            "in the league's time zone."
        ),
        examples=['18:15']
    )
    need_id: Optional[str] = Field(
        default=None,
        max_length=MAX_IDENTIFIER_LENGTH,
        description=(
            'The need ID to set the volunteer count for, for `set_slots`. '
            'Each opportunity of an event has its own volunteer count.'
        ),
        examples=['879609']
    )
    slots: Optional[int] = Field(
        default=None,
        ge=0,
        description='The volunteer count, for `set_slots`.',
        examples=[4]
    )
    minutes: Optional[int] = Field(
        default=None,
        description=(
            'The number of minutes to move both shift times, for `nudge`. '
            'A negative number moves the shift earlier.'
        ),
        examples=[-15]
    )


class EditRequest(RequestModel):
    """ One user action, as a list of operations. """

    operations: List[EventOperationRequest] = Field(
        min_length=1,
        max_length=MAX_OPERATIONS,
        description=(
            'The operations, in order. Each operation uses the result of '
            'the one before it.\n\n'
            'The service applies all of the operations or none of them. '
            'If an operation would leave an event unable to become a '
            'correct shift, the service refuses the request and writes no '
            'changes.'
        )
    )

    def fingerprint(self) -> str:
        """ Return a fingerprint of the request's operations.

            Includes every field of each operation.

            Args:
                None.

            Returns:
                fingerprint (str):
                    Every operation, in order, as name and value pairs.
        """

        return '|'.join(
            ','.join(
                f'{name}={value}'
                for name, value in sorted(
                    operation.model_dump(exclude_none=True).items()
                )
            )
            for operation in self.operations
        )


class AddEventRequest(RequestModel):
    """ The uncollected event to add to the run. """

    uncollected_id: str = Field(
        min_length=1,
        max_length=MAX_IDENTIFIER_LENGTH,
        description=(
            "The ID of the event to add, from the run's uncollected list. "
            'You may only add an event whose `addable` is true.'
        ),
        examples=['1a2b3c4d5e6f7g8h9i0j']
    )
