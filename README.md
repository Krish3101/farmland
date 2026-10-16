# Farmland

Farm boundaries arrive in a spreadsheet as four GPS corners typed by hand, with stray spaces, missing decimal points, swapped latitude and longitude, and degree signs. Farmland repairs those strings inside PostGIS into valid farm polygons with an area, serves them as RFC 7946 GeoJSON, and lists every farm it could not repair with the reason, so no farm is dropped silently.

## Run (macOS)

Needs Docker and uv (`brew install uv`).

```bash
cp .env.example .env
docker compose up -d
uv sync
uv run python scripts/ingest.py             # prints "10 farms built, 0 rejected"
uv run uvicorn src.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/docs> to try the endpoints. To see the farms on a map, paste the reply of `/api/farms` into [geojson.io](https://geojson.io).

## How it works

1. `scripts/ingest.py` reads `data/farmers_data.xls` (10 dummy farms), names the columns and writes the rows to `raw_farms` exactly as typed.
2. In the same transaction it runs `sql/clean_and_build.sql`, so a re-run rebuilds everything or nothing.
3. `clean_corner()` turns each corner string into a point inside India (latitude 6 to 38, longitude 66 to 98), or `NULL` if it cannot be repaired safely.
4. The `farm_candidates` view joins a farm's four points into a convex hull and works out a reject reason, if any. The hull gives the same polygon whatever order the corners were typed in; on this sheet 2 of the 10 farms would otherwise cross themselves.
5. `farms` is a materialized view of the valid farms with polygon, area in m² and GeoJSON, indexed by `farm_id` and a spatial GiST index on `geom`; `farm_rejections` lists the rest.
6. The API selects from those two views and does no geometry work per request.

| Typed in the sheet | Result |
| --- | --- |
| `17. 504503, 73.988443` | `17.504503, 73.988443`: the space is removed |
| `185228398, 74.9514` | `18.5228398, 74.9514`: a decimal point goes in after two digits |
| `74.9514, 18.5228` | `18.5228, 74.9514`: latitude and longitude are swapped back |
| `18.52N, 74.95E` | `NULL`: hemisphere letters are not guessed, so the farm is rejected |
| `48.85, 2.35` | `NULL`: outside India |

## API

| Method | Path | What it does |
| --- | --- | --- |
| `GET` | `/health` | Database reachable and the `farms` view built; 200, or 503 |
| `GET` | `/api/farms?limit=&offset=` | All valid farms as a GeoJSON FeatureCollection |
| `GET` | `/api/farms/{farm_id}` | One farm as a GeoJSON Feature, or 404 |
| `GET` | `/api/rejections` | Farms that were left out, with the reason |

The farm id is the sheet's phone column. `DATABASE_URL` defaults to the container above.

## Developer & Testing Workflow

The test suite runs both offline unit tests and live PostGIS integration checks:

```bash
# Run full test suite (starts with offline unit checks)
uv run pytest -v

# Run only offline unit tests without Docker/PostgreSQL
uv run pytest -m "not integration"

# Code quality and formatting checks
uv run ruff check .
uv run ruff format --check .

# Validate lockfile integrity
uv lock --check
```

The test suite covers:
- **Coordinate parsing & boundary repair**: Space removal, missing decimal point recovery, coordinate swapping, and regional bounding box filtering across 25 edge cases.
- **PostGIS geometry & indexing**: RFC 7946 CCW polygon convex hull generation, spheroid area in m², unique `farm_id` index, and spatial GiST indexing.
- **API contracts & serialization**: RFC 7946 GeoJSON Feature and FeatureCollection serialization, pagination, 404 on missing farms, and 422 validation on invalid query parameters and NUL characters.
- **Error handling & resilience**: 503 Service Unavailable handling on uninitialized materialized views or database disconnections via dependency injection.
- **Spreadsheet ingestion**: Multi-column parsing and single-transaction table creation and view materialization.
