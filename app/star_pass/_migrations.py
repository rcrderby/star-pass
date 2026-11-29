#!/usr/bin/env python3
""" Updates the schema of an existing database.

    'CREATE TABLE IF NOT EXISTS' does not change an existing table, so a
    new column needs a migration.

    Do not change a version's steps after it is released, because an
    updated database does not run them again.  Add a new version.
"""

# Imports - Python Standard Library
from dataclasses import dataclass


@dataclass(frozen=True)
class Step:
    """ A migration step.

        A step adds a column, sets its values, or removes it.  A new
        column's definition must match the schema.

        Attributes:
            table (str):
                Table the step is about.

            column (str):
                The column that shows whether the step needs to run. All
                of a version's steps are checked before any of them run.

            removes (bool):
                Whether the step removes the column.  If True, the step
                runs when the column **exists**.  Otherwise, it runs
                when the column **does not exist**.

            statement (str):
                What to run.
    """

    table: str
    column: str
    statement: str
    removes: bool = False


# The migration steps for each schema version.  They run only if the
# database has an earlier version.  A new table already has the current
# columns, so its steps do not run.
#
# A version's steps are fixed once a release has run them.
MIGRATIONS = {
    4: (
        # The process that holds the job.  The default must be the value
        # of '_records.JOB_HOLDER_SERVICE'.
        Step(
            table='jobs',
            column='held_by',
            statement=(
                'ALTER TABLE jobs '
                "ADD COLUMN held_by TEXT NOT NULL DEFAULT 'service'"
            )
        ),
    ),
    7: (
        # The kind of revision, and its source revision.  SQLite
        # requires a default for a new NOT NULL column.  The next four
        # steps set the values.
        Step(
            table='revisions',
            column='kind',
            statement=(
                'ALTER TABLE revisions '
                "ADD COLUMN kind TEXT NOT NULL DEFAULT ''"
            )
        ),
        Step(
            table='revisions',
            column='source',
            statement='ALTER TABLE revisions ADD COLUMN source INTEGER'
        ),
        # Convert each 'label' to a kind.  Do not change these strings,
        # because they must match the values in the database.
        #
        # These steps check for 'kind' before any step runs, so it does
        # not exist yet.
        Step(
            table='revisions',
            column='kind',
            statement=(
                "UPDATE revisions SET kind = 'collected' "
                "WHERE label = 'As collected'"
            )
        ),
        Step(
            table='revisions',
            column='kind',
            statement=(
                "UPDATE revisions SET kind = 'recollected' "
                "WHERE label = 'As recollected'"
            )
        ),
        Step(
            table='revisions',
            column='kind',
            statement=(
                "UPDATE revisions SET kind = 'continued', "
                "source = CAST("
                "SUBSTR(label, LENGTH('Continued from revision ') + 1) "
                'AS INTEGER) '
                "WHERE label LIKE 'Continued from revision %'"
            )
        ),
        Step(
            table='revisions',
            column='kind',
            statement=(
                "UPDATE revisions SET kind = 'reverted', "
                "source = CAST("
                "SUBSTR(label, LENGTH('Reverted to revision ') + 1) "
                'AS INTEGER) '
                "WHERE label LIKE 'Reverted to revision %'"
            )
        ),
        # Remove 'label', because it is NOT NULL and new revisions do
        # not have a value for it.  Do not rebuild the 'revisions'
        # table.  The foreign key from 'events' cascades, so that would
        # delete every event.
        Step(
            table='revisions',
            column='kind',
            statement='ALTER TABLE revisions DROP COLUMN label'
        )
    ),
    8: (
        # Each role's timing and default volunteer count.  Categories
        # can use the same opportunity with different timing.  SQLite
        # requires a default for a new NOT NULL column.  The next step
        # sets the values.
        Step(
            table='event_roles',
            column='offset_start',
            statement=(
                'ALTER TABLE event_roles '
                'ADD COLUMN offset_start INTEGER NOT NULL DEFAULT 0'
            )
        ),
        Step(
            table='event_roles',
            column='offset_end',
            statement=(
                'ALTER TABLE event_roles '
                'ADD COLUMN offset_end INTEGER NOT NULL DEFAULT 0'
            )
        ),
        Step(
            table='event_roles',
            column='max_length',
            statement=(
                'ALTER TABLE event_roles ADD COLUMN max_length INTEGER'
            )
        ),
        Step(
            table='event_roles',
            column='default_slots',
            statement=(
                'ALTER TABLE event_roles '
                'ADD COLUMN default_slots INTEGER NOT NULL DEFAULT 0'
            )
        ),
        # Copy the timing from each role's opportunity.  If there is no
        # opportunity, 'default_slots' uses the role's volunteer count.
        Step(
            table='event_roles',
            column='offset_start',
            statement=(
                'UPDATE event_roles SET '
                'offset_start = COALESCE(('
                '    SELECT o.offset_start FROM opportunities AS o'
                '    WHERE o.run_id = event_roles.run_id'
                '      AND o.need_id = event_roles.need_id'
                '), 0), '
                'offset_end = COALESCE(('
                '    SELECT o.offset_end FROM opportunities AS o'
                '    WHERE o.run_id = event_roles.run_id'
                '      AND o.need_id = event_roles.need_id'
                '), 0), '
                'max_length = ('
                '    SELECT o.max_length FROM opportunities AS o'
                '    WHERE o.run_id = event_roles.run_id'
                '      AND o.need_id = event_roles.need_id'
                '), '
                'default_slots = COALESCE(('
                '    SELECT o.default_slots FROM opportunities AS o'
                '    WHERE o.run_id = event_roles.run_id'
                '      AND o.need_id = event_roles.need_id'
                '), event_roles.slots)'
            )
        ),
        # Remove the opportunity columns that are now part of each role.
        # These steps run only if the columns exist.
        Step(
            table='opportunities',
            column='max_length',
            removes=True,
            statement=(
                'ALTER TABLE opportunities DROP COLUMN max_length'
            )
        ),
        Step(
            table='opportunities',
            column='offset_start',
            removes=True,
            statement=(
                'ALTER TABLE opportunities DROP COLUMN offset_start'
            )
        ),
        Step(
            table='opportunities',
            column='offset_end',
            removes=True,
            statement=(
                'ALTER TABLE opportunities DROP COLUMN offset_end'
            )
        ),
        Step(
            table='opportunities',
            column='default_slots',
            removes=True,
            statement=(
                'ALTER TABLE opportunities DROP COLUMN default_slots'
            )
        )
    ),
    9: (
        # The category from the collection, used by an undo and by
        # 'was_edited'.  It is null when there was no match.
        Step(
            table='events',
            column='collected_category',
            statement=(
                'ALTER TABLE events ADD COLUMN collected_category TEXT'
            )
        ),
        # Use each event's current category, because its collected
        # category was not stored.
        Step(
            table='events',
            column='collected_category',
            statement='UPDATE events SET collected_category = category'
        )
    ),
    10: (
        # The edit's action and values.  SQLite requires a default for a
        # new NOT NULL column.  Existing entries do not have these
        # values.
        Step(
            table='change_log',
            column='action',
            statement=(
                'ALTER TABLE change_log '
                "ADD COLUMN action TEXT NOT NULL DEFAULT ''"
            )
        ),
        Step(
            table='change_log',
            column='subject',
            statement='ALTER TABLE change_log ADD COLUMN subject TEXT'
        ),
        Step(
            table='change_log',
            column='subject_count',
            statement=(
                'ALTER TABLE change_log '
                'ADD COLUMN subject_count INTEGER NOT NULL DEFAULT 1'
            )
        ),
        Step(
            table='change_log',
            column='category',
            statement='ALTER TABLE change_log ADD COLUMN category TEXT'
        ),
        Step(
            table='change_log',
            column='shift_time',
            statement='ALTER TABLE change_log ADD COLUMN shift_time TEXT'
        ),
        Step(
            table='change_log',
            column='minutes',
            statement='ALTER TABLE change_log ADD COLUMN minutes INTEGER'
        ),
        Step(
            table='change_log',
            column='slots',
            statement='ALTER TABLE change_log ADD COLUMN slots INTEGER'
        ),
        Step(
            table='change_log',
            column='need_id',
            statement='ALTER TABLE change_log ADD COLUMN need_id TEXT'
        ),
        # Remove 'entry', because it is NOT NULL and new entries do not
        # have a value for it.
        Step(
            table='change_log',
            column='entry',
            removes=True,
            statement='ALTER TABLE change_log DROP COLUMN entry'
        )
    ),
    11: (
        # The calendar event's note.  It is null until the run is
        # collected again.
        Step(
            table='events',
            column='calendar_note',
            statement=(
                'ALTER TABLE events ADD COLUMN calendar_note TEXT'
            )
        ),
        Step(
            table='uncollected_events',
            column='calendar_note',
            statement=(
                'ALTER TABLE uncollected_events '
                'ADD COLUMN calendar_note TEXT'
            )
        )
    ),
    12: (
        # The volunteer count sent with each shift.
        Step(
            table='sent_shifts',
            column='slots',
            statement='ALTER TABLE sent_shifts ADD COLUMN slots INTEGER'
        ),
    )
}
