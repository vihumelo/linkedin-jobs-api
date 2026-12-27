"""Orchestrates LinkedIn location searches and result extraction."""

import logging

from app.clients.linkedin_sdui_client import LOCATION_SEARCH_INTEGRATION, LinkedInSduiClient
from app.parsers.linkedin_sdui_locations import LocationSearchStructureError, parse_location_search
from app.schemas.locations import LocationQuery, LocationSearchResponse

logger = logging.getLogger(__name__)


class LocationSearchService:
    """Coordinates the location request, parsing, and response construction."""

    def __init__(self, sdui_client: LinkedInSduiClient) -> None:
        """Stores the client used to query LinkedIn's location suggestions."""

        self._sdui_client = sdui_client

    async def search(self, name: str) -> LocationSearchResponse:
        """Searches locations by name and builds the validated API response."""

        stream = await self._sdui_client.search_locations(name)
        try:
            locations = parse_location_search(stream)
        except LocationSearchStructureError:
            logger.warning(
                "The LinkedIn location search response was not recognized.",
                extra={
                    "event": "upstream.response.unrecognized",
                    "integration": LOCATION_SEARCH_INTEGRATION,
                },
            )
            raise
        return LocationSearchResponse(query=LocationQuery(name=name), locations=locations)
