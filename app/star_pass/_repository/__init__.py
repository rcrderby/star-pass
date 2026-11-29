#!/usr/bin/env python3
""" Repositories for the database.

    All SQL for stored records is in this package.  Callers use records,
    and not SQL.

    Each type of record has its own repository.

    Read and write a run's opportunities, a revision's events, and an
    event's roles as complete sets.

    Stored times are in ISO-8601 UTC format.
"""

# Imports - Local
from ._change_log import ChangeLogRepository
from ._events import EventRepository
from ._idempotency import IdempotencyRepository
from ._jobs import JobRepository
from ._revisions import RevisionRepository
from ._runs import RunRepository
from ._sent import SentShiftRepository
from ._uncollected import UncollectedRepository
from ._unmatched import UnmatchedTitleRepository

__all__ = [
    'ChangeLogRepository',
    'EventRepository',
    'IdempotencyRepository',
    'JobRepository',
    'RevisionRepository',
    'RunRepository',
    'SentShiftRepository',
    'UncollectedRepository',
    'UnmatchedTitleRepository'
]
