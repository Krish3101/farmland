from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api import router
from src.database import DATABASE_URL, SessionLocal, engine


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    engine.dispose()


app = FastAPI(
    title="Farmland",
    description="Serves cleaned farmland boundaries as GeoJSON, backed by PostGIS.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router)

__all__ = ["DATABASE_URL", "SessionLocal", "app", "engine"]
