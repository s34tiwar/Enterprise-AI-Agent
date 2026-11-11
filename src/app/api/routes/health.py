from datetime import UTC, datetime

from fastapi import APIRouter

from app.models.health import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="healthy",
        service="enterprise-knowledge-ai-agent",
        version="0.1.0",
        timestamp=datetime.now(UTC),
    )