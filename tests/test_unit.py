"""Tier 1 offline unit tests that execute without requiring a running PostGIS instance."""

from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from scripts.ingest import COLUMNS, DEFAULT_EXCEL_PATH
from src.database import get_db
from src.main import app
from src.schemas import (
    FarmFeature,
    FarmFeatureCollection,
    FarmProperties,
    HealthResponse,
    to_feature,
)


@pytest.fixture
def test_client():
    with TestClient(app) as client:
        yield client


# --- Schema & Helper Unit Tests ---


def test_to_feature_structure():
    geojson_geom = {
        "type": "Polygon",
        "coordinates": [
            [
                [75.237454, 17.943258],
                [75.237671, 17.944271],
                [75.237287, 17.944327],
                [75.237089, 17.943318],
                [75.237454, 17.943258],
            ]
        ],
    }
    feature = to_feature("8805508334", 4580.5, geojson_geom)
    assert feature["type"] == "Feature"
    assert feature["geometry"] == geojson_geom
    assert feature["properties"]["farm_id"] == "8805508334"
    assert feature["properties"]["area_m2"] == 4580.5

    # Verify Pydantic model parses it successfully
    model = FarmFeature.model_validate(feature)
    assert model.properties.farm_id == "8805508334"
    assert model.properties.area_m2 == 4580.5


def test_pydantic_farm_properties_validation():
    props = FarmProperties(farm_id="9999999999", area_m2=1234.5)
    assert props.farm_id == "9999999999"
    assert props.area_m2 == 1234.5

    with pytest.raises(ValidationError):
        FarmProperties.model_validate({"farm_id": "999"})  # missing area_m2


def test_pydantic_farm_feature_collection():
    fc = FarmFeatureCollection(type="FeatureCollection", features=[])
    assert fc.type == "FeatureCollection"
    assert fc.features == []


def test_health_response_schema():
    healthy = HealthResponse(status="healthy", database="connected", version="0.1.0")
    assert healthy.error is None
    assert healthy.model_dump()["status"] == "healthy"

    unhealthy = HealthResponse(
        status="unhealthy",
        database="disconnected",
        version="0.1.0",
        error="Connection failed",
    )
    assert unhealthy.error == "Connection failed"


# --- Endpoint Contract Unit Tests (Mocked DB Session) ---


def test_health_check_uninitialized_view(test_client: TestClient):
    mock_session = MagicMock()
    # Simulate database connected but materialized view not built
    mock_session.execute.return_value.scalar.return_value = False

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        response = test_client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["database"] == "connected"
        assert "not initialized" in data["error"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_health_check_database_exception(test_client: TestClient):
    mock_session = MagicMock()
    mock_session.execute.side_effect = Exception("DB Connection refused")

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        response = test_client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["database"] == "disconnected"
        assert "connectivity check failed" in data["error"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_get_farm_not_found(test_client: TestClient):
    mock_session = MagicMock()
    mock_session.execute.return_value.first.return_value = None

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        response = test_client.get("/api/farms/9999999999")
        assert response.status_code == 404
        assert "No farm with id 9999999999" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_list_farms_validation_error(test_client: TestClient):
    # Ge=1 check
    assert test_client.get("/api/farms?limit=0").status_code == 422
    # Le=1000 check
    assert test_client.get("/api/farms?limit=1001").status_code == 422
    # Ge=0 check for offset
    assert test_client.get("/api/farms?offset=-1").status_code == 422


def test_get_farm_nul_byte_validation(test_client: TestClient):
    # Path regex pattern rejects NUL character (URL percent-encoded)
    response = test_client.get("/api/farms/88055%0008334")
    assert response.status_code == 422

    # Path parameter exceeds max_length=64
    response_long = test_client.get("/api/farms/" + "1" * 65)
    assert response_long.status_code == 422


# --- Ingestion Parser Unit Test (Offline) ---


def test_spreadsheet_parsing_structure():
    assert Path(DEFAULT_EXCEL_PATH).exists(), "data/farmers_data.xls must exist"
    df = pd.read_excel(
        DEFAULT_EXCEL_PATH,
        engine="xlrd",
        header=None,
        skiprows=3,
        usecols=range(1, 11),
        names=COLUMNS,
        dtype=str,
    )
    assert len(df) == 10
    assert list(df.columns) == COLUMNS
    # Ensure corners are non-empty for the 10 dummy farms
    for col in ["corner_a", "corner_b", "corner_c", "corner_d"]:
        assert df[col].notna().all()
