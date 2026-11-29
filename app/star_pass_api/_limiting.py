#!/usr/bin/env python3
""" Rate limits for each caller.

    Applies to the API service, and not to the command line client's
    local mode.

    Stores the attempts in memory, so a restart clears them. Each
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
    """ A rate limit for each caller's attempts.

        Attributes:
            _allowed (int):
                The number of attempts each caller may make in a period.

            _window (float):
                The length of the period, in seconds.

            _attempts (Dict[str, Deque[float]]):
                The times of each caller's recent attempts.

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
                    The number of attempts each caller may make in a
                    period.

                window_seconds (float):
                    The length of the period.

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
        """ Count an attempt, or return the time to wait.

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
        """ Remove old attempts, and callers with no attempts.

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
