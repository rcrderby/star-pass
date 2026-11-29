#!/usr/bin/env python3
""" star_pass default values. """

# Imports - Python Standard Library
from os import getenv
from pathlib import Path
from typing import Any, Callable, List

# Imports - Third-Party
from dotenv import load_dotenv

# Imports - Local
from ._exceptions import ConfigurationError


# Environment
# The encoding for file contents, such as JSON, YAML, and .env files.
FILE_ENCODING = 'utf-8'
# .env file path
ENV_FILE_PATH = './.env'
# Load the .env file before reading any settings.  Environment variables
# override the file.  Changes to the file require a restart.
#
# Do not call 'getenv' before this line, because it would not use the
# values in the file.
load_dotenv(
    dotenv_path=ENV_FILE_PATH,
    encoding=FILE_ENCODING
)

# The league's time zone, as an IANA name.  Use it for calendar days and
# times, because servers often use UTC.
LOCAL_TIMEZONE = getenv(
    'LOCAL_TIMEZONE',
    'America/Los_Angeles'
)

# Date and time formatting
AMPLIFY_DATE_TIME_FORMAT = '%Y-%m-%d %H:%M'
# Amplify returns shift/response datetimes with seconds.
AMPLIFY_SHIFT_DATETIME_FORMAT = '%Y-%m-%d %H:%M:%S'
# How a date is written wherever one is stored or compared.
ISO_DATE_FORMAT = '%Y-%m-%d'
SIMPLE_DATE_FORMAT = '%A, %B %d %Y'
SIMPLE_TIME_FORMAT = '%H:%M'


def _number(
        var_name: str,
        default: str,
        kind: Callable[[str], Any],
        description: str
) -> Any:
    """ Return a numeric setting, or raise an error that names it.

        Args:
            var_name (str):
                Name of the environment variable to read.

            default (str):
                The default value, as text.  It is converted in the same
                way as a value from the environment.

            kind (Callable):
                'int' or 'float'.

            description (str):
                What that kind is called in the refusal.

        Raises:
            ConfigurationError:
                When the value cannot be read as that kind.

        Returns:
            value (Any):
                The number.
    """

    raw = getenv(var_name, default)

    try:
        return kind(raw)

    except (TypeError, ValueError) as error:
        raise ConfigurationError(
            f'{var_name} must be {description}, and is {raw!r}. It is '
            'read from the environment or the .env file at the '
            'repository root (see .env.example).'
        ) from error


def int_env(
        var_name: str,
        default: str
) -> int:
    """ Return a whole-number setting, or say which one is unusable.

        Raises an error that names the variable and its invalid value.

        Args:
            var_name (str):
                Name of the environment variable to read.

            default (str):
                The default value.

        Raises:
            ConfigurationError:
                When the value is not a whole number.

        Returns:
            value (int):
                The number.
    """

    return _number(
        var_name=var_name,
        default=default,
        kind=int,
        description='a whole number'
    )


def float_env(
        var_name: str,
        default: str
) -> float:
    """ Return a numeric setting, or raise an error that names it.

        Raises an error that names the variable and its invalid value.

        Args:
            var_name (str):
                Name of the environment variable to read.

            default (str):
                The default value.

        Raises:
            ConfigurationError:
                When the value is not a number.

        Returns:
            value (float):
                The number.
    """

    return _number(
        var_name=var_name,
        default=default,
        kind=float,
        description='a number'
    )


def _get_env_list(
        var_name: str,
        default: List[str]
) -> List[str]:
    """ Read a comma-separated environment variable as a list.

        Args:
            var_name (str):
                Name of the environment variable to read.

            default (List[str]):
                Value to return when the variable is unset.

        Returns:
            List[str]:
                The values, without surrounding spaces, or 'default'
                when the variable is not set.  The list is empty when
                the variable is blank.
    """

    raw_value = getenv(var_name)

    if raw_value is None:
        return default

    return [
        stripped
        for stripped in (item.strip() for item in raw_value.split(','))
        if stripped
    ]


# Path relative to this file
CURRENT_FILE_PATH = Path(__file__).parent
# 'app' directory path
APP_DIR_PATH = CURRENT_FILE_PATH.parent
# 'data' directory path
DATA_DIR_PATH = Path.joinpath(
    APP_DIR_PATH.parent,
    'data'
)
# 'models' directory path
MODELS_DIR_PATH = Path.joinpath(
    APP_DIR_PATH.parent,
    'models'
)

# The SQLite database file.
DATABASE_FILE = Path(
    getenv(
        'STAR_PASS_DATABASE_PATH',
        str(
            Path.joinpath(
                DATA_DIR_PATH,
                'star_pass.db'
            )
        )
    )
)
# The number of jobs that can run at the same time.  Other jobs are
# queued.  SQLite allows only one writer, so use one worker.
JOB_WORKERS = int_env(
    'STAR_PASS_JOB_WORKERS',
    '1'
)

# The number of seconds to wait for a database lock.
DATABASE_BUSY_TIMEOUT = float_env(
    'STAR_PASS_DATABASE_BUSY_TIMEOUT',
    '5'
)

# HTTP request configuration
BASE_HEADERS = {
    'Accept': 'application/json',
    'Content-Type': 'application/json'
}
BASE_AMPLIFY_URL = getenv(
    'BASE_AMPLIFY_URL',
    'https://api.galaxydigital.com/api'
)
BASE_GCAL_URL = getenv(
    'BASE_GCAL_URL',
    'https://www.googleapis.com/calendar/v3/calendars'
)
HTTP_TIMEOUT = int_env(
    'HTTP_TIMEOUT',
    '10'
)

# HTTP retry configuration
# Total retry attempts for transient failures.
HTTP_RETRY_TOTAL = int_env(
    'HTTP_RETRY_TOTAL',
    '3'
)
# Exponential backoff factor between retries, in seconds.
HTTP_RETRY_BACKOFF_FACTOR = float_env(
    'HTTP_RETRY_BACKOFF_FACTOR',
    '0.5'
)
# The status codes to retry.  urllib3 does not retry POST requests for
# these codes, which prevents duplicate shifts.  See
# 'Helpers._build_session'.
HTTP_RETRY_STATUS_FORCELIST = (429, 500, 502, 503, 504)

# Logging configuration
LOG_LEVEL = getenv(
    'LOG_LEVEL',
    'INFO'
)

# The minimum score (0-100) for a fuzzy match.  Used when a title does
# not include an alias.  A title with a lower score has no match.
FUZZY_MATCH_THRESHOLD = int_env(
    'FUZZY_MATCH_THRESHOLD',
    '80'
)

# Google Calendar values
BASE_GCAL_ENDPOINT = '/events'
GCAL_ORDER_BY = 'startTime'
GCAL_SHOW_DELETED = 'false'
GCAL_SINGLE_EVENTS = 'true'
# The time zone for window dates with no UTC offset.  Adjusts for
# Daylight Saving Time.
GCAL_TIMEZONE = getenv(
    'GCAL_TIMEZONE',
    LOCAL_TIMEZONE
)
GCAL_EVENTS_QUERY_STRINGS = _get_env_list(
    'GCAL_EVENTS_QUERY_STRINGS',
    ['']
)
GCAL_PRACTICES_QUERY_STRINGS = _get_env_list(
    'GCAL_PRACTICES_QUERY_STRINGS',
    ['officials', 'scrimmage']
)
BASE_GCAL_PARAMS = {
    'orderBy': GCAL_ORDER_BY,
    'q': '',
    'showDeleted': GCAL_SHOW_DELETED,
    'singleEvents': GCAL_SINGLE_EVENTS,
    'timeMin': '',
    'timeMax': '',
}
# The calendars' IDs.  **Do not add default values**, because they could
# be another organization's calendars.
#
# The API service checks for these values at startup.  The Slack summary
# does not need them.
GCAL_EVENTS_CAL_ID = getenv('GCAL_EVENTS_CAL_ID')
GCAL_PRACTICES_CAL_ID = getenv('GCAL_PRACTICES_CAL_ID')
# 'notes' is whether to store the descriptions of the calendar's events.
# Do not use the calendar's name to decide this.
GCAL_CALENDARS = {
    'events': {
        'gcal_id': GCAL_EVENTS_CAL_ID,
        'query_strings': GCAL_EVENTS_QUERY_STRINGS,
        'notes': True
    },
    'practices': {
        'gcal_id': GCAL_PRACTICES_CAL_ID,
        'query_strings': GCAL_PRACTICES_QUERY_STRINGS,
        'notes': False
    }
}

GCAL_PREFIX_FILTERS = (
    'canceled',
    'cancelled',
    'derby daze',
    'summer camp'
)

# The field for shifts in a request to Amplify.
SHIFTS_DICT_KEY_NAME = 'shifts'

# Amplify shift output formatting
VERBOSITY_LEVELS = (
    'basic',    # Shift name and number of new shifts
    'simple',   # Basic data plus shift dates and times
    'detailed'  # JSON data with headings
)

# Slack configuration
# Destination channel IDs (non-secret deployment config).  The bot
# token itself is a secret and is read in slack_notify.py, not here.
SLACK_CHANNEL_ID = getenv('SLACK_CHANNEL_ID')
SLACK_DEV_CHANNEL_ID = getenv('SLACK_DEV_CHANNEL_ID')
# Displayed when a Slack post is skipped in check mode (dry run).
SLACK_CHECK_MODE_MESSAGE = '\n** Slack Check Mode Run (no message sent) **'
# The text after a sign-up button's label.  Shows that the button opens
# a browser.  Use an empty value for no text.
#
# U+FE0E makes the arrow (U+2197) display as text, and not as an emoji.
# Use escape sequences, because U+FE0E is invisible.
SLACK_SIGN_UP_BUTTON_SUFFIX = getenv(
    'SLACK_SIGN_UP_BUTTON_SUFFIX',
    ' \u2197\ufe0e'
)
# The style of the sign-up buttons: 'primary', 'danger', or an empty
# value for the default style.
SLACK_SIGN_UP_BUTTON_STYLE = getenv(
    'SLACK_SIGN_UP_BUTTON_STYLE',
    'primary'
)
# Call to action shown above the sign-up buttons.
SLACK_SIGN_UP_PROMPT = getenv(
    'SLACK_SIGN_UP_PROMPT',
    "Sign up if you plan to attend and haven't already. Thanks!"
)
# Emoji for the summary's heading, as Slack shortcodes such as
# ':flamingo::zebra:'.  The default is none.
SLACK_SUMMARY_EMOJI = getenv(
    'SLACK_SUMMARY_EMOJI',
    ''
)
# Separates an event's name from a role in an opportunity's title. The
# summary uses it to group opportunities.
SLACK_TITLE_SEPARATOR = getenv(
    'SLACK_TITLE_SEPARATOR',
    ': '
)
# Comma-separated Amplify need IDs summarized when -N is not supplied.
SLACK_SUMMARY_NEED_IDS = _get_env_list(
    'SLACK_SUMMARY_NEED_IDS',
    []
)
# The number of days in a summary, including its first day.
SLACK_SUMMARY_DAYS = int_env(
    'SLACK_SUMMARY_DAYS',
    '1'
)
# The number of days from today to a summary's first day.  0 is today,
# and 1 is tomorrow.
SLACK_SUMMARY_START_IN_DAYS = int_env(
    'SLACK_SUMMARY_START_IN_DAYS',
    '0'
)

# Amplify responses (sign-ups)
# Public need-detail URL used for shift sign-up link buttons.
AMPLIFY_NEED_DETAIL_URL = getenv(
    'AMPLIFY_NEED_DETAIL_URL',
    'https://rosecityrollers.galaxydigital.com/need/detail/'
)
# The timeout in seconds for reading a page of responses, which takes
# longer than other requests.
AMPLIFY_RESPONSES_TIMEOUT = int_env(
    'AMPLIFY_RESPONSES_TIMEOUT',
    '90'
)
# The number of days of responses to read.  Amplify cannot filter
# responses by an opportunity's or a shift's date, so the summary
# filters them.
#
# Increase this value if shifts are created further ahead.
# 'AmplifyResponses' logs a warning when it may be too small.
AMPLIFY_RESPONSES_SINCE_DAYS = int_env(
    'AMPLIFY_RESPONSES_SINCE_DAYS',
    '90'
)
# Results per page for the responses read (the API maximum is 150).
AMPLIFY_RESPONSES_PER_PAGE = int_env(
    'AMPLIFY_RESPONSES_PER_PAGE',
    '150'
)
# Safety cap on the number of response pages read in one run.
AMPLIFY_RESPONSES_MAX_PAGES = int_env(
    'AMPLIFY_RESPONSES_MAX_PAGES',
    '80'
)
# Datetime format the API expects for the 'since_created' parameter.
AMPLIFY_RESPONSES_SINCE_FORMAT = '%Y-%m-%d %H:%M'
# The minimum number of days between the start of the responses and the
# oldest sign-up.  A smaller number logs a warning, because some
# sign-ups may be missing.
AMPLIFY_RESPONSES_MARGIN_WARN_DAYS = int_env(
    'AMPLIFY_RESPONSES_MARGIN_WARN_DAYS',
    '7'
)

# Amplify Shift lookup data model
SLACK_ROLE_LABELS_FILE_NAME = 'slack_role_labels.yml'
SLACK_ROLE_LABELS_FILE = Path.joinpath(
    MODELS_DIR_PATH,
    SLACK_ROLE_LABELS_FILE_NAME
)

SHIFTS_INFO_FILE_NAME = 'shift_info.yml'
SHIFTS_INFO_FILE = Path.joinpath(
    MODELS_DIR_PATH,
    SHIFTS_INFO_FILE_NAME
)

# The retention periods.  They limit how long volunteers' names and
# schedules are stored.  Never delete sent shifts, because they prevent
# duplicate shifts.

# The number of days to keep the log of a finished job.  The job is not
# deleted.
RETENTION_JOB_LOG_DAYS = int_env(
    'STAR_PASS_RETENTION_JOB_LOG_DAYS',
    '90'
)

# The number of days of inactivity before a run's old revisions are
# deleted.  The first and current revisions are never deleted.
RETENTION_REVISION_DAYS = int_env(
    'STAR_PASS_RETENTION_REVISION_DAYS',
    '90'
)

# The number of days to keep an unmatched title after its latest
# sighting.  A title is deleted sooner if the data model matches it. Use
# at least a year, because calendar events repeat annually.
RETENTION_UNMATCHED_TITLE_DAYS = int_env(
    'STAR_PASS_RETENTION_UNMATCHED_TITLE_DAYS',
    '365'
)

# The number of hours before an idempotency key with no response is
# deleted.  This must be longer than the longest write.
RETENTION_ABANDONED_KEY_HOURS = int_env(
    'STAR_PASS_RETENTION_ABANDONED_KEY_HOURS',
    '24'
)

# The number of hours between checks for data to delete.
RETENTION_SWEEP_HOURS = float_env(
    'STAR_PASS_RETENTION_SWEEP_HOURS',
    '24'
)
