#!/usr/bin/env python3
""" Draw the architecture diagrams and write them to 'docs/architecture'.

    Run this after changing the deployment or a run's steps, and commit
    the files that it writes.  Deployment changes include its services,
    its networks and where its credentials are stored:

        python scripts/generate_architecture.py

    To change a diagram, edit its boxes, frames and arrows below, and
    not its SVG file.

    Each position is set by hand.  The script stops if a label is too
    wide for its box, or if an arrow uses a box or a side that does not
    exist.

    '_drawing.py' draws the diagrams.  'tests/test_architecture.py'
    fails if a committed file is out of date.
"""

# Imports - Python Standard Library
import sys
from pathlib import Path
from typing import Tuple

# Imports - Local
from _drawing import Box, Diagram, Edge, Frame, Note, render

# The output directory and the command to update the files.  A test
# shows this command if a file is out of date.
OUTPUT_DIRECTORY = Path(__file__).parent.parent / 'docs' / 'architecture'
REGENERATE_COMMAND = 'python scripts/generate_architecture.py'

# The deployment, from left to right.  Only Caddy publishes a port. The
# two frames are the networks in 'compose.yaml'.  Only the frontend
# service is on both networks.
TOPOLOGY = Diagram(
    name='topology',
    title='star-pass deployment: two networks, one published port',
    description=(
        'A browser reaches Caddy, the only service publishing a port. '
        'Caddy proxies to the frontend on the edge network. The '
        'frontend proxies to the API on the backend network. Caddy is '
        'not on the backend network. Only the API has the Amplify '
        'token and the database, and only the API reaches Amplify '
        'and the League Calendar.'
    ),
    size=(1060, 470),
    frames=(
        Frame(label='edge network', at=(184, 118, 430, 176)),
        Frame(label='backend network', at=(394, 136, 460, 252))
    ),
    boxes=(
        Box(
            name='browser',
            kind='actor',
            at=(24, 156, 130, 98),
            lines=('Browser', 'no credential', 'session cookie')
        ),
        Box(
            name='caddy',
            kind='service',
            at=(204, 156, 160, 98),
            lines=(
                'Caddy',
                'only published port',
                '80 and 443',
                'TLS ends here'
            )
        ),
        Box(
            name='frontend',
            kind='service',
            at=(414, 156, 180, 98),
            lines=(
                'Frontend',
                'adds the API token',
                'checks the origin',
                'no Amplify token'
            )
        ),
        Box(
            name='api',
            kind='service',
            at=(644, 156, 180, 98),
            lines=(
                'API',
                'has AMPLIFY_TOKEN',
                'reads ./.env read-only',
                'owns the database'
            )
        ),
        Box(
            name='database',
            kind='store',
            at=(659, 300, 150, 58),
            lines=('star_pass.db', 'a named volume')
        ),
        Box(
            name='amplify',
            kind='external',
            at=(884, 141, 150, 58),
            lines=('Amplify', 'read and written')
        ),
        Box(
            name='calendar',
            kind='external',
            at=(884, 225, 150, 58),
            lines=('League Calendar', 'read at collection')
        )
    ),
    edges=(
        Edge(start='browser:right', end='caddy:left', label='HTTPS'),
        Edge(start='caddy:right', end='frontend:left', label='HTTP'),
        Edge(start='frontend:right', end='api:left', label='HTTP'),
        Edge(start='api:bottom', end='database:top'),
        Edge(
            start='api:right',
            end='amplify:left',
            shift=(-18, 0)
        ),
        Edge(
            start='api:right',
            end='calendar:left',
            shift=(18, 0)
        )
    ),
    notes=(
        Note(
            at=(24, 424),
            text=(
                'Caddy is not on the backend network. The frontend is '
                'the only path to the API, the service with the Amplify '
                'token.'
            )
        ),
        Note(
            at=(24, 444),
            text=(
                'Neither application service publishes a port. The API '
                'documentation at /docs and /redoc may not be reached '
                'from the host.'
            )
        )
    )
)

# The steps in a run.  The middle column shows the four steps in order,
# and the other columns show what each step uses.  The scheduled Slack
# message is below the line, and is separate.
RUN_PATHS = Diagram(
    name='run-paths',
    title='A run, and what each step touches',
    description=(
        'A run collects a date range, is reviewed, is previewed and is '
        'sent. Every step reads the database. Collecting reads the '
        'League Calendar and the Amplify listings. The preview reads '
        'Amplify, and the send reads and writes it. Collecting and '
        'sending run as jobs, watched over the job stream. The '
        'scheduled Slack post runs elsewhere and touches none of it.'
    ),
    size=(1060, 870),
    frames=(),
    boxes=(
        Box(
            name='page',
            kind='actor',
            at=(300, 64, 360, 56),
            lines=(
                'The web UI in the browser',
                'every call below goes through Caddy and the frontend'
            )
        ),
        Box(
            name='database',
            kind='store',
            at=(60, 150, 190, 424),
            lines=(
                'star_pass.db',
                'runs, revisions,',
                'events, the change',
                'log, and the shifts',
                'a send recorded',
                '',
                'read by every step',
                'below, written by',
                'all but the preview'
            )
        ),
        Box(
            name='collect',
            kind='flow',
            at=(300, 150, 360, 88),
            lines=(
                '1. Collect',
                'POST /v1/runs',
                'runs as a job on a thread',
                'watched over the job stream below'
            )
        ),
        Box(
            name='review',
            kind='flow',
            at=(300, 262, 360, 88),
            lines=(
                '2. Review',
                'GET /v1/runs/{id}',
                'POST and PATCH /v1/runs/{id}/events',
                'every edit writes a log entry'
            )
        ),
        Box(
            name='preview',
            kind='flow',
            at=(300, 374, 360, 88),
            lines=(
                '3. Preview',
                'GET /v1/runs/{id}/preview',
                'reads Amplify before it answers',
                'read only'
            )
        ),
        Box(
            name='send',
            kind='flow',
            at=(300, 486, 360, 88),
            lines=(
                '4. Send',
                'POST /v1/runs/{id}/send',
                'runs as a job on a thread',
                'resumable where it was interrupted'
            )
        ),
        Box(
            name='stream',
            kind='service',
            at=(300, 598, 360, 76),
            lines=(
                'The job stream',
                'GET /v1/jobs/{id}/events',
                'server-sent, and passed on unbuffered'
            )
        ),
        Box(
            name='calendar',
            kind='external',
            at=(710, 88, 320, 76),
            lines=(
                'League Calendar',
                'the events in the date range',
                'read once, at collection'
            )
        ),
        Box(
            name='amplify',
            kind='external',
            at=(710, 262, 320, 312),
            lines=(
                'Amplify',
                'the listings, read at collection',
                'the shifts it already has,',
                'read again at preview and',
                'once more per opportunity',
                'as a send writes to it',
                '',
                'the only service outside',
                'this host a run writes to'
            )
        ),
        Box(
            name='runner',
            kind='external',
            at=(60, 752, 230, 76),
            lines=(
                'GitHub Actions',
                'Wednesday and Friday',
                '18:12 UTC'
            )
        ),
        Box(
            name='image',
            kind='service',
            at=(330, 752, 230, 76),
            lines=(
                'The slim image',
                'star-pass -s',
                'no database, no web UI'
            )
        ),
        Box(
            name='upstream',
            kind='external',
            at=(600, 752, 190, 76),
            lines=('Amplify', 'read only')
        ),
        Box(
            name='slack',
            kind='external',
            at=(830, 752, 170, 76),
            lines=('Slack', 'one post')
        )
    ),
    edges=(
        Edge(start='page:bottom', end='collect:top'),
        Edge(start='collect:bottom', end='review:top'),
        Edge(start='review:bottom', end='preview:top'),
        Edge(start='preview:bottom', end='send:top'),
        Edge(
            start='database:right',
            end='collect:left',
            both_ways=True,
            shift=(-168, 0)
        ),
        Edge(
            start='database:right',
            end='review:left',
            both_ways=True,
            shift=(-56, 0)
        ),
        Edge(
            start='database:right',
            end='preview:left',
            shift=(56, 0)
        ),
        Edge(
            start='database:right',
            end='send:left',
            both_ways=True,
            shift=(168, 0)
        ),
        Edge(
            start='collect:right',
            end='calendar:left',
            shift=(-20, 0)
        ),
        Edge(
            start='collect:right',
            end='amplify:left',
            shift=(30, -118)
        ),
        Edge(
            start='preview:right',
            end='amplify:left',
            shift=(0, -18)
        ),
        Edge(start='send:right', end='amplify:left', shift=(0, 82)),
        Edge(start='send:bottom', end='stream:top', dashed=True),
        Edge(start='runner:right', end='image:left'),
        Edge(start='image:right', end='upstream:left'),
        Edge(start='upstream:right', end='slack:left')
    ),
    notes=(
        Note(
            at=(24, 722),
            text='The scheduled Slack post, separate from everything '
                 'above',
            style='section'
        ),
        Note(
            at=(24, 852),
            text=(
                'It runs on a temporary GitHub machine, from an image '
                'with only what the summary needs: no API service, '
                'frontend, database or web UI.'
            )
        )
    ),
    rules=(700,)
)

DIAGRAMS = (TOPOLOGY, RUN_PATHS)


def write(
        directory: Path = OUTPUT_DIRECTORY
) -> Tuple[Path, ...]:
    """ Draw every diagram and write it where it belongs.

        Args:
            directory (Path):
                Where the files go.  Created when it is absent.

        Returns:
            written (Tuple[Path, ...]):
                The files, in the order they were written.
    """

    directory.mkdir(parents=True, exist_ok=True)
    written = []

    for diagram in DIAGRAMS:
        path = directory / f'{diagram.name}.svg'
        path.write_text(render(diagram=diagram), encoding='utf-8')
        written.append(path)

    return tuple(written)


def main() -> int:
    """ Write every diagram and report where each one went.

        Args:
            None.

        Returns:
            status (int):
                Zero, for a process that succeeded.
    """

    for path in write():
        print(f'Wrote {path}')

    return 0


if __name__ == '__main__':
    sys.exit(main())
