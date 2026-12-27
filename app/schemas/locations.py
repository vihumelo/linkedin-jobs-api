"""Pydantic models for location searches and responses."""

from pydantic import BaseModel, ConfigDict


class LocationQuery(BaseModel):
    """Parameters actually used in the location search."""

    model_config = ConfigDict(extra="forbid")

    name: str


class LocationListing(BaseModel):
    """Location suggested by LinkedIn, identified by the ID used in job searches."""

    model_config = ConfigDict(extra="forbid")

    geo_id: str
    name: str


class LocationSearchResponse(BaseModel):
    """Structured response for a location search."""

    model_config = ConfigDict(extra="forbid")

    query: LocationQuery
    locations: list[LocationListing]
