#!/usr/bin/env python3
""" Data for the collection tests. """

# Imports - Python Standard Library
from typing import Any, Callable, Dict

# Constants
# A calendar with one empty search term, so it is read once.
CALENDAR = 'events'

# A calendar with two search terms, so it is read three times.  An event
# that matches both terms is returned twice.
REPEATING_CALENDAR = 'practices'
NEED_ID = '879609'
OTHER_NEED_ID = '879610'

# A function that returns the response to a request.
Script = Callable[[Dict[str, Any]], Dict[str, Any]]


def an_item(
    identifier: str = 'gcal-1',
    summary: str = 'Wheels of Justice vs Rose City',
    start: str = '2026-09-03T19:00:00-07:00',
    end: str = '2026-09-03T21:00:00-07:00',
    description: str | None = None
) -> Dict[str, Any]:
    """ Return a calendar item.

        Like the calendar, the item does not have a description by
        default.
    """
    item: Dict[str, Any] = {
        'id': identifier,
        'summary': summary,
        'start': {'dateTime': start},
        'end': {'dateTime': end}
    }

    if description is not None:
        item['description'] = description

    return item
