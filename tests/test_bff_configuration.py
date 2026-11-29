#!/usr/bin/env python3
""" Tests that the frontend does not start with invalid settings.

    The service must not start without its token, session secret, and
    web UI files.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=protected-access

# Imports - Third-Party
import pytest

# Imports - Local
from _importing import imported_modules
from star_pass_bff import _defaults
from star_pass_bff._configuration import (
    check_configuration,
    ConfigurationError
)

# Constants
# This is not a real secret, and meets the minimum length. Bandit
# reports names that look like credentials.
LONG_ENOUGH = 'test-star-pass-signing-value-not-a-real-one'


class TestWhatItRefusesToStartWithout:
    def test_a_credential_for_the_api(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(_defaults, 'API_TOKEN', None)

        with pytest.raises(ConfigurationError) as error:
            check_configuration()

        assert 'STAR_PASS_API_TOKEN' in str(error.value)

    def test_something_to_sign_a_session_with(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(_defaults, 'SESSION_SECRET', None)

        with pytest.raises(ConfigurationError) as error:
            check_configuration()

        assert 'STAR_PASS_SESSION_SECRET' in str(error.value)

    def test_a_signing_value_long_enough_to_be_generated(
        self,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(_defaults, 'SESSION_SECRET', 'short')

        with pytest.raises(ConfigurationError) as error:
            check_configuration()

        assert str(_defaults.SESSION_SECRET_MINIMUM_LENGTH) in str(
            error.value
        )

    def test_a_page_to_give_a_browser(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pytest.TempPathFactory
    ) -> None:
        # The service must not start without the web UI's files.
        monkeypatch.setattr(_defaults, 'WEB_ROOT', tmp_path)

        with pytest.raises(ConfigurationError) as error:
            check_configuration()

        assert _defaults.WEB_INDEX in str(error.value)
        assert str(tmp_path) in str(error.value)


class TestWhatItStartsWith:
    def test_a_credential_a_signing_value_and_a_page(
        self,
        monkeypatch: pytest.MonkeyPatch,
        tmp_path: pytest.TempPathFactory
    ) -> None:
        monkeypatch.setattr(_defaults, 'API_TOKEN', 'an-api-value')
        monkeypatch.setattr(_defaults, 'SESSION_SECRET', LONG_ENOUGH)
        # Create this file here, so that the test does not need the real
        # one.
        (tmp_path / _defaults.WEB_INDEX).write_text(
            '<!DOCTYPE html>',
            encoding='utf-8'
        )
        monkeypatch.setattr(_defaults, 'WEB_ROOT', tmp_path)

        assert check_configuration() is None


class TestANumericSettingThatIsNotANumber:
    # The error must include the setting's name and value.

    @pytest.mark.parametrize(
        'var_name, bad',
        (
            ('STAR_PASS_SESSION_MAX_AGE_SECONDS', '432O0'),
            ('STAR_PASS_BFF_TIMEOUT_SECONDS', '12O')
        )
    )
    def test_it_is_named_along_with_its_value(
        self,
        monkeypatch: pytest.MonkeyPatch,
        var_name: str,
        bad: str
    ) -> None:
        monkeypatch.setenv(var_name, bad)

        with pytest.raises(ConfigurationError) as error:
            _defaults._number(
                var_name=var_name,
                default='1',
                kind=int,
                description='a whole number'
            )

        said = str(error.value)

        assert var_name in said
        assert bad in said
        assert '.env' in said

    def test_a_usable_value_is_read_as_its_kind(self) -> None:
        # Check that a valid value is accepted.
        assert _defaults._number(
            var_name='STAR_PASS_NOT_SET_ANYWHERE',
            default='90',
            kind=int,
            description='a whole number'
        ) == 90

        assert _defaults._number(
            var_name='STAR_PASS_NOT_SET_ANYWHERE',
            default='9.5',
            kind=float,
            description='a number'
        ) == 9.5

    def test_the_settings_themselves_are_numbers(self) -> None:
        # Check that the default values are valid.
        assert isinstance(_defaults.SESSION_MAX_AGE_SECONDS, int)
        assert isinstance(_defaults.REQUEST_TIMEOUT_SECONDS, float)


class TestWhatItDoesNotImport:
    def test_nothing_of_the_domain(self) -> None:
        # This package must not import the core.
        loaded = imported_modules(statement='import star_pass_bff')

        assert 'star_pass' not in loaded

    def test_nothing_of_the_api_service_either(self) -> None:
        # The API service imports the core, so this package must not
        # import it.
        loaded = imported_modules(statement='import star_pass_bff')

        assert 'star_pass_api' not in loaded

    def test_it_is_importable_on_its_own(self) -> None:
        # Check that the core's module name is correct.
        loaded = imported_modules(
            statement=(
                'from star_pass_bff import create_app\n'
                'assert create_app is not None'
            )
        )

        assert 'star_pass_bff' in loaded
