from typing import Any

from fastapi import APIRouter, Query

from services.geocoding import resolve_location
from services.insights import enrich_location_insights
from services.weather import get_current_weather

router = APIRouter(prefix="/weather", tags=["Real-Time Weather"])


@router.get("/current")
async def read_current_weather(
    location: str = Query(
        ...,
        min_length=2,
        max_length=150,
        description="City, postal code, landmark, or 'lat, lon' coordinates.",
        examples=["Tokyo", "10001", "Eiffel Tower", "21.0285, 105.8542"],
    ),
) -> dict[str, Any]:
    """Resolve any location format and return real-time weather, air quality, and travel insights."""
    resolved = await resolve_location(location)
    current = await get_current_weather(resolved.latitude, resolved.longitude)
    insights = await enrich_location_insights(
        resolved_name=resolved.resolved_name,
        latitude=resolved.latitude,
        longitude=resolved.longitude,
        source=resolved.source,
        current_weather=current,
    )

    return {
        "query": location.strip(),
        "location": {
            "resolved_name": resolved.resolved_name,
            "latitude": resolved.latitude,
            "longitude": resolved.longitude,
            "resolution_source": resolved.source,
        },
        "current_weather": current,
        "destination_summary": insights["destination_summary"],
        "air_quality": insights["air_quality"],
        "travel_advisories": insights["travel_advisories"],
        "external_links": insights["external_links"],
    }