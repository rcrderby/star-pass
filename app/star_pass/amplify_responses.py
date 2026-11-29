#!/usr/local/bin/python3
""" Amplify response (sign-up) reader classes and methods.

    Reads volunteers' responses from Amplify, and creates the sign-up
    summary for 'slack_notify.build_summary_blocks'.

    Use 'GET /responses', and not 'GET /needs/{id}/responses', which
    does not support pages and times out (504) for large opportunities.
    Uses 'since_created' to limit the responses, and then selects those
    for the opportunities.  Includes only future shifts.
"""

# Imports - Python Standard Library
from datetime import datetime, timedelta
from typing import (
    Any, Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple
)

# Imports - Local
from . import _defaults
from ._helpers import amplify_headers, Helpers, load_env_file
from ._logging import get_logger
from ._wording import counted
from ._progress import Spinner
from ._summary_window import (
    local_now,
    _format_clock,
    _format_day_heading,
    _format_long_date,
    _format_slot_when,
    _response_created_dt,
    _upcoming_shifts,
    _window_end,
    _window_start,
    _window_title
)

# Load environment variables
load_env_file()

# Constants
BASE_AMPLIFY_URL = _defaults.BASE_AMPLIFY_URL
HTTP_TIMEOUT = _defaults.HTTP_TIMEOUT
RESPONSES_HTTP_TIMEOUT = _defaults.AMPLIFY_RESPONSES_TIMEOUT
RESPONSES_SINCE_DAYS = _defaults.AMPLIFY_RESPONSES_SINCE_DAYS
RESPONSES_PER_PAGE = _defaults.AMPLIFY_RESPONSES_PER_PAGE
RESPONSES_MAX_PAGES = _defaults.AMPLIFY_RESPONSES_MAX_PAGES
RESPONSES_SINCE_FORMAT = _defaults.AMPLIFY_RESPONSES_SINCE_FORMAT
RESPONSES_MARGIN_WARN_DAYS = _defaults.AMPLIFY_RESPONSES_MARGIN_WARN_DAYS
AMPLIFY_NEED_DETAIL_URL = _defaults.AMPLIFY_NEED_DETAIL_URL
SUMMARY_DAYS = _defaults.SLACK_SUMMARY_DAYS
SUMMARY_START_IN_DAYS = _defaults.SLACK_SUMMARY_START_IN_DAYS
AMPLIFY_SHIFT_DATETIME_FORMAT = _defaults.AMPLIFY_SHIFT_DATETIME_FORMAT
LOCAL_TIMEZONE = _defaults.LOCAL_TIMEZONE

# The status of a response that fills a slot.
ACTIVE_RESPONSE_STATUS = 'active'

# Module logger
logger = get_logger(__name__)


def _max_numeric_id(
        rows: List[Dict[str, Any]]
) -> Optional[int]:
    """ Return the largest numeric 'id' among rows, for the page cursor.

        Args:
            rows (List[Dict[str, Any]]):
                Response objects, each with an 'id'.

        Returns:
            max_id (int | None):
                The largest integer 'id', or None when none are numeric.
    """

    ids = [
        int(row['id'])
        for row in rows
        if str(row.get('id', '')).isdigit()
    ]

    return max(ids) if ids else None


def _build_need_shifts(
        shifts: List[Dict[str, Any]],
        counts: Dict[str, int]
) -> List[Dict[str, Any]]:
    """ Build the per-shift entries for one need in a summary.

        Args:
            shifts (List[Dict[str, Any]]):
                The need's shifts to summarize, in display order.

            counts (Dict[str, int]):
                Active sign-up counts keyed by string shift ID.

        Returns:
            need_shifts (List[Dict[str, Any]]):
                For each shift, its time ('when'), date heading ('day'),
                original start value ('sort_key'), and number of
                sign-ups ('filled').
    """

    need_shifts = []
    for shift in shifts:
        need_shifts.append(
            {
                'when': _format_slot_when(shift=shift),
                'day': _format_day_heading(shift=shift),
                'sort_key': shift.get('start') or '',
                'filled': counts.get(str(shift.get('id')), 0)
            }
        )

    return need_shifts


def count_signups_by_shift(
        responses: List[Dict[str, Any]]
) -> Dict[str, int]:
    """ Count active sign-ups per shift ID.

        Args:
            responses (List[Dict[str, Any]]):
                Amplify responses, each with a 'shift' and a
                'response_status'.

        Returns:
            counts (Dict[str, int]):
                The number of active responses for each shift ID, as a
                string. Ignores inactive responses and responses with no
                shift ID.
    """

    counts: Dict[str, int] = {}

    for response in responses:
        # Count only active responses.
        if response.get('response_status') != ACTIVE_RESPONSE_STATUS:
            continue

        shift = response.get('shift') or {}
        shift_id = shift.get('id')
        if shift_id is None:
            continue

        # Use strings, because the API can return a number or a string.
        key = str(shift_id)
        counts[key] = counts.get(key, 0) + 1

    return counts


class AmplifyResponses:
    """ Read Amplify response (sign-up) data for a need. """

    def __init__(
            self,
            timeout: int = HTTP_TIMEOUT,
            since_days: int = RESPONSES_SINCE_DAYS
    ) -> None:
        """ Class initialization method.

            Args:
                timeout (int, optional):
                    The timeout for reading an opportunity.  Defaults to
                    'HTTP_TIMEOUT'.

                since_days (int, optional):
                    The number of days of responses to read.  Defaults
                    to 'AMPLIFY_RESPONSES_SINCE_DAYS'.

            Returns:
                None.
        """

        # Initialize helper methods
        self.helpers = Helpers()
        self.timeout = timeout
        self.since_days = since_days

        return None

    def get_need(
            self,
            need_id: str | int
    ) -> Dict[str, Any]:
        """ Read a single Amplify need.

            Args:
                need_id (str | int):
                    Amplify need ID.

            Returns:
                need (Dict[str, Any]):
                    The need object ('data'), including its 'shifts'.
        """

        # Construct and send the request
        url = f'{BASE_AMPLIFY_URL}/needs/{need_id}'
        api_request_data = {
            'method': 'GET',
            'url': url,
            'headers': amplify_headers(),
            'json': None,
            'timeout': self.timeout
        }
        response = self.helpers.send_api_request(
            api_request_data=api_request_data,
            display_request_status=False
        )

        return self.helpers.response_json(response).get('data', {})

    def _read_responses_page(
            self,
            since_created: str,
            since_id: Optional[int]
    ) -> List[Dict[str, Any]]:
        """ Read one page of the top-level responses endpoint.

            Args:
                since_created (str):
                    Lower bound for a response's creation datetime.

                since_id (int | None):
                    Page cursor, or None for the first page.

            Returns:
                page (List[Dict[str, Any]]):
                    The page's response objects.
        """

        # Server-side filters: recent, active, one page at a time
        params: Dict[str, Any] = {
            'show_inactive': 'No',
            'per_page': RESPONSES_PER_PAGE,
            'since_created': since_created
        }
        if since_id is not None:
            params['since_id'] = since_id

        response = self.helpers.send_api_request(
            api_request_data={
                'method': 'GET',
                'url': f'{BASE_AMPLIFY_URL}/responses',
                'headers': amplify_headers(),
                'json': None,
                'timeout': RESPONSES_HTTP_TIMEOUT,
                'params': params
            },
            display_request_status=False
        )

        return self.helpers.response_json(response).get('data') or []

    def get_recent_responses(
            self,
            since_created: str,
            need_ids: Optional[Iterable[str | int]] = None,
            progress: Optional[Callable[[str], None]] = None
    ) -> List[Dict[str, Any]]:
        """ Read recent responses through the paged top-level endpoint.

            Reads pages of active responses, using 'since_created' and
            'since_id'.  If there are 'need_ids', returns only their
            responses.

            The API cannot filter responses by opportunity or shift
            date.  Do not use 'GET /needs/{id}/responses', which does
            not support pages and times out for large opportunities.

            Read the responses once for all of the opportunities.

            Args:
                since_created (str):
                    The earliest time a response was created, in
                    'AMPLIFY_RESPONSES_SINCE_FORMAT'.

                need_ids (Iterable[str | int], optional):
                    The opportunities whose responses to return.
                    Defaults to all of them.

                progress (Callable[[str], None], optional):
                    A function to call with a status message for each
                    page.

            Returns:
                responses (List[Dict[str, Any]]):
                    The responses, for 'need_ids' if there are any.
        """

        # Use strings, because the API can return a number or a string.
        wanted = (
            {str(need_id) for need_id in need_ids}
            if need_ids is not None
            else None
        )

        collected: List[Dict[str, Any]] = []
        since_id: Optional[int] = None
        pages = 0

        while pages < RESPONSES_MAX_PAGES:
            if progress is not None:
                progress(f'Reading recent sign-ups (page {pages + 1})')

            page = self._read_responses_page(
                since_created=since_created,
                since_id=since_id
            )
            pages += 1

            # Keep only the responses for these opportunities.
            for row in page:
                if (
                    wanted is None
                    or str((row.get('need') or {}).get('id')) in wanted
                ):
                    collected.append(row)

            # A short page is the last page
            if len(page) < RESPONSES_PER_PAGE:
                break

            # Advance the cursor, stopping if it cannot move forward
            next_id = _max_numeric_id(rows=page)
            if next_id is None or next_id == since_id:
                message = (
                    f'Reading sign-ups stopped after '
                    f'{counted(count=pages, noun="page")}. The summary '
                    'shows the sign-ups read so far.'
                )
                logger.warning(message)
                break

            since_id = next_id

        else:
            message = (
                f'Reached the limit of {RESPONSES_MAX_PAGES} sign-up '
                'pages. The summary may be incomplete. To read fewer '
                'sign-ups, lower AMPLIFY_RESPONSES_SINCE_DAYS.'
            )
            logger.warning(message)

        return collected

    def _log_window_margin(
            self,
            responses: List[Dict[str, Any]],
            upcoming_ids: Set[str],
            cutoff: datetime
    ) -> None:
        """ Log how close the counted sign-ups sit to the window edge.

            'since_created' uses the date of the sign-up, and not of the
            shift, so the summary can miss early sign-ups.  Logs a
            warning if the oldest sign-up is close to the start of the
            responses.

            Args:
                responses (List[Dict[str, Any]]):
                    The fetched (need-filtered) responses.

                upcoming_ids (Set[str]):
                    String shift IDs of the summarized upcoming shifts.

                cutoff (datetime):
                    The 'since_created' lower bound.

            Returns:
                None.
        """

        # Creation times of the sign-ups that produced the shown counts
        created_times = []
        for response in responses:
            if response.get('response_status') != ACTIVE_RESPONSE_STATUS:
                continue
            shift_id = str((response.get('shift') or {}).get('id'))
            if shift_id not in upcoming_ids:
                continue
            created = _response_created_dt(response=response)
            if created is not None:
                created_times.append(created)

        if not created_times:
            return None

        oldest = min(created_times)
        margin_days = (oldest - cutoff).total_seconds() / 86400
        oldest_display = oldest.strftime(AMPLIFY_SHIFT_DATETIME_FORMAT)

        if margin_days < RESPONSES_MARGIN_WARN_DAYS:
            message = (
                f'The oldest counted sign-up ({oldest_display}) was created '
                f'{margin_days:.1f} days after the sign-up limit '
                f'({cutoff.strftime(AMPLIFY_SHIFT_DATETIME_FORMAT)}). '
                'If older sign-ups should count, increase '
                'AMPLIFY_RESPONSES_SINCE_DAYS (currently '
                f'{self.since_days}).'
            )
            logger.warning(message)
        else:
            message = (
                f'The oldest counted sign-up ({oldest_display}) is '
                f'{margin_days:.1f} days inside the {self.since_days}-day '
                'sign-up limit.'
            )
            logger.info(message)

        return None

    def _summarize_needs(
            self,
            need_ids: Sequence[str | int],
            counts: Dict[str, int],
            now: datetime,
            window_end: datetime,
            progress: Optional[Callable[[str], None]] = None
    ) -> Tuple[List[Dict[str, Any]], Set[str]]:
        """ Build the per-need entries of a summary.

            Args:
                need_ids (Sequence[str | int]):
                    Amplify need IDs, in display order.

                counts (Dict[str, int]):
                    Active sign-up counts keyed by string shift ID.

                now (datetime):
                    Start of the shift window.

                window_end (datetime):
                    End of the shift window (see '_window_end').

                progress (Callable[[str], None], optional):
                    Called with a status line as each need is read.

            Returns:
                result (Tuple[List[Dict[str, Any]], Set[str]]):
                    The opportunities with shifts in the window, and the
                    IDs of those shifts as strings.
        """

        summary_needs = []
        upcoming_ids: Set[str] = set()
        total = len(need_ids)

        for number, need_id in enumerate(need_ids, start=1):
            if progress is not None:
                progress(f'Reading opportunity {number} of {total}')

            need = self.get_need(need_id=need_id)
            upcoming = _upcoming_shifts(
                shifts=need.get('shifts', []),
                now=now,
                window_end=window_end
            )

            # Do not include an opportunity with no shifts in the
            # window.
            if not upcoming:
                continue

            upcoming_ids.update(
                str(shift.get('id')) for shift in upcoming
            )
            summary_needs.append(
                {
                    # Remove extra spaces, so that opportunities are
                    # grouped correctly.
                    'title': need.get(
                        'need_title', f'Opportunity {need_id}'
                    ).strip(),
                    'signup_url': (
                        f'{AMPLIFY_NEED_DETAIL_URL}?need_id={need_id}'
                    ),
                    'shifts': _build_need_shifts(
                        shifts=upcoming,
                        counts=counts
                    )
                }
            )

        return (summary_needs, upcoming_ids)

    def build_summary(
            self,
            need_ids: Sequence[str | int],
            title: Optional[str] = None,
            now: Optional[datetime] = None,
            days: Optional[int] = None,
            start_in_days: Optional[int] = None
    ) -> Dict[str, Any]:
        """ Build a sign-up summary covering one or more needs.

            Combines the opportunities' shifts with the number of
            sign-ups for each one.  Includes only shifts in the window
            that have not started.

            Reads the responses ONCE for all of the opportunities.

            Args:
                need_ids (Sequence[str | int]):
                    Amplify need IDs, in display order.

                title (str, optional):
                    The summary's heading.  Defaults to the window's
                    date or dates.

                now (datetime, optional):
                    The current time, used for the window,
                    'since_created', and 'as_of'.  Defaults to the
                    current local time.

                start_in_days (int, optional):
                    The number of days from 'now' to the first day.  0
                    is today, and 1 is tomorrow.  Defaults to
                    'SLACK_SUMMARY_START_IN_DAYS'.

                days (int, optional):
                    The number of days in the summary, including its
                    first day. Defaults to 'SLACK_SUMMARY_DAYS'.

            Raises:
                ValueError:
                    If 'days' is less than one, or 'need_ids' is empty.

            Returns:
                summary (Dict[str, Any]):
                    A summary with 'title', 'as_of', and 'needs'.  Each
                    need has a 'title', 'signup_url', and 'shifts'.
                    'needs' does not include opportunities with no
                    shifts in the window.
        """

        if not need_ids:
            raise ValueError('At least one need ID is required.')

        if now is None:
            now = local_now()

        if days is None:
            days = SUMMARY_DAYS

        if start_in_days is None:
            start_in_days = SUMMARY_START_IN_DAYS

        # The window's start and end.
        window_start = _window_start(
            now=now,
            start_in_days=start_in_days
        )
        window_end = _window_end(
            now=window_start,
            days=days
        )

        # The server-side window bounding the responses read
        cutoff = now - timedelta(days=self.since_days)
        since_created = cutoff.strftime(RESPONSES_SINCE_FORMAT)

        # Show progress, because these requests take a long time.  The
        # spinner is shown only if stderr is a terminal.
        with Spinner(message='Reading recent sign-ups') as spinner:
            # Read the responses once for all of the opportunities.
            responses = self.get_recent_responses(
                since_created=since_created,
                need_ids=need_ids,
                progress=spinner.update
            )
            counts = count_signups_by_shift(responses=responses)

            summary_needs, upcoming_ids = self._summarize_needs(
                need_ids=need_ids,
                counts=counts,
                now=window_start,
                window_end=window_end,
                progress=spinner.update
            )

        # Warn when the counts sit close to the window edge
        self._log_window_margin(
            responses=responses,
            upcoming_ids=upcoming_ids,
            cutoff=cutoff
        )

        return {
            'title': title or _window_title(
                now=window_start,
                window_end=window_end
            ),
            'as_of': (
                f'{_format_clock(value=now)} on '
                f'{_format_long_date(value=now)}'
            ),
            # A summary of one day does not need date headings.
            'multi_day': days > 1,
            'needs': summary_needs
        }
