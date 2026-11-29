""" Shared pytest configuration and fixtures.

    Sets test values in the environment *before* importing star_pass.
    Tests must not need a .env file or network access.
"""

# Imports - Python Standard Library
import importlib.util
import os
import sqlite3
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List

# Imports - Third-Party
import dotenv

# Do not load a real .env file, because its values could change the test
# results.  star_pass loads it when it is imported, so replace
# 'load_dotenv' first.
dotenv.load_dotenv = lambda *args, **kwargs: False

# Set these before importing star_pass.  Do not use real values.
os.environ.setdefault('AMPLIFY_TOKEN', 'test-amplify-token')
os.environ.setdefault('GCAL_TOKEN', 'test-gcal-token')
# Test IDs for the calendars, which have no default values.
os.environ.setdefault('GCAL_EVENTS_CAL_ID', 'test-events-calendar-id')
os.environ.setdefault('GCAL_PRACTICES_CAL_ID', 'test-practices-calendar-id')
# Tests for a missing credential must delete it with monkeypatch.
os.environ.setdefault('SLACK_BOT_TOKEN', 'test-slack-not-a-real-token')
# This must meet the API token's minimum length.
os.environ.setdefault(
    'STAR_PASS_API_TOKEN',
    'test-star-pass-api-value-not-a-real-one'
)
# This must meet the session secret's minimum length.  The test client
# uses HTTP, so turn off Secure cookies.
os.environ.setdefault(
    'STAR_PASS_SESSION_SECRET',
    'test-star-pass-signing-value-not-a-real-one'
)
os.environ.setdefault('STAR_PASS_COOKIES_SECURE', 'false')

# The fixtures that replace external services.
pytest_plugins = ('_upstream',)

# Imports below intentionally follow the env setup above.
# pylint: disable=wrong-import-position

# Imports - Third-Party
import pytest  # noqa: E402
# Pytest finds fixtures that are imported here.
# pylint: disable-next=unused-import
from documents import (  # noqa: E402,F401
    fixture_make_event_document,
    fixture_make_run_document,
    fixture_window_document
)
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

# Imports - Local
from star_pass import _database  # noqa: E402
from star_pass import _models  # noqa: E402
from star_pass._database import connect  # noqa: E402
from star_pass._helpers import Helpers  # noqa: E402
from star_pass._job_runner import JobRunner  # noqa: E402
from star_pass._records import (  # noqa: E402
    Event,
    EventRole,
    JOB_KIND_COLLECT,
    JOB_KIND_SEND,
    JOB_STATUS_SUCCEEDED,
    LogEntry,
    Match,
    MATCH_KIND_FUZZY,
    OP_NUDGE,
    Opportunity,
    RUN_STATUS_UNSENT,
    ShiftIdentity,
    UncollectedEvent,
    UNCOLLECTED_ALL_DAY,
    UNCOLLECTED_EXCLUDED,
    UNCOLLECTED_SEARCH,
    UNCOLLECTED_UNTITLED
)
from star_pass._repository import (  # noqa: E402
    ChangeLogRepository,
    EventRepository,
    IdempotencyRepository,
    JobRepository,
    RevisionRepository,
    RunRepository,
    SentShiftRepository,
    UncollectedRepository,
    UnmatchedTitleRepository
)
from star_pass_api import create_app  # noqa: E402
from star_pass_api._defaults import API_PRINCIPAL_ID  # noqa: E402
from star_pass_cli._commands import run_command  # noqa: E402
from star_pass_cli._mode import API_URL_VARIABLE  # noqa: E402


# The entry point is a script, so it is not on the import path.
ENTRY_POINT = Path(__file__).resolve().parent.parent / 'app' / '__main__.py'


def load_entry_point() -> Any:
    """ Return 'app/__main__.py' as an importable module.

        Uses a name other than '__main__', so that the script does not
        run when it is imported.
    """
    spec = importlib.util.spec_from_file_location(
        'star_pass_main',
        ENTRY_POINT
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


@pytest.fixture(name='entry_point')
def fixture_entry_point() -> Any:
    """ Return the entry point. """
    return load_entry_point()


@pytest.fixture
def helpers() -> Helpers:
    """ Return a fresh Helpers instance for each test. """
    return Helpers()


@pytest.fixture(name='database_path')
def fixture_database_path(tmp_path: Path) -> Path:
    """ Return a path for a database that does not exist yet. """
    return tmp_path / 'state' / 'star_pass.db'


@pytest.fixture(name='connection')
def fixture_connection(database_path: Path) -> Iterator[sqlite3.Connection]:
    """ Return a connection to an empty database of this test's own. """
    open_connection = connect(path=database_path)
    yield open_connection
    open_connection.close()


@pytest.fixture(name='connect_to_database')
def fixture_connect_to_database(
    database_path: Path
) -> Callable[[], sqlite3.Connection]:
    """ Return a way to open a connection to the test's database.

        A SQLite connection must stay on one thread, so other threads
        use this function to open their own.
    """
    return partial(connect, path=database_path)


@pytest.fixture(name='runs')
def fixture_runs(connection: sqlite3.Connection) -> RunRepository:
    """ Return a run repository on the test's database. """
    return RunRepository(connection=connection)


@pytest.fixture(name='revisions')
def fixture_revisions(connection: sqlite3.Connection) -> RevisionRepository:
    """ Return a revision repository on the test's database. """
    return RevisionRepository(connection=connection)


@pytest.fixture(name='events')
def fixture_events(connection: sqlite3.Connection) -> EventRepository:
    """ Return an event repository on the test's database. """
    return EventRepository(connection=connection)


@pytest.fixture(name='change_log')
def fixture_change_log(connection: sqlite3.Connection) -> ChangeLogRepository:
    """ Return a change log repository on the test's database. """
    return ChangeLogRepository(connection=connection)


@pytest.fixture(name='jobs')
def fixture_jobs(connection: sqlite3.Connection) -> JobRepository:
    """ Return a job repository on the test's database. """
    return JobRepository(connection=connection)


@pytest.fixture(name='sent')
def fixture_sent(connection: sqlite3.Connection) -> SentShiftRepository:
    """ Return a sent shift repository on the test's database. """
    return SentShiftRepository(connection=connection)


@pytest.fixture(name='uncollected')
def fixture_uncollected(
    connection: sqlite3.Connection
) -> UncollectedRepository:
    """ Return an uncollected event repository on the database. """
    return UncollectedRepository(connection=connection)


@pytest.fixture(name='unmatched')
def fixture_unmatched(
    connection: sqlite3.Connection
) -> UnmatchedTitleRepository:
    """ Return an unmatched title repository on the database. """
    return UnmatchedTitleRepository(connection=connection)


@pytest.fixture(name='idempotency')
def fixture_idempotency(
    connection: sqlite3.Connection
) -> IdempotencyRepository:
    """ Return an idempotency repository on the test's database. """
    return IdempotencyRepository(connection=connection)


@pytest.fixture(name='shift_identity')
def fixture_shift_identity() -> ShiftIdentity:
    """ Return one shift's identity: need, date, start and end. """
    return ('123456', '2026-09-05', '18:00', '20:00')


@pytest.fixture(name='run_id')
def fixture_run_id(runs: RunRepository) -> str:
    """ Return the ID of a run stored with a one-month window. """
    return runs.create(
        calendar='practices',
        window_start='2026-09-01',
        window_end='2026-10-01'
    ).id


@pytest.fixture(name='other_run_id')
def fixture_other_run_id(runs: RunRepository) -> str:
    """ Return the ID of a second run, for a test that needs two. """
    return runs.create(
        calendar='events',
        window_start='2026-09-01',
        window_end='2026-10-01'
    ).id


@pytest.fixture(name='revision')
def fixture_revision(
    revisions: RevisionRepository,
    run_id: str
) -> int:
    """ Return the number of a first, empty revision of the run. """
    return revisions.create(run_id=run_id, replacing=True).number


@pytest.fixture(name='collected')
def fixture_collected(
    events: EventRepository,
    runs: RunRepository,
    run_id: str,
    revision: int,
    make_event: Callable[..., Event]
) -> str:
    """ Return a run with one event in its first revision.

        The run's status is 'unsent', as it is after a collection.
    """
    events.add(
        run_id=run_id,
        revision=revision,
        event=make_event()
    )
    runs.set_status(run_id=run_id, status=RUN_STATUS_UNSENT)

    return run_id


@pytest.fixture(name='edited')
def fixture_edited(
    events: EventRepository,
    revisions: RevisionRepository,
    collected: str,
    make_event: Callable[..., Event]
) -> str:
    """ Return that run with a second revision moving the event. """
    revisions.create(run_id=collected)
    events.replace(
        run_id=collected,
        revision=2,
        event=make_event(shift_start='19:45')
    )

    return collected


@pytest.fixture(name='populated')
# pylint: disable-next=too-many-arguments,too-many-positional-arguments
def fixture_populated(
    add_log_entry: Callable[..., None],
    edited: str,
    events: EventRepository,
    job_id: str,
    make_event: Callable[..., Event],
    make_opportunity: Callable[..., Opportunity],
    runs: RunRepository
) -> str:
    """ Return a run with several types of data.

        Has two revisions, a repeated event, an event that blocks the
        run, a fuzzy match, an opportunity, and a change log entry.
    """
    del job_id

    runs.set_opportunities(
        run_id=edited,
        opportunities=[make_opportunity()]
    )
    events.add(
        run_id=edited,
        revision=2,
        event=make_event(
            id='event-2',
            match=Match(kind=MATCH_KIND_FUZZY, keyword=None, score=71)
        )
    )
    events.add(
        run_id=edited,
        revision=2,
        event=make_event(id='event-3', category=None, roles=())
    )
    events.add(
        run_id=edited,
        revision=2,
        event=make_event(id='event-4', added_by_hand=True)
    )
    add_log_entry(
        run_id=edited,
        revision=2,
        subject='Adult Scrimmages',
        minutes=30
    )

    return edited


@pytest.fixture(name='not_collected')
def fixture_not_collected(
    uncollected: UncollectedRepository
) -> Callable[[str], List[Any]]:
    """ Return a way to record what a run's window left out.

        Has one event for each reason.  Only the first can be added.
        The dates are not in the same order as the reasons.
    """

    def record(run_id: str) -> List[Any]:
        """ Store one left-out event per reason, and return them. """
        rows = [
            UncollectedEvent(
                id='gcal-8',
                reason=UNCOLLECTED_UNTITLED,
                date='2026-09-08',
                calendar_start='08:00',
                calendar_end='09:00'
            ),
            UncollectedEvent(
                id='gcal-9',
                reason=UNCOLLECTED_ALL_DAY,
                title='Board Retreat',
                date='2026-09-09'
            ),
            UncollectedEvent(
                id='gcal-10',
                reason=UNCOLLECTED_EXCLUDED,
                title='CANCELED: Adult Scrimmages',
                date='2026-09-10',
                calendar_start='19:00',
                calendar_end='21:00'
            ),
            UncollectedEvent(
                id='gcal-11',
                reason=UNCOLLECTED_SEARCH,
                title='Junior Bout',
                date='2026-09-11',
                calendar_start='18:00',
                calendar_end='20:00'
            )
        ]
        uncollected.replace(run_id=run_id, uncollected=rows)

        return rows

    return record


@pytest.fixture(name='add_second_event')
def fixture_add_second_event(
    events: EventRepository,
    collected: str,
    revision: int,
    make_event: Callable[..., Event]
) -> Callable[..., None]:
    """ Return a way to add one more event to the collected run. """

    def add(**overrides: Any) -> None:
        """ Add an event, replacing any field named in 'overrides'. """
        events.add(
            run_id=collected,
            revision=revision,
            event=make_event(id='event-2', **overrides)
        )

    return add


@pytest.fixture(name='add_log_entry')
def fixture_add_log_entry(
    change_log: ChangeLogRepository
) -> Callable[..., None]:
    """ Return a way to append one entry to a run's change log. """

    def add(
        run_id: str,
        revision: int,
        action: str = OP_NUDGE,
        **values: Any
    ) -> None:
        """ Append one entry, recorded against the one principal.

            Adds a nudge by default.
        """
        change_log.add(
            run_id=run_id,
            revision=revision,
            principal_id=API_PRINCIPAL_ID,
            recorded=LogEntry(action=action, **values)
        )

    return add


@pytest.fixture(name='job_principal')
def fixture_job_principal() -> str:
    """ Return the principal ID for test jobs. """
    return 'static-token'


@pytest.fixture(name='job_id')
def fixture_job_id(
    jobs: JobRepository,
    run_id: str,
    job_principal: str
) -> str:
    """ Return the ID of a queued collect job for the run. """
    return jobs.create(
        run_id=run_id,
        kind=JOB_KIND_COLLECT,
        principal_id=job_principal
    ).id


@pytest.fixture(name='finished_job')
def fixture_finished_job(
    jobs: JobRepository,
    job_principal: str,
    run_id: str
) -> str:
    """ Return a job that has ended, with an entry in its log. """
    job = jobs.create(
        run_id=run_id,
        kind=JOB_KIND_SEND,
        principal_id=job_principal
    )
    jobs.start(job_id=job.id)
    jobs.add_event(job_id=job.id, kind='step')
    jobs.finish(job_id=job.id, status=JOB_STATUS_SUCCEEDED)

    return job.id


@pytest.fixture(name='labelled')
def fixture_labelled(
    runs: RunRepository,
    collected: str,
    make_opportunity: Callable[..., Opportunity]
) -> str:
    """ Return the collected run with its opportunity stored. """
    runs.set_opportunities(
        run_id=collected,
        opportunities=[make_opportunity()]
    )

    return collected


@pytest.fixture(name='build_parser')
def fixture_build_parser(
    entry_point: Any
) -> Callable[[], Any]:
    """ Return the entry point's parser builder. """
    return entry_point.build_parser


@pytest.fixture(name='cli')
def fixture_cli(
    build_parser: Callable[[], Any],
    monkeypatch: pytest.MonkeyPatch,
    service_database: Path
) -> Callable[..., int]:
    """ Return a way to run a command against the test's database.

        Uses the real client with a test database.
    """
    del service_database

    monkeypatch.delenv(API_URL_VARIABLE, raising=False)

    def run(*argv: str) -> int:
        """ Parse the arguments and run what they selected. """
        return run_command(args=build_parser().parse_args(argv))

    return run


@pytest.fixture(name='working_on')
def fixture_working_on(
    jobs: JobRepository
) -> Callable[..., Any]:
    """ Return a way to put a running job on a run. """

    def start(
        run_id: str,
        kind: str = JOB_KIND_SEND,
        principal_id: str = 'someone-else'
    ) -> Any:
        """ Return a job that has begun on that run. """
        job = jobs.create(
            run_id=run_id,
            kind=kind,
            principal_id=principal_id
        )
        jobs.start(job_id=job.id)

        return job

    return start


def an_event(**overrides: Any) -> Event:
    """ Return an event, replacing any field named in 'overrides'.

        The collected category is the same as the category by default.
    """
    fields: dict = {
        'id': 'event-1',
        'title': 'Adult Scrimmages',
        'date': '2026-09-03',
        'calendar_start': '19:00',
        'calendar_end': '21:00',
        'shift_start': '19:15',
        'shift_end': '21:30',
        'category': 'scrimmage',
        'roles': (
            EventRole(
                need_id='905196',
                slots=4,
                offset_start=15,
                offset_end=30,
                max_length=165,
                default_slots=4
            ),
        )
    }
    fields.update(overrides)
    fields.setdefault('collected_category', fields['category'])

    return Event(**fields)


@pytest.fixture(name='make_event')
def fixture_make_event() -> Callable[..., Event]:
    """ Return a factory building an event, with fields overridable. """
    return an_event


@pytest.fixture(name='matching_model')
def fixture_matching_model(shift_model: Callable[..., None]) -> None:
    """ Install a data model the fixture event's category is in.

        The data model does not have the category and need ID in
        'make_event', so this adds them.

        The offsets and volunteer count match the event's.

        Adds the category only to the run's calendar.
    """
    shift_model(
        categories={
            'scrimmage': a_category(
                need_ids=[a_need(identifier='905196', slots=4)]
            )
        },
        calendars=('practices',)
    )

    return None


@pytest.fixture(name='moved_event')
def fixture_moved_event(
    events: EventRepository,
    collected: str,
    revision: int,
    make_event: Callable[..., Event],
    matching_model: None
) -> str:
    """ Return the collected run, its event's shift start moved.

        The event's shift times do not match the data model.
    """
    del matching_model
    events.replace(
        run_id=collected,
        revision=revision,
        event=make_event(shift_start='18:45')
    )

    return collected


@pytest.fixture(name='make_role')
def fixture_make_role() -> Callable[..., EventRole]:
    """ Return a factory building an event role, fields overridable. """

    def build(**overrides: Any) -> EventRole:
        """ Return a role, replacing any overridden field. """
        fields: dict = {
            'need_id': '905196',
            'slots': 4,
            'offset_start': 15,
            'offset_end': 30,
            'max_length': 165,
            'default_slots': 4
        }
        fields.update(overrides)

        return EventRole(**fields)

    return build


@pytest.fixture(name='make_opportunity')
def fixture_make_opportunity() -> Callable[..., Opportunity]:
    """ Return a factory building an opportunity, fields overridable. """

    def build(**overrides: Any) -> Opportunity:
        """ Return an opportunity, replacing any overridden field. """
        fields: dict = {
            'need_id': '905196',
            'title': 'Adult Scrimmages: Skating Officials',
            'url': 'https://example.test/need/detail/905196'
        }
        fields.update(overrides)

        return Opportunity(**fields)

    return build


@pytest.fixture(name='api')
def fixture_api() -> FastAPI:
    """ Return a service of this test's own. """
    return create_app()


@pytest.fixture(name='client')
def fixture_client(api: FastAPI) -> TestClient:
    """ Return a client that returns errors as responses.

        The default client raises unexpected exceptions.
    """
    return TestClient(
        app=api,
        raise_server_exceptions=False
    )


@pytest.fixture(name='api_credential')
def fixture_api_credential() -> str:
    """ Return the token the test service authenticates against. """
    return os.environ['STAR_PASS_API_TOKEN']


@pytest.fixture(name='authenticated_client')
def fixture_authenticated_client(
    api: FastAPI,
    api_credential: str
) -> TestClient:
    """ Return a client that presents a valid bearer token. """
    return TestClient(
        app=api,
        raise_server_exceptions=False,
        headers={'Authorization': f'Bearer {api_credential}'}
    )


@pytest.fixture(name='service_database')
def fixture_service_database(
    monkeypatch: pytest.MonkeyPatch,
    database_path: Path
) -> Path:
    """ Point the service at the test's own database.

        Changes the path of the service's database.
    """
    monkeypatch.setattr(_database, 'DATABASE_FILE', database_path)

    return database_path


@pytest.fixture(name='start_service')
def fixture_start_service(
    service_database: Path,
    api_credential: str
) -> Callable[[], Any]:
    """ Return a way to start a service on the test's database.

        Runs the service's startup and shutdown.  The other client does
        not.
    """
    del service_database

    @contextmanager
    def start() -> Iterator[TestClient]:
        """ Start a service and yield a client that authenticates. """
        with TestClient(
            app=create_app(),
            raise_server_exceptions=False,
            headers={'Authorization': f'Bearer {api_credential}'}
        ) as client:
            yield client

    return start


class WaitingRunner(JobRunner):
    """ A job runner that can wait for its jobs.

        Saves each job's future.  Tests must wait for a job before they
        read its results.
    """

    def __init__(self, connect_to: Any) -> None:
        """ Run one job at a time and remember them. """
        super().__init__(connect=connect_to, workers=1)
        self.futures: list = []

    def submit(self, job_id: str, work: Any) -> Any:
        """ Start a job, and save its future. """
        future = super().submit(job_id=job_id, work=work)
        self.futures.append(future)

        return future


@pytest.fixture(name='started_client')
def fixture_started_client(
    running_client: TestClient
) -> TestClient:
    """ Return a started service whose jobs a test can wait for. """
    running_client.app.state.runner = WaitingRunner(
        # pylint: disable-next=protected-access
        connect_to=running_client.app.state.runner._connect
    )

    return running_client


@pytest.fixture(name='finish_jobs')
def fixture_finish_jobs(
    started_client: TestClient
) -> Callable[[], None]:
    """ Return a way to wait for every job the service has started. """

    def wait() -> None:
        """ Wait for all of the jobs. """
        for future in started_client.app.state.runner.futures:
            future.result()

        return None

    return wait


@pytest.fixture(name='anonymous_client')
def fixture_anonymous_client(
    service_database: Path
) -> Iterator[TestClient]:
    """ Return a started service's client that presents no credential. """
    del service_database

    with TestClient(
        app=create_app(),
        raise_server_exceptions=False
    ) as client:
        yield client


@pytest.fixture(name='running_client')
def fixture_running_client(
    start_service: Callable[[], Any]
) -> Iterator[TestClient]:
    """ Return a client for a service that has actually started. """
    with start_service() as client:
        yield client


# The data model for collection and editing tests.
SHIFT_CALENDAR = 'events'
REPEATING_SHIFT_CALENDAR = 'practices'
SHIFT_NEED_ID = '879609'
OTHER_SHIFT_NEED_ID = '879610'


def a_need(
    identifier: str = SHIFT_NEED_ID,
    offset_start: int = 15,
    offset_end: int = 30,
    max_length: Any = 165,
    slots: int = 12
) -> Dict[str, Any]:
    """ Return one need ID's entry in a category. """
    return {
        'id': identifier,
        'offset_start': offset_start,
        'offset_end': offset_end,
        'max_length': max_length,
        'slots': slots
    }


def a_category(
    need_ids: List[Dict[str, Any]],
    aliases: tuple = ('wheels',)
) -> Dict[str, Any]:
    """ Return one category of the shift data model. """
    return {
        'description': 'Adult Games',
        'aliases': list(aliases),
        'need_ids': need_ids
    }


def a_model(
    categories: Dict[str, Any],
    calendars: tuple = (SHIFT_CALENDAR, REPEATING_SHIFT_CALENDAR)
) -> Dict[str, Any]:
    """ Return a data model.

        Each calendar has the same categories.
    """
    entry = {
        'categories': categories,
        'default': {
            'description': 'Unknown Game',
            'need_ids': [a_need(identifier='')]
        }
    }

    return {'calendar': {calendar: entry for calendar in calendars}}


@pytest.fixture(name='shift_model')
def fixture_shift_model(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[..., None]:
    """ Return a way to replace the shift data model. """

    def replace(
        categories: Dict[str, Any],
        calendars: tuple = (SHIFT_CALENDAR, REPEATING_SHIFT_CALENDAR)
    ) -> None:
        monkeypatch.setattr(
            _models,
            'get_shifts_info',
            lambda: a_model(categories=categories, calendars=calendars)
        )

    return replace
