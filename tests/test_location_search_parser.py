"""Tests for extracting locations from LinkedIn's typeahead stream."""

from pathlib import Path

import pytest

from app.parsers.linkedin_sdui_locations import (
    LocationSearchStructureError,
    parse_location_search,
)

STREAM = (Path(__file__).parent / "fixtures" / "linkedin_location_search.txt").read_text(
    encoding="utf-8"
)
EMPTY_STREAM = STREAM.split("\na:")[0]


def test_parser_returns_locations_in_linkedin_order() -> None:
    """Pairs each displayed name with the ID applied by its own suggestion."""

    locations = parse_location_search(STREAM)

    assert [(location.geo_id, location.name) for location in locations] == [
        ("103501557", "Curitiba, Paraná, Brasil"),
        ("90009579", "Curitiba e Região"),
        ("102459444", "Curitibanos, Santa Catarina, Brasil"),
    ]


def test_parser_ignores_repeated_locations() -> None:
    """Returns each location ID only once."""

    assert len(parse_location_search(STREAM + STREAM)) == 3


def test_parser_accepts_recognized_list_without_suggestions() -> None:
    """Treats a location list without suggestions as an empty result."""

    assert parse_location_search(EMPTY_STREAM) == []


@pytest.mark.parametrize(
    "stream",
    [
        "",
        "<html>login</html>",
        '0:{"response":{}}',
        "0:{invalid",
        STREAM.replace("job-search-location-tyah-result", "renamed-view"),
        STREAM.replace("textProps", "renamedProps"),
        STREAM.replace("staticValue", "renamedValue"),
    ],
)
def test_parser_rejects_unrecognized_structure(stream: str) -> None:
    """Reports a format change instead of returning a misleading empty or partial list."""

    with pytest.raises(LocationSearchStructureError):
        parse_location_search(stream)
