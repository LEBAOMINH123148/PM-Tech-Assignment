from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from database import get_db
from models import WeatherQuery
from schemas import (
    WeatherRecordCreate,
    WeatherRecordResponse,
    WeatherRecordUpdate,
    validate_date_range,
)
from services.exporter import ExportFormat, export_weather_records
from services.geocoding import resolve_location
from services.insights import enrich_location_insights
from services.weather import get_date_range_weather

router = APIRouter(tags=["Weather Records (CRUD) & Export"])


@router.post(
    "/records",
    response_model=WeatherRecordResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_weather_record(
    payload: WeatherRecordCreate,
    db: Session = Depends(get_db),
) -> WeatherQuery:
    """Validate location & date range, fetch temperatures + advisories, and persist to SQLite."""
    resolved = await resolve_location(payload.raw_location)
    weather_data = await get_date_range_weather(
        latitude=resolved.latitude,
        longitude=resolved.longitude,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    insights = await enrich_location_insights(
        resolved_name=resolved.resolved_name,
        latitude=resolved.latitude,
        longitude=resolved.longitude,
        source=resolved.source,
        daily_temperatures=weather_data["daily_temperatures"],
    )

    record = WeatherQuery(
        raw_location=payload.raw_location,
        resolved_name=resolved.resolved_name,
        latitude=resolved.latitude,
        longitude=resolved.longitude,
        start_date=payload.start_date,
        end_date=payload.end_date,
        temp_min_c=weather_data["temp_min_c"],
        temp_max_c=weather_data["temp_max_c"],
        temp_mean_c=weather_data["temp_mean_c"],
        daily_temperatures=weather_data["daily_temperatures"],
        travel_advisories=insights["travel_advisories"],
        external_links=insights["external_links"],
        notes=payload.notes,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/records", response_model=list[WeatherRecordResponse])
def list_weather_records(
    location: str | None = Query(
        default=None,
        description="Optional case-insensitive filter by location name.",
    ),
    db: Session = Depends(get_db),
) -> list[WeatherQuery]:
    """Read all stored weather records, optionally filtered by location."""
    query = db.query(WeatherQuery)
    if location and location.strip():
        term = f"%{location.strip()}%"
        query = query.filter(
            WeatherQuery.resolved_name.ilike(term)
            | WeatherQuery.raw_location.ilike(term)
        )
    return query.order_by(WeatherQuery.id.desc()).all()


@router.get("/records/{record_id}", response_model=WeatherRecordResponse)
def get_weather_record(
    record_id: int,
    db: Session = Depends(get_db),
) -> WeatherQuery:
    """Read a single weather record by its ID."""
    record = db.query(WeatherQuery).filter(WeatherQuery.id == record_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Weather record with ID {record_id} was not found.",
        )
    return record


@router.put("/records/{record_id}", response_model=WeatherRecordResponse)
async def update_weather_record(
    record_id: int,
    payload: WeatherRecordUpdate,
    db: Session = Depends(get_db),
) -> WeatherQuery:
    """Update notes, location, or date range with full validation and weather refresh."""
    record = db.query(WeatherQuery).filter(WeatherQuery.id == record_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Weather record with ID {record_id} was not found.",
        )

    # Take input if provided, otherwise use existing record's date 
    effective_start = payload.start_date or record.start_date
    effective_end = payload.end_date or record.end_date

    try:
        validate_date_range(effective_start, effective_end)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    # See if user only change note or update with the same information
    location_changed = (
        payload.raw_location is not None
        and payload.raw_location != record.raw_location
    )
    dates_changed = (
        effective_start != record.start_date or effective_end != record.end_date
    )

    if location_changed:
        assert payload.raw_location is not None
        resolved = await resolve_location(payload.raw_location)
        record.raw_location = payload.raw_location
        record.resolved_name = resolved.resolved_name
        record.latitude = resolved.latitude
        record.longitude = resolved.longitude
        source_hint = resolved.source
    else:
        source_hint = (
            "coordinates"
            if record.resolved_name.startswith("GPS (")
            else "open-meteo"
        )

    if location_changed or dates_changed:
        weather_data = await get_date_range_weather(
            latitude=record.latitude,
            longitude=record.longitude,
            start_date=effective_start,
            end_date=effective_end,
        )
        insights = await enrich_location_insights(
            resolved_name=record.resolved_name,
            latitude=record.latitude,
            longitude=record.longitude,
            source=source_hint,
            daily_temperatures=weather_data["daily_temperatures"],
        )
        record.start_date = effective_start
        record.end_date = effective_end
        record.temp_min_c = weather_data["temp_min_c"]
        record.temp_max_c = weather_data["temp_max_c"]
        record.temp_mean_c = weather_data["temp_mean_c"]
        record.daily_temperatures = weather_data["daily_temperatures"]
        record.travel_advisories = insights["travel_advisories"]
        record.external_links = insights["external_links"]
    
    if "notes" in payload.model_fields_set:
        record.notes = payload.notes

    db.commit()
    db.refresh(record)
    return record


@router.delete("/records/{record_id}")
def delete_weather_record(
    record_id: int,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Delete a stored weather record by its ID."""
    record = db.query(WeatherQuery).filter(WeatherQuery.id == record_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Weather record with ID {record_id} was not found.",
        )

    db.delete(record)
    db.commit()
    return {"message": f"Weather record #{record_id} deleted successfully."}


@router.get("/export")
def export_records(
    format: ExportFormat = Query(
        default="json",
        description="Choose export file format: json, csv, markdown, or xml.",
    ),
    db: Session = Depends(get_db),
) -> Response:
    """Export all persisted database records into a downloadable JSON, CSV, Markdown, or XML file."""
    records = db.query(WeatherQuery).order_by(WeatherQuery.id.asc()).all()
    content, media_type, filename = export_weather_records(records, format)
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )
