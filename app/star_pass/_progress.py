#!/usr/local/bin/python3
""" Show progress in the terminal.

    Reading Amplify's responses for a sign-up summary can take more than
    10 seconds, because the API cannot filter them by opportunity or
    shift date.

    'Spinner' shows a status message, which the caller can update.

    Writes to stderr only if it is a terminal, so that log files do not
    include the animation.
"""

# Imports - Python Standard Library
import sys
import threading
from types import TracebackType
from typing import Optional, TextIO, Type

# Use only ASCII characters, because some Windows consoles cannot
# display others.
SPINNER_FRAMES = ('-', '\\', '|', '/')

# The number of seconds between frames.
SPINNER_INTERVAL = 0.1


class Spinner:
    """ Show a line of animated progress text in a terminal. """

    def __init__(
            self,
            message: str = 'Working',
            stream: Optional[TextIO] = None,
            interval: float = SPINNER_INTERVAL,
            enabled: Optional[bool] = None
    ) -> None:
        """ Class initialization method.

            Args:
                message (str, optional):
                    The first text to show. Defaults to 'Working'.

                stream (TextIO, optional):
                    The output stream. Defaults to None, which uses the
                    current 'sys.stderr'.

                interval (float, optional):
                    The number of seconds between frames. Defaults to
                    'SPINNER_INTERVAL'.

                enabled (bool, optional):
                    Whether to show the animation. Defaults to None,
                    which shows it only in a terminal.

            Returns:
                None.
        """

        self.message = message
        self.interval = interval

        # Use the current 'sys.stderr', so that redirected output works.
        self._stream = stream if stream is not None else sys.stderr

        if enabled is None:
            # A stream without 'isatty' is not a terminal.
            enabled = bool(getattr(self._stream, 'isatty', bool)())
        self.enabled = enabled

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._width = 0

        return None

    def update(
            self,
            message: str
    ) -> None:
        """ Replace the text next to the animation.

            Args:
                message (str):
                    The new text.

            Returns:
                None.
        """

        self.message = message

        return None

    def stop(
            self,
            clear: bool = True
    ) -> None:
        """ Stop the animation, and wait for its thread to end.

            Args:
                clear (bool, optional):
                    Whether to clear the status line. Defaults to True.

            Returns:
                None.
        """

        if self._thread is None:
            return None

        self._stop.set()
        self._thread.join()
        self._thread = None

        if clear is True:
            self._erase()

        return None

    def __enter__(self) -> 'Spinner':
        """ Start the animation at the start of a 'with' block.

            Returns:
                spinner (Spinner):
                    This spinner.
        """

        if self.enabled is True:
            self._stop.clear()
            # A daemon thread does not stop Python from exiting.
            self._thread = threading.Thread(
                target=self._spin,
                daemon=True
            )
            self._thread.start()

        return self

    def __exit__(
            self,
            exc_type: Optional[Type[BaseException]],
            exc_value: Optional[BaseException],
            traceback: Optional[TracebackType]
    ) -> None:
        """ Stop the animation at the end of a 'with' block, even after
            an error.

            Args:
                exc_type (Type[BaseException] | None):
                    The type of the block's error, if any.

                exc_value (BaseException | None):
                    The block's error, if any.

                traceback (TracebackType | None):
                    The traceback of the block's error, if any.

            Returns:
                None, so that exceptions are still raised.
        """

        self.stop()

        return None

    def _write(
            self,
            text: str
    ) -> None:
        """ Write text to the stream, and ignore a closed stream.

            Args:
                text (str):
                    The text to write.

            Returns:
                None.
        """

        try:
            self._stream.write(text)
            self._stream.flush()
        except (ValueError, OSError):
            # The stream closed, so turn off the animation.
            self.enabled = False

        return None

    def _erase(self) -> None:
        """ Clear the line, and return the cursor to its start.

            Returns:
                None.
        """

        if self._width:
            self._write(f'\r{" " * self._width}\r')
            self._width = 0

        return None

    def _spin(self) -> None:
        """ Show the animation until it is stopped. Runs on its own
            thread.

            Returns:
                None.
        """

        frame = 0

        while not self._stop.is_set():
            line = f'{SPINNER_FRAMES[frame]} {self.message}'
            frame = (frame + 1) % len(SPINNER_FRAMES)

            # Add spaces to clear any text from a longer message.
            padding = max(self._width - len(line), 0)
            self._write(f'\r{line}{" " * padding}')
            self._width = max(self._width, len(line))

            self._stop.wait(self.interval)

        return None
