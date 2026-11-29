#!/usr/bin/env python3
""" Parses server-sent events.

    Converts the lines of an event stream to 'StreamEvent' records.

    The field names are from the server-sent events specification.
"""

# Imports - Python Standard Library
import json
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, Iterator, List, Optional

# Constants
# The fields to read, and the separator after a field's name.
#
# A comment starts with the separator, so its field name is empty and
# the parser ignores it.  Keep-alive messages are comments.
EVENT_FIELD = 'event'
DATA_FIELD = 'data'
ID_FIELD = 'id'
FIELD_SEPARATOR = ':'

# The specification's default name for an event with no name.
DEFAULT_EVENT = 'message'

# The specification removes one space from the start of a value.
VALUE_PREFIX = ' '


class StreamProtocolError(Exception):
    """ An event with an invalid format.

        Do not skip an invalid event, because the caller would miss a
        report from the job.
    """


@dataclass(frozen=True)
class StreamEvent:
    """ An event from a stream.

        Attributes:
            kind (str):
                The event's name.  This is the kind of a job event, or
                the name of the last event in the stream.

            payload (Dict[str, Any]):
                The event's data, which depends on its name.

            id (int, optional):
                The job event's ID, or None for a frame that is not a
                job event. Use the last ID to reconnect to the stream.
    """

    kind: str
    payload: Dict[str, Any]
    id: Optional[int] = None


@dataclass
class _Frame:
    """ The fields of one frame, while it is still being read.

        Attributes:
            kind (str, optional):
                The 'event' field's value, or None.

            data (List[str]):
                The 'data' lines, in order.  Several lines make one
                value.

            identifier (str, optional):
                The 'id' field's text, or None.
    """

    kind: Optional[str] = None
    data: List[str] = field(default_factory=list)
    identifier: Optional[str] = None


def _parsed_identifier(
        identifier: Optional[str]
) -> Optional[int]:
    """ Return a frame's identifier as the number it resumes from.

        Args:
            identifier (str, optional):
                The 'id' field's text, or None.

        Raises:
            StreamProtocolError:
                If the text is not a number.

        Returns:
            identifier (int | None):
                The identifier, or None when the frame had none.
    """

    if identifier is None:
        return None

    try:
        return int(identifier)

    except ValueError as error:
        raise StreamProtocolError(
            f'The stream sent "{identifier}" as an event identifier. '
            'An event identifier must be a number.'
        ) from error


def _parsed_payload(
        data: List[str]
) -> Dict[str, Any]:
    """ Return a frame's parsed data.

        Args:
            data (List[str]):
                The frame's data lines, which make one value.

        Raises:
            StreamProtocolError:
                If the value is not a JSON object.

        Returns:
            payload (Dict[str, Any]):
                The parsed data.
    """

    joined = '\n'.join(data)

    try:
        payload = json.loads(joined)

    except ValueError as error:
        raise StreamProtocolError(
            'The stream sent an event whose data is not JSON.'
        ) from error

    if not isinstance(payload, dict):
        raise StreamProtocolError(
            'The stream sent an event whose data is not an object.'
        )

    return payload


def _dispatched(
        frame: _Frame
) -> Optional[StreamEvent]:
    """ Return the event a completed frame describes, if it is one.

        Args:
            frame (_Frame):
                The fields read since the last blank line.

        Raises:
            StreamProtocolError:
                If the frame's ID or data is invalid.

        Returns:
            event (StreamEvent | None):
                The event, or None for a frame with no data.  The
                specification ignores a frame with no data.
    """

    if not frame.data:
        return None

    return StreamEvent(
        kind=frame.kind if frame.kind is not None else DEFAULT_EVENT,
        payload=_parsed_payload(data=frame.data),
        id=_parsed_identifier(identifier=frame.identifier)
    )


def _read_field(
        frame: _Frame,
        line: str
) -> None:
    """ Add one line of a frame to what has been read of it.

        Args:
            frame (_Frame):
                The frame being read.

            line (str):
                A line that is not blank.  Comments are ignored.

        Returns:
            None.
    """

    name, separator, value = line.partition(FIELD_SEPARATOR)

    # In the specification, a line with no separator is a field with an
    # empty value.
    if separator and value.startswith(VALUE_PREFIX):
        value = value[len(VALUE_PREFIX):]

    if name == DATA_FIELD:
        frame.data.append(value)

    elif name == EVENT_FIELD:
        frame.kind = value

    elif name == ID_FIELD:
        frame.identifier = value

    # Ignore other fields, as the specification requires.

    return None


def events(
        lines: Iterable[str]
) -> Iterator[StreamEvent]:
    """ Return what a stream reported, as it reports it.

        Ignores an incomplete frame at the end of the stream. A blank
        line marks the end of a frame.

        Args:
            lines (Iterable[str]):
                The stream's lines, without line endings.

        Raises:
            StreamProtocolError:
                If a frame's ID or data is invalid.

        Yields:
            event (StreamEvent):
                The events, in order.  Comments are ignored.
    """

    frame = _Frame()

    for line in lines:
        if line:
            _read_field(frame=frame, line=line)
            continue

        dispatched = _dispatched(frame=frame)
        frame = _Frame()

        if dispatched is not None:
            yield dispatched
