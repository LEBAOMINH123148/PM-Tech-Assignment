import csv
import io
import json
import xml.etree.ElementTree as ET
from typing import Any, Literal

from models import WeatherQuery

ExportFormat = Literal["json", "csv", "markdown", "xml"]


def _serialize_record(record: WeatherQuery) -> dict[str, Any]:
    """Convert a SQLAlchemy WeatherQuery row into a plain JSON-safe dictionary."""
    return {
        "id": record.id,
        "raw_location": record.raw_location,
        "resolved_name": record.resolved_name,
        "latitude": record.latitude,
        "longitude": record.longitude,
        "start_date": record.start_date.isoformat(),
        "end_date": record.end_date.isoformat(),
        "temp_min_c": record.temp_min_c,
        "temp_max_c": record.temp_max_c,
        "temp_mean_c": record.temp_mean_c,
        "daily_temperatures": record.daily_temperatures or [],
        "travel_advisories": record.travel_advisories or [],
        "external_links": record.external_links or {},
        "notes": record.notes or "",
        "created_at": record.created_at.isoformat() if record.created_at else "",
        "updated_at": record.updated_at.isoformat() if record.updated_at else "",
    }


def _to_json(rows: list[dict[str, Any]]) -> str:
    return json.dumps(rows, indent=2, ensure_ascii=False)


def _to_csv(rows: list[dict[str, Any]]) -> str:
    output = io.StringIO()
    fieldnames = [
        "id",
        "raw_location",
        "resolved_name",
        "latitude",
        "longitude",
        "start_date",
        "end_date",
        "temp_min_c",
        "temp_max_c",
        "temp_mean_c",
        "travel_advisories",
        "google_maps_url",
        "notes",
        "created_at",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for row in rows:
        writer.writerow(
            {
                "id": row["id"],
                "raw_location": row["raw_location"],
                "resolved_name": row["resolved_name"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "start_date": row["start_date"],
                "end_date": row["end_date"],
                "temp_min_c": row["temp_min_c"],
                "temp_max_c": row["temp_max_c"],
                "temp_mean_c": row["temp_mean_c"],
                "travel_advisories": " | ".join(row["travel_advisories"]),
                "google_maps_url": row["external_links"].get("google_maps", ""),
                "notes": row["notes"],
                "created_at": row["created_at"],
            }
        )
    return output.getvalue()


def _to_markdown(rows: list[dict[str, Any]]) -> str:
    lines = [
        "# Weather & Travel Records Export",
        "",
        f"Total records: **{len(rows)}**",
        "",
        "| ID | Location | Date Range | Min / Mean / Max (°C) | Notes |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]

    for row in rows:
        safe_loc = row["resolved_name"].replace("|", "\\|")
        safe_notes = (row["notes"] or "-").replace("|", "\\|")
        date_span = f"{row['start_date']} to {row['end_date']}"
        temps = f"{row['temp_min_c']} / {row['temp_mean_c']} / {row['temp_max_c']}"
        lines.append(
            f"| {row['id']} | {safe_loc} | {date_span} | {temps} | {safe_notes} |"
        )

    lines.append("")
    for row in rows:
        lines.append(f"## Record #{row['id']}: {row['resolved_name']}")
        lines.append(f"- **Coordinates:** {row['latitude']}, {row['longitude']}")
        lines.append(f"- **Dates:** {row['start_date']} to {row['end_date']}")
        lines.append("- **Travel Advisories:**")
        for advice in row["travel_advisories"]:
            lines.append(f"  - {advice}")
        lines.append("")

    return "\n".join(lines)


def _to_xml(rows: list[dict[str, Any]]) -> str:
    root = ET.Element("weather_records", count=str(len(rows)))

    for row in rows:
        record_el = ET.SubElement(root, "record", id=str(row["id"]))
        simple_fields = (
            "raw_location",
            "resolved_name",
            "latitude",
            "longitude",
            "start_date",
            "end_date",
            "temp_min_c",
            "temp_max_c",
            "temp_mean_c",
            "notes",
            "created_at",
            "updated_at",
        )
        for field in simple_fields:
            child = ET.SubElement(record_el, field)
            child.text = str(row[field])

        advisories_el = ET.SubElement(record_el, "travel_advisories")
        for advice in row["travel_advisories"]:
            item_el = ET.SubElement(advisories_el, "advisory")
            item_el.text = advice

        daily_el = ET.SubElement(record_el, "daily_temperatures")
        for day in row["daily_temperatures"]:
            ET.SubElement(
                daily_el,
                "day",
                date=str(day["date"]),
                min_c=str(day["temp_min_c"]),
                mean_c=str(day["temp_mean_c"]),
                max_c=str(day["temp_max_c"]),
            )

    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(
        root, encoding="unicode"
    )


def export_weather_records(
    records: list[WeatherQuery], export_format: ExportFormat
) -> tuple[str, str, str]:
    """Serialize database records and return (content, media_type, filename)."""
    serialized = [_serialize_record(record) for record in records]

    if export_format == "json":
        return _to_json(serialized), "application/json", "weather_records.json"
    if export_format == "csv":
        return _to_csv(serialized), "text/csv", "weather_records.csv"
    if export_format == "markdown":
        return _to_markdown(serialized), "text/markdown", "weather_records.md"
    return _to_xml(serialized), "application/xml", "weather_records.xml"
