"""Routes for operations on LinkedIn locations."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.clients.linkedin_sdui_client import LinkedInSduiClient
from app.clients.linkedin_session import (
    LinkedInAuthenticationError,
    LinkedInCredentialsError,
    LinkedInResponseError,
    LinkedInServiceUnavailableError,
    LinkedInSessionInvalidError,
    LinkedInTimeoutError,
)
from app.core.dependencies import get_linkedin_sdui_client
from app.parsers.linkedin_sdui_locations import LocationSearchStructureError
from app.schemas.locations import LocationSearchResponse
from app.services.location_search import LocationSearchService

router = APIRouter(prefix="/locations", tags=["locations"])


@router.get("/search", response_model=LocationSearchResponse)
async def search_locations(
    sdui_client: Annotated[
        LinkedInSduiClient,
        Depends(get_linkedin_sdui_client),
    ],
    name: str = Query(..., min_length=1),
) -> LocationSearchResponse:
    """Searches LinkedIn locations by name and returns their IDs for job searches."""

    if not name.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="The name parameter must not contain only whitespace.",
        )

    try:
        return await LocationSearchService(sdui_client).search(name)
    except (LinkedInCredentialsError, LinkedInServiceUnavailableError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The authenticated LinkedIn service is unavailable.",
        ) from exc
    except LinkedInTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The LinkedIn request exceeded the time limit.",
        ) from exc
    except LinkedInSessionInvalidError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "The LinkedIn session configured in this API is expired or invalid. "
                "The API operator must renew the LinkedIn cookies."
            ),
        ) from exc
    except LinkedInAuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="LinkedIn rejected the configured authentication.",
        ) from exc
    except LinkedInResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not obtain valid results from LinkedIn.",
        ) from exc
    except LocationSearchStructureError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The LinkedIn response format is not recognized.",
        ) from exc
