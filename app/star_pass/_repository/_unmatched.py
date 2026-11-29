#!/usr/bin/env python3
""" The repository for titles the data model did not match.

    Each row is **one sighting** of a title. A run records each title
    once, and a sighting without a run always adds a row. A title's
    entry includes its number of sightings.

    Do not update rows. Delete all of a title's rows together, so that
    its count is correct.
"""

# Imports - Python Standard Library
import sqlite3
from typing import List, Optional

# Imports - Local
from .._database import execute, query, query_one, transaction
from .._logging import get_logger
from .._records import UnmatchedTitle
from ._common import insert_statement, Repository, utc_now

# Constants
# The columns for a sighting.
UNMATCHED_COLUMNS = (
    'calendar',
    'title',
    'run_id',
    'recorded_at',
    'principal_id'
)

# Selects one entry for each title and calendar, with its number of
# sightings.
UNMATCHED_SELECT = """
    SELECT
        calendar             AS calendar,
        title                AS title,
        COUNT(*)             AS times_seen,
        MIN(recorded_at)     AS first_seen,
        MAX(recorded_at)     AS last_seen
    FROM unmatched_titles
"""

# Newest first, by the latest sighting's ID, because sightings can have
# the same time.
UNMATCHED_ORDER = 'ORDER BY MAX(id) DESC'

# Module logger
logger = get_logger(__name__)


def _to_unmatched(
        row: sqlite3.Row
) -> UnmatchedTitle:
    """ Create an unmatched title from a row.

        Args:
            row (sqlite3.Row):
                A row with a title's grouped sightings.

        Returns:
            unmatched (UnmatchedTitle):
                The unmatched title.
    """

    return UnmatchedTitle(
        calendar=row['calendar'],
        title=row['title'],
        times_seen=row['times_seen'],
        first_seen=row['first_seen'],
        last_seen=row['last_seen']
    )


class UnmatchedTitleRepository(Repository):
    """ Store titles the data model did not match, and their sightings.

        Adds sightings, and returns one entry for each title.
    """

    def record(
            self,
            calendar: str,
            title: str,
            principal_id: str,
            run_id: Optional[str] = None
    ) -> UnmatchedTitle:
        """ Record a sighting of an unmatched title.

            A run records each title only once, so that collecting the
            run again does not increase the title's count.

            Args:
                calendar (str):
                    The title's calendar.

                title (str):
                    The title, exactly as it is in the League Calendar.

                principal_id (str):
                    The ID of the user who recorded the sighting.

                run_id (str, optional):
                    The sighting's run. Defaults to None.

            Raises:
                UpstreamError:
                    If the sighting cannot be written.

            Returns:
                unmatched (UnmatchedTitle):
                    The title's updated entry.
        """

        with transaction(connection=self._connection):
            if not self._recorded_by(
                run_id=run_id,
                calendar=calendar,
                title=title
            ):
                execute(
                    connection=self._connection,
                    statement=insert_statement(
                        table='unmatched_titles',
                        columns=UNMATCHED_COLUMNS
                    ),
                    parameters=(
                        calendar,
                        title,
                        run_id,
                        utc_now(),
                        principal_id
                    )
                )

                message = (
                    'Recorded an unmatched title in the '
                    f'"{calendar}" calendar'
                )
                logger.info(message)

        # Read the entry for its total number of sightings.
        return self.get(calendar=calendar, title=title)

    def _recorded_by(
            self,
            run_id: Optional[str],
            calendar: str,
            title: str
    ) -> bool:
        """ Return whether a run already recorded a title.

            Args:
                run_id (str | None):
                    The run's ID. None always returns False.

                calendar (str):
                    The title's calendar.

                title (str):
                    The title.

            Raises:
                UpstreamError:
                    If the log cannot be read.

            Returns:
                recorded (bool):
                    Whether the run recorded the title.
        """

        if run_id is None:
            return False

        return query_one(
            connection=self._connection,
            statement=(
                'SELECT 1 FROM unmatched_titles '
                'WHERE run_id = ? AND calendar = ? AND title = ? '
                'LIMIT 1'
            ),
            parameters=(run_id, calendar, title)
        ) is not None

    def get(
            self,
            calendar: str,
            title: str
    ) -> Optional[UnmatchedTitle]:
        """ Return a title and its number of sightings.

            Args:
                calendar (str):
                    The title's calendar.

                title (str):
                    The title.

            Raises:
                UpstreamError:
                    If the event cannot be read.

            Returns:
                unmatched (UnmatchedTitle | None):
                    The title, or None when it has no sightings.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                f'{UNMATCHED_SELECT} '
                'WHERE calendar = ? AND title = ? '
                'GROUP BY calendar, title'
            ),
            parameters=(calendar, title)
        )

        return _to_unmatched(row=row) if row is not None else None

    def forget(
            self,
            calendar: str,
            title: str
    ) -> int:
        """ Delete all of a title's sightings in one calendar.

            Deletes all of the title's sightings. The caller decides
            which titles to delete.

            Args:
                calendar (str):
                    The calendar's key.

                title (str):
                    The title.

            Raises:
                UpstreamError:
                    If the sightings cannot be removed.

            Returns:
                removed (int):
                    The number of deleted sightings.
        """

        cursor = execute(
            connection=self._connection,
            statement=(
                'DELETE FROM unmatched_titles '
                'WHERE calendar = ? AND title = ?'
            ),
            parameters=(calendar, title)
        )

        return cursor.rowcount

    def list_all(self) -> List[UnmatchedTitle]:
        """ Return the unmatched titles, newest to oldest.

            Args:
                None.

            Raises:
                UpstreamError:
                    If the jobs cannot be read.

            Returns:
                unmatched (List[UnmatchedTitle]):
                    An entry for each title in each calendar.
        """

        rows = query(
            connection=self._connection,
            statement=(
                f'{UNMATCHED_SELECT} '
                f'GROUP BY calendar, title {UNMATCHED_ORDER}'
            )
        )

        return [_to_unmatched(row=row) for row in rows]
