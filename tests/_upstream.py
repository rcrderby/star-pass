#!/usr/bin/env python3
""" Fixtures that replace external services.

    'conftest.py' registers this module as a plugin.

    Tests must not send requests to external services.
"""

# Imports - Python Standard Library
import json
from typing import Any, Callable, Dict, List

# Imports - Third-Party
import pytest
from requests import Response

# Constants
# The end of the path for creating shifts.
SHIFT_CREATE_SUFFIX = '/shifts'


@pytest.fixture(name='make_amplify_shift')
def fixture_make_amplify_shift() -> Callable[..., dict]:
    """ Return a factory building a shift as Amplify describes one.

        The default is the default event's shift.
    """

    def build(**overrides: Any) -> dict:
        """ Return a shift, replacing any field named in 'overrides'. """
        shift: dict = {
            'id': 1,
            'start': '2026-09-03 19:15:00',
            'end': '2026-09-03 21:30:00',
            'duration': 135
        }
        shift.update(overrides)

        return shift

    return build


@pytest.fixture(name='answer_requests')
def fixture_answer_requests(
    monkeypatch: pytest.MonkeyPatch
) -> Callable[[Callable[[dict], dict]], list]:
    """ Return a function that sets the response to each request.

        Replaces 'Helpers.send_api_request', so there are no live
        requests.

        The function receives the full request, because two calendar
        requests can have the same path.

        Returns a list of the requests, in order.
    """

    def script(body_for: Callable[[dict], dict]) -> list:
        """ Set the response to each request. """
        sent: list = []

        def send(
            _self: Any,
            api_request_data: dict,
            **_ignored: Any
        ) -> Response:
            """ Return the response to a request. """
            sent.append(api_request_data)
            response = Response()
            response.status_code = 200
            response.headers['Content-Type'] = 'application/json'
            # pylint: disable-next=protected-access
            response._content = json.dumps(
                body_for(api_request_data)
            ).encode('utf-8')

            return response

        monkeypatch.setattr(
            'star_pass._helpers.Helpers.send_api_request',
            send
        )

        return sent

    return script


@pytest.fixture(name='amplify_holds')
def fixture_amplify_holds(
    answer_requests: Callable[[Callable[[dict], dict]], None]
) -> Callable[..., None]:
    """ Return a function that sets the existing shifts in Amplify.

        Also returns each opportunity's title.  There are no live
        requests.

        Like Amplify, the response does not have 'shifts' if an
        opportunity has none.

        Returns a list of the requests.
    """

    def script(
        shifts: dict | None = None,
        titled: bool = True
    ) -> list:
        """ Set the shifts in each opportunity. """
        held = shifts if shifts is not None else {}

        def need_body(request: dict) -> dict:
            """ Return an opportunity. """
            url = request['url']

            if url.endswith(SHIFT_CREATE_SUFFIX):
                # A send does not use the response to a create request.
                return {}

            need_id = url.rsplit('/', 1)[-1]
            data: dict = {}

            if titled:
                data['need_title'] = f'Need {need_id}'

            if need_id in held:
                data['shifts'] = held[need_id]

            return {'data': data}

        return answer_requests(need_body)

    return script


@pytest.fixture(name='credential_accepted')
def fixture_credential_accepted(
    answer_requests: Callable[[Callable[[dict], dict]], list]
) -> List[Dict[str, Any]]:
    """ Accept the Amplify credential, and return the requests.

        The credential test does not use the response's rows.
    """
    return answer_requests(lambda _request: {'data': []})
