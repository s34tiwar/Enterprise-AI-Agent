from fastapi import FastAPI
from app.core.performance import TraceMiddleware

from app.api.routes.agent import router as agent_router
from app.api.routes.agentic import router as agentic_router
from app.api.routes.auth import router as auth_router
from app.api.routes.security import router as security_router
from app.api.routes.crm import router as crm_router
from app.api.routes.health import router as health_router
from app.api.routes.rag import router as rag_router

app = FastAPI(
    title="Enterprise Knowledge AI Agent",
    description="Permission-aware enterprise knowledge and CRM retrieval API.",
    version="0.1.0",
)

app.add_middleware(TraceMiddleware)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(security_router)
app.include_router(crm_router)
app.include_router(agent_router)
app.include_router(agentic_router)
app.include_router(rag_router)
