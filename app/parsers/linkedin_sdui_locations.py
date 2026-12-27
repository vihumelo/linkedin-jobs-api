"""Extracts locations from LinkedIn's location typeahead stream.

The stream uses the React Server Components format: one ``id:content`` row per line, where the
content of the rows of interest is JSON.
"""

import json
import re
from collections.abc import Iterator

from app.core.json_types import JSONValue, normalize_json_value
from app.schemas.locations import LocationListing

JSON_ROW_PATTERN = re.compile(r"[0-9a-f]+:(?=[\[{])")
LOCATION_LIST_ID = "semanticSearchBoxLocationList"
LOCATION_RESULT_VIEW = "job-search-location-tyah-result"


class LocationSearchStructureError(ValueError):
    """Indicates that a response does not contain recognized location suggestions."""


def parse_location_search(stream: str) -> list[LocationListing]:
    """Returns the suggested locations in LinkedIn's order, without duplicate IDs."""

    nodes = [node for row in _json_rows(stream) for node in _objects(row)]
    if not any(node.get("id") == LOCATION_LIST_ID for node in nodes):
        raise LocationSearchStructureError("The response has no location list.")

    locations: dict[str, LocationListing] = {}
    for node in nodes:
        tracking = node.get("viewTrackingSpecs")
        if not isinstance(tracking, dict) or tracking.get("viewName") != LOCATION_RESULT_VIEW:
            continue
        geo_id = _geo_id(node)
        name = _displayed_text(node)
        if geo_id is None or name is None:
            raise LocationSearchStructureError("A location suggestion has no ID or name.")
        locations.setdefault(geo_id, LocationListing(geo_id=geo_id, name=name))

    if not locations and any("geoId" in node for node in nodes):
        raise LocationSearchStructureError("The location suggestions were not recognized.")
    return list(locations.values())


def _json_rows(stream: str) -> Iterator[JSONValue]:
    """Decodes the rows holding JSON arrays or objects and ignores module references."""

    for line in stream.split("\n"):
        match = JSON_ROW_PATTERN.match(line)
        if match is None:
            continue
        try:
            yield normalize_json_value(json.loads(line[match.end() :]))
        except ValueError as exc:
            raise LocationSearchStructureError("The response has an invalid JSON row.") from exc


def _objects(value: JSONValue) -> Iterator[dict[str, JSONValue]]:
    """Yields every JSON object nested in a value, in document order."""

    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _objects(item)
    elif isinstance(value, list):
        for item in value:
            yield from _objects(item)


def _geo_id(result: dict[str, JSONValue]) -> str | None:
    """Returns the location ID that selecting the suggestion applies to the job search."""

    for node in _objects(result):
        values = node.get("geoId")
        if not isinstance(values, list):
            continue
        for value in values:
            geo_id = value.get("staticValue") if isinstance(value, dict) else None
            if isinstance(geo_id, str) and geo_id.isascii() and geo_id.isdigit():
                return geo_id
    return None


def _displayed_text(result: dict[str, JSONValue]) -> str | None:
    """Returns the text shown to the user for a suggestion."""

    for node in _objects(result):
        text_props = node.get("textProps")
        children = text_props.get("children") if isinstance(text_props, dict) else None
        parts = children if isinstance(children, list) else [children]
        text = "".join(part for part in parts if isinstance(part, str)).strip()
        if text:
            return text
    return None
