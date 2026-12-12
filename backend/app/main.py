from __future__ import annotations

import os
from contextlib import asynccontextmanager
import uuid
from datetime import datetime

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth.router import router as auth_router
from app.events.router import router as events_router
from app.registrations.router import router as registrations_router
from app.groups.router import router as groups_router
from app.programs.router import router as programs_router
from app.testing.router import router as testing_router
from app.core.error_handlers import problem_exception_handler, validation_exception_handler
from app.core.database import Base, engine, SessionLocal, EventDB

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        def_id = uuid.UUID("11111111-1111-4111-8111-111111111111")
        existing = db.query(EventDB).filter(EventDB.id == def_id).first()
        if not existing:
            default_event = EventDB(
                id=def_id,
                name="Výchozí akce",
                description="Výchozí celostátní skautská akce pro testování a ověření systému.",
                start_date=datetime(2025, 6, 1, 9, 0, 0),
                end_date=datetime(2036, 12, 31, 23, 59, 59),
                registration_starts_at=datetime(2020, 1, 1, 0, 0, 0),
                registration_ends_at=datetime(2035, 12, 31, 23, 59, 59),
                program_selection_starts_at=datetime(2020, 1, 1, 0, 0, 0),
                program_selection_closes_at=datetime(2035, 12, 31, 23, 59, 59),
                max_capacity=100,
                max_group_size=15,
                allowed_roles="participant,group_leader,organizer,program_team",
            )
            db.add(default_event)
            db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()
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
    return {"status": "ok"}


api_v1_router.include_router(auth_router)
api_v1_router.include_router(events_router)
api_v1_router.include_router(registrations_router)
api_v1_router.include_router(groups_router)
api_v1_router.include_router(programs_router)
api_v1_router.include_router(testing_router)

app.include_router(api_v1_router)
