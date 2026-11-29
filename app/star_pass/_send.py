#!/usr/bin/env python3
""" Send a revision's shifts to Amplify.

    A send cannot be undone. Always check for existing shifts before
    creating any.

    **Sends one request for each opportunity.** Each shift has its own
    record, and existing shifts are skipped.

    **Records a batch only after its request succeeds.** If there is no
    response, the run is 'partly_sent', and the next send creates the
    missing shifts.

    **Reads each opportunity immediately before creating its shifts.**
    Another user may create shifts during a send.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Imports - Local
from . import _defaults
from ._database import transaction
from ._derived import minutes_between
from ._exceptions import ValidationError
from ._helpers import amplify_headers, Helpers
from ._logging import get_logger
from ._wording import counted
from ._opportunities import read_need, shifts_in, UNKNOWN_TITLE
from ._preview import asked_for, PlannedShift, split_by_existing
from ._reading import read_run_for_send
from ._records import (
    IdempotencyRecord,
    Job,
    JOB_HOLDER_SERVICE,
    JOB_KIND_SEND,
    Opportunity,
    Run,
    RUN_STATUS_PARTLY_SENT,
    RUN_STATUS_SENT
)
from ._reporting import (
    Reporter,
    ShiftBatch,
    STEP_READ_OPPORTUNITY
)
from ._repository import (
    IdempotencyRepository,
    JobRepository,
    RunRepository,
    SentShiftRepository
)

# Constants
AMPLIFY_DATE_TIME_FORMAT = _defaults.AMPLIFY_DATE_TIME_FORMAT
BASE_AMPLIFY_URL = _defaults.BASE_AMPLIFY_URL
HTTP_TIMEOUT = _defaults.HTTP_TIMEOUT
SHIFTS_DICT_KEY_NAME = _defaults.SHIFTS_DICT_KEY_NAME

# Module logger
logger = get_logger(__name__)


def shifts_url(
        need_id: str
) -> str:
    """ Return the URL for creating an opportunity's shifts.

        Args:
            need_id (str):
                The Amplify need ID.

        Returns:
            url (str):
                The URL for the request.
    """

    return f'{BASE_AMPLIFY_URL}/needs/{need_id}/shifts'


def _shift_body(
        shift: PlannedShift
) -> Dict[str, str]:
    """ Return a shift for a request to Amplify.

        Amplify uses a start time and a duration. Uses the same
        function as the length shown to users.

        Amplify requires every value to be a string.

        Args:
            shift (PlannedShift):
                The shift to create.

        Raises:
            ValueError:
                If the shift's times are not times.

        Returns:
            body (Dict[str, str]):
                The shift's data, for the request.
    """

    return {
        'start': f'{shift.date} {shift.shift_start}',
        'duration': str(
            minutes_between(
                start=shift.shift_start,
                end=shift.shift_end
            )
        ),
        'slots': str(shift.slots)
    }


def payload_for(
        shifts: Sequence[PlannedShift]
) -> Dict[str, Any]:
    """ Return the request body for an opportunity's shifts.

        Args:
            shifts (Sequence[PlannedShift]):
                The shifts to create for the opportunity.

        Raises:
            ValueError:
                If a shift's times are not valid.

        Returns:
            payload (Dict[str, Any]):
                The request body.
    """

    return {
        SHIFTS_DICT_KEY_NAME: [
            _shift_body(shift=shift) for shift in shifts
        ]
    }


def _titles(
        opportunities: Sequence[Opportunity]
) -> Dict[str, str]:
    """ Return each opportunity's title, by need ID.

        Args:
            opportunities (Sequence[Opportunity]):
                The run's opportunities.

        Returns:
            titles (Dict[str, str]):
                Each need ID and its title.
    """

    return {
        opportunity.need_id: opportunity.title
        for opportunity in opportunities
    }


def _create(
        helpers: Helpers,
        need_id: str,
        shifts: Sequence[PlannedShift],
        timeout: int = HTTP_TIMEOUT
) -> Dict[str, Any]:
    """ Create an opportunity's shifts in Amplify.

        Args:
            helpers (Helpers):
                Sends the request to Amplify.

            need_id (str):
                The need ID of the opportunity.

            shifts (Sequence[PlannedShift]):
                The shifts to create.

            timeout (int, optional):
                The HTTP timeout. Defaults to the configured value.

        Raises:
            UpstreamError:
                If the request fails. Do not record the shifts, because
                Amplify may not have created them.

            ValueError:
                If a shift's times are not valid.

        Returns:
            payload (Dict[str, Any]):
                The request body, for the reporter.
    """

    payload = payload_for(shifts=shifts)

    helpers.send_api_request(
        api_request_data={
            'method': 'POST',
            'url': shifts_url(need_id=need_id),
            'headers': amplify_headers(),
            'json': payload,
            'timeout': timeout
        },
        display_request_status=False
    )

    return payload


def _record(
        connection: sqlite3.Connection,
        run_id: str,
        shifts: Sequence[PlannedShift],
        principal_id: str,
        idempotency_key: str
) -> None:
    """ Record a batch's shifts, and set the run's status.

        Use one transaction, so that a run with sent shifts is never
        'unsent'. An 'unsent' run can be collected again, but its
        shifts in Amplify cannot be deleted.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run's ID.

            shifts (Sequence[PlannedShift]):
                The created shifts.

            principal_id (str):
                The ID of the user who sent the shifts.

            idempotency_key (str):
                The send's idempotency key.

        Raises:
            ValidationError:
                If a shift is already recorded.

            UpstreamError:
                If the record cannot be written.

        Returns:
            None.
    """

    with transaction(connection=connection):
        SentShiftRepository(connection=connection).record(
            run_id=run_id,
            identities=[shift.identity for shift in shifts],
            principal_id=principal_id,
            idempotency_key=idempotency_key,
            slots=[shift.slots for shift in shifts]
        )
        RunRepository(connection=connection).mark_sent(
            run_id=run_id,
            status=RUN_STATUS_PARTLY_SENT
        )

    return None


def blocked_message(
        blocking: int
) -> str:
    """ Return the error message for a revision that cannot be sent.

        Args:
            blocking (int):
                The number of events that cannot become shifts.

        Returns:
            message (str):
                The message.
    """

    if blocking == 1:
        return (
            'The run was not sent because 1 event cannot become a shift. '
            'Correct the event, then send the run again.'
        )

    return (
        f'The run was not sent because {blocking} events cannot become '
        'shifts. Correct the events, then send the run again.'
    )


def finished_message(
        run_id: str
) -> str:
    """ Return the message for a run that is already sent.

        The core and the contract package both use this message.

        Args:
            run_id (str):
                The run's ID.

        Returns:
            message (str):
                The message.
    """

    return (
        f'Run ID {run_id} was sent to Amplify and may not be sent '
        'again. Start a new run to collect events.'
    )


def claim(
        connection: sqlite3.Connection,
        run_id: str,
        key: str,
        fingerprint: str,
        principal_id: str,
        *,
        held_by: str = JOB_HOLDER_SERVICE
) -> Tuple[Optional[IdempotencyRecord], Optional[Job]]:
    """ Reserve a key for a send and create the job, or return the first
        one.

        Uses one transaction, so that each reserved key has a job.
        Otherwise, the run could be sent twice, or could not be sent
        with that key.

        The API and the command line both use this function.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The ID of the run to send.

            key (str):
                The key from the request.

            fingerprint (str):
                The request's fingerprint.

            principal_id (str):
                Who made the request.

            held_by (str, optional):
                Which of 'JOB_HOLDERS' runs the job. Defaults to the
                service.

        Raises:
            ValidationError:
                If there is no such run, or a record cannot be saved.

            UpstreamError:
                If the database refuses the write.

        Returns:
            claimed (Tuple[IdempotencyRecord | None, Job | None]):
                The existing reservation and no job, or no reservation
                and the new job.
    """

    with transaction(connection=connection):
        existing = IdempotencyRepository(connection=connection).reserve(
            operation=JOB_KIND_SEND,
            key=key,
            run_id=run_id,
            fingerprint=fingerprint,
            principal_id=principal_id
        )

        if existing is not None:
            return existing, None

        return None, JobRepository(connection=connection).create(
            run_id=run_id,
            kind=JOB_KIND_SEND,
            principal_id=principal_id,
            held_by=held_by
        )


def _refuse(
        message: str
) -> None:
    """ Log why a send is refused, and raise an error.

        Args:
            message (str):
                The message for the user.

        Raises:
            ValidationError:
                Always.

        Returns:
            None.
    """

    logger.error(message)

    raise ValidationError(message)


@dataclass(frozen=True)
class _Sending:
    """ The values that every batch in a send uses.

        Attributes:
            connection (sqlite3.Connection):
                The database connection to write to.

            helpers (Helpers):
                Sends the requests to Amplify.

            run_id (str):
                The run's ID.

            titles (Dict[str, str]):
                Each need ID and its title.

            principal_id (str):
                Who made the request.

            idempotency_key (str):
                The send's idempotency key.
    """

    connection: sqlite3.Connection
    helpers: Helpers
    run_id: str
    titles: Dict[str, str]
    principal_id: str
    idempotency_key: str


def _send_to(
        sending: _Sending,
        need_id: str,
        wanted: Sequence[PlannedShift],
        index: int,
        reporter: Reporter
) -> Sequence[PlannedShift]:
    """ Create an opportunity's missing shifts, and record them.

        Read the opportunity immediately before creating its shifts,
        because another user may create them during the send.

        Args:
            sending (_Sending):
                The send's settings.

            need_id (str):
                The need ID of the opportunity.

            wanted (Sequence[PlannedShift]):
                The revision's shifts for the opportunity.

            index (int):
                The opportunity's position in the send, starting at 1.

            reporter (Reporter):
                Reports the progress.

        Raises:
            UpstreamError:
                If the opportunity cannot be read, or its shifts cannot
                be created.

            ValidationError:
                If a shift is already recorded for the run.

        Returns:
            created (Sequence[PlannedShift]):
                The created shifts. Empty if they were all already in
                Amplify.
    """

    reporter.step_started(
        step=STEP_READ_OPPORTUNITY,
        subject=need_id
    )
    existing = shifts_in(
        need_id=need_id,
        need=read_need(helpers=sending.helpers, need_id=need_id)
    )
    reporter.step_finished()

    creating, already = split_by_existing(
        shifts=wanted,
        existing=existing
    )
    # If all of the shifts are already in Amplify, do not create or
    # record any. Report the opportunity.
    payload = payload_for(shifts=())

    if creating:
        payload = _create(
            helpers=sending.helpers,
            need_id=need_id,
            shifts=creating
        )
        _record(
            connection=sending.connection,
            run_id=sending.run_id,
            shifts=creating,
            principal_id=sending.principal_id,
            idempotency_key=sending.idempotency_key
        )

    reporter.opportunity_sent(
        batch=ShiftBatch(
            index=index,
            need_id=need_id,
            title=sending.titles.get(need_id, UNKNOWN_TITLE),
            url=shifts_url(need_id=need_id),
            shifts=payload[SHIFTS_DICT_KEY_NAME],
            skipped=len(already),
            payload=payload
        )
    )

    return creating


def send(
        connection: sqlite3.Connection,
        run_id: str,
        reporter: Reporter,
        principal_id: str,
        idempotency_key: str
) -> Run:
    """ Create a run's missing shifts in Amplify.

        Args:
            connection (sqlite3.Connection):
                The database connection to use.

            run_id (str):
                The ID of the run to send.

            reporter (Reporter):
                Reports the progress.

            principal_id (str):
                Who made the request.

            idempotency_key (str):
                The send's idempotency key.

        Raises:
            ValidationError:
                If there is no such run, it is already sent, or an event
                cannot create a shift.

            UpstreamError:
                If an opportunity cannot be read, or its shifts cannot
                be created. Shifts created before the failure stay in
                Amplify and in the run's records.

        Returns:
            run (Run):
                The run.
    """

    run = RunRepository(connection=connection).get(run_id=run_id)
    gathered = read_run_for_send(connection=connection, run_id=run_id)

    if run is None or gathered is None:
        _refuse(
            message=f'There is no run with the ID "{run_id}".'
        )

    # Refuse a sent run before reading Amplify. A partly sent run
    # continues, and creates only its missing shifts.
    if run.status == RUN_STATUS_SENT:
        _refuse(message=finished_message(run_id=run_id))

    events, opportunities = gathered
    asked = asked_for(events=events)

    if asked.blocking_events:
        _refuse(message=blocked_message(blocking=asked.blocking_events))

    sending = _Sending(
        connection=connection,
        helpers=Helpers(),
        run_id=run_id,
        titles=_titles(opportunities=opportunities),
        principal_id=principal_id,
        idempotency_key=idempotency_key
    )
    created = 0

    reporter.sending_started(opportunities=len(asked.by_opportunity))

    for index, (need_id, wanted) in enumerate(
        iterable=sorted(asked.by_opportunity.items()),
        start=1
    ):
        created += len(
            _send_to(
                sending=sending,
                need_id=need_id,
                wanted=wanted,
                index=index,
                reporter=reporter
            )
        )

    return _finished(
        connection=connection,
        run_id=run_id,
        created=created,
        asked_of=list(asked.by_opportunity)
    )


def _finished(
        connection: sqlite3.Connection,
        run_id: str,
        created: int,
        asked_of: List[str]
) -> Run:
    """ Update the run's status after a send, and return the run.

        All of the revision's shifts are now in Amplify.

        Does not change a run with no shifts, so that it can be
        collected again.

        A run is also 'sent' if all of its shifts were already in
        Amplify.
            That run has no sent shift records.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run.

            created (int):
                The number of shifts this send created.

            asked_of (List[str]):
                The need IDs of the opportunities in the send.

        Raises:
            ValidationError:
                If the run cannot be updated.

        Returns:
            run (Run):
                The run.
    """

    runs = RunRepository(connection=connection)

    if asked_of:
        runs.mark_sent(run_id=run_id, status=RUN_STATUS_SENT)

    opportunities = counted(
        count=len(asked_of),
        noun='opportunity',
        plural='opportunities'
    )
    message = (
        f'Sent {counted(count=created, noun="shift")} for run ID '
        f'{run_id} across {opportunities}'
    )
    logger.info(message)

    return runs.get(run_id=run_id)
