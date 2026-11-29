""" Tests for converting a calendar event's description to text. """
# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Third-Party
import pytest

# Imports - Local
from star_pass._calendar_note import NOTE_LIMIT, as_text


class TestWhatTheCalendarWrote:
    @pytest.mark.parametrize(
        'description, expected',
        [
            # Plain text.
            (
                'G2: Doors at 1 PM, Game at 1:30 PM',
                'G2: Doors at 1 PM, Game at 1:30 PM'
            ),
            # An HTML table.
            (
                '<br><table><colgroup><col /></colgroup><tbody><tr><td>'
                'Doors at 6 PM, Game at 7 PM</td></tr></tbody></table>',
                'Doors at 6 PM, Game at 7 PM'
            ),
            # Remove formatting, and keep the text on one line.
            ('<b>Doors</b> at <i>6 PM</i>', 'Doors at 6 PM'),
            ('Tacos &amp; Rollers', 'Tacos & Rollers'),
        ]
    )
    def test_a_description_becomes_the_sentence_it_holds(
        self, description, expected
    ) -> None:
        assert as_text(description=description) == expected

    @pytest.mark.parametrize(
        'description, expected',
        [
            ('<p>Doors at 6 PM</p><p>Game at 7 PM</p>',
             'Doors at 6 PM\nGame at 7 PM'),
            ('Doors at 6 PM<br>Game at 7 PM',
             'Doors at 6 PM\nGame at 7 PM'),
            ('<tr><td>One</td></tr><tr><td>Two</td></tr>', 'One\nTwo'),
        ]
    )
    def test_a_block_of_text_keeps_its_own_line(
        self, description, expected
    ) -> None:
        # Keep each line separate.
        assert as_text(description=description) == expected

    @pytest.mark.parametrize(
        'description',
        ['<script>alert(1)</script>', '<style>td{color:red}</style>']
    )
    def test_what_is_not_prose_is_not_kept(self, description) -> None:
        # The contents of these elements are not part of the note.
        assert as_text(description=f'{description}Doors at 6') == 'Doors at 6'

    @pytest.mark.parametrize(
        'description',
        [None, '', '   ', '<div>   </div>', '<br><br>']
    )
    def test_nothing_written_is_nothing_stored(self, description) -> None:
        # Return None, and not an empty string.
        assert as_text(description=description) is None

    def test_a_long_description_is_capped(self) -> None:
        # It crosses the wire on every read of every row of a run.
        assert len(as_text(description='x' * (NOTE_LIMIT * 3))) == NOTE_LIMIT

    def test_a_tag_is_never_kept(self) -> None:
        converted = as_text(
            description='<img src=x onerror=alert(1)>Doors at 6'
        )

        assert '<' not in converted and converted == 'Doors at 6'
