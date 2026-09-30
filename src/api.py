import logging
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy import text

from src.database import DbSession
from src.schemas import (
    FarmFeature,
    FarmFeatureCollection,
    FarmRejection,
    HealthResponse,
    to_feature,
)

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Database reachable and the farms view built",
    tags=["System"],
    responses={503: {"model": HealthResponse, "description": "Service Unavailable"}},
)
def health_check(session: DbSession):
    try:
        view_ready = session.execute(text("SELECT to_regclass('farms') IS NOT NULL")).scalar()
        if not view_ready:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "status": "unhealthy",
                    "database": "connected",
                    "version": "0.1.0",
                    "error": "Database materialized view is not initialized.",
                },
            )
        return {
            "status": "healthy",
            "database": "connected",
            "version": "0.1.0",
        }
    except Exception as exc:
        logger.error("Health check failed: %s", exc, exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "unhealthy",
                "database": "disconnected",
                "version": "0.1.0",
                "error": "Database connectivity check failed.",
            },
        )


@router.get(
    "/api/farms",
    response_model=FarmFeatureCollection,
    summary="All valid farms as a GeoJSON FeatureCollection",
    tags=["Farmland"],
)
def list_farms(
    session: DbSession,
    limit: Annotated[
        int, Query(ge=1, le=1000, description="Maximum number of farms to return.")
    ] = 100,
    offset: Annotated[int, Query(ge=0, description="Number of farms to skip.")] = 0,
):
    rows = session.execute(
        text(
            "SELECT farm_id, area_m2, geojson FROM farms "
            "ORDER BY farm_id LIMIT :limit OFFSET :offset"
        ),
        {"limit": limit, "offset": offset},
    ).all()
    return {"type": "FeatureCollection", "features": [to_feature(*row) for row in rows]}


@router.get(
    "/api/farms/{farm_id}",
    response_model=FarmFeature,
    summary="One farm as a GeoJSON Feature",
    tags=["Farmland"],
)
def get_farm(
    farm_id: Annotated[
        str,
        Path(max_length=64, pattern=r"^[^\x00]*$", examples=["8805508334"]),
    ],
    session: DbSession,
):
    # Postgres text can't hold a NUL byte; reject it here instead of failing the query.
    row = session.execute(
        text("SELECT farm_id, area_m2, geojson FROM farms WHERE farm_id = :id"),
        {"id": farm_id},
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"No farm with id {farm_id}")
    return to_feature(*row)


@router.get(
    "/api/rejections",
    response_model=list[FarmRejection],
    summary="Farms that were left out, with the reason",
    tags=["Farmland"],
)
def list_rejections(session: DbSession):
    rows = session.execute(
        text("SELECT farm_id, reject_reason FROM farm_rejections ORDER BY farm_id")
    ).all()
    return [{"farm_id": farm_id, "reject_reason": reason} for farm_id, reason in rows]
