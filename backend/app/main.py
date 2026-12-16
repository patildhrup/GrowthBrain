from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import approvals, campaigns, dashboard, health, marketing, research, settings as settings_routes, workflows
from app.core.config import BACKEND_DIR, settings
from app.core.errors import GrowthBrainError
from app.core.logging import configure_logging
from app.database.base import init_db
from app.services.maintenance import maintenance
from app.workflows.runtime import runtime

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------ langchain shim
# The ``langchain`` umbrella package is NOT a dependency of this project (the
# app uses ``langchain-core`` and ``langchain-openai`` directly). If it happens
# to be installed in the environment, langchain >= 1.0 removed the module-level
# ``debug`` and ``verbose`` attributes. Ensure they exist so any code path that
# reads them does not crash with ``AttributeError``.
try:  # pragma: no cover - defensive shim for optional third-party package
    import langchain  # noqa: F401

    for _attr in ("debug", "verbose"):
        if not hasattr(langchain, _attr):
            setattr(langchain, _attr, False)  # type: ignore[attr-defined]
except ImportError:
    pass

# ------------------------------------------------------------------ JsonPlusSerializer shim
# langgraph-checkpoint-sqlite serializes checkpoint state with
# ``langgraph.checkpoint.serde.jsonplus.JsonPlusSerializer``. Incompatible
# langchain/langgraph version combinations (for example after installing the
# ``langchain`` umbrella package) ship a serializer without ``dumps``/``loads``,
# which crashes checkpoint persistence with
# ``'JsonPlusSerializer' object has no attribute 'dumps'``. Add the missing
# methods defensively so checkpoint save/resume works even in mixed environments.
try:  # pragma: no cover - defensive shim for optional third-party package
    from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

    serializer = JsonPlusSerializer()

    if not hasattr(serializer, "dumps"):
        import json as _json

        def _dumps(self, obj):  # type: ignore[no-redef]
            return _json.dumps(obj)

        JsonPlusSerializer.dumps = _dumps  # type: ignore[attr-defined]

    if not hasattr(serializer, "loads"):
        import json as _json

        def _loads(self, data):  # type: ignore[no-redef]
            return _json.loads(data)

        JsonPlusSerializer.loads = _loads  # type: ignore[attr-defined]
except ImportError:
    pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    logger.info("Starting %s %s", settings.app_name, settings.app_version)
    await init_db()
    await runtime.startup()
    await maintenance.start()
    try:
        yield
    finally:
        await maintenance.stop()
        await runtime.shutdown()
        logger.info("%s stopped", settings.app_name)


configure_logging()
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Multi-agent marketing automation and executive research. "
        "Every publish is gated by a real human approval interrupt."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Last-Event-ID"],
)


@app.exception_handler(GrowthBrainError)
async def growthbrain_error_handler(request: Request, exc: GrowthBrainError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": {
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "internal_error",
                "message": "An unexpected error occurred. Check the backend logs.",
                "details": {"type": type(exc).__name__},
            }
        },
    )


for module in (health, workflows, marketing, research, approvals, campaigns, dashboard, settings_routes):
    app.include_router(module.router, prefix=settings.api_prefix)


@app.get("/")
async def root() -> dict:
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "api": settings.api_prefix,
        "docs": "/docs",
        "health": f"{settings.api_prefix}/health",
    }


@app.get("/health", include_in_schema=False)
async def root_health() -> dict:
    return await health.health()


frontend_dist = BACKEND_DIR.parent / "frontend" / "dist"
if settings.serve_frontend and frontend_dist.exists():
    app.mount("/", StaticFiles(directory=str(frontend_dist), html=True), name="frontend")
    logger.info("Serving built frontend from %s", frontend_dist)
