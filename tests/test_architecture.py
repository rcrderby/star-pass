#!/usr/bin/env python3
""" Tests for the architecture diagrams.

    These tests check that the committed diagrams are current. They
    also check that the networks match 'compose.yaml' and that the paths
    match the API specification.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
import json
import re
from pathlib import Path
from typing import Set

# Imports - Third-Party
import pytest
import yaml

# Imports - Local
from _scripts import loaded_script

# Constants
REPOSITORY_ROOT = Path(__file__).parent.parent
SCRIPTS = REPOSITORY_ROOT / 'scripts'
GENERATOR = SCRIPTS / 'generate_architecture.py'
DRAWING_MODULE = SCRIPTS / '_drawing.py'
COMPOSE_FILE = REPOSITORY_ROOT / 'compose.yaml'
CONTRACT_FILE = REPOSITORY_ROOT / 'docs' / 'api' / 'openapi.json'

# Matches a path in a diagram. The diagrams use '{id}' for every path
# parameter, so compare the paths without the parameters' names.
ADDRESS = re.compile(r'/v1/[\w\-{}/]+')
PARAMETER = re.compile(r'{[^}]*}')


def _shapes(addresses: Set[str]) -> Set[str]:
    """ Remove the names of the path parameters.

        Args:
            addresses (Set[str]):
                The paths, with their parameter names.

        Returns:
            shapes (Set[str]):
                The paths, without the parameters' names.
    """

    return {
        PARAMETER.sub('{}', address)
        for address in addresses
    }


DRAWING = loaded_script('_drawing', DRAWING_MODULE)
ARCHITECTURE = loaded_script('generate_architecture', GENERATOR)

# This text is 226 wide as a heading and 191 wide on other lines.
# Without padding, a width of 244 leaves 220, and 264 leaves 240.
#
# Keep both widths close to 226. If the padding were removed only once,
# 244 would leave 232, and the text would fit.
LABEL = 'a label thirty characters wide'
NARROW = 244
WIDE = 264


def _one_box(width: int, lines=None):
    """ Create a diagram with one box.

        Args:
            width (int):
                The box's width.

            lines (Optional[Tuple[str, ...]]):
                The box's text. Defaults to LABEL.

        Returns:
            diagram (Diagram):
                A diagram with one box.
    """

    return DRAWING.Diagram(
        name='one-box',
        title='One box, and what it says',
        description='A box built to measure, for the checks below.',
        size=(width + 40, 100),
        frames=(),
        boxes=(
            DRAWING.Box(
                name='box',
                kind='service',
                at=(20, 20, width, 60),
                lines=lines or (LABEL,)
            ),
        ),
        edges=()
    )


DRIFT_MESSAGE = (
    'A committed diagram no longer matches the generator. Run '
    f'"{ARCHITECTURE.REGENERATE_COMMAND}" and commit the result.'
)

DIAGRAMS = ARCHITECTURE.DIAGRAMS
BY_NAME = {diagram.name: diagram for diagram in DIAGRAMS}


@pytest.fixture(name='committed')
def fixture_committed():
    def read(name: str) -> str:
        path = ARCHITECTURE.OUTPUT_DIRECTORY / f'{name}.svg'

        return path.read_text(encoding='utf-8')

    return read


def _two_boxes(start: str = 'here:right'):
    """ Return a diagram with two boxes and an arrow.

        Args:
            start (str):
                The start of the arrow.

        Returns:
            diagram (Diagram):
                Return two boxes, with an arrow from 'start' to the
                second one.
    """

    def box(name: str, left: int):
        return DRAWING.Box(
            name=name,
            kind='service',
            at=(left, 20, 100, 60),
            lines=('a box',)
        )

    return DRAWING.Diagram(
        name='two-boxes',
        title='Two boxes, and an arrow',
        description='A diagram built to measure, for the checks below.',
        size=(300, 100),
        frames=(),
        boxes=(box('here', 20), box('there', 180)),
        edges=(DRAWING.Edge(start=start, end='there:left'),)
    )


class TestTheCommittedCopies:
    @pytest.mark.parametrize('diagram', DIAGRAMS, ids=lambda d: d.name)
    def test_a_committed_copy_matches_the_generator(
        self,
        diagram,
        committed
    ) -> None:
        drawn = DRAWING.render(diagram=diagram)

        assert committed(diagram.name) == drawn, DRIFT_MESSAGE

    def test_every_diagram_is_committed(self) -> None:
        # Check for files that have no diagram. Another test
        # checks that each diagram has a file.
        written = {
            path.stem
            for path in ARCHITECTURE.OUTPUT_DIRECTORY.glob('*.svg')
        }

        assert written == set(BY_NAME)


class TestWritingTheFiles:
    """ The test above compares the diagrams, and not the files.

        Other tests use 'render', so test the command that writes the
        files.
    """

    def test_one_file_is_written_for_each_diagram(self, tmp_path) -> None:
        written = ARCHITECTURE.write(directory=tmp_path)

        assert {path.name for path in written} == {
            f'{diagram.name}.svg' for diagram in DIAGRAMS
        }

    def test_what_is_written_is_what_is_drawn(self, tmp_path) -> None:
        ARCHITECTURE.write(directory=tmp_path)

        for diagram in DIAGRAMS:
            written = tmp_path / f'{diagram.name}.svg'

            assert written.read_text(encoding='utf-8') == DRAWING.render(
                diagram=diagram
            )


class TestWhatAnArrowMayName:
    """ Test the errors for invalid arrows.

        An arrow must start and end at a box that exists, and at one of
        its sides. Other tests check the real diagrams.
    """

    def test_an_arrow_naming_a_box_that_is_absent_is_refused(
        self
    ) -> None:
        with pytest.raises(DRAWING.NoSuchAnchor):
            DRAWING.render(diagram=_two_boxes(start='absent:right'))

    def test_an_arrow_naming_a_side_that_is_absent_is_refused(
        self
    ) -> None:
        with pytest.raises(DRAWING.NoSuchAnchor):
            DRAWING.render(diagram=_two_boxes(start='here:middle'))

    def test_an_arrow_naming_both_properly_is_drawn(self) -> None:
        # Check that a valid arrow is drawn.
        assert '<line' in DRAWING.render(diagram=_two_boxes())

    @pytest.mark.parametrize('diagram', DIAGRAMS, ids=lambda d: d.name)
    def test_no_two_boxes_share_a_name(self, diagram) -> None:
        # Arrows use a box's name, so each name must be unique.
        names = [box.name for box in diagram.boxes]

        assert len(names) == len(set(names))


class TestALabelThatDoesNotFit:
    """ Tests for labels that are too wide.

        Use widths that are close to the limit. LABEL is 226 wide as a
        heading and 191 wide on other lines.
    """

    def test_a_heading_wider_than_its_box_is_refused(self) -> None:
        with pytest.raises(DRAWING.LabelTooWide):
            DRAWING.render(diagram=_one_box(width=NARROW))

    def test_the_same_heading_fits_a_wider_box(self) -> None:
        # Check that the text is drawn in a wider box.
        assert LABEL in DRAWING.render(diagram=_one_box(width=WIDE))

    def test_a_line_below_the_heading_is_measured_smaller(self) -> None:
        # Only the first line uses the heading size.
        drawn = DRAWING.render(
            diagram=_one_box(width=NARROW, lines=('short', LABEL))
        )

        assert LABEL in drawn


class TestWhatThePicturesClaim:
    def test_the_networks_drawn_are_the_networks_deployed(self) -> None:
        compose = yaml.safe_load(
            COMPOSE_FILE.read_text(encoding='utf-8')
        )
        drawn = {
            frame.label.removesuffix(' network')
            for frame in BY_NAME['topology'].frames
        }

        assert drawn == set(compose['networks'])

    def test_the_addresses_drawn_are_addresses_the_contract_has(
        self
    ) -> None:
        contract = json.loads(
            CONTRACT_FILE.read_text(encoding='utf-8')
        )
        drawn = {
            match
            for box in BY_NAME['run-paths'].boxes
            for line in box.lines
            for match in ADDRESS.findall(line)
        }

        assert drawn, 'No address was found in the picture at all.'
        assert _shapes(drawn) <= _shapes(set(contract['paths']))
