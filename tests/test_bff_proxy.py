#!/usr/bin/env python3
""" Tests for the frontend service's proxy.

    These tests check two requirements.

    The browser must receive the API's response without changes,
    including streams.

    The browser must never receive the API token. A write requires a
    session and a CSRF token, and must come from the same site.
"""

# pylint: disable=missing-function-docstring,missing-class-docstring

# Imports - Python Standard Library
from typing import Any, Callable, Dict, Iterator, List, Tuple

# Imports - Third-Party
import httpx2
import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

# Imports - Local
from star_pass_bff import _defaults, create_app
from star_pass_bff._proxy import MAX_BODY_BYTES
from star_pass_bff._sessions import carries_our_token, csrf_token

# Constants
RUNS_PATH = f'{_defaults.API_PREFIX}/v1/runs'

# The response from the API.
ANSWER = {'runs': []}

# An event stream from the API.
STREAM_BODY = b'event: step\ndata: {"label": "Reading"}\n\n'


@pytest.fixture(name='asked')
def fixture_asked() -> List[httpx2.Request]:
    """ Return the list of requests to the API. """
    return []


@pytest.fixture(name='answering')
def fixture_answering(
    asked: List[httpx2.Request]
) -> Callable[..., Any]:
    """ Return a function that sets the API's response. """

    def script(
        status_code: int = 200,
        json: Any = None,
        headers: Dict[str, str] = None,
        content: bytes = None
    ) -> httpx2.MockTransport:
        """ Set the response to every request, and record the requests. """

        def handle(request: httpx2.Request) -> httpx2.Response:
            """ Record a request, and return the response. """
            asked.append(request)

            if content is not None:
                # Use an async iterator, so that this is a stream. With
                # bytes, the test would not check that the proxy streams
                # it.
                return httpx2.Response(
                    status_code,
                    content=_arriving(content=content),
                    headers=headers or {}
                )

            return httpx2.Response(
                status_code,
                json=ANSWER if json is None else json,
                headers=headers or {}
            )

        return httpx2.MockTransport(handle)

    return script


@pytest.fixture(name='browser')
def fixture_browser(
    answering: Callable[..., Any]
) -> Callable[..., Iterator[TestClient]]:
    """ Return a function that creates a browser for the frontend.

        Replace the API connection after the application starts, because
        startup creates the real one.
    """

    def opened(**answers: Any) -> Tuple[TestClient, Any]:
        """ Return a client and the replaced API. """
        api = create_app()
        client = TestClient(api)
        client.__enter__()  # pylint: disable=unnecessary-dunder-call
        api.state.api = httpx2.AsyncClient(
            transport=answering(**answers),
            base_url=_defaults.API_URL
        )

        return client, api

    return opened


@pytest.fixture(name='loaded')
def fixture_loaded(
    browser: Callable[..., Any]
) -> Callable[..., Tuple[TestClient, Any]]:
    """ Return a function that creates a browser and loads the web UI.

        Loading the page starts a session. Do not use an API path,
        because the request would be recorded.
    """

    def opened(**answers: Any) -> Tuple[TestClient, Any]:
        """ Return a client with a session, and the test API. """
        client, api = browser(**answers)
        client.get('/')

        return client, api

    return opened


def writing(
    client: TestClient
) -> Dict[str, str]:
    """ Return the headers for a write. """
    return {
        _defaults.CSRF_HEADER: client.cookies[_defaults.CSRF_COOKIE]
    }


class TestWhatTheBrowserIsGiven:
    def test_a_first_visit_is_given_a_session(
        self,
        browser: Callable[..., Any]
    ) -> None:
        client, _api = browser()

        client.get(RUNS_PATH)

        assert client.cookies[_defaults.SESSION_COOKIE]

    def test_script_cannot_read_the_session(
        self,
        browser: Callable[..., Any]
    ) -> None:
        # Scripts must not be able to read the session cookie.
        client, _api = browser()

        answer = client.get(RUNS_PATH)

        assert 'httponly' in _cookie_header(
            answer=answer,
            name=_defaults.SESSION_COOKIE
        )

    def test_script_can_read_the_token(
        self,
        browser: Callable[..., Any]
    ) -> None:
        # The web UI must read this cookie to send its value in a
        # header.
        client, _api = browser()

        answer = client.get(RUNS_PATH)

        assert 'httponly' not in _cookie_header(
            answer=answer,
            name=_defaults.CSRF_COOKIE
        )

    def test_neither_is_sent_on_another_site_s_request(
        self,
        browser: Callable[..., Any]
    ) -> None:
        client, _api = browser()

        answer = client.get(RUNS_PATH)

        for name in (_defaults.SESSION_COOKIE, _defaults.CSRF_COOKIE):
            assert 'samesite=strict' in _cookie_header(
                answer=answer,
                name=name
            )

    def test_a_browser_that_has_one_is_not_given_another(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()
        first = client.cookies[_defaults.SESSION_COOKIE]

        client.get(RUNS_PATH)

        assert client.cookies[_defaults.SESSION_COOKIE] == first

    def test_the_token_is_this_session_s(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        assert client.cookies[_defaults.CSRF_COOKIE] == csrf_token(
            session=client.cookies[_defaults.SESSION_COOKIE]
        )


class TestWhatReachesTheApi:
    def test_the_path_below_the_prefix(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        client.get(f'{RUNS_PATH}/r-1')

        assert asked[-1].url.path == '/v1/runs/r-1'

    def test_the_query_it_was_asked_with(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        client.get(f'{RUNS_PATH}?limit=5')

        assert asked[-1].url.params['limit'] == '5'

    def test_the_credential_this_service_holds(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        client.get(RUNS_PATH)

        assert asked[-1].headers['authorization'] == (
            f'Bearer {_defaults.API_TOKEN}'
        )

    def test_not_a_credential_the_browser_supplied(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        client.get(RUNS_PATH, headers={'Authorization': 'Bearer made-up'})

        assert asked[-1].headers['authorization'] == (
            f'Bearer {_defaults.API_TOKEN}'
        )

    def test_not_the_browser_s_cookies(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        client.get(RUNS_PATH)

        assert 'cookie' not in asked[-1].headers

    def test_the_idempotency_key_a_write_carries(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # Keyed writes require this header.
        client, _api = loaded()

        client.post(
            f'{RUNS_PATH}/r-1/revisions',
            headers={**writing(client=client), 'Idempotency-Key': 'once'}
        )

        assert asked[-1].headers['idempotency-key'] == 'once'


class TestWhatComesBack:
    def test_the_status_the_api_answered(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded(status_code=404)

        assert client.get(RUNS_PATH).status_code == 404

    def test_the_body_the_api_answered(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        assert client.get(RUNS_PATH).json() == ANSWER

    def test_a_problem_document_keeps_its_media_type(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded(
            status_code=409,
            headers={'content-type': 'application/problem+json'}
        )

        assert client.get(RUNS_PATH).headers['content-type'] == (
            'application/problem+json'
        )

    def test_a_rate_limited_answer_still_says_when_to_come_back(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded(
            status_code=429,
            headers={'retry-after': '30'}
        )

        assert client.get(RUNS_PATH).headers['retry-after'] == '30'

    def test_an_event_stream_is_passed_on_as_one(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded(
            content=STREAM_BODY,
            headers={'content-type': 'text/event-stream'}
        )

        answer = client.get(f'{_defaults.API_PREFIX}/v1/jobs/j-1/events')

        assert answer.headers['content-type'] == 'text/event-stream'
        assert answer.content == STREAM_BODY
        # A response with a known length is not a stream.
        assert 'content-length' not in answer.headers

    def test_an_api_that_cannot_be_reached_is_a_bad_gateway(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, api = loaded()
        api.state.api = httpx2.AsyncClient(
            transport=httpx2.MockTransport(_refuse),
            base_url=_defaults.API_URL
        )

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 502
        # The response must not include the API's address.
        assert _defaults.API_URL not in answer.text


class TestWhatMakesAReadOurs:
    def test_a_read_without_a_session_is_refused(
        self,
        asked: List[httpx2.Request],
        browser: Callable[..., Any]
    ) -> None:
        # Reads also require a session, because the proxy adds the API
        # token.
        client, _api = browser()
        before = len(asked)

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 403
        assert 'does not have a star-pass session' in answer.json()['detail']
        # The refusal makes no upstream request.
        assert len(asked) == before

    def test_a_read_with_a_session_goes_through(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = client.get(RUNS_PATH)

        assert answer.status_code == 200
        assert asked[-1].method == 'GET'

    def test_loading_the_page_is_all_a_browser_has_to_do(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # Loading the web UI creates a session.
        client, _api = loaded()

        assert client.get(RUNS_PATH).status_code == 200

    def test_a_read_needs_no_token_in_a_header(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # Only writes use this token.
        client, _api = loaded()
        client.cookies.delete(_defaults.CSRF_COOKIE)

        assert client.get(RUNS_PATH).status_code == 200

    def test_a_refused_read_still_hands_back_a_session(
        self,
        browser: Callable[..., Any]
    ) -> None:
        # Reloading the page must work, because the error message
        # suggests it.
        client, _api = browser()

        client.get(RUNS_PATH)

        assert client.cookies[_defaults.SESSION_COOKIE]


class TestHowMuchAWriteMayCarry:
    def test_a_body_within_the_limit_goes_through(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = _writing_body(client, b'x' * (MAX_BODY_BYTES // 2))

        assert answer.status_code == 200
        assert len(asked[-1].content) == MAX_BODY_BYTES // 2

    def test_a_body_over_the_limit_is_refused(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()
        before = len(asked)

        answer = _writing_body(client, b'x' * (MAX_BODY_BYTES + 1))

        assert answer.status_code == 413
        # The refusal makes no upstream request.
        assert len(asked) == before

    def test_a_body_with_no_declared_length_is_measured(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # This request does not have a length, so the proxy must measure
        # the body while reading it.
        client, _api = loaded()
        before = len(asked)

        answer = _writing_body(client, _chunks())

        assert answer.status_code == 413
        assert len(asked) == before


class TestWhatMakesAWriteOurs:
    def test_a_write_from_the_page_goes_through(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = client.post(RUNS_PATH, headers=writing(client=client))

        assert answer.status_code == 200
        assert asked[-1].method == 'POST'

    def test_a_write_without_the_token_is_refused(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()
        before = len(asked)

        answer = client.post(RUNS_PATH)

        assert answer.status_code == 403
        # The refusal makes no upstream request.
        assert len(asked) == before

    def test_a_write_carrying_the_wrong_token_is_refused(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = client.post(
            RUNS_PATH,
            headers={_defaults.CSRF_HEADER: csrf_token(session='another')}
        )

        assert answer.status_code == 403

    def test_a_write_carrying_a_non_ascii_token_is_refused(
        self
    ) -> None:
        # Call the function directly, because httpx cannot send
        # non-ASCII headers. A non-ASCII token must be refused, and not
        # raise an error.
        carried = carries_our_token(
            request=_carrying('t\u00f6k\u00e9n'.encode('latin-1')),
            session='a-session'
        )

        assert carried is False

    def test_asked_directly_this_session_token_is_ours(
        self
    ) -> None:
        # Check that the correct token is accepted.
        carried = carries_our_token(
            request=_carrying(csrf_token(session='a-session').encode()),
            session='a-session'
        )

        assert carried is True

    def test_a_write_from_a_browser_with_no_session_is_refused(
        self,
        browser: Callable[..., Any]
    ) -> None:
        client, _api = browser()

        answer = client.post(RUNS_PATH)

        assert answer.status_code == 403
        assert 'does not have a star-pass session' in answer.json()['detail']

    def test_a_write_another_site_says_it_sent_is_refused(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = client.post(
            RUNS_PATH,
            headers={
                **writing(client=client),
                'Origin': 'https://not-star-pass.example'
            }
        )

        assert answer.status_code == 403

    def test_a_write_the_browser_says_is_cross_site_is_refused(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # Scripts on other sites cannot change this header.
        client, _api = loaded()

        answer = client.post(
            RUNS_PATH,
            headers={
                **writing(client=client),
                'Sec-Fetch-Site': 'cross-site'
            }
        )

        assert answer.status_code == 403

    def test_a_refusal_says_what_to_do_about_it(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        answer = client.post(RUNS_PATH)

        assert answer.headers['content-type'].startswith(
            'application/problem+json'
        )
        assert 'Reload the page' in answer.json()['detail']

    def test_a_read_needs_none_of_it(
        self,
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        client, _api = loaded()

        assert client.get(RUNS_PATH).status_code == 200


async def _arriving(
    content: bytes
) -> Any:
    """ Yield a response in several parts. """
    for piece in content.splitlines(keepends=True):
        yield piece


class TestWhatIsServedAtTheRoot:
    def test_the_page_the_session_belongs_to(
        self,
        browser: Callable[..., Any]
    ) -> None:
        # The web UI must have the same origin as this service.
        client, _api = browser()

        answer = client.get('/')

        assert answer.status_code == 200
        assert answer.headers['content-type'].startswith('text/html')

    def test_loading_it_is_what_gives_the_session(
        self,
        browser: Callable[..., Any]
    ) -> None:
        # Loading the page sets both cookies.
        client, _api = browser()

        client.get('/')

        assert client.cookies[_defaults.SESSION_COOKIE]
        assert client.cookies[_defaults.CSRF_COOKIE]

    def test_the_proxy_is_reached_before_the_page_is(
        self,
        asked: List[httpx2.Request],
        loaded: Callable[..., Tuple[TestClient, Any]]
    ) -> None:
        # The mount at the root matches every path, so the proxy must be
        # added before it.
        client, _api = loaded()

        client.get(f'{RUNS_PATH}/r-1')

        assert asked[-1].url.path == '/v1/runs/r-1'

    def test_anything_else_is_refused_as_a_document(
        self,
        browser: Callable[..., Any]
    ) -> None:
        client, _api = browser()

        answer = client.get('/not-a-page')

        assert answer.status_code == 404
        assert answer.headers['content-type'].startswith(
            'application/problem+json'
        )


def _carrying(token: bytes) -> Request:
    """ Return a request with this CSRF token. """
    return Request({
        'type': 'http',
        'method': 'POST',
        'path': RUNS_PATH,
        'headers': [(_defaults.CSRF_HEADER.lower().encode(), token)]
    })


def _chunks() -> Iterator[bytes]:
    """ Send more than the maximum number of bytes, in parts. """
    for _ in range((MAX_BODY_BYTES // 8192) + 2):
        yield b'x' * 8192


def _writing_body(
    client: TestClient,
    content: Any
) -> Any:
    """ Send a write, and return the response. """
    return client.post(
        RUNS_PATH,
        headers=writing(client=client),
        content=content
    )


def _refuse(request: httpx2.Request) -> httpx2.Response:
    """ Raise the error for a service that is not available. """
    raise httpx2.ConnectError('nothing listening', request=request)


def _cookie_header(
    answer: Any,
    name: str
) -> str:
    """ Return a cookie's 'Set-Cookie' header, in lowercase. """
    return next(
        value.lower()
        for key, value in answer.headers.multi_items()
        if key.lower() == 'set-cookie' and value.startswith(f'{name}=')
    )
