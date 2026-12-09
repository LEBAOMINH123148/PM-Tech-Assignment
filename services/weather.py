import asyncio
from datetime import date, timedelta
from typing import Any

import httpx
from fastapi import HTTPException

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
REQUEST_TIMEOUT_SECONDS = 10.0

WMO_WEATHER_CODES: dict[int, str] = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    71: "Slight snowfall",
    73: "Moderate snowfall",
    75: "Heavy snowfall",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def decode_weather_code(code: int | None) -> str:
    """Convert WMO numeric weather code into a human-readable description."""
    if code is None:
        return "Unknown"
    return WMO_WEATHER_CODES.get(code, f"Weather code {code}")


async def get_current_weather(latitude: float, longitude: float) -> dict[str, Any]:
    """Fetch real-time weather metrics for verified coordinates."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": (
            "temperature_2m,apparent_temperature,"
            "relative_humidity_2m,wind_speed_10m,weather_code"
        ),
        "timezone": "auto",
    }

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.get(OPEN_METEO_FORECAST_URL, params=params)
            response.raise_for_status()
            payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Current weather service temporarily unavailable: {exc}",
        ) from exc

    current = payload.get("current")
    if not current:
        raise HTTPException(
            status_code=502,
            detail="Weather provider returned an unexpected payload.",
        )

    weather_code = current.get("weather_code")
    return {
        "observed_at": current.get("time"),
        "timezone": payload.get("timezone"),
        "temperature_c": current.get("temperature_2m"),
        "apparent_temperature_c": current.get("apparent_temperature"),
        "humidity_percent": current.get("relative_humidity_2m"),
        "wind_speed_kmh": current.get("wind_speed_10m"),
        "weather_code": weather_code,
        "condition": decode_weather_code(weather_code),
    }


async def _fetch_daily_segment(
    client: httpx.AsyncClient,
    url: str,
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Fetch daily min/max/mean temperatures from either Forecast or Archive API."""
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": "temperature_2m_max,temperature_2m_min,temperature_2m_mean",
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "timezone": "auto",
    }
    response = await client.get(url, params=params)
    response.raise_for_status()
    daily = response.json().get("daily", {})

    dates = daily.get("time", [])
    max_temps = daily.get("temperature_2m_max", [])
    min_temps = daily.get("temperature_2m_min", [])
    mean_temps = daily.get("temperature_2m_mean", [])

    records: list[dict[str, Any]] = []
    for idx, day_str in enumerate(dates):
        t_max = max_temps[idx] if idx < len(max_temps) else None
        t_min = min_temps[idx] if idx < len(min_temps) else None
        t_mean = mean_temps[idx] if idx < len(mean_temps) else None

        if t_mean is None and t_max is not None and t_min is not None:
            t_mean = round((t_max + t_min) / 2, 1)

        if t_max is None or t_min is None or t_mean is None:
            continue

        records.append(
            {
                "date": day_str,
                "temp_min_c": round(float(t_min), 1),
                "temp_max_c": round(float(t_max), 1),
                "temp_mean_c": round(float(t_mean), 1),
            }
        )
    return records


async def get_date_range_weather(
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    """Fetch and aggregate daily temperatures across past, future, or mixed date ranges."""
    # Open-Meteo Archive has a ~2-5 day reanalysis delay, whereas Forecast serves recent days cleanly.
    archive_cutoff = date.today() - timedelta(days=5)

    try:
        async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
            # if date range in the past, then call archive
            if end_date <= archive_cutoff:
                daily_records = await _fetch_daily_segment(
                    client, OPEN_METEO_ARCHIVE_URL, latitude, longitude, start_date, end_date
                )
            # if date range in the future, then call forecast
            elif start_date > archive_cutoff:
                daily_records = await _fetch_daily_segment(
                    client, OPEN_METEO_FORECAST_URL, latitude, longitude, start_date, end_date
                )
            # if date range in both past and future, then call both archive and forecaste
            else:
                past_task = _fetch_daily_segment(
                    client,
                    OPEN_METEO_ARCHIVE_URL,
                    latitude,
                    longitude,
                    start_date,
                    archive_cutoff,
                )
                recent_and_future_task = _fetch_daily_segment(
                    client,
                    OPEN_METEO_FORECAST_URL,
                    latitude,
                    longitude,
                    archive_cutoff + timedelta(days=1),
                    end_date,
                )
                past_records, future_records = await asyncio.gather(
                    past_task, recent_and_future_task
                )
                daily_records = past_records + future_records
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Historical/forecast weather service temporarily unavailable: {exc}",
        ) from exc

    if not daily_records:
        raise HTTPException(
            status_code=422,
            detail="No temperature data available for the selected location and date range.",
        )

    overall_min = round(min(item["temp_min_c"] for item in daily_records), 1)
    overall_max = round(max(item["temp_max_c"] for item in daily_records), 1)
    overall_mean = round(
        sum(item["temp_mean_c"] for item in daily_records) / len(daily_records), 1
    )

    return {
        "temp_min_c": overall_min,
        "temp_max_c": overall_max,
        "temp_mean_c": overall_mean,
        "daily_temperatures": daily_records,
    }