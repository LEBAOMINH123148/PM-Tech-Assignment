import re
from dataclasses import dataclass

import httpx
from fastapi import HTTPException

OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_HEADERS = {
    "User-Agent": "WeatherTravelIntelligenceAPI-LeBaoMinh/1.0"
}
REQUEST_TIMEOUT_SECONDS = 10.0

COORDINATE_PATTERN = re.compile(
    r"^\s*([+-]?\d+(?:\.\d+)?)\s*,\s*([+-]?\d+(?:\.\d+)?)\s*$"
)


@dataclass(frozen=True)
class ResolvedLocation:
    """Normalized location output shared across weather, insights, and DB layers."""

    resolved_name: str
    latitude: float
    longitude: float
    source: str


def _parse_coordinates(raw_location: str) -> ResolvedLocation | None:
    """Detect 'lat, lon' strings and validate global coordinate bounds."""
    match = COORDINATE_PATTERN.match(raw_location)
    if not match:
        return None

    latitude = float(match.group(1))
    longitude = float(match.group(2))

    if not (-90.0 <= latitude <= 90.0 and -180.0 <= longitude <= 180.0):
        raise HTTPException(
            status_code=422,
            detail=(
                "Invalid GPS coordinates: latitude must be between -90 and 90, "
                "and longitude must be between -180 and 180."
            ),
        )

    return ResolvedLocation(
        resolved_name=f"GPS ({latitude:.4f}, {longitude:.4f})",
        latitude=latitude,
        longitude=longitude,
        source="coordinates",
    )


async def _search_open_meteo(
    client: httpx.AsyncClient, query: str
) -> ResolvedLocation | None:
    """Query Open-Meteo Geocoding API for cities, towns, postal codes."""
    response = await client.get(
        OPEN_METEO_GEOCODING_URL,
        params={"name": query, "count": 5, "language": "en", "format": "json"},
    )
    response.raise_for_status()
    results = response.json().get("results")
    if not results:
        return None

    top = results[0]
    name_parts: list[str] = []
    for key in ("name", "admin1", "country"):
        part = top.get(key)
        if part and part not in name_parts:
            name_parts.append(part)

    return ResolvedLocation(
        resolved_name=", ".join(name_parts),
        latitude=float(top["latitude"]),
        longitude=float(top["longitude"]),
        source="open-meteo",
    )


async def _search_nominatim(
    client: httpx.AsyncClient, query: str
) -> ResolvedLocation | None:
    """Fallback to OpenStreetMap Nominatim for specific landmarks and points of interest."""
    response = await client.get(
        NOMINATIM_SEARCH_URL,
        params={"q": query, "format": "json", "limit": 1},
        headers=NOMINATIM_HEADERS,
    )
    response.raise_for_status()
    results = response.json()
    if not results:
        return None

    top = results[0]
    return ResolvedLocation(
        resolved_name=str(top["display_name"]),
        latitude=float(top["lat"]),
        longitude=float(top["lon"]),
        source="nominatim",
    )


async def resolve_location(raw_location: str) -> ResolvedLocation:
    """Resolve user location input into verified coordinates or raise HTTP 422."""
    cleaned = raw_location.strip()
    if not cleaned:
        raise HTTPException(status_code=422, detail="Location must not be blank.")

    parsed_coords = _parse_coordinates(cleaned)
    if parsed_coords is not None:
        return parsed_coords

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            meteo_match = await _search_open_meteo(client, cleaned)
            if meteo_match is not None:
                return meteo_match

            nominatim_match = await _search_nominatim(client, cleaned)
            if nominatim_match is not None:
                return nominatim_match
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Geocoding service temporarily unavailable: {exc}",
        ) from exc

    raise HTTPException(
        status_code=422,
        detail=(
            f"Location '{cleaned}' could not be found. "
            "Please enter a valid city, postal code, landmark, or 'lat, lon' coordinates."
        ),
    )
