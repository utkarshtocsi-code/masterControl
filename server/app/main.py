"""NEXUS ADMIN Management Server entrypoint."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.v1 import admin_ops, auth, control, devices, files, monitoring, remote, software, ws
from app.core.config import get_settings
from app.database.seed import seed_rbac
from app.database.session import Base, SessionLocal, engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if not get_settings().is_sqlite:
        with engine.begin() as conn:
            for stmt in (
                "ALTER TABLE devices ALTER COLUMN ram_total_bytes TYPE BIGINT",
                "ALTER TABLE devices ALTER COLUMN storage_total_bytes TYPE BIGINT",
                "ALTER TABLE devices ALTER COLUMN storage_available_bytes TYPE BIGINT",
                "ALTER TABLE device_metrics ALTER COLUMN ram_used_bytes TYPE BIGINT",
                "ALTER TABLE device_metrics ALTER COLUMN storage_used_bytes TYPE BIGINT",
                "ALTER TABLE device_metrics ALTER COLUMN uptime_seconds TYPE BIGINT",
                "ALTER TABLE file_transfers ALTER COLUMN file_size TYPE BIGINT",
                "ALTER TABLE file_transfers ALTER COLUMN bytes_transferred TYPE BIGINT",
                "ALTER TABLE devices ADD COLUMN IF NOT EXISTS auto_remote_enabled BOOLEAN NOT NULL DEFAULT FALSE",
            ):
                conn.execute(text(stmt))
    db = SessionLocal()
    try:
        seed_rbac(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="NEXUS ADMIN Management Server",
        version="1.0.0",
        description="Centralized Laptop Management & Remote Administration Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "service": "nexus-admin-server", "version": "1.0.0"}

    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(devices.router, prefix="/api/v1")
    app.include_router(monitoring.router, prefix="/api/v1")
    app.include_router(files.router, prefix="/api/v1")
    app.include_router(software.router, prefix="/api/v1")
    app.include_router(control.router, prefix="/api/v1")
    app.include_router(remote.router, prefix="/api/v1")
    app.include_router(admin_ops.router, prefix="/api/v1")
    app.include_router(ws.router)

    frontend_dist = Path(__file__).resolve().parents[2] / "desktop" / "frontend" / "dist"
    if frontend_dist.is_dir():
        app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")

    return app


app = create_app()
