""" Characterization tests for star_pass.gcal_data.GCALData.

    Creating a 'GCALData' object does not send a request.
"""
# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=protected-access,redefined-outer-name

# Imports - Python Standard Library
import copy
import logging
from unittest.mock import Mock

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._records import (
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_UNTITLED
)
from star_pass import gcal_data
from star_pass._exceptions import ConfigurationError
from star_pass.gcal_data import exclusion_reason, GCALData


@pytest.fixture
def gcal() -> GCALData:
    return GCALData(gcal_name='practices')


def _mock_response(payload: dict) -> Mock:
    # Return a response with this JSON.
    response = Mock()
    response.json.return_value = payload
    return response


def _timed_item(summary: str, start: str, end: str) -> dict:
    # A Google Calendar item for an event with a start and end time.
    return {
        'summary': summary,
        'start': {'dateTime': start},
        'end': {'dateTime': end}
    }


def _all_day_item(summary: str, start: str, end: str) -> dict:
    # An all-day event has 'date' and not 'dateTime'.
    return {
        'summary': summary,
        'start': {'date': start},
        'end': {'date': end}
    }


class TestFilterGcalItems:

    def test_keeps_an_ordinary_event(self, gcal):
        items = [
            _timed_item(
                'Wreckers A/B Scrimmage',
                '2099-01-05T18:00:00-08:00',
                '2099-01-05T20:00:00-08:00'
            )
        ]

        assert gcal.filter_gcal_items(items) == items

    @pytest.mark.parametrize(
        'title',
        [
            'CANCELED: Adult Scrimmage',
            'Cancelled Officials Practice',
            'Derby Daze',
            'Summer Camp Session 2'
        ]
    )
    def test_drops_excluded_titles(self, gcal, title):
        items = [
            _timed_item(
                title,
                '2099-01-05T18:00:00-08:00',
                '2099-01-05T20:00:00-08:00'
            )
        ]

        assert gcal.filter_gcal_items(items) == []

    def test_drops_all_day_events(self, gcal, caplog):
        # Without this filter, a missing 'dateTime' would raise
        # KeyError.
        items = [_all_day_item('Board Retreat', '2099-01-05', '2099-01-06')]

        with caplog.at_level(logging.WARNING, logger='star_pass'):
            result = gcal.filter_gcal_items(items)

        assert result == []
        assert 'Board Retreat' in caplog.text
        assert 'all-day' in caplog.text

    def test_drops_untitled_events(self, gcal, caplog):
        # Without this filter, a missing 'summary' would raise KeyError.
        items = [
            {
                'start': {'dateTime': '2099-01-05T18:00:00-08:00'},
                'end': {'dateTime': '2099-01-05T20:00:00-08:00'}
            }
        ]

        with caplog.at_level(logging.WARNING, logger='star_pass'):
            result = gcal.filter_gcal_items(items)

        assert result == []
        assert 'no title' in caplog.text

    def test_keeps_only_the_usable_items(self, gcal):
        good = _timed_item(
            'Wreckers A/B Scrimmage',
            '2099-01-05T18:00:00-08:00',
            '2099-01-05T20:00:00-08:00'
        )
        items = [
            good,
            _timed_item(
                'CANCELLED: Adult Scrimmage',
                '2099-01-06T18:00:00-08:00',
                '2099-01-06T20:00:00-08:00'
            ),
            _all_day_item('Board Retreat', '2099-01-07', '2099-01-08'),
        ]

        assert gcal.filter_gcal_items(items) == [good]


class TestWhyAnItemIsNotCollected:
    # The filter and the stored reasons use the same function.

    def test_a_usable_item_has_no_reason(self):
        assert exclusion_reason(
            gcal_item=_timed_item(
                'Wreckers A/B Scrimmage',
                '2099-01-05T18:00:00-08:00',
                '2099-01-05T20:00:00-08:00'
            )
        ) is None

    def test_an_untitled_item_is_untitled_rather_than_excluded(self):
        assert exclusion_reason(
            gcal_item={
                'start': {'dateTime': '2099-01-05T18:00:00-08:00'},
                'end': {'dateTime': '2099-01-05T20:00:00-08:00'}
            }
        ) == UNCOLLECTED_UNTITLED

    def test_an_excluded_title_is_excluded(self):
        assert exclusion_reason(
            gcal_item=_timed_item(
                'CANCELED: Adult Scrimmage',
                '2099-01-05T18:00:00-08:00',
                '2099-01-05T20:00:00-08:00'
            )
        ) == UNCOLLECTED_EXCLUDED

    def test_an_all_day_item_is_an_all_day_one(self):
        assert exclusion_reason(
            gcal_item=_all_day_item(
                'Board Retreat',
                '2099-01-05',
                '2099-01-06'
            )
        ) == UNCOLLECTED_ALL_DAY

    def test_a_cancelled_all_day_item_is_reported_as_excluded(self):
        # An excluded all-day event must have the 'excluded' reason.
        assert exclusion_reason(
            gcal_item=_all_day_item(
                'CANCELLED: Board Retreat',
                '2099-01-05',
                '2099-01-06'
            )
        ) == UNCOLLECTED_EXCLUDED


class TestReadingAWindowWhole:

    def test_a_searched_calendar_is_read_again_without_a_query(
        self,
        monkeypatch
    ):
        # 'practices' has two search terms, so it is also read without
        # one.
        gcal = GCALData(gcal_name='practices')
        queries = []

        def fake_send(api_request_data, **_kwargs):
            queries.append(api_request_data['params']['q'])

            return _mock_response({'items': [{'id': queries[-1] or 'all'}]})

        monkeypatch.setattr(gcal.helpers, 'send_api_request', fake_send)

        read = gcal.read_window(
            timeMin='2099-01-01T00:00:00-00:00',
            timeMax='2099-01-31T00:00:00-00:00'
        )

        assert queries == ['officials', 'scrimmage', '']
        assert read.searched == [{'id': 'officials'}, {'id': 'scrimmage'}]
        assert read.everything == [{'id': 'all'}]

    def test_a_calendar_read_whole_already_is_not_read_twice(
        self,
        monkeypatch
    ):
        # 'events' has an empty search term, so it is read only once.
        gcal = GCALData(gcal_name='events')
        queries = []

        def fake_send(api_request_data, **_kwargs):
            queries.append(api_request_data['params']['q'])

            return _mock_response({'items': [{'id': 'a'}]})

        monkeypatch.setattr(gcal.helpers, 'send_api_request', fake_send)

        read = gcal.read_window(
            timeMin='2099-01-01T00:00:00-00:00',
            timeMax='2099-01-31T00:00:00-00:00'
        )

        assert queries == ['']
        assert read.everything == read.searched == [{'id': 'a'}]


class TestACalendarWithoutAnIdentifier:
    # These IDs have no default values, so do not send a request without
    # one.

    @pytest.mark.parametrize('missing', (None, ''))
    def test_it_is_refused_however_it_is_missing(
        self, monkeypatch, missing
    ):
        # An empty value is also an error, because '.env.example' has
        # empty values.
        gcal = GCALData(gcal_name='events')
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'gcal_id', missing
        )

        with pytest.raises(ConfigurationError) as error:
            gcal._calendar_settings()

        assert 'events' in str(error.value)

    def test_no_search_terms_is_a_setting_rather_than_a_fault(
        self, monkeypatch
    ):
        # An empty list is valid.  Reject only None.
        gcal = GCALData(gcal_name='events')
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'gcal_id', 'a-calendar'
        )
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'query_strings', []
        )

        gcal_id, query_strings = gcal._calendar_settings()

        assert gcal_id == 'a-calendar'
        assert query_strings == []

    def test_an_identifier_that_is_there_is_used(self, monkeypatch):
        # Check that a valid ID is accepted.
        gcal = GCALData(gcal_name='events')
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'gcal_id', 'a-calendar'
        )

        gcal_id, query_strings = gcal._calendar_settings()

        assert gcal_id == 'a-calendar'
        assert query_strings is not None

    def test_an_identifier_carrying_the_separator_is_refused(
        self, monkeypatch
    ):
        # The URL already has this '/'.  Another one would cause a 404
        # error.
        gcal = GCALData(gcal_name='events')
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'gcal_id', '/a-calendar'
        )

        with pytest.raises(ConfigurationError) as error:
            gcal._calendar_settings()

        assert 'Remove the first slash' in str(error.value)


class TestTheAddressRead:
    def test_the_separator_comes_from_the_url(self, monkeypatch):
        gcal = GCALData(gcal_name='events')
        monkeypatch.setitem(
            gcal_data.GCAL_CALENDARS['events'], 'gcal_id', 'a-calendar'
        )
        asked = []

        def fake_send(api_request_data, **_kwargs):
            asked.append(api_request_data['url'])

            return _mock_response({'items': []})

        monkeypatch.setattr(gcal.helpers, 'send_api_request', fake_send)

        gcal.get_gcal_shift_data(
            timeMin='2099-01-01T00:00:00-00:00',
            timeMax='2099-01-31T00:00:00-00:00'
        )

        assert asked
        assert asked[0] == (
            f'{gcal_data.BASE_GCAL_URL}/a-calendar'
            f'{gcal_data.BASE_GCAL_ENDPOINT}'
        )
        assert '//' not in asked[0].partition('://')[2]


class TestGetGcalShiftData:
    # The 'events' calendar has only one search term.

    def test_follows_next_page_token(self, monkeypatch):
        gcal = GCALData(gcal_name='events')
        pages = [
            _mock_response(
                {'items': [{'id': 'a'}], 'nextPageToken': 'PAGE2'}
            ),
            _mock_response(
                {'items': [{'id': 'b'}]}
            ),
        ]
        seen_params = []

        def fake_send(api_request_data, **_kwargs):
            # Snapshot params per call; the method mutates one dict.
            seen_params.append(copy.deepcopy(api_request_data['params']))
            return pages[len(seen_params) - 1]

        monkeypatch.setattr(gcal.helpers, 'send_api_request', fake_send)

        result = gcal.get_gcal_shift_data(
            timeMin='2099-01-01T00:00:00-00:00',
            timeMax='2099-01-31T00:00:00-00:00'
        )

        # Items from both pages are accumulated in order.
        assert result == [{'id': 'a'}, {'id': 'b'}]
        # Two requests: the initial page and the next-page follow-up.
        assert len(seen_params) == 2
        assert 'pageToken' not in seen_params[0]
        assert seen_params[1]['pageToken'] == 'PAGE2'

    def test_missing_items_key_does_not_raise(self, monkeypatch):
        gcal = GCALData(gcal_name='events')
        response = _mock_response({})  # no 'items', no 'nextPageToken'

        monkeypatch.setattr(
            gcal.helpers,
            'send_api_request',
            lambda **_kwargs: response
        )

        result = gcal.get_gcal_shift_data(
            timeMin='2099-01-01T00:00:00-00:00',
            timeMax='2099-01-31T00:00:00-00:00'
        )

        assert result == []
