"""Offline tests for the location search HTTP endpoint."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.clients.linkedin_session import (
    LinkedInAuthenticationError,
    LinkedInCredentialsError,
    LinkedInResponseError,
    LinkedInServiceUnavailableError,
    LinkedInSessionInvalidError,
    LinkedInTimeoutError,
)
from app.core.dependencies import get_linkedin_sdui_client
from app.main import create_app

FIXTURE = Path(__file__).parent / "fixtures" / "linkedin_location_search.txt"


class FakeLinkedInSduiClient:
    """Fake client that returns a fixed stream or raises a fixed error."""

    def __init__(self, result: str | Exception) -> None:
        """Stores the outcome of every search."""

        self.result = result
        self.calls: list[str] = []

    async def search_locations(self, name: str) -> str:
        """Records the name and produces the configured outcome."""

        self.calls.append(name)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make_client(sdui_client: FakeLinkedInSduiClient) -> TestClient:
    """Creates a test client whose SDUI dependency is replaced."""

    app = create_app()
    app.dependency_overrides[get_linkedin_sdui_client] = lambda: sdui_client
    return TestClient(app)


def test_search_locations_returns_geo_ids_for_job_search() -> None:
    """Returns the documented contract with locations in LinkedIn's order."""

    sdui_client = FakeLinkedInSduiClient(FIXTURE.read_text(encoding="utf-8"))

    with make_client(sdui_client) as client:
        response = client.get("/api/locations/search", params={"name": "curitiba"})

    assert response.status_code == 200
    assert sdui_client.calls == ["curitiba"]
    assert response.json() == {
        "query": {"name": "curitiba"},
        "locations": [
            {"geo_id": "103501557", "name": "Curitiba, Paraná, Brasil"},
            {"geo_id": "90009579", "name": "Curitiba e Região"},
            {"geo_id": "102459444", "name": "Curitibanos, Santa Catarina, Brasil"},
        ],
    }


@pytest.mark.parametrize("params", [{}, {"name": ""}, {"name": "   "}])
def test_search_locations_rejects_invalid_names(params: dict[str, str]) -> None:
    """Rejects missing or blank names before calling LinkedIn."""

    sdui_client = FakeLinkedInSduiClient("")

    with make_client(sdui_client) as client:
        response = client.get("/api/locations/search", params=params)

    assert response.status_code == 422
    assert sdui_client.calls == []


@pytest.mark.parametrize(
    ("result", "expected_status", "expected_detail"),
    [
        (LinkedInCredentialsError("x"), 503, "unavailable"),
        (LinkedInServiceUnavailableError("x"), 503, "unavailable"),
        (LinkedInTimeoutError("x"), 504, "time limit"),
        (LinkedInSessionInvalidError("x"), 502, "expired or invalid"),
        (LinkedInAuthenticationError("x"), 502, "rejected the configured authentication"),
        (LinkedInResponseError("x"), 502, "Could not obtain valid results"),
        ("<html></html>", 502, "format is not recognized"),
    ],
)
def test_search_locations_maps_upstream_failures(
    result: str | Exception,
    expected_status: int,
    expected_detail: str,
) -> None:
    """Converts integration failures into the documented HTTP statuses."""

    with make_client(FakeLinkedInSduiClient(result)) as client:
        response = client.get("/api/locations/search", params={"name": "curitiba"})

    assert response.status_code == expected_status
    assert expected_detail in response.json()["detail"]
