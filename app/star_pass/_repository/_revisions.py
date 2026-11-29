#!/usr/bin/env python3
""" The numbered versions of a run's events. """

# Imports - Python Standard Library
import sqlite3
from typing import List, Optional

# Imports - Local
from .._database import execute, query, query_one, transaction
from .._exceptions import ValidationError
from .._logging import get_logger
from .._records import (
    Revision,
    REVISION_COLLECTED,
    REVISION_CONTINUED,
    REVISION_RECOLLECTED,
    REVISION_REVERTED
)
from ._common import (
    copy_statement,
    EVENT_COLUMNS,
    EVENT_ROLE_COLUMNS,
    insert_statement,
    LAST_TOUCHED,
    Repository,
    utc_now
)

# Constants
# Selects revisions with the number of changes in each one.
REVISION_SELECT = """
    SELECT
        revisions.run_id      AS run_id,
        revisions.number      AS number,
        revisions.created_at  AS created_at,
        revisions.kind        AS kind,
        revisions.source      AS source,
        (
            SELECT COUNT(*)
            FROM change_log
            WHERE change_log.run_id = revisions.run_id
              AND change_log.revision = revisions.number
        ) AS change_count
    FROM revisions
"""

# Deletes old revisions, but never a run's first or current revision.
# Uses a run's latest activity.  Adds only the 'LAST_TOUCHED' constant
# to the SQL.
FORGET_SUPERSEDED = f"""
    DELETE FROM revisions
    WHERE number > 1
      AND number < (
          SELECT MAX(later.number) FROM revisions AS later
          WHERE later.run_id = revisions.run_id
      )
      AND run_id IN (
          SELECT runs.id FROM runs
          WHERE {LAST_TOUCHED} < ?
      )
"""  # nosec B608

# Module logger
logger = get_logger(__name__)


def _to_revision(
        row: sqlite3.Row
) -> Revision:
    """ Build a revision record from a row.

        Args:
            row (sqlite3.Row):
                A row from the revisions table.

        Returns:
            revision (Revision):
                The revision the row describes.
    """

    return Revision(
        run_id=row['run_id'],
        number=row['number'],
        created_at=row['created_at'],
        kind=row['kind'],
        source_revision=row['source'],
        change_count=row['change_count']
    )


class RevisionRepository(Repository):
    """ The numbered versions of a run's events.

        A new revision starts as a copy of another revision, unless it
        is from a collection.  Reverting adds a copy of an earlier
        revision.
    """

    def create(
            self,
            run_id: str,
            replacing: bool = False
    ) -> Revision:
        """ Add a revision, continuing from the current one or replacing it.

            Copies the current revision's events, unless the new
            revision is from a collection or is the run's first.

            A revision with 'replacing' set is from the run's first
            collection if the run has no revisions, or from a later
            collection.

            Args:
                run_id (str):
                    Run to add the revision to.

                replacing (bool, optional):
                    Whether the revision starts with no events.
                    Defaults to False, which copies the current
                    revision.

            Raises:
                ValidationError:
                    If there is no such run.

                UpstreamError:
                    If the revision cannot be written.

            Returns:
                revision (Revision):
                    The revision that was added, now the current one.
        """

        with transaction(connection=self._connection):
            current = self._current_number(run_id=run_id)

            if not replacing:
                return self._add(
                    run_id=run_id,
                    kind=REVISION_CONTINUED,
                    source=current or None
                )

            return self._add(
                run_id=run_id,
                kind=(
                    REVISION_COLLECTED
                    if current == 0
                    else REVISION_RECOLLECTED
                ),
                source=None
            )

    def revert_to(
            self,
            run_id: str,
            number: int
    ) -> Revision:
        """ Add a copy of an earlier revision.

            Does not delete any revisions.

            Args:
                run_id (str):
                    Run to revert.

                number (int):
                    The revision to copy, recorded as the new revision's
                    source.

            Raises:
                ValidationError:
                    If the run has no such revision.

                UpstreamError:
                    If the revision cannot be written.

            Returns:
                revision (Revision):
                    The revision that was added, now the current one.
        """

        with transaction(connection=self._connection):
            if self.get(run_id=run_id, number=number) is None:
                message = (
                    f'Run "{run_id}" has no revision {number} to '
                    'revert to.'
                )
                logger.error(message)
                raise ValidationError(message)

            return self._add(
                run_id=run_id,
                kind=REVISION_REVERTED,
                source=number
            )

    def get(
            self,
            run_id: str,
            number: int
    ) -> Optional[Revision]:
        """ Return one revision.

            Args:
                run_id (str):
                    Run the revision belongs to.

                number (int):
                    Which revision to read.

            Raises:
                UpstreamError:
                    If the revision cannot be read.

            Returns:
                revision (Revision | None):
                    The revision, or None when there is no such
                    revision.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                f'{REVISION_SELECT} '
                'WHERE revisions.run_id = ? AND revisions.number = ?'
            ),
            parameters=(run_id, number)
        )

        return _to_revision(row=row) if row is not None else None

    def list_all(
            self,
            run_id: str
    ) -> List[Revision]:
        """ Return a run's revisions, oldest first.

            Args:
                run_id (str):
                    Run to read the revisions of.

            Raises:
                UpstreamError:
                    If they cannot be read.

            Returns:
                revisions (List[Revision]):
                    Every revision of the run, in order.
        """

        rows = query(
            connection=self._connection,
            statement=(
                f'{REVISION_SELECT} '
                'WHERE revisions.run_id = ? ORDER BY revisions.number'
            ),
            parameters=(run_id,)
        )

        return [_to_revision(row=row) for row in rows]

    def forget_superseded(
            self,
            cutoff: str
    ) -> int:
        """ Delete old revisions of inactive runs.

            Never deletes a run's first or current revision, because a
            user can revert to the first revision.

            Uses 'LAST_TOUCHED' for a run's latest activity.  A
            revision's own timestamp is the time it was created.

            Args:
                cutoff (str):
                    An ISO-8601 UTC timestamp.  Deletes the old
                    revisions of runs whose latest activity is before
                    it.

            Raises:
                UpstreamError:
                    If the revisions cannot be removed.

            Returns:
                removed (int):
                    How many revisions were deleted.
        """

        cursor = execute(
            connection=self._connection,
            statement=FORGET_SUPERSEDED,
            parameters=(cutoff,)
        )

        return cursor.rowcount

    def delete(
            self,
            run_id: str,
            number: int
    ) -> None:
        """ Delete one revision and the events in it.

            Args:
                run_id (str):
                    Run the revision belongs to.

                number (int):
                    Which revision to delete.

            Raises:
                UpstreamError:
                    If the revision cannot be deleted.

            Returns:
                None.
        """

        execute(
            connection=self._connection,
            statement=(
                'DELETE FROM revisions '
                'WHERE run_id = ? AND number = ?'
            ),
            parameters=(run_id, number)
        )

        return None

    def _add(
            self,
            run_id: str,
            kind: str,
            source: Optional[int]
    ) -> Revision:
        """ Add the next revision, optionally copying an earlier one.

            **The revision to copy is also recorded as the source.** A
            revision from a collection has no source.

            Args:
                run_id (str):
                    Run to add the revision to.

                kind (str):
                    The kind of revision, one of
                    '_records.REVISION_KINDS'.

                source (int, optional):
                    The revision to copy, or None to start with no
                    events.

            Raises:
                ValidationError:
                    If there is no such run.

                UpstreamError:
                    If the revision cannot be written.

            Returns:
                revision (Revision):
                    The revision that was added.
        """

        with transaction(connection=self._connection):
            number = self._current_number(run_id=run_id) + 1
            created_at = utc_now()

            execute(
                connection=self._connection,
                statement=insert_statement(
                    table='revisions',
                    columns=(
                        'run_id',
                        'number',
                        'created_at',
                        'kind',
                        'source'
                    )
                ),
                parameters=(run_id, number, created_at, kind, source)
            )

            if source is not None:
                # Copy the events before their roles, because roles have
                # a foreign key to their event.
                for table, columns in (
                    ('events', EVENT_COLUMNS),
                    ('event_roles', EVENT_ROLE_COLUMNS)
                ):
                    execute(
                        connection=self._connection,
                        statement=copy_statement(
                            table=table,
                            columns=columns
                        ),
                        parameters=(number, run_id, source)
                    )

        message = f'Added revision {number} to run {run_id}'
        logger.debug(message)

        # A new revision has no changes.
        return Revision(
            run_id=run_id,
            number=number,
            created_at=created_at,
            kind=kind,
            source_revision=source,
            change_count=0
        )

    def _current_number(
            self,
            run_id: str
    ) -> int:
        """ Return a run's highest revision number.

            Args:
                run_id (str):
                    Run to read.

            Raises:
                UpstreamError:
                    If the number cannot be read.

            Returns:
                number (int):
                    The current revision number, or 0 when the run has
                    no revisions.
        """

        row = query_one(
            connection=self._connection,
            statement=(
                'SELECT COALESCE(MAX(number), 0) AS number '
                'FROM revisions WHERE run_id = ?'
            ),
            parameters=(run_id,)
        )

        return row['number'] if row is not None else 0
