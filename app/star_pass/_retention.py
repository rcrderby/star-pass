#!/usr/bin/env python3
""" Deletes old data, based on the retention policy.

    Each type of data has its own retention period:

    - **Job logs**, but not the jobs
    - **Revisions**, except a run's first and current revisions
    - **Idempotency keys** that have no response
    - **Unmatched titles**, which are also deleted when the data model
      matches them

    **Never delete sent shifts**, because they prevent duplicate
    shifts.

    The API does not provide this operation.
"""

# Imports - Python Standard Library
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

# Imports - Local
from . import _defaults
from ._helpers import Helpers
from ._logging import get_logger
from ._wording import counted
from ._repository import (
    IdempotencyRepository,
    JobRepository,
    RevisionRepository,
    UnmatchedTitleRepository
)

# Module logger
logger = get_logger(__name__)


@dataclass(frozen=True)
class Swept:
    """ The number of items that were deleted.

        Attributes:
            job_events (int):
                Event log rows deleted.

            revisions (int):
                The number of deleted revisions.  The database also
                deletes their events, which are not counted.

            unmatched_titles (int):
                Sightings deleted, across every title forgotten.

            idempotency_keys (int):
                The number of deleted idempotency keys with no response.
    """

    job_events: int = 0
    revisions: int = 0
    unmatched_titles: int = 0
    idempotency_keys: int = 0

    def __bool__(self) -> bool:
        """ Return whether any items were deleted.

            Args:
                None.

            Returns:
                removed (bool):
                    Whether any count is above zero.
        """

        return bool(
            self.job_events
            or self.revisions
            or self.unmatched_titles
            or self.idempotency_keys
        )


def sweep(
        connection: sqlite3.Connection,
        now: Optional[datetime] = None,
        helpers: Optional[Helpers] = None
) -> Swept:
    """ Delete data that is older than its retention period.

        Args:
            connection (sqlite3.Connection):
                The connection to use.  It must be used on one thread.

            now (datetime, optional):
                The time to measure retention periods from.  Defaults to
                the current time.  Tests supply their own value.

            helpers (Helpers, optional):
                Checks titles against the data model.  Defaults to a new
                'Helpers'.

        Raises:
            UpstreamError:
                If a deletion fails.

        Returns:
            swept (Swept):
                The number of items that were deleted.
    """

    moment = now if now is not None else datetime.now(timezone.utc)

    swept = Swept(
        job_events=JobRepository(
            connection=connection
        ).forget_events_before(
            cutoff=_before(
                moment=moment,
                days=_defaults.RETENTION_JOB_LOG_DAYS
            )
        ),
        revisions=RevisionRepository(
            connection=connection
        ).forget_superseded(
            cutoff=_before(
                moment=moment,
                days=_defaults.RETENTION_REVISION_DAYS
            )
        ),
        unmatched_titles=_forget_titles(
            connection=connection,
            moment=moment,
            helpers=helpers if helpers is not None else Helpers()
        ),
        idempotency_keys=IdempotencyRepository(
            connection=connection
        ).forget_abandoned(
            cutoff=_before(
                moment=moment,
                hours=_defaults.RETENTION_ABANDONED_KEY_HOURS
            )
        )
    )

    if swept:
        sightings = counted(
            count=swept.unmatched_titles,
            noun='unmatched title sighting'
        )
        reservations = counted(
            count=swept.idempotency_keys,
            noun='incomplete idempotency key'
        )
        message = (
            'Retention removed '
            f'{counted(count=swept.job_events, noun="job event")}, '
            f'{counted(count=swept.revisions, noun="revision")}, '
            f'{sightings}, and {reservations}.'
        )
        logger.info(message)

    return swept


def _forget_titles(
        connection: sqlite3.Connection,
        moment: datetime,
        helpers: Helpers
) -> int:
    """ Forget the titles that have stopped being worth a look.

        Deletes a title if the data model matches it, because titles can
        include people's names.  Uses the same check as a collection.

        Also deletes a title whose latest sighting is too old. Use the
        latest sighting, and not each row's time, so that the title's
        count is correct.

        Args:
            connection (sqlite3.Connection):
                Connection to write on.

            moment (datetime):
                The time to measure the retention period from.

            helpers (Helpers):
                Checks titles against the data model.

        Raises:
            UpstreamError:
                If a title cannot be read or removed.

        Returns:
            removed (int):
                How many sightings were deleted.
    """

    unmatched = UnmatchedTitleRepository(connection=connection)
    stale = _before(
        moment=moment,
        days=_defaults.RETENTION_UNMATCHED_TITLE_DAYS
    )
    removed = 0

    for entry in unmatched.list_all():
        matched_now = helpers.match_shift_info(
            gcal_name=entry.calendar,
            need_name=entry.title
        ).category is not None

        if matched_now or entry.last_seen < stale:
            removed += unmatched.forget(
                calendar=entry.calendar,
                title=entry.title
            )

    return removed


def _before(
        moment: datetime,
        days: int = 0,
        hours: int = 0
) -> str:
    """ Return the time at the start of a retention period.

        Args:
            moment (datetime):
                What to measure back from.

            days (int, optional):
                How many days the window is.

            hours (int, optional):
                How many hours the window is.

        Returns:
            cutoff (str):
                An ISO-8601 UTC timestamp, in the same format as the
                database, so that SQL can compare them.
    """

    return (
        moment.astimezone(timezone.utc)
        - timedelta(days=days, hours=hours)
    ).isoformat(timespec='seconds')
