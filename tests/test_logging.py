#!/usr/bin/env python3
""" Tests for the log's format and output.

    Each log entry is one line of JSON.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring
# pylint: disable=protected-access

# Imports - Python Standard Library
import io
import json
import logging
import sys

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass import _logging
from star_pass._exceptions import ConfigurationError


@pytest.fixture(name='formatter')
def _formatter() -> _logging.JSONFormatter:
    return _logging.JSONFormatter()


@pytest.fixture(name='written')
def _written():
    """ Read what the real handler writes.

        Do not use 'capsys'.  The log handler saves 'sys.stderr' before
        pytest replaces it, so replace the handler's stream.
    """

    _logging.configure_logging()
    ours = [
        one
        for one in logging.getLogger().handlers
        if isinstance(one.formatter, _logging.JSONFormatter)
    ]

    assert ours, 'the JSON handler is not on the root logger'

    handler = ours[0]
    kept = handler.stream
    handler.stream = io.StringIO()

    yield lambda: [
        json.loads(line)
        for line in handler.stream.getvalue().splitlines()
        if line.strip()
    ]

    handler.stream = kept


def _record(
        message: str = 'a message',
        args=None,
        level: int = logging.INFO,
        name: str = 'star_pass.example',
        exc_info=None
) -> logging.LogRecord:
    return logging.LogRecord(
        name, level, 'a_file.py', 1, message, args, exc_info
    )


class TestALineIsJSON:
    def test_it_parses(self, formatter):
        assert json.loads(formatter.format(_record()))

    def test_it_carries_the_four_things_a_line_is_read_for(
        self, formatter
    ):
        written = json.loads(
            formatter.format(
                _record(message='what happened', level=logging.WARNING)
            )
        )

        assert written['level'] == 'WARNING'
        assert written['logger'] == 'star_pass.example'
        assert written['message'] == 'what happened'
        assert written['time'].startswith('20')

    def test_the_time_is_stamped_in_utc(self, formatter):
        # The time must include a time zone.
        written = json.loads(formatter.format(_record()))

        assert written['time'].endswith('+00:00')

    def test_a_record_is_one_line(self, formatter):
        # A message can include newlines, but the entry must be one
        # line.
        line = formatter.format(_record(message='first\nsecond'))

        assert '\n' not in line
        assert json.loads(line)['message'] == 'first\nsecond'

    def test_the_arguments_are_rendered_into_the_message(
        self, formatter
    ):
        # Use the complete message, which has its redacted values.
        written = json.loads(
            formatter.format(
                _record(message='key=%s', args=('REDACTED',))
            )
        )

        assert written['message'] == 'key=REDACTED'


class TestWhatIsNotSerialized:
    def test_nothing_a_caller_attached_reaches_the_line(
        self, formatter
    ):
        # Extra attributes are not redacted, so do not include them.
        # Bandit reports names that look like credentials, so this name
        # does not include 'token'.
        record = _record()
        record.carried = 'nothing-redacted-this'

        written = json.loads(formatter.format(record))

        assert 'carried' not in written
        assert 'nothing-redacted-this' not in json.dumps(written)


class TestAnExceptionIsKept:
    def test_the_traceback_survives(self, formatter):
        try:
            raise ValueError('boom')
        except ValueError:
            written = json.loads(
                formatter.format(_record(exc_info=sys.exc_info()))
            )

            assert 'ValueError: boom' in written['exception']

    def test_a_record_without_one_says_nothing_about_it(
        self, formatter
    ):
        assert 'exception' not in json.loads(formatter.format(_record()))


class TestWhereALineGoes:
    def test_the_handler_is_on_the_root(self):
        # The root logger's handler formats the records from every
        # package.
        _logging.configure_logging()
        root = logging.getLogger()

        assert any(
            isinstance(handler.formatter, _logging.JSONFormatter)
            for handler in root.handlers
        )

    def test_it_is_standard_error(self):
        # Use standard error, because the command line writes its
        # results to standard output.
        _logging.configure_logging()
        ours = [
            handler
            for handler in logging.getLogger().handlers
            if isinstance(handler.formatter, _logging.JSONFormatter)
        ]

        assert ours
        assert all(handler.stream is sys.stderr for handler in ours)

    def test_configuring_twice_adds_no_second_handler(self):
        # 'get_logger' can be called many times, but must add only one
        # handler.
        _logging.configure_logging()
        before = len(logging.getLogger().handlers)
        _logging.configure_logging()

        assert len(logging.getLogger().handlers) == before

    def test_it_still_propagates(self):
        # The handler is on the root logger, so the package logger must
        # propagate.
        assert _logging.configure_logging().propagate is True


class TestEveryPackageIsHeard:
    def test_each_one_talks_at_the_configured_level(self):
        # Every package must use this level.
        _logging.configure_logging()

        for name in _logging.APPLICATION_LOGGERS:
            assert logging.getLogger(name).level == _logging._resolve_level(
                _logging.LOG_LEVEL
            )

    def test_the_service_packages_are_among_them(self):
        # Check the name, so that this test fails if the package is
        # removed from the list.
        assert 'star_pass' in _logging.APPLICATION_LOGGERS
        assert 'star_pass_api' in _logging.APPLICATION_LOGGERS
        assert 'star_pass_bff' in _logging.APPLICATION_LOGGERS

    def test_a_service_record_comes_out_as_json(self, written):
        # This logger is not inside the 'star_pass' logger, but must
        # also use the format.
        logging.getLogger('star_pass_api._problems').warning(
            '422 Unprocessable request [abc123] POST /v1/runs'
        )

        line = written()[-1]

        assert line['logger'] == 'star_pass_api._problems'
        assert line['level'] == 'WARNING'
        assert 'abc123' in line['message']

    def test_a_service_record_at_info_is_not_dropped(self, written):
        # This package must also use the INFO level.
        logging.getLogger('star_pass_api._problems').info('still here')

        assert written()[-1]['message'] == 'still here'

    def test_a_library_nobody_named_is_still_formatted(self, written):
        # Other packages also use the root logger's handler.
        logging.getLogger('some_library').warning('a warning')

        assert written()[-1]['logger'] == 'some_library'


class TestTheServerIsSentTheSameWay:
    def test_uvicorn_keeps_no_handler_of_its_own(self):
        # Uvicorn adds its own handlers and turns off propagation.
        for name in _logging.SERVER_LOGGERS:
            logging.getLogger(name).addHandler(logging.NullHandler())
            logging.getLogger(name).propagate = False

        _logging.send_server_logs_the_same_way()

        for name in _logging.SERVER_LOGGERS:
            assert logging.getLogger(name).handlers == []
            assert logging.getLogger(name).propagate is True

    def test_a_server_line_comes_out_as_json(self, written):
        _logging.send_server_logs_the_same_way()
        # Use a complete message.  Another test checks messages with
        # arguments.
        access = logging.getLogger('uvicorn.access')
        access.warning('POST /v1/runs 202')

        line = written()[-1]

        assert line['logger'] == 'uvicorn.access'
        assert line['message'] == 'POST /v1/runs 202'


class TestTheLevelADeploymentAsksFor:
    @pytest.mark.parametrize('name', sorted(_logging.LEVELS))
    def test_every_level_resolves(self, name):
        assert _logging._resolve_level(name) == _logging.LEVELS[name]

    def test_it_reads_a_name_in_any_case(self):
        assert _logging._resolve_level('  debug ') == logging.DEBUG

    def test_a_name_that_is_not_a_level_is_refused(self):
        with pytest.raises(ConfigurationError) as error:
            _logging._resolve_level('INF')

        assert 'LOG_LEVEL' in str(error.value)
        assert 'INF' in str(error.value)

    def test_an_attribute_of_the_logging_module_is_not_one(self):
        # 'logging.BASIC_FORMAT' is not a log level.
        with pytest.raises(ConfigurationError):
            _logging._resolve_level('BASIC_FORMAT')
