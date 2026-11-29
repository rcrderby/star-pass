#!/usr/bin/env python3
""" Requests that are sent in both modes.

    These are not in 'conftest.py', because more than one directory has
    a file with that name.
"""

# The request to collect a run.
A_COLLECTION = {
    'calendar': 'events',
    'window': {'start': '2026-09-01', 'end': '2026-10-01'}
}

# The request to collect a run again with no changes.
NO_CHANGES = {'expectedChangeCount': 0}

# The request to send a run with no shifts.
NOTHING_TO_SEND = {'expectedShiftCount': 0}
