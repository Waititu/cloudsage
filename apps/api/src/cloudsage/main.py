from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from cloudsage.api.routes import (
    analytics,
    costs,
    findings,
    health,
    ingestion,
    inventory,
    readiness,
)
from cloudsage.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="AWS Cost Intelligence and Optimization Platform",
    version="0.3.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(readiness.router)
app.include_router(costs.router, prefix="/api/v1")
app.include_router(ingestion.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(inventory.router, prefix="/api/v1")
app.include_router(findings.router, prefix="/api/v1")
