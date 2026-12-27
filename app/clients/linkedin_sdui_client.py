"""Asynchronous client for LinkedIn's server-driven UI (SDUI) actions."""

import logging
from time import perf_counter

import httpx

from app.clients.linkedin_session import (
    LinkedInAuthenticationError,
    LinkedInResponseError,
    LinkedInServiceUnavailableError,
    LinkedInSession,
    LinkedInSessionInvalidError,
    LinkedInTimeoutError,
    redirected_to_authentication,
)
from app.core.json_types import JSONValue

logger = logging.getLogger(__name__)
LINKEDIN_SDUI_ACTION_URL = "https://www.linkedin.com/flagship-web/rsc-action/actions/server-request"
LOCATION_SEARCH_REQUEST_ID = (
    "com.linkedin.sdui.impl.jobseeker.jobsearch.data.requests.semanticLocationTypeaheadRequest"
)
LINKEDIN_SDUI_CONTENT_TYPE = "application/octet-stream"
LOCATION_INPUT_STATE = "JobSearchResultsPage_LocationTypeaheadInputText"
LOCATION_SEARCH_INTEGRATION = "linkedin_location_search_sdui"


class LinkedInSduiClient:
    """Performs authenticated SDUI requests to LinkedIn."""

    def __init__(self, session: LinkedInSession) -> None:
        """Initializes the client with the shared authenticated session."""

        self._session = session

    async def search_locations(self, name: str) -> str:
        """Requests location suggestions and returns the React Server Components stream."""

        self._session.require_credentials(LOCATION_SEARCH_INTEGRATION)

        started_at = perf_counter()
        try:
            response = await self._session.http_client.post(
                LINKEDIN_SDUI_ACTION_URL,
                params={"sduiid": LOCATION_SEARCH_REQUEST_ID},
                json=_location_search_body(name),
                headers={
                    "csrf-token": self._session.csrf_token,
                    "x-li-rsc-stream": "true",
                },
            )
        except LinkedInSessionInvalidError:
            logger.error(
                "LinkedIn rejected the configured session as expired or invalid; renew "
                "LINKEDIN_LI_AT and LINKEDIN_JSESSIONID.",
                extra={
                    "event": "upstream.session.invalid",
                    "integration": LOCATION_SEARCH_INTEGRATION,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                },
            )
            raise
        except httpx.TimeoutException as exc:
            logger.warning(
                "The LinkedIn SDUI request timed out.",
                extra={
                    "event": "upstream.request.failed",
                    "integration": LOCATION_SEARCH_INTEGRATION,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                    "error_type": type(exc).__name__,
                },
            )
            raise LinkedInTimeoutError("The LinkedIn request exceeded the time limit.") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "A network error occurred while requesting the LinkedIn SDUI endpoint.",
                extra={
                    "event": "upstream.request.failed",
                    "integration": LOCATION_SEARCH_INTEGRATION,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                    "error_type": type(exc).__name__,
                },
            )
            raise LinkedInResponseError("Could not query LinkedIn.") from exc

        logger.log(
            logging.WARNING if response.status_code >= 400 else logging.INFO,
            "Received a response from LinkedIn.",
            extra={
                "event": "upstream.response",
                "integration": LOCATION_SEARCH_INTEGRATION,
                "upstream_status": response.status_code,
                "duration_ms": round((perf_counter() - started_at) * 1000, 2),
            },
        )
        _validate_sdui_response(response)
        return response.text


def _location_search_body(name: str) -> dict[str, JSONValue]:
    """Builds the smallest typeahead action LinkedIn accepts.

    The payload names the UI state holding the typed text, and ``states`` provides its value.
    """

    input_state: dict[str, JSONValue] = {
        "key": LOCATION_INPUT_STATE,
        "namespace": "MemoryNamespace",
    }
    return {
        "requestId": LOCATION_SEARCH_REQUEST_ID,
        "requestedArguments": {
            "payload": {"locationKeywordsField": input_state},
            "states": [{**input_state, "value": name}],
        },
    }


def _validate_sdui_response(response: httpx.Response) -> None:
    """Raises a safe integration error when LinkedIn returns an unsuccessful response."""

    if response.status_code in (401, 403) or redirected_to_authentication(response):
        raise LinkedInAuthenticationError("LinkedIn rejected the configured authentication.")
    if response.status_code == 429 or response.status_code >= 500:
        raise LinkedInServiceUnavailableError("LinkedIn's SDUI endpoint is unavailable.")
    if response.is_error:
        raise LinkedInResponseError("LinkedIn returned an error response.")
    if LINKEDIN_SDUI_CONTENT_TYPE not in response.headers.get("content-type", "").casefold():
        raise LinkedInResponseError("LinkedIn did not return a valid SDUI response.")
