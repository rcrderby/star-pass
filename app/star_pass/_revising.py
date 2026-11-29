#!/usr/bin/env python3
""" Save revisions, and revert to them.

    An edit changes a run's current revision. Saving keeps the current
    revision and adds a copy to edit. Reverting adds a copy of an
    earlier revision to edit.

    Saving and reverting do not change or delete earlier revisions.

    Reverting to revision 1 removes the events a user added. Revision 1
    includes edits made before it was saved. To read the calendar again,
    collect the run again.
"""

# Imports - Python Standard Library
import sqlite3
from typing import Optional

# Imports - Local
from ._database import transaction
from ._exceptions import ValidationError
from ._logging import get_logger
from ._records import Revision
from ._repository import EventRepository, RevisionRepository, RunRepository

# Constants
# The revision from the run's first collection. Reverting to it also
# removes the events a user added.
#
# Includes the edits made before the first save.
COLLECTED_REVISION = 1

# Module logger
logger = get_logger(__name__)


def seal(
        connection: sqlite3.Connection,
        run_id: str
) -> Optional[Revision]:
    """ Save a run's current revision, and add a copy to edit.

        Does not add a change log entry, because that would count as a
        change in the new revision. The idempotency key's record
        includes who saved the revision.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The ID of the run to save a revision of.

        Raises:
            ValidationError:
                If the run has no revisions.

            UpstreamError:
                If the revision cannot be written.

        Returns:
            revision (Revision | None):
                The new current revision, or None when there is no such
                run.
    """

    if RunRepository(connection=connection).get(run_id=run_id) is None:
        return None

    revisions = RevisionRepository(connection=connection)
    sealed = revisions.list_all(run_id=run_id)

    if not sealed:
        # Only a collection can add a run's first revision.
        message = (
            f'Run ID {run_id} has no revision to save. Collect events '
            'first.'
        )
        logger.error(message)
        raise ValidationError(message)

    opened = revisions.create(run_id=run_id)

    message = (
        f'Saved revision {opened.number - 1} of run ID {run_id} and '
        f'started revision {opened.number}'
    )
    logger.info(message)

    return opened


def revert(
        connection: sqlite3.Connection,
        run_id: str,
        number: int
) -> Optional[Revision]:
    """ Add a copy of an earlier revision, and make it current.

        Adds one revision, and does not delete any revisions. It does
        not need to save the current revision first.

        Reverting to revision 1 removes the events a user added. They
        can be added again, because they are still in the list of
        uncollected events.

        Revision 1 includes the edits made before it was saved.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run to revert.

            number (int):
                The number of the revision to copy.

        Raises:
            ValidationError:
                If the run has no such revision.

            UpstreamError:
                If the revision cannot be written.

        Returns:
            revision (Revision | None):
                The copy of the earlier revision, or None when there is
                no such run.
    """

    if RunRepository(connection=connection).get(run_id=run_id) is None:
        return None

    with transaction(connection=connection):
        opened = RevisionRepository(connection=connection).revert_to(
            run_id=run_id,
            number=number
        )

        if number == COLLECTED_REVISION:
            _drop_hand_added(
                connection=connection,
                run_id=run_id,
                revision=opened.number
            )

    message = (
        f'Reverted run ID {run_id} to revision {number} and started '
        f'revision {opened.number}'
    )
    logger.info(message)

    return opened


def _drop_hand_added(
        connection: sqlite3.Connection,
        run_id: str,
        revision: int
) -> None:
    """ Remove the events a user added from a revision.

        Args:
            connection (sqlite3.Connection):
                The database connection to write to.

            run_id (str):
                The run's ID.

            revision (int):
                The number of the revision to remove them from.

        Raises:
            UpstreamError:
                If an event cannot be removed.

        Returns:
            None.
    """

    events = EventRepository(connection=connection)

    for event in events.list_all(run_id=run_id, revision=revision):
        if event.added_by_hand:
            events.remove(
                run_id=run_id,
                revision=revision,
                event_id=event.id
            )

    return None
