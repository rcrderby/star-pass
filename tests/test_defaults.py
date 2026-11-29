""" Tests for star_pass._defaults.

    The module must load the .env file before it reads any settings.
"""
# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=redefined-outer-name
# pylint: disable=protected-access

# Imports - Python Standard Library
import importlib
from pathlib import Path
from re import findall

# Imports - Third-Party
# The real function, which 'conftest' replaces.  These tests use it with
# a temporary file.
from dotenv.main import load_dotenv as real_load_dotenv
import dotenv
import pytest

# Imports - Local
from star_pass import _defaults
from star_pass._exceptions import ConfigurationError

# The modules with numeric settings.  The frontend service is not
# included, because it cannot import the core.
REPOSITORY_ROOT = Path(__file__).parent.parent
DEFAULTS_MODULES = (
    REPOSITORY_ROOT / 'app' / 'star_pass' / '_defaults.py',
    REPOSITORY_ROOT / 'app' / 'star_pass_api' / '_defaults.py'
)


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    # Change to the temporary directory, because ENV_FILE_PATH is a
    # relative path.
    monkeypatch.setattr(dotenv, 'load_dotenv', real_load_dotenv)
    monkeypatch.chdir(tmp_path)

    def write(contents: str):
        (tmp_path / '.env').write_text(contents, encoding='utf-8')
        return importlib.reload(_defaults)

    yield write

    # Restore the replacement function before reloading the module, so
    # that it does not read a real .env file.
    monkeypatch.undo()
    importlib.reload(_defaults)


class TestEnvFileIsLoadedFirst:
    # The .env file must be loaded before the first setting is read.

    def test_local_timezone_comes_from_the_env_file(
        self, env_file, monkeypatch
    ):
        # The wrong time zone would collect events for the wrong days.
        monkeypatch.delenv('LOCAL_TIMEZONE', raising=False)

        reloaded = env_file('LOCAL_TIMEZONE=America/New_York\n')

        assert reloaded.LOCAL_TIMEZONE == 'America/New_York'

    def test_the_process_environment_wins_over_the_file(
        self, env_file, monkeypatch
    ):
        # Environment variables must override the file.
        monkeypatch.setenv('LOCAL_TIMEZONE', 'America/Denver')

        reloaded = env_file('LOCAL_TIMEZONE=America/New_York\n')

        assert reloaded.LOCAL_TIMEZONE == 'America/Denver'

    def test_the_default_still_applies_with_no_value_anywhere(
        self, env_file, monkeypatch
    ):
        monkeypatch.delenv('LOCAL_TIMEZONE', raising=False)

        reloaded = env_file('\n')

        assert reloaded.LOCAL_TIMEZONE == 'America/Los_Angeles'

    def test_no_setting_is_read_before_the_load(self):
        # Every 'getenv' call must be after 'load_dotenv'.
        source = (
            _defaults.CURRENT_FILE_PATH / '_defaults.py'
        ).read_text(encoding='utf-8')
        lines = source.splitlines()

        load_line = next(
            number
            for number, text in enumerate(lines)
            if text.startswith('load_dotenv(')
        )
        early_reads = [
            f'{number + 1}: {text.strip()}'
            for number, text in enumerate(lines[:load_line])
            if 'getenv(' in text
        ]

        assert not early_reads


class TestANumberThatIsNotOne:
    @pytest.mark.parametrize(
        'reader, wrong',
        [
            (_defaults.int_env, '1O'),
            (_defaults.int_env, ''),
            (_defaults.int_env, '1.5'),
            (_defaults.float_env, '0.5s'),
            (_defaults.float_env, 'ten')
        ]
    )
    def test_it_is_refused(self, reader, wrong, monkeypatch):
        monkeypatch.setenv('STAR_PASS_A_NUMBER', wrong)

        with pytest.raises(ConfigurationError):
            reader('STAR_PASS_A_NUMBER', '1')

    def test_the_refusal_names_the_variable_and_the_value(
        self, monkeypatch
    ):
        # The error must include the setting's name and value.
        monkeypatch.setenv('HTTP_TIMEOUT', '1O')

        with pytest.raises(ConfigurationError) as error:
            _defaults.int_env('HTTP_TIMEOUT', '10')

        assert 'HTTP_TIMEOUT' in str(error.value)
        assert '1O' in str(error.value)

    def test_a_default_that_is_not_a_number_is_refused_too(self):
        # Default values must also be valid.
        with pytest.raises(ConfigurationError):
            _defaults.int_env('STAR_PASS_UNSET_ON_PURPOSE', 'zero')


class TestANumberThatIsOne:
    def test_a_whole_number_is_read(self, monkeypatch):
        monkeypatch.setenv('STAR_PASS_A_NUMBER', '42')

        assert _defaults.int_env('STAR_PASS_A_NUMBER', '1') == 42

    def test_a_fraction_is_read(self, monkeypatch):
        monkeypatch.setenv('STAR_PASS_A_NUMBER', '0.25')

        assert _defaults.float_env('STAR_PASS_A_NUMBER', '1') == 0.25

    def test_the_default_is_used_when_it_is_unset(self, monkeypatch):
        monkeypatch.delenv('STAR_PASS_A_NUMBER', raising=False)

        assert _defaults.int_env('STAR_PASS_A_NUMBER', '7') == 7


class TestEveryNumericSettingGoesThroughThem:
    @pytest.mark.parametrize(
        'module', DEFAULTS_MODULES, ids=lambda path: path.parent.name
    )
    def test_nothing_converts_a_setting_by_hand(self, module):
        # Do not use 'int(getenv(...))', because its errors do not
        # include the setting's name.
        source = module.read_text(encoding='utf-8')

        by_hand = findall(
            r'(?:int|float)\(\s*getenv\(', source.replace('\n', ' ')
        )

        assert by_hand == []


class TestAListSetting:
    def test_a_variable_set_to_nothing_names_no_values(
        self, monkeypatch
    ):
        # An unset GitHub variable has an empty value.
        monkeypatch.setenv('STAR_PASS_A_LIST', '')

        assert _defaults._get_env_list('STAR_PASS_A_LIST', ['x']) == []

    def test_an_unset_variable_takes_the_default(self, monkeypatch):
        monkeypatch.delenv('STAR_PASS_A_LIST', raising=False)

        assert _defaults._get_env_list('STAR_PASS_A_LIST', ['x']) == ['x']

    def test_blanks_between_values_are_dropped(self, monkeypatch):
        monkeypatch.setenv('STAR_PASS_A_LIST', 'a, ,b,')

        assert _defaults._get_env_list(
            'STAR_PASS_A_LIST', []
        ) == ['a', 'b']


class TestTheCalendarsCarryNoDefault:
    def test_neither_falls_back_to_a_value(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # These have no default values, which could be another
        # organization's calendars.
        #
        # Reload the module without these variables, to check that there
        # are no default values.
        monkeypatch.delenv('GCAL_EVENTS_CAL_ID', raising=False)
        monkeypatch.delenv('GCAL_PRACTICES_CAL_ID', raising=False)

        # Reloading the module loads the .env file again, so use a
        # temporary directory that does not have one.
        monkeypatch.chdir(tmp_path)

        try:
            without = importlib.reload(_defaults)

            assert without.GCAL_EVENTS_CAL_ID is None
            assert without.GCAL_PRACTICES_CAL_ID is None
        finally:
            # Restore the module for the other tests.
            monkeypatch.undo()
            importlib.reload(_defaults)
