#!/usr/bin/env python3
""" Tests for reading events from a stream.

    Only the remote client reads this format, because the local client
    reads the database.  Other tests check that both clients return the
    same events.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import List

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass_client._stream import (
    DEFAULT_EVENT,
    events,
    StreamEvent,
    StreamProtocolError
)

# Constants
# A complete frame has a name and a JSON object, and ends with a blank
# line.
A_FRAME = ['id: 7', 'event: progress', 'data: {"done": 1}', '']


def read(lines: List[str]) -> List[StreamEvent]:
    return list(events(lines=lines))


class TestReadingAFrame:
    def test_a_frame_becomes_one_event(self) -> None:
        assert read(A_FRAME) == [
            StreamEvent(kind='progress', payload={'done': 1}, id=7)
        ]

    def test_two_frames_become_two_events(self) -> None:
        assert [
            event.kind for event in read(A_FRAME + A_FRAME)
        ] == ['progress', 'progress']

    def test_a_frame_with_no_identifier_has_none(self) -> None:
        assert read(
            ['event: job_finished', 'data: {"status": "succeeded"}', '']
        )[0].id is None

    def test_a_frame_that_names_no_event_takes_the_default_name(
        self
    ) -> None:
        assert read(['data: {}', ''])[0].kind == DEFAULT_EVENT

    def test_data_split_across_lines_is_one_value(self) -> None:
        assert read(
            ['event: progress', 'data: {"done":', 'data: 1}', '']
        )[0].payload == {'done': 1}

    def test_the_break_between_data_lines_is_part_of_the_value(
        self
    ) -> None:
        # Join the lines with a newline.  Otherwise, '1' and '2' would
        # become 12, which is a valid number.
        with pytest.raises(StreamProtocolError):
            read(['event: progress', 'data: {"done": 1', 'data: 2}', ''])

    def test_a_field_this_client_does_not_read_is_ignored(self) -> None:
        # The service can add new fields.
        assert read(
            ['retry: 5000', 'event: progress', 'data: {"done": 1}', '']
        ) == [StreamEvent(kind='progress', payload={'done': 1})]

    def test_one_space_is_dropped_from_a_value_and_only_one(self) -> None:
        assert read(['event:  progress', 'data: {}', ''])[0].kind == (
            ' progress'
        )


class TestWhatIsNotAnEvent:
    def test_a_comment_reports_nothing(self) -> None:
        # How the stream stays open while a job is quiet.
        assert not read([': keep-alive', ''])

    def test_a_comment_between_frames_leaves_them_alone(self) -> None:
        assert len(read(A_FRAME + [': keep-alive', ''] + A_FRAME)) == 2

    def test_a_frame_carrying_no_data_reports_nothing(self) -> None:
        assert not read(['event: progress', ''])

    def test_a_frame_the_stream_ended_in_the_middle_of_is_discarded(
        self
    ) -> None:
        # A frame with no blank line at the end is not complete.
        assert not read(['event: progress', 'data: {"done": 1}'])

    def test_an_unterminated_frame_does_not_lose_the_ones_before_it(
        self
    ) -> None:
        assert len(read(A_FRAME + ['event: progress', 'data: {"do'])) == 1


class TestAFrameThatCannotBeRead:
    def test_an_identifier_that_is_not_a_number_is_refused(self) -> None:
        # Clients use this number to continue a stream.
        with pytest.raises(StreamProtocolError) as error:
            read(['id: seven', 'event: progress', 'data: {}', ''])

        assert 'seven' in str(error.value)

    def test_data_that_is_not_json_is_refused(self) -> None:
        with pytest.raises(StreamProtocolError):
            read(['event: progress', 'data: not json at all', ''])

    def test_data_that_is_json_but_not_an_object_is_refused(self) -> None:
        with pytest.raises(StreamProtocolError):
            read(['event: progress', 'data: [1, 2]', ''])

    def test_a_frame_is_refused_rather_than_skipped(self) -> None:
        # Do not skip an invalid frame, because the caller would not
        # know that an event is missing.
        with pytest.raises(StreamProtocolError):
            read(A_FRAME + ['event: progress', 'data: {', ''] + A_FRAME)
