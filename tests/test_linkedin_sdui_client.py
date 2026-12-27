"""Offline tests for the LinkedIn SDUI client."""

import asyncio
import json
from collections.abc import Callable

import httpx
import pytest

from app.clients.linkedin_sdui_client import LinkedInSduiClient
from app.clients.linkedin_session import (
    LinkedInAuthenticationError,
    LinkedInCredentialsError,
    LinkedInResponseError,
    LinkedInServiceUnavailableError,
    LinkedInSession,
    LinkedInSessionInvalidError,
    LinkedInTimeoutError,
    create_authenticated_http_client,
)
from app.core.config import Settings


def search(
    handler: Callable[[httpx.Request], httpx.Response],
    settings: Settings | None = None,
) -> str:
    """Searches for a location through a mocked LinkedIn transport."""

    configured = settings or Settings(linkedin_li_at="li-at-test", linkedin_jsessionid='"ajax:1"')

    async def call_client() -> str:
        transport = httpx.MockTransport(handler)
        async with create_authenticated_http_client(configured, transport) as http_client:
            client = LinkedInSduiClient(LinkedInSession(http_client, configured))
            return await client.search_locations("São José")

    return asyncio.run(call_client())


def test_search_locations_sends_typed_name_and_returns_stream() -> None:
    """Sends the name as the typeahead input state with the CSRF token."""

    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(
            200,
            content='1:["São José"]'.encode(),
            headers={"content-type": "application/octet-stream"},
        )

    assert search(handler) == '1:["São José"]'
    assert len(requests) == 1
    request = requests[0]
    assert request.method == "POST"
    assert request.url.path == "/flagship-web/rsc-action/actions/server-request"
    assert request.url.params["sduiid"].endswith(".semanticLocationTypeaheadRequest")
    assert request.headers["csrf-token"] == "ajax:1"
    assert request.headers["x-li-rsc-stream"] == "true"
    arguments = json.loads(request.content)["requestedArguments"]
    input_state = arguments["payload"]["locationKeywordsField"]
    assert arguments["states"] == [{**input_state, "value": "São José"}]


def test_search_locations_requires_credentials_before_request() -> None:
    """Does not send a request when the authentication cookies are missing."""

    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Should not send a request to {request.url}.")

    with pytest.raises(LinkedInCredentialsError):
        search(handler, Settings(linkedin_li_at="", linkedin_jsessionid=""))


@pytest.mark.parametrize(
    ("status_code", "headers", "expected_error"),
    [
        (401, {}, LinkedInAuthenticationError),
        (403, {}, LinkedInAuthenticationError),
        (429, {}, LinkedInServiceUnavailableError),
        (500, {}, LinkedInServiceUnavailableError),
        (400, {}, LinkedInResponseError),
        (200, {"content-type": "text/html"}, LinkedInResponseError),
        (302, {"set-cookie": 'li_at="delete me"; Path=/'}, LinkedInSessionInvalidError),
    ],
)
def test_search_locations_maps_error_responses(
    status_code: int,
    headers: dict[str, str],
    expected_error: type[Exception],
) -> None:
    """Maps unsuccessful LinkedIn responses to safe integration errors."""

    with pytest.raises(expected_error):
        search(lambda request: httpx.Response(status_code, headers=headers))


@pytest.mark.parametrize(
    ("network_error", "expected_error"),
    [
        (httpx.ReadTimeout, LinkedInTimeoutError),
        (httpx.ConnectError, LinkedInResponseError),
    ],
)
def test_search_locations_maps_network_errors(
    network_error: type[httpx.RequestError],
    expected_error: type[Exception],
) -> None:
    """Maps timeouts and other network errors to safe integration errors."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise network_error("network failure", request=request)

    with pytest.raises(expected_error):
        search(handler)
