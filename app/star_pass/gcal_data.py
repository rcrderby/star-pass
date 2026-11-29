#!/usr/local/bin/python3
""" Collect League Calendar events. """

# Imports - Python Standard Library
from copy import copy
from dataclasses import dataclass
from os import getenv
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError
from ._records import (
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_UNTITLED
)
from ._reporting import (
    Reporter,
    STEP_FILTER_EVENTS,
    STEP_READ_CALENDAR
)
from ._helpers import Helpers, load_env_file
from ._logging import get_logger

# Load environment variables
load_env_file()

# Constants
# Authentication
GCAL_TOKEN = getenv(
    key='GCAL_TOKEN'
)

# HTTP request configuration
BASE_GCAL_HEADERS = copy(_defaults.BASE_HEADERS)
GCAL_CALENDARS = _defaults.GCAL_CALENDARS
BASE_GCAL_ENDPOINT = _defaults.BASE_GCAL_ENDPOINT
BASE_GCAL_PARAMS = _defaults.BASE_GCAL_PARAMS
BASE_GCAL_URL = _defaults.BASE_GCAL_URL
HTTP_TIMEOUT = _defaults.HTTP_TIMEOUT

# Returns every event in the date range, because the search term is
# empty.
WHOLE_WINDOW_QUERY = ''

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class WindowRead:
    """ The search results and all of the events in a date range.

        Compare the two lists to find the events that the search terms
        did not return.

        Attributes:
            searched (List[Dict[str, Any]]):
                The events from the search terms, for use in the run.

            everything (List[Dict[str, Any]]):
                All of the events in the date range.
    """

    searched: List[Dict[str, Any]]
    everything: List[Dict[str, Any]]


def item_times(
        gcal_item: Dict[str, Any]
) -> Tuple[str, str] | None:
    """ Return a League Calendar event's start and end times.

        An all-day event has a 'date' and no 'dateTime', so it cannot
        create a shift.

        Args:
            gcal_item (Dict[str, Any]):
                An event from the League Calendar.

        Returns:
            times (Tuple[str, str] | None):
                The start and end times as ISO datetimes, or None if
                either is missing.
    """

    start = (gcal_item.get('start') or {}).get('dateTime')
    end = (gcal_item.get('end') or {}).get('dateTime')

    if not start or not end:
        return None

    return start, end


def _is_excluded_title(
        need_name: str
) -> bool:
    """ Return whether an event's title contains a filtered term.

        Args:
            need_name (str):
                The event's title.

        Returns:
            bool:
                Whether the title contains a filtered term.
    """

    title = need_name.lower()

    return any(
        excluded_term in title
        for excluded_term in _defaults.GCAL_PREFIX_FILTERS
    )


def exclusion_reason(
        gcal_item: Dict[str, Any]
) -> Optional[str]:
    """ Return why an event cannot become a shift, or None.

        Used to filter events, and to store the reason with the run.

        Args:
            gcal_item (Dict[str, Any]):
                An event from the League Calendar.

        Returns:
            reason (str | None):
                A value from 'UNCOLLECTED_REASONS', or None if the event
                can create a shift.
    """

    # An event with no title cannot be matched to an opportunity
    if not gcal_item.get('summary'):
        return UNCOLLECTED_UNTITLED

    # Canceled events, and events with no officials, cannot create
    # shifts.
    if _is_excluded_title(need_name=gcal_item['summary']) is True:
        return UNCOLLECTED_EXCLUDED

    # An all-day event has no start and end times.
    if item_times(gcal_item=gcal_item) is None:
        return UNCOLLECTED_ALL_DAY

    return None


class GCALData:
    """ Collect events from the League Calendar. """
    def __init__(
            self,
            gcal_name: str,
            reporter: Reporter | None = None,
            **kwargs: Any
    ) -> None:
        """ Class initialization method.

            Does not send any requests. Use 'get_gcal_shift_data' or
            'read_window' to read events, and 'filter_gcal_items' to
            remove events that cannot create shifts.

            Args:
                gcal_name (str):
                    The calendar, such as 'Practices' or 'Events'.

                reporter (Reporter, optional):
                    Receives progress events. Defaults to None, which
                    ignores them.

                **kwargs (Any, optional):
                    Not used.

            Return:
                None.
        """

        # Initialize helper methods
        self.helpers = Helpers()

        # The default reporter does nothing.
        self.reporter = reporter if reporter is not None else Reporter()

        # Check that 'gcal_name' is a configured calendar
        self.gcal_name = gcal_name.lower()
        self.helpers.get_gcal_info(
            gcal_name=gcal_name.lower()
        )

        return None

    def _calendar_settings(self) -> Tuple[str, Sequence[str]]:
        """ Return the calendar's ID and search terms.

            Args:
                None.

            Raises:
                ConfigurationError:
                    If a setting is missing or empty.

            Returns:
                settings (Tuple[str, Sequence[str]]):
                    The calendar's ID and search terms.
        """

        gcal_id = GCAL_CALENDARS[self.gcal_name].get('gcal_id')
        query_strings = GCAL_CALENDARS[self.gcal_name].get('query_strings')

        # Reject a missing or empty ID. For search terms, reject only
        # None, because [''] is valid.
        if not gcal_id or query_strings is None:
            # Log an error message and raise an error
            message = (
                f'The "{self.gcal_name}" calendar is not configured '
                'correctly.'
            )
            logger.error(message)
            raise ConfigurationError(message)

        # The URL already has this '/'. Another one would cause a 404
        # error.
        if gcal_id.startswith('/'):
            message = (
                f'The League Calendar ID for "{self.gcal_name}" starts '
                'with "/". Remove the first slash.'
            )
            logger.error(message)
            raise ConfigurationError(message)

        return gcal_id, query_strings

    def _read(  # pylint: disable=too-many-locals
            self,
            query_strings: Sequence[str],
            timeMin: str,  # pylint: disable=invalid-name
            timeMax: str,  # pylint: disable=invalid-name
            timeout: int = HTTP_TIMEOUT
    ) -> List[Dict[str, Any]]:
        """ Return the events that match the search terms.

            Used for reads with and without search terms, so that they
            handle pages and duplicates in the same way.

            Args:
                query_strings (Sequence[str]):
                    The search terms. Each one is a separate request.

                timeMin (str):
                    The start date and time, in ISO 8601 format.

                timeMax (str):
                    The end date and time, in ISO 8601 format.

                timeout (int, optional):
                    The HTTP timeout. Defaults to HTTP_TIMEOUT.

            Raises:
                ConfigurationError:
                    If the calendar is not configured.

                UpstreamError:
                    If the calendar cannot be read.

            Returns:
                items (List[Dict[str, Any]]):
                    The events, in the order of the searches.
        """

        # The events from every search
        gcal_shift_data = []

        # The request's settings
        method = 'GET'
        headers = BASE_GCAL_HEADERS

        gcal_id, _ = self._calendar_settings()

        # Create the URL. Do not include '/' in the calendar's ID.
        url = (
            f'{BASE_GCAL_URL}'
            f'/{gcal_id}'
            f'{BASE_GCAL_ENDPOINT}'
        )

        # The request's parameters
        params = {}
        params.update(**BASE_GCAL_PARAMS)
        params.update({'timeMin': timeMin})
        params.update({'timeMax': timeMax})
        params.update({'key': GCAL_TOKEN})

        # Send a request for each search term
        for query_string in query_strings:

            # Set the search term, and remove the previous term's page
            # token.
            params.update({'q': query_string})
            params.pop('pageToken', None)

            # Read every page. The API returns 'nextPageToken' if there
            # are more results, and returns 250 results on each page by
            # default.
            while True:

                # Set the request's search term
                api_request_data = {
                    'method': method,
                    'url': url,
                    'headers': headers,
                    'params': params,
                    'timeout': timeout
                }

                # Send the request
                response = self.helpers.send_api_request(
                    api_request_data=api_request_data
                )
                response_json = self.helpers.response_json(response)

                # Add the results. 'items' can be missing.
                gcal_shift_data += response_json.get('items') or []

                # Stop if the response has no token for the next page.
                next_page_token = response_json.get('nextPageToken')
                if not next_page_token:
                    break
                params.update({'pageToken': next_page_token})

        return gcal_shift_data

    def get_gcal_shift_data(
            self,
            timeMin: str,  # pylint: disable=invalid-name
            timeMax: str,  # pylint: disable=invalid-name
            timeout: int = HTTP_TIMEOUT
    ) -> List[Dict[str, Any]]:
        """ Read events from the League Calendar.

            Args:
                timeMin (str):
                    The start of the date range, as an ISO datetime.

                    Example:
                        '2024-09-01T00:00:00-00:00'

                timeMax (str):
                    The end of the date range, as an ISO datetime.

                    Example:
                        '2024-10-10T00:00:00-00:00'

                timeout (int, optional):
                    The HTTP timeout. Defaults to HTTP_TIMEOUT.

            Raises:
                ConfigurationError:
                    If the calendar is not configured.

                UpstreamError:
                    If the calendar cannot be read.

            Returns:
                gcal_shift_data (List[Dict[str, Any]]):
                    The response from the League Calendar.
        """

        _, query_strings = self._calendar_settings()

        return self._read(
            query_strings=query_strings,
            timeMin=timeMin,
            timeMax=timeMax,
            timeout=timeout
        )

    def read_window(
            self,
            timeMin: str,  # pylint: disable=invalid-name
            timeMax: str,  # pylint: disable=invalid-name
            timeout: int = HTTP_TIMEOUT
    ) -> WindowRead:
        """ Read a date range with and without the search terms.

            Reads the calendar with its search terms, and again without
            them. Reads it once if its search term is empty.

            Args:
                timeMin (str):
                    The start of the date range.

                timeMax (str):
                    The end of the date range, which is not included.

                timeout (int, optional):
                    Each request's timeout. Defaults to 'HTTP_TIMEOUT'.

            Raises:
                ConfigurationError:
                    If the deployment has not configured the calendar.

                UpstreamError:
                    If either request fails.

            Returns:
                read (WindowRead):
                    The events from the search terms, and every event in
                    the date range.
        """

        # Report one step for both reads, so that it finishes after the
        # second.
        self.reporter.step_started(step=STEP_READ_CALENDAR)

        _, query_strings = self._calendar_settings()
        searched = self.get_gcal_shift_data(
            timeMin=timeMin,
            timeMax=timeMax,
            timeout=timeout
        )
        read = WindowRead(
            searched=searched,
            everything=(
                searched
                if WHOLE_WINDOW_QUERY in query_strings
                else self._read(
                    query_strings=(WHOLE_WINDOW_QUERY,),
                    timeMin=timeMin,
                    timeMax=timeMax,
                    timeout=timeout
                )
            )
        )

        self.reporter.step_finished()

        return read

    def filter_gcal_items(
            self,
            gcal_shift_data: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """ Remove the events that cannot become shifts.

            Filter events before matching their titles, so that the log
            does not include warnings about canceled events. Events
            with no 'dateTime' or 'summary' cannot create shifts.

            'exclusion_reason' selects the events to remove.

            Args:
                gcal_shift_data (List[Dict[str, Any]]):
                    The events from the League Calendar.

            Returns:
                filtered_gcal_items (List[Dict[str, Any]]):
                    The events that can become shifts.
        """

        # Report that the step started
        self.reporter.step_started(step=STEP_FILTER_EVENTS)

        filtered_gcal_items = []
        for gcal_item in gcal_shift_data:
            reason = exclusion_reason(gcal_item=gcal_item)

            if reason is None:
                filtered_gcal_items.append(gcal_item)
                continue

            # Do not log excluded titles. Log the other reasons,
            # because someone may expect those events to create shifts.
            if reason == UNCOLLECTED_UNTITLED:
                message = (
                    'Skipping a League Calendar event with no title '
                    f'(starting {self._item_start(gcal_item)})'
                )
                logger.warning(message)

            elif reason == UNCOLLECTED_ALL_DAY:
                message = (
                    f'Skipping "{gcal_item["summary"]}" because it has '
                    'no start and end time (an all-day event cannot '
                    'become a shift)'
                )
                logger.warning(message)

        # Report that the step finished
        self.reporter.step_finished()

        return filtered_gcal_items

    @staticmethod
    def _item_start(
            gcal_item: Dict[str, Any]
    ) -> str:
        """ Return when a League Calendar event starts, for a log
            message.

            Args:
                gcal_item (Dict[str, Any]):
                    An event from the League Calendar.

            Returns:
                str:
                    The start time, the date of an all-day event, or 'an
                    unknown date'.
        """

        start = gcal_item.get('start') or {}

        return (
            start.get('dateTime')
            or start.get('date')
            or 'an unknown date'
        )
