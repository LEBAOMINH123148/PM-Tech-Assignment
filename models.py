from datetime import datetime, timezone

from sqlalchemy import JSON, Column, Date, DateTime, Float, Integer, String

from database import Base


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class WeatherQuery(Base):
    """Persisted weather query, enriched metrics, advisories, and user notes."""

    __tablename__ = "weather_queries"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    raw_location = Column(String(150), nullable=False)
    resolved_name = Column(String(255), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)

    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)

    temp_min_c = Column(Float, nullable=False)
    temp_max_c = Column(Float, nullable=False)
    temp_mean_c = Column(Float, nullable=False)
    daily_temperatures = Column(JSON, nullable=False)

    travel_advisories = Column(JSON, nullable=False)
    external_links = Column(JSON, nullable=False)
    notes = Column(String(1000), nullable=True)

    created_at = Column(DateTime(timezone=True), default=_utc_now, nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=_utc_now,
        onupdate=_utc_now,
        nullable=False,
    )
