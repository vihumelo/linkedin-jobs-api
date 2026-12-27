"""Asynchronous client for LinkedIn HTML pages."""

import logging
from time import perf_counter
from typing import Literal

import httpx

from app.clients.linkedin_session import (
    LinkedInAuthenticationError,
    LinkedInResponseError,
    LinkedInSession,
    LinkedInSessionInvalidError,
    LinkedInTimeoutError,
    redirected_to_authentication,
)
from app.schemas.jobs import SeniorityLevel, WorkplaceType

logger = logging.getLogger(__name__)
LINKEDIN_SEARCH_URL = "https://www.linkedin.com/jobs/search-results/"
JOBS_SEARCH_INTEGRATION = "linkedin_jobs_search"
WORKPLACE_TYPE_ATTRIBUTE = "f_SA_id_225001"
WORKPLACE_TYPE_IDS: dict[WorkplaceType, str] = {
    "on_site": "296001",
    "hybrid": "1621001",
    "remote": "272001",
}
SENIORITY_LEVEL_ATTRIBUTE = "f_SA_id_227001"
SENIORITY_LEVEL_IDS: dict[SeniorityLevel, str] = {
    "entry": "276001",
    "senior": "277001",
    "manager": "278001",
    "director": "272003",
    "executive": "279001",
}


class LinkedInHtmlClient:
    """Requests LinkedIn HTML pages through the authenticated session."""

    def __init__(self, session: LinkedInSession) -> None:
        """Initializes the client with the shared authenticated session."""

        self._session = session

    async def search_jobs(
        self,
        keywords: str | None,
        geo_id: str,
        f_tpr: Literal["r86400", "r604800", "r2592000"],
        start: int,
        company_id: str | None = None,
        workplace_type: list[WorkplaceType] | None = None,
        seniority_level: list[SeniorityLevel] | None = None,
    ) -> str:
        """Requests the LinkedIn results HTML page for the supplied parameters."""

        self._session.require_credentials(JOBS_SEARCH_INTEGRATION)

        started_at = perf_counter()
        try:
            response = await self._session.http_client.get(
                LINKEDIN_SEARCH_URL,
                params=_search_params(
                    keywords, geo_id, f_tpr, start, company_id, workplace_type, seniority_level
                ),
            )
        except LinkedInSessionInvalidError:
            logger.error(
                "LinkedIn rejected the configured session as expired or invalid; renew "
                "LINKEDIN_LI_AT and LINKEDIN_JSESSIONID.",
                extra={
                    "event": "upstream.session.invalid",
                    "integration": JOBS_SEARCH_INTEGRATION,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                },
            )
            raise
        except httpx.TimeoutException as exc:
            logger.warning(
                "The LinkedIn integration request timed out.",
                extra={
                    "event": "upstream.request.failed",
                    "integration": JOBS_SEARCH_INTEGRATION,
                    "duration_ms": round((perf_counter() - started_at) * 1000, 2),
                    "error_type": type(exc).__name__,
                },
            )
            raise LinkedInTimeoutError("The LinkedIn request exceeded the time limit.") from exc
        except httpx.RequestError as exc:
            logger.warning(
                "A network error occurred while requesting LinkedIn.",
                extra={
                    "event": "upstream.request.failed",
                    "integration": JOBS_SEARCH_INTEGRATION,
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
                "integration": JOBS_SEARCH_INTEGRATION,
                "upstream_status": response.status_code,
                "duration_ms": round((perf_counter() - started_at) * 1000, 2),
            },
        )
        if response.status_code in (401, 403):
            raise LinkedInAuthenticationError("LinkedIn rejected the configured authentication.")
        if response.is_error:
            logger.warning("LinkedIn responded with HTTP status %s.", response.status_code)
            raise LinkedInResponseError("LinkedIn returned an error response.")
        if redirected_to_authentication(response):
            raise LinkedInAuthenticationError("LinkedIn redirected the request to authentication.")
        if "text/html" not in response.headers.get("content-type", "").casefold():
            raise LinkedInResponseError("LinkedIn did not return a valid HTML page.")
        if not response.text.strip():
            raise LinkedInResponseError("LinkedIn returned an empty page.")
        return response.text


def _search_params(
    keywords: str | None,
    geo_id: str,
    f_tpr: str,
    start: int,
    company_id: str | None,
    workplace_type: list[WorkplaceType] | None,
    seniority_level: list[SeniorityLevel] | None,
) -> dict[str, str | int]:
    """Builds the search query, adding only the optional filters that were supplied."""

    params: dict[str, str | int] = {
        "keywords": keywords if keywords is not None else "jobs",
        "geoId": geo_id,
        "f_TPR": f_tpr,
        "origin": "SEMANTIC_SEARCH_LANDING_PAGE",
        "start": start,
    }
    if company_id is not None:
        params["f_C"] = company_id
    attribute_filters: list[str] = []
    if workplace_type:
        workplace_ids = ",".join(WORKPLACE_TYPE_IDS[item] for item in dict.fromkeys(workplace_type))
        attribute_filters.append(f"{WORKPLACE_TYPE_ATTRIBUTE}:{workplace_ids}")
    if seniority_level:
        seniority_ids = ",".join(
            SENIORITY_LEVEL_IDS[item] for item in dict.fromkeys(seniority_level)
        )
        attribute_filters.append(f"{SENIORITY_LEVEL_ATTRIBUTE}:{seniority_ids}")
    if attribute_filters:
        params["f_SAL"] = "$".join(attribute_filters)
    return params
