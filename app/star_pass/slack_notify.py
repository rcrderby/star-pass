#!/usr/local/bin/python3
""" Create and post Slack messages.

    Creates Block Kit messages and posts them to Slack. With
    'check_mode', displays the message and does not post it.
"""

# Imports - Python Standard Library
from os import getenv
from typing import Any, Dict, List, Optional, Tuple

# Imports - Third-Party
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

# Imports - Local
from . import _defaults
from ._helpers import Helpers, load_env_file
from ._logging import get_logger
from . import _models
from ._reporting import Reporter

# Load environment variables
load_env_file()

# Constants
# The Slack bot token. Read it only from the environment.
SLACK_BOT_TOKEN = getenv(
    key='SLACK_BOT_TOKEN'
)

# Deployment configuration
SLACK_CHANNEL_ID = _defaults.SLACK_CHANNEL_ID
SLACK_DEV_CHANNEL_ID = _defaults.SLACK_DEV_CHANNEL_ID
SLACK_SIGN_UP_BUTTON_STYLE = _defaults.SLACK_SIGN_UP_BUTTON_STYLE
SLACK_SIGN_UP_BUTTON_SUFFIX = _defaults.SLACK_SIGN_UP_BUTTON_SUFFIX
SLACK_SIGN_UP_PROMPT = _defaults.SLACK_SIGN_UP_PROMPT
SLACK_SUMMARY_EMOJI = _defaults.SLACK_SUMMARY_EMOJI
TITLE_SEPARATOR = _defaults.SLACK_TITLE_SEPARATOR

# Slack's maximum number of characters in a button's text.
BUTTON_TEXT_LIMIT = 75


# Module logger
logger = get_logger(__name__)


def _split_title(
        title: str
) -> Tuple[str, str]:
    """ Return the event and the role in an opportunity's title.

        Titles can include an event and a role, such as 'Adult
        Scrimmages: Skating Officials'. The summary groups roles by
        event. A title with no separator is its own group.

        Args:
            title (str):
                The opportunity's title.

        Returns:
            parts (Tuple[str, str]):
                The event's name and the role. Both are the full title
                if it has no separator.
    """

    event, separator, role = title.partition(TITLE_SEPARATOR)

    if not separator or not role.strip():
        return (title, title)

    return (event.strip(), role.strip())


def _short_role(
        role: str
) -> str:
    """ Return a role's short label from the role label model.

        Slack shortens long button text. A role that is not in the
        model uses its full text.

        Args:
            role (str):
                The role, exactly as it is in the opportunity's title.

        Returns:
            label (str):
                The short label, or the role if it does not have one.
    """

    return _models.get_slack_role_labels().get(role, role)


def _build_rows(
        needs: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """ Return a row for each event and time.

        Each row is an event at one time, with the number of sign-ups
        for each role.

        Ordered by start time, and then by the order of 'needs'.

        Args:
            needs (List[Dict[str, Any]]):
                The summary's opportunities, each with a 'title' and
                'shifts'. See 'amplify_responses.build_summary'.

        Returns:
            rows (List[Dict[str, Any]]):
                A row for each event and time, with 'event', 'when',
                'day', 'sort_key', and 'entries'. Each entry has a
                label and a count, in the order of 'needs'.
    """

    rows: Dict[Any, Dict[str, Any]] = {}
    event_order: Dict[str, int] = {}

    for need in needs:
        event, role = _split_title(title=need.get('title', 'Shifts'))
        event_order.setdefault(event, len(event_order))

        for shift in need.get('shifts', []):
            sort_key = shift.get('sort_key', '')
            row = rows.setdefault(
                (sort_key, event),
                {
                    'event': event,
                    'when': shift.get('when', 'Time TBD'),
                    'day': shift.get('day', ''),
                    'sort_key': sort_key,
                    'entries': []
                }
            )
            row['entries'].append(
                {
                    'label': role,
                    'filled': shift.get('filled', 0)
                }
            )

    return sorted(
        rows.values(),
        key=lambda row: (row['sort_key'], event_order[row['event']])
    )


def _group_rows_by_day(
        rows: List[Dict[str, Any]]
) -> List[Dict[str, Any]]:
    """ Group the rows by date, and keep their order.

        Args:
            rows (List[Dict[str, Any]]):
                The rows, in order, from '_build_rows'.

        Returns:
            days (List[Dict[str, Any]]):
                An entry for each date, with its 'day' and 'rows'.
    """

    days: Dict[str, Dict[str, Any]] = {}

    for row in rows:
        day = days.setdefault(
            row['day'],
            {'day': row['day'], 'rows': []}
        )
        day['rows'].append(row)

    return list(days.values())


def _format_count(
        entry: Dict[str, Any],
        event: str
) -> str:
    """ Return the text for a role's number of sign-ups.

        Args:
            entry (Dict[str, Any]):
                An entry from a row, with a 'label' and a 'filled'
                count.

            event (str):
                The event's name.

        Returns:
            count (str):
                The count and label. Uses any short label from the
                model, and the singular form for 1.
    """

    filled = entry['filled']
    label = entry['label']

    if label == event:
        # A title with no separator does not have a role, so use the
        # default label.
        label = _models.get_slack_default_role_label()
    else:
        label = _short_role(role=label)

    # Shorten the label before making it singular, such as '1 x SO'.
    #
    # Do not change a label that ends in 'ss'. Add any irregular
    # plurals to the role label model.
    if filled == 1 and label.endswith('s') and not label.endswith('ss'):
        label = label[:-1]

    return f'{filled} x {label}'


def _bold(
        text: str
) -> Dict[str, Any]:
    """ Return bold 'rich_text' text.

        Args:
            text (str):
                The text.

        Returns:
            element (Dict[str, Any]):
                A bold 'rich_text' text element.
    """

    return {
        'type': 'text',
        'text': text,
        'style': {'bold': True}
    }


def _build_day_elements(
        day: Dict[str, Any],
        show_heading: bool
) -> List[Dict[str, Any]]:
    """ Return the 'rich_text' elements for a date's rows.

        Use styled text, and not 'mrkdwn'. Slack can read the colons in
        a time range as an emoji, which breaks the bold text.

        Args:
            day (Dict[str, Any]):
                A 'day' and its 'rows', from '_group_rows_by_day'.

            show_heading (bool):
                Whether to include the date. A summary of one day does
                not need it.

        Returns:
            elements (List[Dict[str, Any]]):
                The day's rows. Each has the event and time in bold,
                and a line for each role.
    """

    elements: List[Dict[str, Any]] = []

    if show_heading is True and day['day']:
        elements.append(_bold(text=day['day']))
        elements.append({'type': 'text', 'text': '\n\n'})

    last_row = len(day['rows']) - 1
    for index, row in enumerate(day['rows']):
        counts = '\n'.join(
            _format_count(entry=entry, event=row['event'])
            for entry in row['entries']
        )
        # Add a blank line between rows, but not after the last one.
        gap = '\n\n' if index < last_row else ''
        elements.append(_bold(text=f'{row["event"]} {row["when"]}'))
        elements.append({'type': 'text', 'text': f'\n{counts}{gap}'})

    return elements


def _build_summary_elements(
        days: List[Dict[str, Any]],
        show_headings: bool
) -> List[Dict[str, Any]]:
    """ Return the 'rich_text' elements for every date.

        Uses one block for all of the days, to control the space between
        them.

        Args:
            days (List[Dict[str, Any]]):
                The dates, in order, from '_group_rows_by_day'.

            show_headings (bool):
                Whether to show a heading for each date.

        Returns:
            elements (List[Dict[str, Any]]):
                The days, in order, with extra space between them.
    """

    elements: List[Dict[str, Any]] = []

    for day in days:
        day_elements = _build_day_elements(
            day=day,
            show_heading=show_headings
        )
        if not day_elements:
            continue

        if elements:
            # Use two blank lines between days, and one between rows.
            elements.append({'type': 'text', 'text': '\n\n\n'})

        elements.extend(day_elements)

    return elements


def _event_position(
        need: Dict[str, Any],
        rows: List[Dict[str, Any]]
) -> int:
    """ Return the position of an event's first row.

        Args:
            need (Dict[str, Any]):
                An opportunity from a summary, with a 'title'.

            rows (List[Dict[str, Any]]):
                The rows, in order, from '_build_rows'.

        Returns:
            position (int):
                The position of the event's first row, or the number of
                rows if it has none.
    """

    event, _role = _split_title(title=need.get('title', 'Shifts'))

    for index, row in enumerate(rows):
        if row['event'] == event:
            return index

    return len(rows)


def _button_text(
        title: str
) -> str:
    """ Return the text for a sign-up button.

        Uses the short role, because Slack shortens long button text.
        Adds the suffix, which shows that the button opens a browser.

        Do not use an emoji shortcode for the suffix, because it takes
        too much space in the button.

        Args:
            title (str):
                The opportunity's title.

        Returns:
            text (str):
                The title and suffix, up to Slack's limit of 75
                characters.
    """

    event, role = _split_title(title=title)

    # A title with no role does not need to be shortened.
    if role == title:
        label = title
    else:
        label = f'{event}{TITLE_SEPARATOR}{_short_role(role=role)}'

    # Shorten the label, and not the suffix.
    room = BUTTON_TEXT_LIMIT - len(SLACK_SIGN_UP_BUTTON_SUFFIX)

    return f'{label[:room].rstrip()}{SLACK_SIGN_UP_BUTTON_SUFFIX}'


def _heading_text(
        title: str
) -> str:
    """ Return the header text, with any configured emoji.

        Args:
            title (str):
                The message title.

        Returns:
            text (str):
                The title, with 'SLACK_SUMMARY_EMOJI' on each side if it
                is set.
    """

    if not SLACK_SUMMARY_EMOJI:
        return title

    return f'{SLACK_SUMMARY_EMOJI} {title} {SLACK_SUMMARY_EMOJI}'


def build_summary_blocks(
        summary: Dict[str, Any]
) -> List[Dict[str, Any]]:
    """ Convert a sign-up summary to Slack Block Kit blocks.

        Groups shifts by event, with a line for each time and a button
        for each opportunity. Each button has its own 'actions' block,
        so that Slack does not put several on one line.

        Args:
            summary (Dict[str, Any]):
                The summary, which has these keys:

                    title (str):
                        Message heading.

                    as_of (str, optional):
                        When the data was read, to show in the message.

                    needs (List[Dict], optional):
                        The opportunities, each with a 'title',
                        'signup_url', and 'shifts'. See
                        'amplify_responses.build_summary'.

        Returns:
            blocks (List[Dict[str, Any]]):
                The Block Kit blocks.
    """

    # The header, with the message title
    blocks: List[Dict[str, Any]] = [
        {
            'type': 'header',
            'text': {
                'type': 'plain_text',
                'text': _heading_text(
                    title=summary.get('title', 'star-pass update')
                ),
                'emoji': True
            }
        }
    ]

    # When the data was read, if available
    as_of = summary.get('as_of')
    if as_of:
        blocks.append(
            {
                'type': 'context',
                'elements': [
                    {
                        'type': 'mrkdwn',
                        'text': f'As of {as_of}'
                    }
                ]
            }
        )

    # The line between the header and the shifts
    blocks.append({'type': 'divider'})

    needs = summary.get('needs', [])
    rows = _build_rows(needs=needs)

    # Use one block for the list, because a Slack message can have only
    # 50 blocks. This also controls the space between days.
    summary_elements = _build_summary_elements(
        days=_group_rows_by_day(rows=rows),
        show_headings=summary.get('multi_day', False)
    )
    if summary_elements:
        blocks.append(
            {
                'type': 'rich_text',
                'elements': [
                    {
                        'type': 'rich_text_section',
                        'elements': summary_elements
                    }
                ]
            }
        )

    # Put the buttons in the same order as the events.
    ordered_needs = sorted(
        needs,
        key=lambda need: _event_position(
            need=need,
            rows=rows
        )
    )

    # Add a heading, and a button for each opportunity. Each
    # 'action_id' must be unique, so it includes an index.
    if needs:
        blocks.append(
            {
                'type': 'section',
                'text': {
                    'type': 'mrkdwn',
                    'text': SLACK_SIGN_UP_PROMPT
                }
            }
        )

    for index, need in enumerate(ordered_needs):
        signup_url = need.get('signup_url')
        if not signup_url:
            continue

        button: Dict[str, Any] = {
            'type': 'button',
            'text': {
                'type': 'plain_text',
                'text': _button_text(title=need.get('title', 'Sign up')),
                'emoji': True
            },
            'url': signup_url,
            'action_id': f'signup_{index}'
        }

        # Slack does not allow an empty style. Do not include it.
        if SLACK_SIGN_UP_BUTTON_STYLE:
            button['style'] = SLACK_SIGN_UP_BUTTON_STYLE

        blocks.append(
            {
                'type': 'actions',
                'elements': [button]
            }
        )

    return blocks


def _summary_fallback_text(
        summary: Dict[str, Any]
) -> str:
    """ Return the plain text version of a summary.

        Slack uses this text for notifications and accessibility.

        Args:
            summary (Dict[str, Any]):
                The summary. See 'build_summary_blocks'.

        Returns:
            text (str):
                A short, plain text version of the message.
    """

    title = summary.get('title', 'star-pass update')
    count = sum(
        len(need.get('shifts', []))
        for need in summary.get('needs', [])
    )

    shifts = 'shift' if count == 1 else 'shifts'

    return f'{title} - {count} {shifts}'


class SlackNotifier:
    """ Post messages with the Slack API. """

    def __init__(
            self,
            channel: Optional[str] = None,
            check_mode: bool = True,
            token: Optional[str] = None,
            client: Optional[WebClient] = None,
            reporter: Optional[Reporter] = None
    ) -> None:
        """ Class initialization method.

            Args:
                channel (str, optional):
                    The channel's ID. Defaults to 'SLACK_CHANNEL_ID'.

                check_mode (bool, optional):
                    Whether to display messages and not post them.
                    Defaults to True.

                token (str, optional):
                    The Slack bot token. Defaults to 'SLACK_BOT_TOKEN'.

                client (WebClient, optional):
                    The Slack client. Defaults to a new client that
                    uses 'token'. Tests supply their own client.

                reporter (Reporter, optional):
                    Receives progress events. Defaults to None, which
                    ignores them.

            Returns:
                None.
        """

        # Initialize helper methods
        self.helpers = Helpers()

        # The default reporter does nothing.
        self.reporter = reporter if reporter is not None else Reporter()

        # Set 'check_mode'
        if isinstance(check_mode, bool) is True:
            self.check_mode = check_mode
        else:
            self.check_mode = self.helpers.convert_to_bool(check_mode)

        # Set the token and the channel
        self.token = token if token is not None else SLACK_BOT_TOKEN
        self.channel = channel if channel is not None else SLACK_CHANNEL_ID

        # Creating a client does not send a request, so it does not need
        # check mode or a token.
        if client is not None:
            self.client = client
        else:
            self.client = WebClient(token=self.token)

        return None

    def post(
            self,
            blocks: List[Dict[str, Any]],
            channel: Optional[str] = None,
            text: Optional[str] = None
    ) -> Optional[Any]:
        """ Post Block Kit blocks to a Slack channel.

            Args:
                blocks (List[Dict[str, Any]]):
                    The Block Kit blocks to post.

                channel (str, optional):
                    The channel's ID. Defaults to the notifier's
                    channel.

                text (str, optional):
                    The text for notifications and accessibility.

            Raises:
                ValueError:
                    If there is no channel, or no token for a live post.

                slack_sdk.errors.SlackApiError:
                    If the Slack Web API returns an error.

            Returns:
                response (Any | None):
                    The response from Slack, or None in check mode.
        """

        # Choose the channel
        target = channel if channel is not None else self.channel

        # Every mode requires a channel
        if not target:
            message = (
                'No Slack channel. Set SLACK_CHANNEL_ID or use '
                '-k/--slack-channel.'
            )
            logger.error(message)
            raise ValueError(message)

        # In check mode, report the blocks without posting them
        if self.check_mode is True:
            self.reporter.slack_dry_run(payload=blocks)
            message = f'Slack check mode: skipped posting to {target}'
            logger.info(message)
            return None

        # Posting a message requires a bot token
        if not self.token:
            message = (
                'SLACK_BOT_TOKEN is not set. Set it to post to Slack.'
            )
            logger.error(message)
            raise ValueError(message)

        # Post the message, and raise any Slack API errors
        try:
            response = self.client.chat_postMessage(
                channel=target,
                blocks=blocks,
                text=text or 'star-pass update'
            )
        except SlackApiError as error:
            # Always redact the error before logging it, because it can
            # include the bot token.
            detail = self.helpers.redact_secrets(error)
            message = f'Slack API error posting to {target}: {detail}'
            logger.error(message)
            raise

        message = f'Posted Slack message to {target}'
        logger.info(message)

        return response

    def post_summary(
            self,
            summary: Dict[str, Any],
            channel: Optional[str] = None
    ) -> Optional[Any]:
        """ Create a summary message and post it.

            Args:
                summary (Dict[str, Any]):
                    The summary. See 'build_summary_blocks'.

                channel (str, optional):
                    The channel's ID. Defaults to the notifier's
                    channel.

            Returns:
                response (Any | None):
                    Slack's response, or None if the summary is empty or
                    'check_mode' is on.
        """

        # Do not post an empty summary. This is not an error. Check
        # mode also skips it, to match a live post.
        if not summary.get('needs'):
            message = (
                'No shifts fall in the summary\'s dates. The summary '
                'was not posted to Slack.'
            )
            logger.info(message)
            self.reporter.summary_skipped()
            return None

        # Create the message from the summary
        blocks = build_summary_blocks(summary=summary)
        text = _summary_fallback_text(summary=summary)

        return self.post(
            blocks=blocks,
            channel=channel,
            text=text
        )
