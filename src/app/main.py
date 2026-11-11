from fastapi import FastAPI

from app.api.routes.health import router as health_router

app = FastAPI(
    title="Enterprise Knowledge AI Agent",
    description="Permission-aware enterprise knowledge and CRM retrieval API.",
    version="0.1.0",
)

app.include_router(health_router)
