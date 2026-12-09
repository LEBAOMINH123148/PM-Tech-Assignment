import asyncio
from typing import Any
from urllib.parse import quote, quote_plus

import httpx

OPEN_METEO_AIR_QUALITY_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
WIKIPEDIA_SUMMARY_URL = "https://en.wikipedia.org/api/rest_v1/page/summary"
REQUEST_HEADERS = {
    "User-Agent": "WeatherTravelIntelligenceAPI-LeBaoMinh/1.0"
}
ENRICHMENT_TIMEOUT_SECONDS = 8.0


def build_external_links(
    resolved_name: str, latitude: float, longitude: float
) -> dict[str, str]:
    """Generate Google Maps, OpenStreetMap, and YouTube links for the destination."""
    encoded_query = quote_plus(resolved_name)
    return {
        "google_maps": f"https://www.google.com/maps/search/?api=1&query={latitude},{longitude}",
        "openstreetmap": f"https://www.openstreetmap.org/?mlat={latitude}&mlon={longitude}#map=13/{latitude}/{longitude}",
        "youtube_travel_videos": f"https://www.youtube.com/results?search_query={encoded_query}+travel+guide+weather",
    }


async def fetch_air_quality_and_uv(
    client: httpx.AsyncClient, latitude: float, longitude: float
) -> dict[str, Any] | None:
    """Fetch real-time US AQI, PM2.5, and UV index from Open-Meteo Air Quality API."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "us_aqi,pm2_5,uv_index",
        "timezone": "auto",
    }
    try:
        response = await client.get(OPEN_METEO_AIR_QUALITY_URL, params=params)
        response.raise_for_status()
        current = response.json().get("current")
        if not current:
            return None

        return {
            "us_aqi": current.get("us_aqi"),
            "pm2_5_ugm3": current.get("pm2_5"),
            "uv_index": current.get("uv_index"),
        }
    except httpx.HTTPError:
        return None


async def fetch_destination_summary(
    client: httpx.AsyncClient, resolved_name: str, source: str
) -> str | None:
    """Fetch a concise destination overview from Wikipedia REST API when available."""
    if source == "coordinates":
        return None

    # "Tokio, North Dakota, United States" -> ["Tokio", "North Dakota", "United States"]
    parts = [part.strip() for part in resolved_name.split(",") if part.strip()]
    if not parts:
        return None

    candidates: list[str] = []
    # If the input is City, State, Country, then try both "City, State" 
    if len(parts) >= 2 and parts[0].lower() != parts[1].lower():
        candidates.append(f"{parts[0]}, {parts[1]}")
    candidates.append(parts[0])
    if not parts[0].lower().endswith("city"):
        candidates.append(f"{parts[0]} City")
    for title in candidates:
        url = f"{WIKIPEDIA_SUMMARY_URL}/{quote(title)}"
        try:
            response = await client.get(
                url, headers=REQUEST_HEADERS, follow_redirects=True
            )
            if response.status_code != 200:
                continue
            payload = response.json()
            # Skip disambuation website
            if payload.get("type") == "disambiguation": 
                continue
            extract = payload.get("extract")
            if extract:
                return str(extract).strip()
        except httpx.HTTPError:
            continue

    return None


def generate_travel_advisories(
    current_weather: dict[str, Any] | None = None,
    daily_temperatures: list[dict[str, Any]] | None = None,
    air_quality: dict[str, Any] | None = None,
) -> list[str]:
    """Produce non-obvious travel and packing advisories from weather and air metrics."""
    advisories: list[str] = []

    if current_weather:
        temp = current_weather.get("temperature_c")
        apparent = current_weather.get("apparent_temperature_c")
        humidity = current_weather.get("humidity_percent")
        wind = current_weather.get("wind_speed_kmh")
        code = current_weather.get("weather_code")

        if temp is not None and apparent is not None and abs(apparent - temp) >= 4.0:
            direction = "warmer" if apparent > temp else "colder"
            advisories.append(
                f"Feels significantly {direction} than the thermometer ({apparent}°C vs {temp}°C) "
                "due to humidity and wind chill — dress for the apparent temperature."
            )

        if humidity is not None and humidity >= 80:
            advisories.append(
                f"High humidity ({humidity}%): breathable moisture-wicking fabrics recommended, "
                "and camera/electronics may fog when moving from AC outdoors."
            )

        if wind is not None and wind >= 35.0:
            advisories.append(
                f"Strong winds ({wind} km/h): secure loose items and expect rougher ferry/outdoor conditions."
            )

        if code is not None and code >= 51:
            advisories.append(
                "Active precipitation or storm conditions detected — carry waterproof footwear and a compact rain shell."
            )

    if daily_temperatures:
        max_swing = max(
            day["temp_max_c"] - day["temp_min_c"] for day in daily_temperatures
        )
        if max_swing >= 12.0:
            advisories.append(
                f"Large day-to-night temperature swing (up to {max_swing:.1f}°C within a single day) — "
                "pack modular layers rather than a single heavy coat."
            )

        period_min = min(day["temp_min_c"] for day in daily_temperatures)
        period_max = max(day["temp_max_c"] for day in daily_temperatures)

        if period_min <= 2.0:
            advisories.append(
                f"Near-freezing lows ({period_min}°C) expected — watch for morning black ice and pack thermal base layers."
            )
        if period_max >= 34.0:
            advisories.append(
                f"Extreme heat highs ({period_max}°C) expected — schedule outdoor sightseeing before 10:00 AM or after 4:00 PM."
            )

    if air_quality:
        aqi = air_quality.get("us_aqi")
        uv = air_quality.get("uv_index")

        if aqi is not None and aqi >= 101:
            advisories.append(
                f"Elevated air pollution (US AQI {aqi}) — consider carrying a mask for extended outdoor walking."
            )

        if uv is not None and uv >= 6.0:
            advisories.append(
                f"High UV radiation (UV Index {uv}) — apply sunscreen and wear UV-blocking sunglasses."
            )

    if not advisories:
        advisories.append(
            "Mild, stable conditions overall — standard daypack and light layers are sufficient."
        )

    return advisories


async def enrich_location_insights(
    resolved_name: str,
    latitude: float,
    longitude: float,
    source: str,
    current_weather: dict[str, Any] | None = None,
    daily_temperatures: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Concurrently gather Air Quality, Wikipedia context, map/video links, and advisories."""
    async with httpx.AsyncClient(timeout=ENRICHMENT_TIMEOUT_SECONDS) as client:
        air_quality, destination_summary = await asyncio.gather(
            fetch_air_quality_and_uv(client, latitude, longitude),
            fetch_destination_summary(client, resolved_name, source),
        )

    external_links = build_external_links(resolved_name, latitude, longitude)
    travel_advisories = generate_travel_advisories(
        current_weather=current_weather,
        daily_temperatures=daily_temperatures,
        air_quality=air_quality,
    )

    return {
        "destination_summary": destination_summary,
        "air_quality": air_quality,
        "travel_advisories": travel_advisories,
        "external_links": external_links,
    }