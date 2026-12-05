from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth.router import router as auth_router
from app.events.router import router as events_router
from app.testing.router import router as testing_router
from app.core.error_handlers import problem_exception_handler, validation_exception_handler
from app.core.database import Base, engine

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="Registrační systém akcí pro skauty",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_exception_handler(StarletteHTTPException, problem_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)

api_v1_router = APIRouter(prefix="/api/v1")


@api_v1_router.get("/health", tags=["test-support"])
def health_check() -> dict[str, str]:
    """Readiness probe matching openAPI.yaml /health."""
    return {"status": "ok"}


api_v1_router.include_router(auth_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(testing_router)

app.include_router(api_v1_router)
