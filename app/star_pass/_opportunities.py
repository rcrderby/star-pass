#!/usr/bin/env python3
""" Reads Amplify opportunities and their shifts.

    Used for collections, previews, and sends.  A run stores its
    opportunities' titles.

    A preview and a send both read the existing shifts.  A send reads
    them again before it writes to each opportunity.

    Creates an opportunity's URL from its need ID, because the Amplify
    API does not return the URL.
"""

# Imports - Python Standard Library
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, Optional, Sequence, Set

# Imports - Local
from . import _defaults
from ._helpers import amplify_headers, Helpers, parse_amplify_datetime
from ._logging import get_logger
from ._records import Event, ShiftIdentity

# Constants
AMPLIFY_NEED_DETAIL_URL = _defaults.AMPLIFY_NEED_DETAIL_URL
BASE_AMPLIFY_URL = _defaults.BASE_AMPLIFY_URL
HTTP_TIMEOUT = _defaults.HTTP_TIMEOUT
ISO_DATE_FORMAT = _defaults.ISO_DATE_FORMAT
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT

# The title for an opportunity that has none.
UNKNOWN_TITLE = 'Unknown'

# The field for an opportunity's shifts in the response.
SHIFTS_KEY = 'shifts'

# Module logger
logger = get_logger(__name__)


def read_need(
        helpers: Helpers,
        need_id: str | int,
        timeout: int = HTTP_TIMEOUT
) -> Dict[str, Any]:
    """ Read an opportunity from Amplify.

        Use one response for both the title and the shifts.

        Args:
            helpers (Helpers):
                Sends the request to Amplify.

            need_id (str | int):
                Amplify need ID to look up.

            timeout (int, optional):
                HTTP timeout.  Defaults to the configured value.

        Raises:
            UpstreamError:
                If the request fails.

        Returns:
            need (Dict[str, Any]):
                The opportunity, or an empty mapping if the response
                does not have one.
    """

    response = helpers.send_api_request(
        api_request_data={
            'method': 'GET',
            'url': f'{BASE_AMPLIFY_URL}/needs/{need_id}',
            'headers': amplify_headers(),
            'json': None,
            'timeout': timeout
        },
        display_request_status=False
    )

    # Handles a response that is not JSON or does not have 'data'.
    return helpers.response_json(response).get('data', {})


def title_of(
        need: Dict[str, Any]
) -> str:
    """ Return what Amplify calls an opportunity it has described.

        Args:
            need (Dict[str, Any]):
                An opportunity, as 'read_need' returns one.

        Returns:
            title (str):
                The opportunity's title, or 'UNKNOWN_TITLE' if it has
                none.
    """

    return need.get('need_title', UNKNOWN_TITLE)


def _ends_at(
        shift: Dict[str, Any],
        started: datetime
) -> Optional[datetime]:
    """ Return when one of Amplify's shifts ends.

        Uses the end time, if it is valid.  Otherwise, uses the
        duration.

        Args:
            shift (Dict[str, Any]):
                One of an opportunity's shifts.

            started (datetime):
                The shift's start time.

        Returns:
            ends (datetime | None):
                The shift's end time, or None if both fields are missing
                or invalid.
    """

    ends = parse_amplify_datetime(shift.get('end'))

    if ends is not None:
        return ends

    try:
        return started + timedelta(minutes=int(shift.get('duration')))

    except (TypeError, ValueError):
        return None


def _identity(
        need_id: str,
        shift: Dict[str, Any]
) -> Optional[ShiftIdentity]:
    """ Return one of Amplify's shifts as a row identity, if it is one.

        Returns None for a shift that ends after midnight, because
        star-pass cannot create one.  Also logs and returns None for a
        shift with invalid times.

        Args:
            need_id (str):
                Opportunity the shift belongs to.

            shift (Dict[str, Any]):
                One of its shifts, as Amplify describes it.

        Returns:
            identity (ShiftIdentity | None):
                The need ID, date, start time, and end time, or None if
                star-pass could not create the shift.
    """

    starts = parse_amplify_datetime(shift.get('start'))
    ends = (
        _ends_at(shift=shift, started=starts)
        if starts is not None
        else None
    )

    if ends is None:
        message = (
            f'Opportunity {need_id} has a shift with times that cannot be '
            f"read: {shift.get('start')!r} to {shift.get('end')!r}. The "
            'shift is not included.'
        )
        logger.warning(message)

        return None

    if starts.date() != ends.date():
        return None

    return (
        str(need_id),
        starts.strftime(ISO_DATE_FORMAT),
        starts.strftime(SIMPLE_TIME_FORMAT),
        ends.strftime(SIMPLE_TIME_FORMAT)
    )


def shifts_in(
        need_id: str | int,
        need: Dict[str, Any]
) -> Set[ShiftIdentity]:
    """ Return an opportunity's existing shifts.

        Always use Amplify to check for existing shifts.  Other runs and
        users can create shifts that this run's records do not include.

        Args:
            need_id (str | int):
                Amplify need ID the shifts belong to.

            need (Dict[str, Any]):
                The opportunity, as 'read_need' returns one.

        Returns:
            identities (Set[ShiftIdentity]):
                The identity of each shift that star-pass could create.
    """

    found = {
        _identity(need_id=str(need_id), shift=shift)
        for shift in need.get(SHIFTS_KEY) or ()
    }

    return {identity for identity in found if identity is not None}


def need_ids_in(
        events: Iterable[Event]
) -> Sequence[str]:
    """ Return the need IDs of a revision's events.

        Includes only the opportunities in the events' roles.

        Args:
            events (Iterable[Event]):
                The revision's events.

        Returns:
            need_ids (Sequence[str]):
                The need IDs, in order, without duplicates.
    """

    ordered: Dict[str, None] = {}

    for event in events:
        for role in event.roles:
            ordered.setdefault(role.need_id, None)

    return tuple(ordered)


def shifts_in_amplify(
        events: Iterable[Event],
        helpers: Optional[Helpers] = None,
        timeout: int = HTTP_TIMEOUT
) -> Set[ShiftIdentity]:
    """ Return the existing shifts in a revision's opportunities.

        Used for previews.  Includes every shift in each opportunity.

        Args:
            events (Iterable[Event]):
                The revision's events, which have the need IDs.

            helpers (Helpers, optional):
                Sends the requests.  Defaults to None, which creates a
                new 'Helpers'.

            timeout (int, optional):
                Each request's timeout.  Defaults to the configured
                value.

        Raises:
            UpstreamError:
                If an opportunity cannot be read.  Do not return an
                empty result, because a send could create duplicate
                shifts.

        Returns:
            identities (Set[ShiftIdentity]):
                The existing shifts in those opportunities.
    """

    reading = helpers if helpers is not None else Helpers()
    found: Set[ShiftIdentity] = set()

    for need_id in need_ids_in(events=events):
        found |= shifts_in(
            need_id=need_id,
            need=read_need(
                helpers=reading,
                need_id=need_id,
                timeout=timeout
            )
        )

    return found


def public_url(
        need_id: str | int
) -> str:
    """ Return where an opportunity is published.

        Args:
            need_id (str | int):
                Amplify need ID.

        Returns:
            url (str):
                The page a volunteer signs up on.
    """

    return f'{AMPLIFY_NEED_DETAIL_URL}{need_id}'
