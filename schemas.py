from datetime import date, datetime, timedelta
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MIN_ALLOWED_DATE = date(1940, 1, 1)
MAX_FORECAST_DAYS_AHEAD = 16
MAX_RANGE_DAYS = 365
MIN_LOCATION_LENGTH = 2
MAX_LOCATION_LENGTH = 150


def normalize_location(value: str | None) -> str | None:
    """Strip whitespace and enforce non-blank location length bounds."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Location must not be blank.")
    if len(cleaned) < MIN_LOCATION_LENGTH or len(cleaned) > MAX_LOCATION_LENGTH:
        raise ValueError(
            f"Location must be between {MIN_LOCATION_LENGTH} and {MAX_LOCATION_LENGTH} characters."
        )
    return cleaned


def validate_date_bounds(value: date | None) -> date | None:
    """Ensure a date falls within Open-Meteo's historical and forecast limits."""
    if value is None:
        return None
    max_allowed_date = date.today() + timedelta(days=MAX_FORECAST_DAYS_AHEAD)
    if value < MIN_ALLOWED_DATE:
        raise ValueError(
            f"Date cannot be earlier than {MIN_ALLOWED_DATE.isoformat()}."
        )
    if value > max_allowed_date:
        raise ValueError(
            f"Date cannot be more than {MAX_FORECAST_DAYS_AHEAD} days in the future "
            f"(latest allowed: {max_allowed_date.isoformat()})."
        )
    return value


def validate_date_range(start_date: date, end_date: date) -> None:
    """Ensure chronological order and cap the date span to MAX_RANGE_DAYS."""
    if start_date > end_date:
        raise ValueError("start_date must be on or before end_date.")
    if (end_date - start_date).days > MAX_RANGE_DAYS:
        raise ValueError(
            f"Date range cannot exceed {MAX_RANGE_DAYS} days."
        )


class WeatherRecordCreate(BaseModel):
    """Request payload for creating a new persisted weather query."""

    raw_location: str = Field(
        ...,
        min_length=MIN_LOCATION_LENGTH,
        max_length=MAX_LOCATION_LENGTH,
        description="City, postal code, landmark, or coordinates entered by the user.",
    )
    start_date: date = Field(..., description="Start date of the weather window (YYYY-MM-DD).")
    end_date: date = Field(..., description="End date of the weather window (YYYY-MM-DD).")
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional personal travel notes.",
    )

    @field_validator("raw_location", mode="before")
    @classmethod
    def _clean_location(cls, value: Any) -> Any:
        if isinstance(value, str):
            return normalize_location(value)
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def _check_date_bounds(cls, value: date) -> date:
        validated = validate_date_bounds(value)
        assert validated is not None
        return validated

    @model_validator(mode="after")
    def _check_date_range(self) -> "WeatherRecordCreate":
        validate_date_range(self.start_date, self.end_date)
        return self


class WeatherRecordUpdate(BaseModel):
    """Partial-update payload allowing notes, location, or date adjustments."""

    raw_location: str | None = Field(
        default=None,
        min_length=MIN_LOCATION_LENGTH,
        max_length=MAX_LOCATION_LENGTH,
        description="Optional updated location query.",
    )
    start_date: date | None = Field(
        default=None,
        description="Optional updated start date (YYYY-MM-DD).",
    )
    end_date: date | None = Field(
        default=None,
        description="Optional updated end date (YYYY-MM-DD).",
    )
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Optional updated personal travel notes.",
    )

    @field_validator("raw_location", mode="before")
    @classmethod
    def _clean_location(cls, value: Any) -> Any:
        if isinstance(value, str):
            return normalize_location(value)
        return value

    @field_validator("start_date", "end_date")
    @classmethod
    def _check_date_bounds(cls, value: date | None) -> date | None:
        return validate_date_bounds(value)

    @model_validator(mode="after")
    def _check_date_range(self) -> "WeatherRecordUpdate":
        if self.start_date is not None and self.end_date is not None:
            validate_date_range(self.start_date, self.end_date)
        return self


class WeatherRecordResponse(BaseModel):
    """Serialized weather query record returned by GET/POST/PUT endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    raw_location: str
    resolved_name: str
    latitude: float
    longitude: float
    start_date: date
    end_date: date
    temp_min_c: float
    temp_max_c: float
    temp_mean_c: float
    daily_temperatures: list[dict[str, Any]]
    travel_advisories: list[str]
    external_links: dict[str, str]
    notes: str | None
    created_at: datetime
    updated_at: datetime
