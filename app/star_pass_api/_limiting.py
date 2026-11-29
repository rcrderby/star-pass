#!/usr/bin/env python3
""" Rate limits for each caller.

    Applies to the API service, and not to the command line client's
    local mode.

    Stores the attempts in memory, so a restart clears them.  Each
    process has its own limits.

    Uses a sliding window, because a fixed window allows twice the limit
    across its boundary.
"""

# Imports - Python Standard Library
from collections import deque
from threading import Lock
from time import monotonic
from typing import Deque, Dict, Optional


class RateLimit:
    """ A count of recent attempts per caller, and what it allows.

        Attributes:
            _allowed (int):
                How many attempts one caller may make in a window.

            _window (float):
                How long that window is, in seconds.

            _attempts (Dict[str, Deque[float]]):
                When each caller's recent attempts were made.

            _lock (Lock):
                Lock this before reading or changing the attempts,
                because requests use more than one thread.
    """

    def __init__(
            self,
            allowed: int,
            window_seconds: float
    ) -> None:
        """ Create a rate limit with no attempts.

            Args:
                allowed (int):
                    How many attempts one caller may make in a window.

                window_seconds (float):
                    How long the window is.

            Returns:
                None.
        """

        self._allowed = allowed
        self._window = window_seconds
        self._attempts: Dict[str, Deque[float]] = {}
        self._lock = Lock()

        return None

    def claim(
            self,
            caller: str
    ) -> Optional[float]:
        """ Count one attempt, or say how long until one is allowed.

            Does not count refused attempts, so that retries do not
            extend the wait.

            Args:
                caller (str):
                    The caller's principal ID.

            Returns:
                wait (float | None):
                    The number of seconds to wait, or None when the
                    attempt is allowed.
        """

        now = monotonic()

        with self._lock:
            self._forget_the_quiet(now=now)
            recent = self._attempts.setdefault(caller, deque())

            if len(recent) >= self._allowed:
                return recent[0] + self._window - now

            recent.append(now)

        return None

    def _forget_the_quiet(
            self,
            now: float
    ) -> None:
        """ Drop attempts that have left the window, and empty callers.

            Removes old attempts for every caller, so that inactive
            callers do not use memory.

            Args:
                now (float):
                    The current time from the limit's clock.

            Returns:
                None.
        """

        expired = now - self._window

        for caller, recent in list(self._attempts.items()):
            while recent and recent[0] <= expired:
                recent.popleft()

            if not recent:
                del self._attempts[caller]

        return None
