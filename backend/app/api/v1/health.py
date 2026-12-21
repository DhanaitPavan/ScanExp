from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.db.session import check_database_health
from app.pipeline.ocr_engine import get_ocr_engine
from app.schemas.common import HealthComponent, HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=HealthResponse)
async def health_live(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Liveness probe — confirms the FastAPI process is serving requests."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        environment=settings.app_env,
        version="0.1.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
        checks={"process": HealthComponent(status="ok")},
    )


@router.get("/health/ready", response_model=HealthResponse)
async def health_ready(
    response: Response,
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Readiness probe — verifies PostgreSQL connectivity."""
    db_ok, db_error = await check_database_health()
    if not db_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        environment=settings.app_env,
        version="0.1.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
        checks={
            "database": HealthComponent(
                status="ok" if db_ok else "unavailable",
                detail=None if db_ok else db_error,
            ),
            "ocr": HealthComponent(status="ok", detail="not_enabled"),
            "llm": HealthComponent(
                status="ok",
                detail=(
                    f"{settings.llm_provider}:{settings.llm_model or 'default'}"
                    if settings.llm_provider != "none" and settings.llm_api_key
                    else "evidence_only"
                ),
            ),
        },
    )


@router.get("/health", response_model=HealthResponse)
async def health(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Combined health overview (always 200 if process is alive; reports degraded dependencies)."""
    db_ok, db_error = await check_database_health()
    ocr_engine = get_ocr_engine(settings.ocr_provider)
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        environment=settings.app_env,
        version="0.1.0",
        timestamp=datetime.now(timezone.utc).isoformat(),
        checks={
            "process": HealthComponent(status="ok"),
            "database": HealthComponent(
                status="ok" if db_ok else "unavailable",
                detail=None if db_ok else db_error,
            ),
            "storage": HealthComponent(status="ok", detail=settings.storage_backend),
            "ocr": HealthComponent(
                status="ok" if ocr_engine is not None else "degraded",
                detail=ocr_engine.name if ocr_engine is not None else f"{settings.ocr_provider}_unavailable",
            ),
            "llm": HealthComponent(
                status="ok",
                detail=(
                    f"{settings.llm_provider}:{settings.llm_model or 'default'}"
                    if settings.llm_provider != "none" and settings.llm_api_key
                    else "evidence_only"
                ),
            ),
        },
    )
