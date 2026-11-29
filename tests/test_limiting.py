#!/usr/bin/env python3
""" Tests for rate limits.

    The limit uses a sliding window. Refused attempts do not count, and
    each caller has its own limit.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass_api._limiting import RateLimit

# Constants
# The window is longer than any of these tests.
ALLOWED = 3
WINDOW = 60.0

# The caller's ID.
CALLER = 'static-token'
ANOTHER = 'somebody-else'


@pytest.fixture(name='clock')
def fixture_clock(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[[float], None]:
    """ Return a function that moves the rate limit's clock.

        Changes the time without waiting.
    """
    reading = [1000.0]
    monkeypatch.setattr(
        'star_pass_api._limiting.monotonic',
        lambda: reading[0]
    )

    def advance(seconds: float) -> None:
        """ Move the clock forward. """
        reading[0] += seconds

    return advance


@pytest.fixture(name='limit')
def fixture_limit(
    clock: Callable[[float], None]
) -> RateLimit:
    """ Return a limit of three attempts each minute, with a test clock. """
    del clock

    return RateLimit(allowed=ALLOWED, window_seconds=WINDOW)


def claim_all(limit: RateLimit, caller: str = CALLER) -> None:
    """ Use all of a caller's allowed attempts. """
    for _attempt in range(ALLOWED):
        assert limit.claim(caller=caller) is None


class TestWhatIsAllowed:
    def test_the_whole_allowance_goes_through(
        self,
        limit: RateLimit
    ) -> None:
        claim_all(limit=limit)

    def test_the_next_attempt_is_refused(
        self,
        limit: RateLimit
    ) -> None:
        claim_all(limit=limit)

        assert limit.claim(caller=CALLER) is not None

    def test_a_refusal_says_how_long_to_wait(
        self,
        clock: Callable[[float], None],
        limit: RateLimit
    ) -> None:
        # The wait ends when the oldest attempt leaves the window.
        claim_all(limit=limit)
        clock(WINDOW / 4)

        assert limit.claim(caller=CALLER) == pytest.approx(WINDOW * 0.75)


class TestHowTheWindowMoves:
    def test_an_attempt_that_ages_out_makes_room(
        self,
        clock: Callable[[float], None],
        limit: RateLimit
    ) -> None:
        claim_all(limit=limit)
        clock(WINDOW)

        assert limit.claim(caller=CALLER) is None

    def test_one_attempt_leaving_frees_exactly_one(
        self,
        clock: Callable[[float], None],
        limit: RateLimit
    ) -> None:
        # Each attempt leaves the window separately. A fixed window
        # would allow twice the limit across its boundary.
        limit.claim(caller=CALLER)
        clock(WINDOW / 2)
        limit.claim(caller=CALLER)
        limit.claim(caller=CALLER)
        clock(WINDOW / 2)

        assert limit.claim(caller=CALLER) is None
        assert limit.claim(caller=CALLER) is not None

    def test_a_refused_attempt_is_not_counted(
        self,
        clock: Callable[[float], None],
        limit: RateLimit
    ) -> None:
        claim_all(limit=limit)
        clock(WINDOW / 2)

        for _refused in range(ALLOWED):
            limit.claim(caller=CALLER)

        clock(WINDOW / 2)

        assert limit.claim(caller=CALLER) is None


class TestWhoIsCounted:
    def test_one_caller_using_it_up_leaves_another_alone(
        self,
        limit: RateLimit
    ) -> None:
        claim_all(limit=limit)

        assert limit.claim(caller=ANOTHER) is None

    def test_a_caller_with_nothing_recent_is_forgotten(
        self,
        clock: Callable[[float], None],
        limit: RateLimit
    ) -> None:
        # Remove inactive callers, so that they do not use memory.
        claim_all(limit=limit)
        clock(WINDOW)

        limit.claim(caller=ANOTHER)

        # pylint: disable-next=protected-access
        held: Any = limit._attempts

        assert list(held) == [ANOTHER]
