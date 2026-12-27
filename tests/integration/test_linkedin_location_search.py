"""Optional online test for the real LinkedIn location search.

Run it explicitly with:
    pytest --integration --no-cov tests/integration/test_linkedin_location_search.py
"""

import asyncio

import pytest

from app.clients.linkedin_sdui_client import LinkedInSduiClient
from app.clients.linkedin_session import LinkedInSession, create_authenticated_http_client
from app.core.config import Settings
from app.services.location_search import LocationSearchService

pytestmark = pytest.mark.integration


def test_linkedin_location_search_by_name_integration(linkedin_settings: Settings) -> None:
    """Finds the known ID of a real city by its name."""

    async def search() -> None:
        async with create_authenticated_http_client(linkedin_settings) as http_client:
            client = LinkedInSduiClient(LinkedInSession(http_client, linkedin_settings))
            response = await LocationSearchService(client).search("Curitiba")

        assert "103501557" in [location.geo_id for location in response.locations]

    asyncio.run(search())
