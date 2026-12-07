from fastapi import APIRouter

from app.models.health import HealthStatus

router = APIRouter()


@router.get("/healthz", response_model=HealthStatus, tags=["health"])
async def health_check() -> HealthStatus:
    return HealthStatus(status="ok")
