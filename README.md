# Weather & Travel Intelligence API

**Author:** Le Bao Minh  
**Assessment:** Tech Assessment #2 (Backend) — PM Accelerator  

A layered FastAPI backend that resolves ambiguous locations (cities, postal codes, landmarks, or raw GPS coordinates), retrieves real-time, historical, and forecast weather data, enriches destinations with air quality, Wikipedia context, external links, and rule-based travel advisories, persists queries in SQLite, and exports stored records in multiple formats.

---

## PM Accelerator Overview

The Product Manager Accelerator Program is designed to support PM professionals through every stage of their careers. From students looking for entry-level jobs to Directors looking to take on a leadership role, our program has helped over hundreds of students fulfill their career aspirations.

Our Product Manager Accelerator community are ambitious and committed. Through our program they have learnt, honed and developed new PM and leadership skills, giving them a strong foundation for their future endeavors.

---

## Key Features

- **3-Stage Location Resolution (`services/geocoding.py`)**
  1. **Direct GPS Coordinates:** Detects `lat, lon` strings via regex before making any network calls and validates global bounds (`-90 <= lat <= 90`, `-180 <= lon <= 180`).
  2. **Open-Meteo Geocoding:** Queries `geocoding-api.open-meteo.com` with cities, towns, and postal codes.
  3. **OpenStreetMap Nominatim Fallback:** Falls back to `nominatim.openstreetmap.org` (with a custom `User-Agent` header) for landmarks and points of interest (e.g., `"Eiffel Tower"`, `"Hoan Kiem Lake"`).
  - Returns `422 Unprocessable Entity` for invalid/unknown locations before touching the database, and `503 Service Unavailable` on upstream network errors.

- **Real-Time, Historical & Forecast Weather (`services/weather.py`)**
  - Fetches current temperature, apparent temperature, relative humidity, wind speed, and WMO weather codes decoded into human-readable conditions.
  - Automatically routes date-range queries between the **Open-Meteo Archive API** (dates older than 5 days) and **Open-Meteo Forecast API** (recent and up to 16-day forecast dates).
  - Concurrently queries and merges both APIs via `asyncio.gather` when a date window spans past and recent/future dates.

- **Concurrent Travel Enrichment & Advisories (`services/insights.py`)**
  - Concurrently fetches **US AQI, PM2.5, and UV Index** (Open-Meteo Air Quality API) and destination summaries (**Wikipedia REST API**, skipped for raw GPS queries), degrading gracefully to `None` if optional services are unavailable.
  - Generates actionable travel and packing advisories (apparent vs. actual temperature gap, high humidity, strong winds, precipitation, large daily temperature swings, near-freezing lows, extreme heat, elevated AQI, and high UV).
  - Builds direct links for **Google Maps**, **OpenStreetMap**, and **YouTube** travel guides.

- **Strict Validation & SQLite Persistence (`models.py`, `schemas.py`, `database.py`)**
  - Persists queries, temperature aggregates, JSON daily breakdowns, advisories, external links, personal notes, and UTC timestamps in `weather.db` (`weather_queries` table).
  - Enforces location trimming & length (`2`–`150` chars, non-blank), chronological dates (`start_date <= end_date`), Open-Meteo boundary dates (`1940-01-01` through `today + 16 days`), and a maximum `365`-day span.
  - Supports partial updates (`PUT /records/{record_id}`), refreshing weather/insights only when location or dates change while allowing `notes`-only edits.

- **Multi-Format Data Export (`services/exporter.py`)**
  - Exports all stored records as downloadable attachments in **JSON**, **CSV**, **Markdown**, or **XML**.

---

## Project Structure

```text
.
├── main.py                 # FastAPI app initialization, OpenAPI metadata, Swagger UI, DB startup, and router registration
├── database.py             # SQLite engine (weather.db), SessionLocal factory, Base, and get_db() dependency
├── models.py               # SQLAlchemy WeatherQuery ORM model (weather_queries table)
├── schemas.py              # Pydantic request/response schemas and date/location validation rules
├── services/
│   ├── __init__.py
│   ├── geocoding.py        # GPS regex parser, Open-Meteo Geocoding client, and Nominatim fallback
│   ├── weather.py          # Current weather, WMO code decoder, and Archive/Forecast date-range aggregator
│   ├── insights.py         # Air quality, Wikipedia summary, external links, and travel advisory engine
│   └── exporter.py         # JSON, CSV, Markdown, and XML serializers for persisted records
├── routers/
│   ├── __init__.py
│   ├── weather.py          # GET /weather/current endpoint
│   └── records.py          # CRUD endpoints (/records) and file export endpoint (/export)
├── requirements.txt        # Pinned Python dependencies
├── .gitignore              # Excludes .venv/, __pycache__/, .env, and *.db
└── README.md
```

---

## External APIs Used

All external data sources are public and require **no API keys**:

| Service | Purpose |
| :--- | :--- |
| [Open-Meteo Geocoding API](https://geocoding-api.open-meteo.com/v1/search) | City, postal code, and fuzzy location lookup |
| [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org/search) | Landmark and point-of-interest fallback geocoding |
| [Open-Meteo Forecast API](https://api.open-meteo.com/v1/forecast) | Current weather and recent/forecast daily temperatures |
| [Open-Meteo Historical Archive API](https://archive-api.open-meteo.com/v1/archive) | Historical daily temperatures back to `1940-01-01` |
| [Open-Meteo Air Quality API](https://air-quality-api.open-meteo.com/v1/air-quality) | Real-time US AQI, PM2.5, and UV index |
| [Wikipedia REST API](https://en.wikipedia.org/api/rest_v1/page/summary) | Concise destination overview |

---

## Setup & Installation

1. **Clone the repository**
   ```bash
   git clone https://github.com/LEBAOMINH123148/PM-Tech-Assignment.git
   cd PM-Tech-Assignment
   ```

2. **Create and activate a virtual environment**

   **Windows (PowerShell / CMD):**
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   ```

   **macOS / Linux:**
   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Start the development server**
   ```bash
   uvicorn main:app --reload
   ```
   SQLite automatically creates `weather.db` on startup (`Base.metadata.create_all(bind=engine)`).

5. **Open Interactive API Docs**
   - Swagger UI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
   - Metadata JSON: [http://127.0.0.1:8000/info](http://127.0.0.1:8000/info)

---

## API Endpoints

### Metadata
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Root metadata returning author, assessment, PM Accelerator details, and `/docs` link |
| `GET` | `/info` | Dedicated metadata endpoint returning the same structured JSON |

### Real-Time Weather
| Method | Endpoint | Query Parameters | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/weather/current` | `location` (required, 2–150 chars) | Resolves city, postal code, landmark, or `"lat, lon"` and returns live weather, air quality, Wikipedia summary, advisories, and external links |

### Persisted Weather Records (CRUD) & Export
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/records` | Validates location & date range (`1940-01-01` to `today + 16 days`, max `365` days), fetches daily weather & advisories, and saves a record (`201 Created`) |
| `GET` | `/records` | Lists all stored records ordered newest first; supports optional `?location=` case-insensitive filtering |
| `GET` | `/records/{record_id}` | Retrieves a single stored record by ID (`404` if not found) |
| `PUT` | `/records/{record_id}` | Partially or fully updates `notes`, `raw_location`, `start_date`, and/or `end_date`; re-fetches weather/insights only if location or dates change |
| `DELETE` | `/records/{record_id}` | Deletes a stored record by ID (`404` if not found) |
| `GET` | `/export` | Downloads all records using `?format=json` (default), `csv`, `markdown`, or `xml` |

---

## Example Requests

### 1. Real-time weather lookup
```bash
curl "http://127.0.0.1:8000/weather/current?location=Hanoi"
```

### 2. Create a persisted weather record
```bash
curl -X POST "http://127.0.0.1:8000/records" \
  -H "Content-Type: application/json" \
  -d '{
    "raw_location": "Tokyo",
    "start_date": "2026-12-01",
    "end_date": "2026-12-05",
    "notes": "Winter packing check"
  }'
```

### 3. Update only notes on an existing record
```bash
curl -X PUT "http://127.0.0.1:8000/records/1" \
  -H "Content-Type: application/json" \
  -d '{
    "notes": "Pack thermal layers and compact umbrella"
  }'
```

### 4. Export stored records
```bash
curl -OJ "http://127.0.0.1:8000/export?format=markdown"
```
