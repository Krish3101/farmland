from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FarmProperties(BaseModel):
    farm_id: str = Field(description="Unique phone number identifying the farm.")
    area_m2: float = Field(
        description="Area of the farm polygon in square metres, measured on the spheroid."
    )


class FarmFeature(BaseModel):
    model_config = ConfigDict(extra="allow")

    type: str = Field(default="Feature", description="GeoJSON Feature type.")
    geometry: dict[str, Any] = Field(
        description="Polygon geometry in WGS84 coordinate reference system."
    )
    properties: FarmProperties


class FarmFeatureCollection(BaseModel):
    type: str = Field(default="FeatureCollection", description="GeoJSON FeatureCollection type.")
    features: list[FarmFeature] = Field(description="List of valid GeoJSON farm features.")


class FarmRejection(BaseModel):
    farm_id: str = Field(description="Farm phone number or row identifier.")
    reject_reason: str = Field(description="Explanation of why the farm was rejected.")


class HealthResponse(BaseModel):
    status: str
    database: str
    version: str
    error: str | None = None


def to_feature(farm_id: str, area_m2: float | int, geojson: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "Feature",
        "geometry": geojson,
        "properties": {"farm_id": farm_id, "area_m2": float(area_m2)},
    }
