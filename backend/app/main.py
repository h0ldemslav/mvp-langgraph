from __future__ import annotations

import os

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="Registrační systém akcí pro skauty",
    version="1.0.0",
)

allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

api_v1_router = APIRouter(prefix="/api/v1")


@api_v1_router.get("/health", tags=["test-support"])
def health_check() -> dict[str, str]:
    """Readiness probe matching openAPI.yaml /health."""
    return {"status": "ok"}


# Feature-slice routers can be registered on `api_v1_router` or `app` below.
app.include_router(api_v1_router)
