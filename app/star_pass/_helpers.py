#!/usr/bin/env python3
""" Helper methods for star_pass.py """

# Imports - Python Standard Library
from dataclasses import dataclass
from datetime import datetime, timedelta
from os import getenv
from typing import Any, Dict, Optional
import re

# Imports - Third-Party
from dateparser import parse
from dotenv import load_dotenv
from thefuzz import fuzz, process
from requests import exceptions, Response, Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Imports - Local
from . import _defaults
from ._exceptions import ConfigurationError, UpstreamError, ValidationError
from ._logging import get_logger
from . import _models
from ._records import Match, MATCH_KIND_FUZZY, MATCH_KIND_KEYWORD

# Constants
AMPLIFY_DATE_TIME_FORMAT = _defaults.AMPLIFY_DATE_TIME_FORMAT
AMPLIFY_SHIFT_DATETIME_FORMAT = _defaults.AMPLIFY_SHIFT_DATETIME_FORMAT
ENV_FILE_PATH = _defaults.ENV_FILE_PATH
FILE_ENCODING = _defaults.FILE_ENCODING
FUZZY_MATCH_THRESHOLD = _defaults.FUZZY_MATCH_THRESHOLD
GCAL_CALENDARS = _defaults.GCAL_CALENDARS
HTTP_RETRY_BACKOFF_FACTOR = _defaults.HTTP_RETRY_BACKOFF_FACTOR
HTTP_RETRY_STATUS_FORCELIST = _defaults.HTTP_RETRY_STATUS_FORCELIST
HTTP_RETRY_TOTAL = _defaults.HTTP_RETRY_TOTAL
SIMPLE_DATE_FORMAT = _defaults.SIMPLE_DATE_FORMAT
SIMPLE_TIME_FORMAT = _defaults.SIMPLE_TIME_FORMAT

# Module logger
logger = get_logger(__name__)


def amplify_headers() -> Dict[str, str]:
    """ Return the headers for an Amplify request.

        Use this function for every request to Amplify.

        Reads the credential from the environment for each request.
        '.env' is loaded only once, so a new credential requires a
        restart.

        Args:
            None.

        Raises:
            ConfigurationError:
                If AMPLIFY_TOKEN is not set or is empty.  Otherwise, the
                request would use 'Bearer None' as its credential.

        Returns:
            headers (Dict[str, str]):
                The base headers plus the bearer credential.
    """

    credential = getenv('AMPLIFY_TOKEN')

    if not credential:
        message = (
            'AMPLIFY_TOKEN is not set. Add it to the .env file at the '
            'repository root (see .env.example).'
        )
        logger.error(message)
        raise ConfigurationError(message)

    headers = dict(_defaults.BASE_HEADERS)
    headers.update(
        {'Authorization': f'Bearer {credential}'}
    )

    return headers


def parse_amplify_datetime(
        value: Any
) -> Optional[datetime]:
    """ Return an Amplify datetime as a datetime, or None.

        Use this function to parse every Amplify date and time.

        Amplify's dates and times have no time zone.

        Args:
            value (Any):
                A datetime string, as Amplify writes one, or None.

        Returns:
            parsed (datetime | None):
                The datetime, or None when the value is missing or
                invalid.
    """

    for date_time_format in (
        AMPLIFY_SHIFT_DATETIME_FORMAT,
        AMPLIFY_DATE_TIME_FORMAT
    ):
        try:
            return datetime.strptime(value, date_time_format)

        except (TypeError, ValueError):
            continue

    return None


@dataclass(frozen=True)
class CategoryMatch:
    """ The category that matches a title, and how it matched.

        Store the match with the event, because the data model can
        change.

        Attributes:
            need_details (Dict[str, Any]):
                The category's need IDs, volunteer counts, and offsets,
                without its aliases.

            category (str, optional):
                The category, or None when there is no match and the
                calendar's default is used.

            match (Match, optional):
                How the title matched, or None when there is no match.
    """

    need_details: Dict[str, Any]
    category: Optional[str] = None
    match: Optional[Match] = None


# Class definitions
class Helpers:
    """ star_pass helper methods. """

    def __init__(self) -> None:
        """ Helpers initialization method.

            Args:
                None.

            Object Attributes:
                _session (requests.Session | None):
                    The HTTP session, which is created when it is first
                    used.

            Returns:
                None.
        """

        self._session: Session | None = None

        return None

    # Accepted string representations for each boolean value.
    _TRUE_STRINGS = frozenset({'true', 't', 'yes', 'y', '1'})
    _FALSE_STRINGS = frozenset({'false', 'f', 'no', 'n', '0'})

    def convert_to_bool(
            self,
            arg_value: str
    ) -> bool:
        """ Convert a string representation of a boolean to a bool.

            Ignores case and surrounding spaces.  Raises ValueError for
            an unknown value.  Do not use a default for an unknown
            value, because that could send live API requests.

            Args:
                arg_value (str):
                    String representation of a boolean. Accepted
                    (case-insensitive) values are:
                        True:  'true', 't', 'yes', 'y', '1'
                        False: 'false', 'f', 'no', 'n', '0'

            Raises:
                ValueError:
                    If 'arg_value' is not a recognized boolean string.

            Returns:
                arg_bool (bool):
                    bool object converted from a string.
        """

        # Normalize the string for comparison
        normalized = arg_value.strip().lower()

        # Map the normalized value to a boolean
        if normalized in self._TRUE_STRINGS:
            return True
        if normalized in self._FALSE_STRINGS:
            return False

        # Fail fast on unrecognized input
        accepted = sorted(self._TRUE_STRINGS | self._FALSE_STRINGS)
        raise ValueError(
            f'Cannot convert {arg_value!r} to a boolean. '
            f'Accepted values (case-insensitive): {accepted}.'
        )

    def format_date_time_amplify(
            self,
            date_time_string: str
    ) -> str:
        """ Format a date and time for Amplify compatibility.

            Examples:
                '5/6/24 11:30' --------------> '2024-05-06 11:30'
                '6 may 2024 11:30 am' -------> '2024-05-06 11:30'
                'may 6th, 2024 11:30 a.m.' --> '2024-05-06 11:30'

                See https://dateparser.readthedocs.io/en/latest
                for more information.

            Args:
                date_time_string (str):
                    Space-separated concatenation of a common date
                    format and a common time format.

            Returns:
                formatted_date_time_string (str):
                    Date/time string in the Amplify-specified format.

                    Example:
                        '2024-05-06 11:30'

                    See https://api.galaxydigital.com/docs/#/Need/needAddShifts
        """

        # Parse date/time string into datetime.datetime object
        dt_object = parse(
            date_string=date_time_string
        )

        # 'dateparser.parse' returns None for an invalid value.
        if dt_object is None:
            raise ValueError(
                f'Cannot read {date_time_string!r} as a date and time.'
            )

        # Convert 'dt_object' to a formatted string
        formatted_date_time_string = dt_object.strftime(
            format=AMPLIFY_DATE_TIME_FORMAT
        )

        return formatted_date_time_string

    def format_shift_date_simple(
            self,
            date_time_string: str
    ) -> str:
        """ Format an Amplify date and time to a simple date format.

            Example:
                '2025-04-09 11:30' ------> 'Wednesday, April 09 2025'

            Args:
                date_time_string (str):
                    Date and time string in the format YYYY-MM-DD HH:MM.

            Returns:
                simple_date_string (str):
                    Date string in the format Wednesday, April 9 2025
        """

        # Convert an Amplify time string to a datetime.datetime object.
        dt_object = datetime.strptime(
            date_time_string,
            "%Y-%m-%d %H:%M"
        )

        # Convert 'dt_object' to a formatted string
        simple_date_string = dt_object.strftime(
            format=SIMPLE_DATE_FORMAT
        )

        return simple_date_string

    def format_shift_time_simple(
            self,
            date_time_string: str,
            shift_duration: str
    ) -> str:
        """ Format an Amplify date and time to a simple shift time.

            Also add an end time based on the duration.

            Example:
                '2025-04-09 11:30' -------> '11:30'

            Args:
                date_time_string (str):
                    Date and time string in the format YYYY-MM-DD HH:MM.

                shift_duration (str):
                    Number of minutes in a shift duration.

            Returns:
                simple_shift_time_string (str):
                    Time string in the format 11:30-12:30.
        """

        # Convert an Amplify time string to a datetime.datetime object.
        dt_object = datetime.strptime(
            date_time_string,
            "%Y-%m-%d %H:%M"
        )

        # Convert 'dt_object' to a formatted start time string
        start_time = dt_object.strftime(
            format=SIMPLE_TIME_FORMAT
        )

        # Convert the shift duration to a timedelta object
        shift_duration_object = timedelta(
            minutes=int(shift_duration)
        )

        # Calculate the shift end time
        end_time_object = dt_object + shift_duration_object

        # Convert 'end_time_object' to a formatted start time string
        end_time = end_time_object.strftime(
            format=SIMPLE_TIME_FORMAT
        )

        # Create a simple shift time string
        simple_shift_time_string = (
            f'{start_time}-{end_time}'
        )

        return simple_shift_time_string

    def get_gcal_info(
            self,
            gcal_name: Dict[str, str]
    ) -> str:
        """ Return a calendar's settings.

            Args:
                gcal_name (str):
                    The calendar's name.

            Raises:
                ConfigurationError:
                    If the calendar is not configured.

            Returns:
                settings (Dict[str, Any]):
                    The calendar's ID, search terms, and other settings.
        """

        # Find the calendar ID.  A failed lookup raises an error below.
        try:
            return GCAL_CALENDARS[gcal_name]

        # Report a 'gcal_name' the configuration does not name
        except KeyError as error:
            message = f'"{gcal_name}" is not a valid calendar name'
            logger.error(message)
            raise ConfigurationError(message) from error

    def search_shift_info(
            self,
            gcal_name: str,
            need_name: str
    ) -> Dict:
        """ Search the shift info data model.

            Args:
                gcal_name (str);
                    The calendar, such as 'Events' or 'Practices'.

                need_name (str);
                    The event's title, such as 'Adult Scrimmage' or
                    'Juniors Game'.

            Returns:
                need_details (Dict):
                    The matching category's settings, or the calendar's
                    default when there is no match.
        """

        return self.match_shift_info(
            gcal_name=gcal_name,
            need_name=need_name
        ).need_details

    def category_named(
            self,
            gcal_name: str,
            category: str
    ) -> CategoryMatch:
        """ Return a category by name.

            The result has no 'Match', because the user chose the
            category.

            Args:
                gcal_name (str):
                    The calendar, such as 'events' or 'practices'.

                category (str):
                    The category's name in the shift data model.

            Raises:
                ValidationError:
                    If the calendar does not have the category.  Do not
                    use the default category here.

            Returns:
                matched (CategoryMatch):
                    The category and its configuration, with no match.
        """

        calendar = _models.get_shifts_info()['calendar'][gcal_name.lower()]
        categories = calendar['categories']

        if category not in categories:
            known = ', '.join(sorted(categories))
            message = (
                f'The "{gcal_name}" calendar has no "{category}" '
                f'category. It defines: {known}.'
            )
            logger.error(message)
            raise ValidationError(message)

        return CategoryMatch(
            need_details=self._category_need_details(categories[category]),
            category=category
        )

    def match_shift_info(
            self,
            gcal_name: str,
            need_name: str
    ) -> CategoryMatch:
        """ Match a title to a category, and say which one and how.

            Returns the category, how it matched, and its settings.  A
            run stores the match, because the data model can change.

            Args:
                gcal_name (str):
                    The calendar, such as 'events' or 'practices'.

                need_name (str):
                    Google Calendar event name to search for.

            Returns:
                matched (CategoryMatch):
                    The category, how the title matched, and the
                    category's settings.
        """

        calendar = _models.get_shifts_info()['calendar'][gcal_name]
        categories = calendar['categories']

        # The category name for each alias.
        alias_categories = {
            alias: name
            for name, category in categories.items()
            for alias in category['aliases']
        }

        # First, look for the longest alias whose words are all in the
        # title.
        best_alias = self._best_literal_alias(
            need_name,
            list(alias_categories)
        )
        if best_alias is not None:
            return self._matched(
                categories=categories,
                name=alias_categories[best_alias],
                match=Match(
                    kind=MATCH_KIND_KEYWORD,
                    keyword=best_alias
                )
            )

        # Otherwise, use the best fuzzy match, if its score is high
        # enough.
        match = process.extractOne(
            query=need_name,
            choices=list(alias_categories),
            scorer=fuzz.token_set_ratio
        )
        if match is not None and match[1] >= FUZZY_MATCH_THRESHOLD:
            return self._matched(
                categories=categories,
                name=alias_categories[match[0]],
                # The score must be a whole number.  'test_helpers'
                # checks this.
                match=Match(
                    kind=MATCH_KIND_FUZZY,
                    score=match[1]
                )
            )

        # There is no match, so log the title and use the default
        # category.
        message = (
            f'No category matches "{need_name}" in the "{gcal_name}" '
            'calendar. The event has no opportunity.'
        )
        logger.warning(message)

        return CategoryMatch(
            need_details=self._category_need_details(calendar['default'])
        )

    @classmethod
    def _matched(
            cls,
            categories: Dict,
            name: str,
            match: Match
    ) -> CategoryMatch:
        """ Return the result for a title that matches a category.

            Args:
                categories (Dict):
                    Every category the calendar defines, by name.

                name (str):
                    The category that matched.

                match (Match):
                    How the title matched.

            Returns:
                matched (CategoryMatch):
                    The category, the match and the configuration.
        """

        return CategoryMatch(
            need_details=cls._category_need_details(categories[name]),
            category=name,
            match=match
        )

    @classmethod
    def _best_literal_alias(
            cls,
            need_name: str,
            aliases: list
    ):
        """ Return the best alias that appears literally in a title.

            All of an alias's words must be in the title.  Selects the
            alias with the most words, then the most characters, and
            then the earliest position in the title.

            Args:
                need_name (str):
                    Event title to search.

                aliases (list):
                    Candidate alias strings.

            Returns:
                str | None:
                    The best matching alias, or None if none match.
        """

        title_tokens = cls._tokenize(need_name)
        title_token_set = set(title_tokens)
        best_alias = None
        best_key = None
        for alias in aliases:
            alias_tokens = cls._tokenize(alias)
            if all(token in title_token_set for token in alias_tokens):
                position = min(
                    title_tokens.index(token) for token in alias_tokens
                )
                key = (len(alias_tokens), len(alias), -position)
                if best_key is None or key > best_key:
                    best_key = key
                    best_alias = alias

        return best_alias

    @staticmethod
    def _tokenize(
            text: str
    ) -> list:
        """ Split text into lowercase alphanumeric word tokens.

            Args:
                text (str):
                    Text to tokenize.

            Returns:
                list:
                    Lowercase alphanumeric tokens, in order.
        """

        return re.findall(r'[a-z0-9]+', text.lower())

    @staticmethod
    def _category_need_details(
            category: Dict
    ) -> Dict:
        """ Return a category's need details without the alias list.

            Args:
                category (Dict):
                    A category's settings from the data model.

            Returns:
                Dict:
                    The category's settings, without its aliases.
        """

        return {
            key: value
            for key, value in category.items()
            if key != 'aliases'
        }

    # Patterns for secrets, which must never be printed or logged.
    # Group 1 is the label to keep.
    _SECRET_PATTERNS = (
        # Query parameters: '?key=', '&api_key=', 'access_token=', ...
        #
        # Match empty values too, so that the output does not show
        # whether a secret is set.
        re.compile(r'(?i)((?:api_|access_|auth_)?(?:key|token)=)[^&\s\'"]*'),
        # Authorization headers, including empty values.
        re.compile(r'(?i)(bearer\s+)[^\s\'"]*'),
        # Slack tokens, which can be found without a label.
        re.compile(r'(xox[abprs]-)[A-Za-z0-9-]+'),
    )

    def redact_secrets(
            self,
            text: Any
    ) -> str:
        """ Redact API keys and bearer tokens from a string.

            Replaces the values of secret parameters, such as
            'key=<value>', and of 'Bearer <token>' headers with
            'REDACTED'. Error messages can include these values in a
            URL.

            Args:
                text (Any):
                    The value to redact, which is converted to a string.

            Returns:
                redacted (str):
                    The text, with its secrets replaced by 'REDACTED'.
        """

        # Substitute each secret pattern, preserving the label prefix
        redacted = str(text)
        for pattern in self._SECRET_PATTERNS:
            redacted = pattern.sub(r'\1REDACTED', redacted)

        return redacted

    def _build_session(self) -> Session:
        """ Return a requests Session with retry and backoff configured.

            Retries temporary failures, with an increasing delay.  Uses
            urllib3's default methods.  Do not add POST to these
            methods, because a retry could create duplicate shifts.  A
            POST is retried only if it cannot connect, so the server did
            not receive it.

            Reuses the session, so that its connections can be reused.

            Args:
                None.

            Returns:
                session (requests.Session):
                    A session that retries temporary failures.
        """

        if self._session is not None:
            return self._session

        retry = Retry(
            total=HTTP_RETRY_TOTAL,
            backoff_factor=HTTP_RETRY_BACKOFF_FACTOR,
            status_forcelist=HTTP_RETRY_STATUS_FORCELIST,
            raise_on_status=False
        )
        adapter = HTTPAdapter(max_retries=retry)

        session = Session()
        session.mount('https://', adapter)
        session.mount('http://', adapter)
        self._session = session

        return session

    def send_api_request(
            self,
            api_request_data: Dict,
            display_request_status: bool = True
    ) -> Response:
        """ Send API request.

            Args:
                api_request_data (Dict):
                    Dictionary of key, value pairs for API request.
                    Common values include:

                    method (str):
                        HTTP method (GET, POST, PUT, PATCH, DELETE).

                    url (str):
                        Fully-qualified API endpoint URI.

                    headers (Dict[str, str]):
                        HTTP headers.

                    json (Any | None):
                        JSON body, or None.

                    timeout (int):
                        HTTP timeout.

                display_request_status (bool, optional):
                    Whether to print the request's result.  Defaults to
                    True.

            Returns:
                response (requests.Response):
                    HTTP server response object.
        """

        # Send the API request through a retry-enabled session
        session = self._build_session()
        try:
            response = session.request(**api_request_data)
        # Every failure 'requests' raises: the rest are subclasses.
        except exceptions.RequestException as error:
            # Always redact the error before logging it, because it can
            # include a URL with a key.
            detail = self.redact_secrets(repr(error))
            message = f'An HTTP error occurred: {detail}'
            logger.error(message)
            raise UpstreamError(message) from error

        # Check for HTTP errors
        try:
            if response.ok is not True:
                response.raise_for_status()

        # Handle non-ok HTTP responses
        except exceptions.HTTPError as error:
            # Redact any secrets before logging
            detail = self.redact_secrets(repr(error))
            message = (
                'The request returned a bad status code '
                f'({response.status_code}): {detail}'
            )
            logger.error(message)
            raise UpstreamError(message) from error

        # Log the HTTP request status
        if display_request_status is True:
            # Create display URL that does not expose any paths or parameters
            display_url = response.request.url.replace(
                response.request.path_url,
                ''
            )

            message = (
                f'HTTP API response: {display_url} -> '
                f'HTTP {response.status_code} {response.reason}'
            )
            logger.info(message)

        return response

    def response_json(
            self,
            response: Response
    ) -> Any:
        """ Parse an HTTP response body as JSON.

            Logs a redacted error if the response is not JSON, such as
            an HTML error page with a 2xx status code.

            Args:
                response (requests.Response):
                    HTTP response whose body should be JSON.

            Raises:
                UpstreamError:
                    If the body is not valid JSON.

            Returns:
                data (Any):
                    The parsed JSON body.
        """

        # 'requests' raises a subclass of ValueError for invalid JSON.
        try:
            return response.json()
        except ValueError as error:
            detail = self.redact_secrets(repr(error))
            message = f'The response body was not valid JSON: {detail}'
            logger.error(message)
            raise UpstreamError(message) from error


# Standalone functions
def require_env_vars(
        *var_names: str
) -> None:
    """ Confirm required environment variables have a value.

        Checks for missing credentials before sending a request.

        Args:
            *var_names (str):
                Names of the environment variables to require.

        Raises:
            ConfigurationError:
                When any named variable is unset or empty.

        Returns:
            None.
    """

    missing = [name for name in var_names if not getenv(name)]

    if missing:
        variables = (
            'this environment variable' if len(missing) == 1
            else 'these environment variables'
        )
        message = (
            f'Missing {", ".join(missing)}. Configure {variables} in '
            'your .env file and restart the application. See '
            '.env.example.'
        )
        logger.error(message)
        raise ConfigurationError(message)

    return None


def load_env_file() -> bool:
    """ Load environment variables from an .env file.

        Args:
            None.

        Returns:
            load_env_status (bool):
                Whether 'load_dotenv' loaded any environment variables
                from the file.
    """

    # Load environment variables
    load_env_status = load_dotenv(
        dotenv_path=ENV_FILE_PATH,
        encoding=FILE_ENCODING
    )

    return load_env_status
