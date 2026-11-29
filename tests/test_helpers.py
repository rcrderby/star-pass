""" Characterization tests for star_pass._helpers.Helpers.

    These tests check the behavior of the helper methods.
"""
# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=protected-access

# Imports - Python Standard Library
import json
import logging
from pathlib import Path
from unittest.mock import Mock

# Imports - Third-Party
import pytest
from thefuzz import fuzz
from urllib3.exceptions import MaxRetryError, ReadTimeoutError

# Imports - Local
from star_pass import _defaults, _models, _helpers
from star_pass._exceptions import ConfigurationError, UpstreamError
from star_pass._records import MATCH_KIND_FUZZY, MATCH_KIND_KEYWORD


class TestAmplifyHeaders:
    def test_the_credential_is_carried(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv('AMPLIFY_TOKEN', 'a-credential')

        headers = _helpers.amplify_headers()

        assert headers['Authorization'] == 'Bearer a-credential'

    def test_a_missing_credential_is_refused(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # Otherwise, the request would use 'Bearer None' as its
        # credential.
        monkeypatch.delenv('AMPLIFY_TOKEN', raising=False)

        with pytest.raises(ConfigurationError) as error:
            _helpers.amplify_headers()

        assert 'AMPLIFY_TOKEN' in str(error.value)

    def test_a_credential_set_to_nothing_is_refused(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv('AMPLIFY_TOKEN', '')

        with pytest.raises(ConfigurationError):
            _helpers.amplify_headers()


class TestConvertToBool:
    @pytest.mark.parametrize(
        'value, expected',
        [
            ('true', True),
            ('false', False),
            ('True', True),
            ('False', False),
            ('  TRUE  ', True),
            ('yes', True),
            ('y', True),
            ('t', True),
            ('1', True),
            ('no', False),
            ('n', False),
            ('f', False),
            ('0', False),
        ]
    )
    def test_valid_boolean_strings(self, helpers, value, expected):
        assert helpers.convert_to_bool(value) is expected

    @pytest.mark.parametrize(
        'value',
        ['maybe', 'flase', '', '2', 'tru', 'noo']
    )
    def test_invalid_input_raises_value_error(self, helpers, value):
        # Do not convert an unknown value, because that could send live
        # requests.
        with pytest.raises(ValueError):
            helpers.convert_to_bool(value)


class TestDateTimeFormatting:
    @pytest.mark.parametrize(
        'value, expected',
        [
            ('5/6/24 11:30', '2024-05-06 11:30'),
            ('6 may 2024 11:30 am', '2024-05-06 11:30'),
        ]
    )
    def test_format_date_time_amplify(self, helpers, value, expected):
        assert helpers.format_date_time_amplify(value) == expected

    def test_format_shift_date_simple(self, helpers):
        # The '%d' directive zero-pads the day.
        result = helpers.format_shift_date_simple('2025-04-09 11:30')
        assert result == 'Wednesday, April 09 2025'

    def test_format_shift_time_simple_adds_end_time(self, helpers):
        result = helpers.format_shift_time_simple('2025-04-09 11:30', '60')
        assert result == '11:30-12:30'


# The expected need IDs for each keyword.  Do not create this file from
# the data model.  Each key is '<calendar>|<keyword>'.
_NEED_IDS_BASELINE = json.loads(
    (
        Path(__file__).resolve().parent
        / 'fixtures' / 'shift_need_ids_expected.json'
    ).read_text(encoding='utf-8')
)


class TestSearchShiftInfo:
    @pytest.mark.parametrize(
        'key, expected_need_ids',
        list(_NEED_IDS_BASELINE.items())
    )
    def test_need_ids_unchanged_after_refactor(
        self, helpers, key, expected_need_ids
    ):
        gcal_name, need_name = key.split('|', 1)
        result = helpers.search_shift_info(
            gcal_name=gcal_name,
            need_name=need_name
        )
        assert result['need_ids'] == expected_need_ids

    @pytest.mark.parametrize(
        'gcal_name, need_name, expected_description',
        [
            # Real event titles sampled from Google Calendar exports.
            ('events', 'GNR v HH', 'Adult Games'),
            (
                'events',
                'G1: Petals Exhibition Bout',
                'Rose Petals HT Games'
            ),
            ('practices', 'Officials', 'Officials Practice'),
            (
                'practices',
                'Adult HT Scrimmage: BB/HH',
                'Adult Scrimmages'
            ),
            ('practices', 'Wreckers A/B Scrimmage', 'Adult Scrimmages'),
            ('practices', 'Buds Mixed Scrimmage', 'Junior Scrimmages'),
            # Synthesized titles a human might reasonably use.
            ('events', 'Axles vs. Jet City', 'Adult Games'),
            ('practices', 'Officiating Practice', 'Officials Practice'),
            ('events', 'PTT vs Cherry City', 'Rose Petals HT Games'),
            ('events', 'BB vs. JRD', 'Adult Games'),
            ('practices', 'Officials Training', 'Officials Practice'),
            # These titles include a group, but the alias and the
            # category do not.
            (
                'practices',
                'Adult Officials Practice',
                'Officials Practice'
            ),
            ('practices', 'Wreckers Mod. Contact', 'Adult Scrimmages'),
            # These titles have only the teams' names, and not the
            # group.
            (
                'events',
                'Lofi Game: Bleeding Hearts v. Rainbow Bites',
                'Rose Buds HT Games'
            ),
            (
                'events',
                'Lofi Game: Bleeding Hearts v. Undead Avengers',
                'Rose Buds HT Games'
            ),
            (
                'events',
                'Death Scar Derby Droids v Rainbow Bites',
                'Rose Buds HT Games'
            ),
            (
                'events',
                'Bad Apples vs Skaters of Doom',
                'Rose Petals HT Games'
            ),
            ('events', 'Killer Bees v Bad Apples', 'Rose Petals HT Games'),
            (
                'events',
                'Heartless Heathers vs High Rollers',
                'Adult Games'
            ),
            (
                'events',
                'Break Neck Betties v Guns N Rollers',
                'Adult Games'
            ),
            # Abbreviations must match whole words.
            ('events', 'UA v DSDD', 'Rose Buds HT Games'),
            ('events', 'BH vs RBB', 'Rose Buds HT Games'),
            ('events', 'BA v SOD', 'Rose Petals HT Games'),
            ('events', 'KB vs BA', 'Rose Petals HT Games'),
            ('events', 'BNB v HR', 'Adult Games'),
        ]
    )
    def test_realistic_event_name_matches(
        self, helpers, gcal_name, need_name, expected_description
    ):
        result = helpers.search_shift_info(
            gcal_name=gcal_name,
            need_name=need_name
        )
        assert result['description'] == expected_description

    def test_unmatched_title_routes_to_review(self, helpers, caplog):
        # A title with no known team must use the default category and
        # log a warning.
        with caplog.at_level(logging.WARNING, logger='star_pass'):
            result = helpers.search_shift_info(
                gcal_name='events',
                need_name='Jet City vs Cherry City'
            )

        assert result['description'] == 'Unknown Game'
        assert result['need_ids'][0]['id'] == ''
        assert 'has no opportunity' in caplog.text.lower()


class TestMatchShiftInfo:

    def test_a_keyword_match_names_the_category(self, helpers):
        matched = helpers.match_shift_info(
            gcal_name='events',
            need_name='Wheels of Justice vs Rose City'
        )

        assert matched.category is not None
        assert matched.need_details['description'] == 'Adult Games'

    def test_a_keyword_match_records_the_alias_that_won(self, helpers):
        matched = helpers.match_shift_info(
            gcal_name='events',
            need_name='Wheels of Justice vs Rose City'
        )

        assert matched.match.kind == MATCH_KIND_KEYWORD
        assert matched.match.keyword in ('wheels', 'woj', 'justice')
        assert matched.match.score is None

    def test_the_buds_home_team_scrimmage_matches_on_its_alias(
        self, helpers
    ):
        # Check the kind of match.  Without the alias, this title would
        # be a fuzzy match, because it is similar to 'buds ntt
        # scrimmage'.
        matched = helpers.match_shift_info(
            gcal_name='practices',
            need_name='Buds HT Scrimmage'
        )

        assert matched.need_details['description'] == 'Junior Scrimmages'
        assert matched.match.kind == MATCH_KIND_KEYWORD
        assert matched.match.keyword == 'buds ht scrimmage'

    def test_the_longest_alias_in_a_title_is_the_one_that_wins(
        self, helpers
    ):
        # Both of the matching aliases have the same category, so check
        # which alias was used.
        matched = helpers.match_shift_info(
            gcal_name='practices',
            need_name='Wreckers Scrimmage'
        )

        assert matched.match.keyword == 'wreckers scrimmage'

    def test_a_fuzzy_match_records_a_score_and_no_alias(
        self, monkeypatch, helpers
    ):
        # Do not use a title that includes an alias, because it would
        # match without a score.
        monkeypatch.setattr(
            'star_pass._helpers.FUZZY_MATCH_THRESHOLD', 1
        )

        matched = helpers.match_shift_info(
            gcal_name='practices',
            need_name='Quilting Circle Meetup'
        )

        assert matched.match.kind == MATCH_KIND_FUZZY
        assert matched.match.keyword is None

    def test_a_fuzzy_score_is_the_one_that_cleared_the_threshold(
        self, monkeypatch, helpers
    ):
        threshold = 30
        monkeypatch.setattr(
            'star_pass._helpers.FUZZY_MATCH_THRESHOLD', threshold
        )

        matched = helpers.match_shift_info(
            gcal_name='practices',
            need_name='Quilting Circle Meetup'
        )

        assert threshold <= matched.match.score <= 100

    def test_the_scorer_answers_in_whole_numbers(self):
        # The stored score must be a whole number, so this test fails if
        # the library changes it.
        assert isinstance(
            fuzz.token_set_ratio('Quilting Circle Meetup', 'buds'),
            int
        )

    def test_an_unmatched_title_names_no_category_and_no_match(
        self, helpers
    ):
        matched = helpers.match_shift_info(
            gcal_name='events',
            need_name='Jet City vs Cherry City'
        )

        assert matched.category is None
        assert matched.match is None

    def test_an_unmatched_title_still_carries_the_review_fallback(
        self, helpers
    ):
        matched = helpers.match_shift_info(
            gcal_name='events',
            need_name='Jet City vs Cherry City'
        )

        assert matched.need_details['description'] == 'Unknown Game'
        assert matched.need_details['need_ids'][0]['id'] == ''

    @pytest.mark.parametrize(
        'gcal_name, need_name',
        [
            ('events', 'Wheels of Justice vs Rose City'),
            ('events', 'Jet City vs Cherry City'),
            ('practices', 'Adult Officiating Practice')
        ]
    )
    def test_the_two_lookups_agree_about_the_configuration(
        self, helpers, gcal_name, need_name
    ):
        assert helpers.search_shift_info(
            gcal_name=gcal_name,
            need_name=need_name
        ) == helpers.match_shift_info(
            gcal_name=gcal_name,
            need_name=need_name
        ).need_details

    def test_the_configuration_carries_no_alias_list(self, helpers):
        matched = helpers.match_shift_info(
            gcal_name='events',
            need_name='Wheels of Justice vs Rose City'
        )

        assert 'aliases' not in matched.need_details


class TestRedactSecrets:
    @pytest.mark.parametrize(
        'text, secret',
        [
            (
                'https://www.googleapis.com/events?key=SUPERSECRET&x=1',
                'SUPERSECRET'
            ),
            (
                "{'Authorization': 'Bearer abc123.token'}",
                'abc123.token'
            ),
        ]
    )
    def test_secret_is_removed(self, helpers, text, secret):
        result = helpers.redact_secrets(text)
        assert secret not in result
        assert 'REDACTED' in result

    def test_preserves_the_label_prefix(self, helpers):
        result = helpers.redact_secrets('?key=SUPERSECRET&page=2')
        assert result == '?key=REDACTED&page=2'

    def test_ordinary_text_is_unchanged(self, helpers):
        text = 'HTTP 404 Not Found for /needs/123/shifts'
        assert helpers.redact_secrets(text) == text

    @pytest.mark.parametrize(
        'text, sentinel',
        [
            ('?api_key=SENTINELVALUE&x=1', 'SENTINELVALUE'),
            ('?access_token=SENTINELVALUE', 'SENTINELVALUE'),
            ('?token=SENTINELVALUE', 'SENTINELVALUE'),
            # Slack tokens can be found without a label.
            ('posted with xoxb-123-456-SENTINELVALUE', 'SENTINELVALUE'),
            ('xoxp-9-9-SENTINELVALUE in a message', 'SENTINELVALUE'),
        ]
    )
    def test_additional_secret_shapes_are_removed(
        self, helpers, text, sentinel
    ):
        result = helpers.redact_secrets(text)
        assert sentinel not in result
        assert 'REDACTED' in result

    def test_a_word_ending_in_token_is_not_mangled(self, helpers):
        # The label patterns require the '=' separator.
        text = 'the token was rejected'
        assert helpers.redact_secrets(text) == text

    @pytest.mark.parametrize(
        'text, expected',
        [
            ("?q=officials&key=')", "?q=officials&key=REDACTED')"),
            ('?key=', '?key=REDACTED'),
            (
                "{'Authorization': 'Bearer '}",
                "{'Authorization': 'Bearer REDACTED'}"
            ),
            ('?api_key=&x=1', '?api_key=REDACTED&x=1'),
            ('?access_token= ', '?access_token=REDACTED '),
        ]
    )
    def test_a_parameter_carrying_nothing_is_redacted_too(
        self, helpers, text, expected
    ):
        # Redact empty values too, so that the output does not show
        # whether a secret is set.
        assert helpers.redact_secrets(text) == expected


def _send_and_expect_upstream_error(
    helpers, monkeypatch, caplog, raise_conn_error
):
    # Raise an error from the session, and return the logged message.
    monkeypatch.setattr(_helpers.Session, 'request', raise_conn_error)

    with caplog.at_level(logging.ERROR, logger='star_pass'):
        with pytest.raises(UpstreamError):
            helpers.send_api_request(
                api_request_data={
                    'method': 'GET',
                    'url': 'https://x/events',
                    'timeout': 3
                }
            )


class TestSearchShiftInfoNeedsTheModel:

    def test_a_malformed_model_reaches_the_caller(
        self, helpers, monkeypatch, tmp_path
    ):
        bad = tmp_path / 'bad.yml'
        bad.write_text('calendar: [unclosed\n', encoding='utf-8')
        monkeypatch.setattr(_defaults, 'SHIFTS_INFO_FILE', bad)
        _models.get_shifts_info.cache_clear()

        try:
            with pytest.raises(ConfigurationError):
                helpers.search_shift_info(
                    gcal_name='events',
                    need_name='GNR v HH'
                )
        finally:
            _models.get_shifts_info.cache_clear()


class TestSendApiRequestRedaction:
    def test_error_repr_with_key_is_redacted(
            self, helpers, monkeypatch, caplog
    ):
        # Bandit reports names that look like credentials.
        sentinel = 'TOPSECRET'

        def raise_conn_error(_self, **_kwargs):
            raise _helpers.exceptions.ConnectionError(
                f'Failed for url https://x/events?key={sentinel}'
            )

        _send_and_expect_upstream_error(
            helpers=helpers,
            monkeypatch=monkeypatch,
            caplog=caplog,
            raise_conn_error=raise_conn_error
        )

        assert sentinel not in caplog.text
        assert 'REDACTED' in caplog.text

    def test_read_timeout_error_is_handled(
            self, helpers, monkeypatch, caplog
    ):
        # This is a real type of error.  It does not include '>: '.
        sentinel = 'TOPSECRET'
        reason = ReadTimeoutError(
            None,
            'https://x/events',
            'Read timed out. (read timeout=10)'
        )
        conn_error = _helpers.exceptions.ConnectionError(
            MaxRetryError(
                None,
                f'https://x/events?key={sentinel}',
                reason=reason
            )
        )

        def raise_conn_error(_self, **_kwargs):
            raise conn_error

        _send_and_expect_upstream_error(
            helpers=helpers,
            monkeypatch=monkeypatch,
            caplog=caplog,
            raise_conn_error=raise_conn_error
        )

        # Handled cleanly (no IndexError), logged, and redacted.
        assert 'An HTTP error occurred' in caplog.text
        assert sentinel not in caplog.text


class TestResponseJson:
    def test_returns_parsed_json(self, helpers):
        response = Mock()
        response.json.return_value = {'data': [1, 2]}
        assert helpers.response_json(response) == {'data': [1, 2]}

    def test_non_json_body_exits(self, helpers, caplog):
        # e.g. an HTML gateway error page returned with a 2xx status.
        response = Mock()
        response.json.side_effect = ValueError('Expecting value')

        with caplog.at_level(logging.ERROR, logger='star_pass'):
            with pytest.raises(UpstreamError):
                helpers.response_json(response)

        assert 'not valid JSON' in caplog.text


class TestBuildSession:
    def test_session_retry_is_configured(self, helpers):
        session = helpers._build_session()
        retry = session.get_adapter('https://example.test').max_retries

        assert retry.total == 3
        assert retry.backoff_factor == 0.5
        assert 429 in retry.status_forcelist
        assert 503 in retry.status_forcelist

    def test_the_session_is_reused(self, helpers):
        # Use one session, so that its connections can be reused.
        assert helpers._build_session() is helpers._build_session()

    def test_each_helpers_instance_has_its_own_session(self):
        assert (
            _helpers.Helpers()._build_session()
            is not _helpers.Helpers()._build_session()
        )

    def test_post_is_not_retried(self, helpers):
        # Do not retry a POST after a read error or a bad status,
        # because that could create duplicate shifts.
        session = helpers._build_session()
        retry = session.get_adapter('https://example.test').max_retries

        assert 'POST' not in retry.allowed_methods
        assert 'GET' in retry.allowed_methods


class TestEveryRequestsFailureIsCaught:
    @pytest.mark.parametrize(
        'raised',
        [
            _helpers.exceptions.ConnectionError,
            _helpers.exceptions.ConnectTimeout,
            _helpers.exceptions.HTTPError,
            _helpers.exceptions.ReadTimeout,
            _helpers.exceptions.Timeout,
            _helpers.exceptions.TooManyRedirects,
            _helpers.exceptions.RequestException,
            _helpers.exceptions.ChunkedEncodingError
        ]
    )
    def test_it_becomes_an_upstream_error(self, raised, monkeypatch):
        # All of these are subclasses of 'RequestException'.
        session = Mock()
        session.request.side_effect = raised('nope')
        monkeypatch.setattr(
            _helpers.Helpers, '_build_session', lambda self: session
        )

        with pytest.raises(UpstreamError):
            _helpers.Helpers().send_api_request(
                api_request_data={
                    'method': 'GET',
                    'url': 'https://example.test/x',
                    'headers': {},
                    'json': None,
                    'timeout': 1
                },
                display_request_status=False
            )
