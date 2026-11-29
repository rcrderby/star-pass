#!/usr/bin/env python3
""" Tests for the API's configuration response.

    Each test changes a setting, and checks that the response changes.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict

# Imports - Third-Party
import pytest
from fastapi.testclient import TestClient

# Imports - Local
from star_pass._models import get_shifts_info
from star_pass_api import _defaults

# Constants
CONFIG_PATH = f'{_defaults.API_VERSION_PREFIX}/config'

# The module that reads the settings for the API and the local client.
SETTINGS = 'star_pass_contract._views'


@pytest.fixture(name='configured')
def fixture_configured(
    monkeypatch: pytest.MonkeyPatch,
    authenticated_client: TestClient
) -> Callable[..., Dict[str, Any]]:
    """ Return a function that changes a setting and reads the
        configuration.
    """

    def read(**settings: Any) -> Dict[str, Any]:
        """ Return the configuration with 'settings' applied. """
        for name, value in settings.items():
            monkeypatch.setattr(f'{SETTINGS}.{name}', value)

        response = authenticated_client.get(CONFIG_PATH)

        assert response.status_code == 200

        return response.json()

    return read


def categories_of(
    calendar: str
) -> list:
    """ Return a calendar's categories in the real data model. """

    return [
        {
            'key': key,
            'label': category['description'],
            'needIds': [str(need['id']) for need in category['need_ids']]
        }
        for key, category in
        get_shifts_info()['calendar'][calendar]['categories'].items()
    ]


class TestWhatTheServiceReports:
    def test_the_timezone_is_the_one_windows_are_read_in(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        assert configured(
            GCAL_TIMEZONE='America/New_York'
        )['timezone'] == 'America/New_York'

    def test_the_threshold_is_the_configured_one(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        assert configured(
            FUZZY_MATCH_THRESHOLD=55
        )['matchThreshold'] == 55

    def test_the_never_collected_terms_are_the_configured_ones(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # JSON does not have tuples, so this is a list.
        assert configured(
            GCAL_PREFIX_FILTERS=('derby daze', 'summer camp')
        )['excludedTitleTerms'] == ['derby daze', 'summer camp']

    def test_a_calendar_reports_what_it_is_searched_for(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        assert configured(
            GCAL_CALENDARS={
                'practices': {
                    'gcal_id': 'a-calendar-identifier',
                    'query_strings': ['officials', 'scrimmage']
                }
            }
        )['calendars'] == [
            {
                'key': 'practices',
                'searchTerms': ['officials', 'scrimmage'],
                'notes': False,
                'categories': categories_of('practices')
            }
        ]

    def test_a_calendar_says_whether_its_entries_carry_notes(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # The response uses the calendar's setting, and not its name.
        assert configured(
            GCAL_CALENDARS={
                'events': {
                    'gcal_id': 'a-calendar-identifier',
                    'query_strings': [''],
                    'notes': True
                }
            }
        )['calendars'][0]['notes'] is True

    def test_a_calendar_reports_the_categories_it_offers(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # An unmatched event may need a category that is not in the run.
        published = configured()['calendars']
        offered = {
            calendar['key']: [
                category['key'] for category in calendar['categories']
            ]
            for calendar in published
        }

        assert offered == {
            calendar: list(body['categories'])
            for calendar, body in get_shifts_info()['calendar'].items()
        }

    def test_a_category_carries_the_needs_it_creates_shifts_under(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        published = {
            category['key']: category
            for calendar in configured()['calendars']
            for category in calendar['categories']
        }

        for calendar, body in get_shifts_info()['calendar'].items():
            for key, category in body['categories'].items():
                assert published[key]['needIds'] == [
                    str(need['id']) for need in category['need_ids']
                ]
                assert published[key]['label'] == category['description']
                assert calendar

    def test_the_fallback_category_is_not_offered(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # Its need IDs are empty, so its events cannot create shifts.
        offered = {
            category['key']
            for calendar in configured()['calendars']
            for category in calendar['categories']
        }

        assert 'default' not in offered

    def test_a_category_with_no_usable_need_is_not_offered(
        self,
        monkeypatch: pytest.MonkeyPatch,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        monkeypatch.setattr(
            f'{SETTINGS}.get_shifts_info',
            lambda: {
                'calendar': {
                    'practices': {
                        'categories': {
                            'usable': {
                                'description': 'Usable',
                                'need_ids': [{'id': 123456}]
                            },
                            'blank': {
                                'description': 'Blank',
                                'need_ids': [{'id': ''}]
                            },
                            'none_at_all': {
                                'description': 'None',
                                'need_ids': []
                            }
                        }
                    }
                }
            }
        )

        offered = [
            category['key']
            for calendar in configured(
                GCAL_CALENDARS={
                    'practices': {
                        'gcal_id': 'a-calendar-identifier',
                        'query_strings': ['officials']
                    }
                }
            )['calendars']
            for category in calendar['categories']
        ]

        assert offered == ['usable']

    def test_an_empty_query_string_is_published_as_it_is_configured(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # An empty search term is a valid setting, because it returns
        # every event.
        answer = configured(
            GCAL_CALENDARS={
                'events': {
                    'gcal_id': 'a-calendar-identifier',
                    'query_strings': ['']
                }
            }
        )

        assert answer['calendars'][0]['searchTerms'] == ['']

    def test_the_calendars_are_reported_in_key_order(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        answer = configured(
            GCAL_CALENDARS={
                'practices': {'gcal_id': 'one', 'query_strings': []},
                'events': {'gcal_id': 'two', 'query_strings': []}
            }
        )

        assert [
            calendar['key'] for calendar in answer['calendars']
        ] == ['events', 'practices']

    def test_no_calendar_identifier_is_published(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # Clients use the calendar's key. The response must not include
        # its ID.
        identifier = 'a-calendar-identifier-not-to-be-published'
        answer = configured(
            GCAL_CALENDARS={
                'events': {
                    'gcal_id': identifier,
                    'query_strings': ['']
                }
            }
        )

        assert identifier not in str(answer)


class TestWhoMayRead:
    def test_a_caller_without_a_credential_is_refused(
        self,
        client: TestClient
    ) -> None:
        assert client.get(CONFIG_PATH).status_code == 401

    def test_the_endpoint_declares_the_scope_it_needs(
        self,
        client: TestClient
    ) -> None:
        published = client.get(
            _defaults.API_OPENAPI_PATH
        ).json()['paths'][CONFIG_PATH]['get']

        assert published['security'] == [{'Bearer token': ['config:read']}]


class TestWhatIsSaidAboutRetention:
    def test_each_window_comes_from_its_own_setting(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # Each retention period has its own setting.
        answer = configured(
            RETENTION_JOB_LOG_DAYS=31,
            RETENTION_REVISION_DAYS=62,
            RETENTION_UNMATCHED_TITLE_DAYS=93
        )

        assert answer['retention'] == {
            'jobLogDays': 31,
            'revisionDays': 62,
            'unmatchedTitleDays': 93
        }

    def test_nothing_is_published_about_the_sent_record(
        self,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        # Sent shifts are never deleted.
        published = configured()['retention']

        assert not [
            key for key in published if 'sent' in key.lower()
        ]


class TestWhatIsSaidAboutCredentialTests:
    def test_the_limit_comes_from_its_settings(
        self,
        monkeypatch: pytest.MonkeyPatch,
        configured: Callable[..., Dict[str, Any]]
    ) -> None:
        monkeypatch.setattr(_defaults, 'CREDENTIAL_TEST_ATTEMPTS', 7)
        monkeypatch.setattr(
            _defaults,
            'CREDENTIAL_TEST_WINDOW_SECONDS',
            120.0
        )

        assert configured()['credentialTestLimit'] == {
            'attempts': 7,
            'windowSeconds': 120
        }


class TestWhatTheEndpointDoesNotDo:
    def test_there_is_no_way_to_write_a_setting(
        self,
        authenticated_client: TestClient
    ) -> None:
        # To change a setting, change the environment and restart the
        # service.
        for method in ('post', 'put', 'patch', 'delete'):
            response = getattr(authenticated_client, method)(CONFIG_PATH)

            assert response.status_code == 405, method
