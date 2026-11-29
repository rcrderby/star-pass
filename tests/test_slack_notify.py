""" Tests for star_pass.slack_notify.

    The client is a Mock, so there are no live requests. The check mode
    tests check that no message is sent.
"""
# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=redefined-outer-name

# Imports - Python Standard Library
from unittest.mock import Mock

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass import _models, slack_notify
from star_pass._reporting import Reporter
from star_pass.slack_notify import (
    SlackNotifier,
    build_summary_blocks,
    _build_rows,
    _build_day_elements,
    _format_count,
    _short_role,
    _group_rows_by_day,
    _split_title,
)

# A test token for posting messages. Bandit reports string literals
# used as tokens (B105 and B106), so use a variable with another name.
FAKE_XOXB = 'xoxb-test'


@pytest.fixture
def summary() -> dict:
    # Two events with four opportunities. The adult event has two time
    # slots, one after the other.
    def _need(title, url, slots):
        return {
            'title': title,
            'signup_url': url,
            'shifts': [
                {
                    'when': when,
                    'day': 'Wednesday, December 17',
                    'sort_key': sort_key,
                    'filled': filled
                }
                for when, sort_key, filled in slots
            ]
        }

    adult = [
        ('7:00-8:00 p.m.', '2025-12-17 19:00:00', 1),
        ('8:00-9:00 p.m.', '2025-12-17 20:00:00', 1),
    ]
    adult_skating = [
        ('7:00-8:00 p.m.', '2025-12-17 19:00:00', 4),
        ('8:00-9:00 p.m.', '2025-12-17 20:00:00', 3),
    ]

    return {
        'title': 'Shift sign-ups for Wednesday, December 17 2025',
        'as_of': '4:50 p.m. on Wednesday, December 17 2025',
        'multi_day': False,
        'needs': [
            _need(
                'Adult Scrimmages: Non-Skating Officials',
                'https://example.org/need/1',
                adult
            ),
            _need(
                'Adult Scrimmages: Skating Officials',
                'https://example.org/need/2',
                adult_skating
            ),
            _need(
                'Juniors Scrimmages: Non-Skating Officials',
                'https://example.org/need/3',
                [('6:00-7:00 p.m.', '2025-12-17 18:00:00', 4)]
            ),
            _need(
                'Juniors Scrimmages: Skating Officials',
                'https://example.org/need/4',
                [('6:00-7:00 p.m.', '2025-12-17 18:00:00', 6)]
            ),
        ]
    }


class RecordingReporter(Reporter):
    """ Record each event. """

    def __init__(self) -> None:
        self.dry_runs = []
        self.skipped = False

    def slack_dry_run(self, payload) -> None:
        self.dry_runs.append(payload)

    def summary_skipped(self) -> None:
        self.skipped = True


class TestSplitTitle:
    def test_default_separator_matches_amplify_titles(self):
        # The titles are similar to 'Adult Scrimmages: Skating
        # Officials'.
        assert slack_notify.TITLE_SEPARATOR == ': '

    def test_splits_on_the_separator(self):
        event, role = _split_title('Adult Scrimmages: Skating Officials')
        assert event == 'Adult Scrimmages'
        assert role == 'Skating Officials'

    def test_title_without_a_separator_is_its_own_group(self):
        # There is no role to remove, so use the full title for both.
        event, role = _split_title('Bout Day Volunteers')
        assert event == 'Bout Day Volunteers'
        assert role == 'Bout Day Volunteers'

    def test_empty_role_falls_back_to_the_full_title(self):
        event, role = _split_title('Trailing Separator: ')
        assert event == 'Trailing Separator: '
        assert role == 'Trailing Separator: '

    def test_only_the_first_separator_splits(self):
        event, role = _split_title('Adult: Skating: Crew Chief')
        assert event == 'Adult'
        assert role == 'Skating: Crew Chief'


class TestBuildRows:
    def test_orders_rows_by_start_time(self, summary):
        rows = _build_rows(summary['needs'])
        # The junior event is first, because it starts first.
        assert [(row['event'], row['when']) for row in rows] == [
            ('Juniors Scrimmages', '6:00-7:00 p.m.'),
            ('Adult Scrimmages', '7:00-8:00 p.m.'),
            ('Adult Scrimmages', '8:00-9:00 p.m.')
        ]

    def test_merges_roles_staffing_the_same_slot(self, summary):
        rows = _build_rows(summary['needs'])
        # The junior event's row has both roles' counts, in the order of
        # their opportunities.
        assert [
            (entry['label'], entry['filled'])
            for entry in rows[0]['entries']
        ] == [
            ('Non-Skating Officials', 4),
            ('Skating Officials', 6)
        ]

    def test_same_time_events_follow_the_need_order(self):
        # If events start at the same time, use the order of the need
        # IDs.
        def _need(title, filled):
            return {
                'title': title,
                'signup_url': 'https://example.org/need/1',
                'shifts': [
                    {
                        'when': '6:00-7:00 p.m.',
                        'day': 'Wednesday, December 17',
                        'sort_key': '2025-12-17 18:00:00',
                        'filled': filled
                    }
                ]
            }

        rows = _build_rows(
            [
                _need('Adult Scrimmages: Skating Officials', 1),
                _need('Juniors Scrimmages: Skating Officials', 2)
            ]
        )
        assert [row['event'] for row in rows] == [
            'Adult Scrimmages',
            'Juniors Scrimmages'
        ]

        reversed_rows = _build_rows(
            [
                _need('Juniors Scrimmages: Skating Officials', 2),
                _need('Adult Scrimmages: Skating Officials', 1)
            ]
        )
        assert [row['event'] for row in reversed_rows] == [
            'Juniors Scrimmages',
            'Adult Scrimmages'
        ]

    def test_handles_no_needs(self):
        assert not _build_rows([])


class TestGroupRowsByDay:
    def test_collects_rows_into_days_in_order(self):
        rows = [
            {'day': 'Wednesday, December 17', 'event': 'A', 'sort_key': '1'},
            {'day': 'Wednesday, December 17', 'event': 'B', 'sort_key': '2'},
            {'day': 'Thursday, December 18', 'event': 'C', 'sort_key': '3'},
        ]
        days = _group_rows_by_day(rows)

        assert [day['day'] for day in days] == [
            'Wednesday, December 17',
            'Thursday, December 18'
        ]
        assert len(days[0]['rows']) == 2
        assert len(days[1]['rows']) == 1


class TestShortRole:
    def test_shortens_a_mapped_role(self):
        assert _short_role('Skating Officials') == 'SOs'

    def test_leaves_an_unmapped_role_alone(self):
        # The model has only the roles that need shorter names.
        assert _short_role('Announcers') == 'Announcers'

    def test_matching_is_exact(self):
        # A role must match a key exactly, including its case.
        assert _short_role('skating officials') == 'skating officials'
        assert _short_role('Skating Official') == 'Skating Official'

    def test_the_shipped_model_covers_both_official_roles(self):
        assert _models.get_slack_role_labels() == {
            'Skating Officials': 'SOs',
            'Non-Skating Officials': 'NSOs'
        }


class TestFormatCount:
    def test_shortens_a_mapped_role(self):
        # The model shortens the role's name.
        entry = {'label': 'Skating Officials', 'filled': 2}
        assert _format_count(entry, 'Adult Scrimmages') == '2 x SOs'

    def test_singular_at_exactly_one(self):
        # Shorten the role before making it singular, to get '1 x SO'.
        entry = {'label': 'Skating Officials', 'filled': 1}
        assert _format_count(entry, 'Adult Scrimmages') == '1 x SO'

    def test_singular_of_the_other_mapped_role(self):
        entry = {'label': 'Non-Skating Officials', 'filled': 1}
        assert _format_count(entry, 'Adult Scrimmages') == '1 x NSO'

    def test_plural_at_any_other_count(self):
        for filled in (0, 2, 11):
            entry = {'label': 'Non-Skating Officials', 'filled': filled}
            assert _format_count(entry, 'Adult Scrimmages') == (
                f'{filled} x NSOs'
            )

    def test_an_unmapped_role_keeps_its_full_text(self):
        entry = {'label': 'Announcers', 'filled': 2}
        assert _format_count(entry, 'Bout Day') == '2 x Announcers'

    def test_double_s_endings_are_left_alone(self):
        entry = {'label': 'Class', 'filled': 1}
        assert _format_count(entry, 'Event') == '1 x Class'

    def test_label_without_a_plural_is_unchanged(self):
        entry = {'label': 'Crew Chief', 'filled': 1}
        assert _format_count(entry, 'Event') == '1 x Crew Chief'

    def test_a_title_with_no_role_uses_the_default_label(self):
        # "Officials Practice" has no role, so use a general name.
        entry = {'label': 'Officials Practice', 'filled': 2}
        assert _format_count(entry, 'Officials Practice') == (
            '2 x Officials'
        )

    def test_the_default_label_is_singular_at_one(self):
        entry = {'label': 'Officials Practice', 'filled': 1}
        assert _format_count(entry, 'Officials Practice') == '1 x Official'


def _day_elements(summary, show_heading=False):
    rows = _build_rows(summary['needs'])
    day = _group_rows_by_day(rows)[0]
    return _build_day_elements(day, show_heading=show_heading)


def _flatten(elements):
    return ''.join(element['text'] for element in elements)


def _rich_text_blocks(blocks):
    return [
        block['elements'][0]['elements']
        for block in blocks if block['type'] == 'rich_text'
    ]


class TestBuildDayElements:
    def test_row_heading_joins_event_and_time(self, summary):
        elements = _day_elements(summary)

        assert elements[0] == {
            'type': 'text',
            'text': 'Juniors Scrimmages 6:00-7:00 p.m.',
            'style': {'bold': True}
        }

    def test_the_time_is_styled_not_marked_up(self, summary):
        # Slack reads the text between two colons as an emoji, so
        # Markdown cannot make a time range bold.
        elements = _day_elements(summary, show_heading=True)
        text = _flatten(elements)

        assert '*' not in text
        assert any(
            element.get('style', {}).get('bold') and ':' in element['text']
            for element in elements
        )

    def test_omits_the_date_heading_for_a_single_day(self, summary):
        assert 'December 17' not in _flatten(_day_elements(summary))

    def test_leads_with_the_date_heading_when_asked(self, summary):
        elements = _day_elements(summary, show_heading=True)

        assert elements[0] == {
            'type': 'text',
            'text': 'Wednesday, December 17',
            'style': {'bold': True}
        }

    def test_one_line_per_role_beneath_the_heading(self, summary):
        assert _flatten(_day_elements(summary)) == (
            'Juniors Scrimmages 6:00-7:00 p.m.\n'
            '4 x NSOs\n'
            '6 x SOs\n\n'
            'Adult Scrimmages 7:00-8:00 p.m.\n'
            '1 x NSO\n'
            '4 x SOs\n\n'
            'Adult Scrimmages 8:00-9:00 p.m.\n'
            '1 x NSO\n'
            '3 x SOs'
        )

    def test_every_row_heading_is_bold(self, summary):
        elements = _day_elements(summary)
        headings = [
            element['text'] for element in elements
            if element.get('style', {}).get('bold')
        ]

        assert headings == [
            'Juniors Scrimmages 6:00-7:00 p.m.',
            'Adult Scrimmages 7:00-8:00 p.m.',
            'Adult Scrimmages 8:00-9:00 p.m.'
        ]


class TestBuildSummaryBlocks:
    def test_header_context_and_divider(self, summary):
        blocks = build_summary_blocks(summary)
        assert blocks[0]['type'] == 'header'
        assert blocks[0]['text']['text'] == (
            'Shift sign-ups for Wednesday, December 17 2025'
        )
        assert blocks[1]['type'] == 'context'
        assert '4:50 p.m.' in blocks[1]['elements'][0]['text']
        assert blocks[2] == {'type': 'divider'}

    def test_one_shift_block_plus_the_prompt(self, summary):
        blocks = build_summary_blocks(summary)
        rich_text = _rich_text_blocks(blocks)
        sections = [b for b in blocks if b['type'] == 'section']

        # Use one block for every shift, because a message can have only
        # 50 blocks. The sign-up text is the only section.
        assert len(rich_text) == 1
        assert len(sections) == 1
        assert 'Juniors Scrimmages 6:00-7:00 p.m.' in _flatten(rich_text[0])

    def test_a_multi_day_summary_shares_one_block(self, summary):
        summary['multi_day'] = True
        summary['needs'][0]['shifts'][0]['day'] = 'Thursday, December 18'
        summary['needs'][0]['shifts'][0]['sort_key'] = '2025-12-18 19:00:00'

        rich_text = _rich_text_blocks(build_summary_blocks(summary))
        text = _flatten(rich_text[0])

        # Use one block for both days, to set the space between them.
        assert len(rich_text) == 1
        assert text.startswith('Wednesday, December 17')
        assert 'Thursday, December 18' in text

    def test_a_new_day_is_set_apart_more_than_a_row(self, summary):
        summary['multi_day'] = True
        summary['needs'][0]['shifts'][0]['day'] = 'Thursday, December 18'
        summary['needs'][0]['shifts'][0]['sort_key'] = '2025-12-18 19:00:00'

        text = _flatten(_rich_text_blocks(build_summary_blocks(summary))[0])
        before_day, _, _ = text.partition('Thursday, December 18')

        # This has more space than the '\n\n' between a day's rows.
        assert before_day.endswith('\n\n\n')

    def test_one_button_per_need_each_on_its_own_row(self, summary):
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']
        # Use one block for each button, so that the buttons are not
        # wrapped.
        assert len(actions) == 4
        assert all(len(block['elements']) == 1 for block in actions)

    def test_buttons_carry_the_full_title_and_url(self, summary):
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']
        button = actions[0]['elements'][0]

        # The buttons and the sections have the same order.
        assert button['text']['text'] == (
            'Juniors Scrimmages: NSOs \u2197\ufe0e'
        )
        assert button['url'] == 'https://example.org/need/3'
        # Slack requires a different action_id for each button in a
        # message.
        ids = [block['elements'][0]['action_id'] for block in actions]
        assert len(set(ids)) == 4

    def test_button_order_matches_the_section_order(self, summary):
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']

        assert [
            block['elements'][0]['text']['text'] for block in actions
        ] == [
            'Juniors Scrimmages: NSOs \u2197\ufe0e',
            'Juniors Scrimmages: SOs \u2197\ufe0e',
            'Adult Scrimmages: NSOs \u2197\ufe0e',
            'Adult Scrimmages: SOs \u2197\ufe0e'
        ]

    def test_buttons_appear_after_every_section(self, summary):
        blocks = build_summary_blocks(summary)
        types = [block['type'] for block in blocks]
        assert types.index('actions') > max(
            index for index, kind in enumerate(types) if kind == 'section'
        )

    def test_long_button_text_is_trimmed(self):
        long_title = 'A' * 100
        blocks = build_summary_blocks(
            {
                'title': 'Long',
                'needs': [
                    {
                        'title': long_title,
                        'signup_url': 'https://example.org/need/1',
                        'shifts': []
                    }
                ]
            }
        )
        button = [
            b for b in blocks if b['type'] == 'actions'
        ][0]['elements'][0]
        text = button['text']['text']

        assert len(text) == 75
        # Shorten the title, and keep the arrow.
        assert text.endswith('\u2197\ufe0e')

    def test_the_default_arrow_asks_for_the_text_glyph(self):
        # Without its variation selector, U+2197 is shown as an emoji.
        assert slack_notify.SLACK_SIGN_UP_BUTTON_SUFFIX == ' \u2197\ufe0e'

    def test_buttons_carry_the_configured_style(self, summary):
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']

        assert all(
            block['elements'][0]['style'] == 'primary'
            for block in actions
        )

    def test_an_empty_style_leaves_the_key_off(self, summary, monkeypatch):
        # Slack does not accept an empty 'style', so do not include it.
        monkeypatch.setattr(slack_notify, 'SLACK_SIGN_UP_BUTTON_STYLE', '')
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']

        assert all(
            'style' not in block['elements'][0] for block in actions
        )

    def test_the_suffix_can_be_turned_off(self, summary, monkeypatch):
        # Use an empty value for no arrow.
        monkeypatch.setattr(
            slack_notify, 'SLACK_SIGN_UP_BUTTON_SUFFIX', ''
        )
        blocks = build_summary_blocks(summary)
        button = [
            b for b in blocks if b['type'] == 'actions'
        ][0]['elements'][0]

        assert button['text']['text'] == 'Juniors Scrimmages: NSOs'

    def test_buttons_shorten_the_role(self, summary):
        # Slack shortens long button text, so use the short title.
        blocks = build_summary_blocks(summary)
        actions = [b for b in blocks if b['type'] == 'actions']

        assert all(
            len(block['elements'][0]['text']['text']) < 30
            for block in actions
        )

    def test_no_button_without_a_signup_url(self):
        blocks = build_summary_blocks(
            {
                'title': 'No Link',
                'needs': [{'title': 'Orphan', 'shifts': []}]
            }
        )
        assert all(block['type'] != 'actions' for block in blocks)

    def test_omits_context_without_as_of(self):
        blocks = build_summary_blocks({'title': 'No Timestamp'})
        assert all(b['type'] != 'context' for b in blocks)

    def test_no_prompt_without_needs(self):
        blocks = build_summary_blocks({'title': 'Nothing'})
        assert all(block['type'] != 'section' for block in blocks)


class TestSlackNotifierPost:
    def test_check_mode_does_not_post(self):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=True,
            client=client
        )
        result = notifier.post(blocks=[{'type': 'divider'}])
        assert result is None
        client.chat_postMessage.assert_not_called()

    def test_live_post_calls_client(self):
        client = Mock()
        client.chat_postMessage.return_value = {'ok': True}
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )
        blocks = [{'type': 'divider'}]
        result = notifier.post(blocks=blocks, text='hello')
        assert result == {'ok': True}
        client.chat_postMessage.assert_called_once_with(
            channel='C123',
            blocks=blocks,
            text='hello'
        )

    def test_channel_argument_overrides_default(self):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )
        notifier.post(blocks=[], channel='C999')
        _, kwargs = client.chat_postMessage.call_args
        assert kwargs['channel'] == 'C999'

    def test_missing_channel_raises(self):
        notifier = SlackNotifier(
            channel=None,
            check_mode=True,
            client=Mock()
        )
        # These tests do not set SLACK_CHANNEL_ID, so the channel is
        # None.
        notifier.channel = None
        with pytest.raises(ValueError):
            notifier.post(blocks=[])

    def test_live_post_without_token_raises(self):
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=Mock()
        )
        # Remove the token before posting.
        notifier.token = None
        with pytest.raises(ValueError):
            notifier.post(blocks=[])

    def test_defaults_to_check_mode(self):
        notifier = SlackNotifier(client=Mock())
        assert notifier.check_mode is True


class TestPostSummary:
    def test_check_mode_builds_but_does_not_post(self, summary):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=True,
            client=client
        )
        assert notifier.post_summary(summary=summary) is None
        client.chat_postMessage.assert_not_called()

    def test_live_summary_posts_blocks_and_fallback_text(self, summary):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )
        notifier.post_summary(summary=summary)
        _, kwargs = client.chat_postMessage.call_args
        assert kwargs['channel'] == 'C123'
        assert kwargs['blocks'][0]['type'] == 'header'
        # The plain text includes the summary's title and number of
        # shifts.
        assert kwargs['text'] == (
            'Shift sign-ups for Wednesday, December 17 2025 - '
            '6 shifts'
        )

    def test_fallback_text_counts_one_shift_in_the_singular(
        self,
        summary
    ):
        summary['needs'] = summary['needs'][:1]
        summary['needs'][0]['shifts'] = summary['needs'][0]['shifts'][:1]
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )
        notifier.post_summary(summary=summary)
        _, kwargs = client.chat_postMessage.call_args
        assert kwargs['text'].endswith(' - 1 shift')


class TestPostSummarySkipsEmpty:
    # Many days have no events, so do not post a message for them.
    def _empty_summary(self) -> dict:
        return {
            'title': 'Shift sign-ups for Tuesday, July 14 2026',
            'as_of': '2026-07-14 09:00',
            'needs': []
        }

    def test_live_post_is_skipped(self):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )

        assert notifier.post_summary(summary=self._empty_summary()) is None
        client.chat_postMessage.assert_not_called()

    def test_check_mode_is_skipped_too(self):
        # A dry run must match a live run, so it must not report an
        # empty message. The reporter controls the output, so check the
        # reporter.
        client = Mock()
        reporter = RecordingReporter()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=True,
            client=client,
            reporter=reporter
        )

        assert notifier.post_summary(summary=self._empty_summary()) is None
        client.chat_postMessage.assert_not_called()
        assert not reporter.dry_runs
        assert reporter.skipped is True

    def test_a_dry_run_with_shifts_reports_the_payload(self, summary):
        # If there are events, report the blocks that a live run would
        # send.
        client = Mock()
        reporter = RecordingReporter()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=True,
            client=client,
            reporter=reporter
        )

        assert notifier.post_summary(summary=summary) is None
        client.chat_postMessage.assert_not_called()
        assert reporter.skipped is False
        assert len(reporter.dry_runs) == 1
        assert reporter.dry_runs[0]

    def test_missing_shifts_key_is_treated_as_empty(self):
        client = Mock()
        notifier = SlackNotifier(
            channel='C123',
            check_mode=False,
            token=FAKE_XOXB,
            client=client
        )

        assert notifier.post_summary(summary={'title': 'No key'}) is None
        client.chat_postMessage.assert_not_called()
