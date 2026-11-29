#!/usr/bin/env python3
""" Converts a calendar event's description to text.

    Descriptions can be plain text or HTML.

    Convert a description before storing it, so that clients do not
    receive HTML.
"""

# Imports - Python Standard Library
from html import unescape
from html.parser import HTMLParser
from typing import List, Optional
import re

# The tags that end a line of text.
_BREAKS_AFTER = frozenset({
    'br', 'div', 'li', 'p', 'td', 'tr', 'table', 'ul', 'ol', 'h1',
    'h2', 'h3', 'h4', 'h5', 'h6'
})

# The maximum length of a note. The API returns every event's note.
NOTE_LIMIT = 1000

# The elements whose contents are not included in a note.
_NOT_PROSE = frozenset({'script', 'style'})

# Matches repeated spaces in a line, and repeated blank lines.
_SPACES = re.compile(r'[^\S\n]+')
_BLANK_LINES = re.compile(r'\n{2,}')


class _Text(HTMLParser):
    """ Extracts text from HTML, with a line for each block. """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: List[str] = []
        self.skipping = 0

    def handle_data(
            self,
            data: str
    ) -> None:
        """ Keep the text, unless it is in an excluded element. """

        if self.skipping == 0:
            self.parts.append(data)

        return None

    def handle_starttag(
            self,
            tag: str,
            attrs: list
    ) -> None:
        """ Start a new line for a tag with no content, such as '<br>'. """

        del attrs

        if tag in _NOT_PROSE:
            self.skipping += 1
        elif tag == 'br':
            self.parts.append('\n')

        return None

    def handle_endtag(
            self,
            tag: str
    ) -> None:
        """ Start a new line after a block of text. """

        if tag in _NOT_PROSE:
            self.skipping = max(self.skipping - 1, 0)
        elif tag in _BREAKS_AFTER:
            self.parts.append('\n')

        return None


def as_text(
        description: Optional[str]
) -> Optional[str]:
    """ Convert a League Calendar description to text.

        Args:
            description (str | None):
                The description, which may be plain text, HTML, blank,
                or missing.

        Returns:
            note (str | None):
                The text, up to 'NOTE_LIMIT' characters, or None when
                the description has no text.
    """

    if not description:
        return None

    reader = _Text()
    reader.feed(description)
    reader.close()

    # Unescape the text again, because the parser can leave entities
    # from plain text.
    text = unescape(''.join(reader.parts))

    text = _SPACES.sub(' ', text)
    text = _BLANK_LINES.sub('\n', text)
    text = '\n'.join(line.strip() for line in text.split('\n'))
    text = text.strip()

    if not text:
        return None

    return text[:NOTE_LIMIT]
