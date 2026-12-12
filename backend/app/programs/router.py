from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict, model_validator
from sqlalchemy.orm import Session
import sqlalchemy.exc

from app.core.database import get_db, UserDB, EventDB
from app.core.auth import get_current_user, security
from fastapi.security import HTTPAuthorizationCredentials
import jwt
from app.core.auth import SECRET_KEY, ALGORITHM, REVOKED_TOKENS

from app.core.errors import ErrorCode, ProblemDetails
from app.registrations.models import RegistrationDB
from app.events.router import _to_naive_utc, _format_utc_iso
from app.programs.models import ProgramDB, ProgramSignupDB

router = APIRouter(tags=["programs"])

def get_optional_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> Optional[UserDB]:
    if not credentials or not credentials.credentials:
        return None
    token = credentials.credentials
    if token in REVOKED_TOKENS:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        user = db.query(UserDB).filter(UserDB.id == uuid.UUID(user_id)).first()
        return user
    except Exception:
        return None

def raise_program_problem(status_code: int, code: ErrorCode, title: str, conflicting_program_id: Optional[str] = None):
    problem = ProblemDetails(
        status=status_code,
        code=code,
        title=title,
        detail=title,
        conflictingProgramId=conflicting_program_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(exclude_none=True),
        media_type="application/problem+json",
    )

class ProgramInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    startsAt: datetime
    endsAt: datetime
    location: str = Field(..., min_length=1, max_length=200)
    capacity: int = Field(..., ge=1)
    availableForRoles: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_program_input(self) -> ProgramInput:
        if self.startsAt >= self.endsAt:
            raise ValueError("startsAt must be < endsAt")
        
        valid_roles = {"participant", "group_leader"}
        if self.availableForRoles is not None:
            if len(self.availableForRoles) != len(set(self.availableForRoles)):
                raise ValueError("availableForRoles must have unique items")
            for r in self.availableForRoles:
                if r not in valid_roles:
                    raise ValueError(f"Invalid role: {r}. Must be one of participant, group_leader")
        return self

class ProgramPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    description: Optional[str] = Field(None, max_length=2000)
    startsAt: Optional[datetime] = None
    endsAt: Optional[datetime] = None
    location: Optional[str] = Field(None, min_length=1, max_length=200)
    capacity: Optional[int] = Field(None, ge=1)
    availableForRoles: Optional[List[str]] = None

    model_config = ConfigDict(min_properties=1)

    @model_validator(mode="after")
    def validate_program_patch(self) -> ProgramPatch:
        valid_roles = {"participant", "group_leader"}
        if self.availableForRoles is not None:
            if len(self.availableForRoles) != len(set(self.availableForRoles)):
                raise ValueError("availableForRoles must have unique items")
            for r in self.availableForRoles:
                if r not in valid_roles:
                    raise ValueError(f"Invalid role: {r}. Must be one of participant, group_leader")
        return self

def format_program(p: ProgramDB, db: Session, user_reg_id: Optional[uuid.UUID] = None) -> dict:
    signed_up_count = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == p.id).count()
    free_spots = max(0, p.capacity - signed_up_count)
    fill_rate = round(signed_up_count / p.capacity, 2) if p.capacity > 0 else 0.0
    if fill_rate > 1.0: fill_rate = 1.0

    is_signed_up = False
    if user_reg_id:
        existing_signup = db.query(ProgramSignupDB).filter(
            ProgramSignupDB.program_id == p.id,
            ProgramSignupDB.registration_id == user_reg_id
        ).first()
        is_signed_up = existing_signup is not None

    roles = p.available_roles.split(",") if p.available_roles else []
    roles = [r.strip() for r in roles if r.strip()]

    return {
        "id": str(p.id),
        "eventId": str(p.event_id),
        "name": p.name,
        "description": p.description,
        "startsAt": _format_utc_iso(p.starts_at),
        "endsAt": _format_utc_iso(p.ends_at),
        "location": p.location,
        "capacity": p.capacity,
        "signedUpCount": signed_up_count,
        "freeSpots": free_spots,
        "fillRate": fill_rate,
        "availableForRoles": roles,
        "isSignedUp": is_signed_up,
    }

def check_user_program_team_or_organizer(user: UserDB, event: EventDB, db: Session) -> bool:
    if user.is_admin:
        return True
    if event.main_organizer_user_id == user.id:
        return True
    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == event.id,
        RegistrationDB.user_id == user.id
    ).first()
    if reg:
        roles = reg.roles.split(",") if reg.roles else []
        if "organizer" in roles or "program_team" in roles or "admin" in roles:
            return True
    return False

def check_user_organizer_or_admin(user: UserDB, event: EventDB, db: Session) -> bool:
    if user.is_admin:
        return True
    if event.main_organizer_user_id == user.id:
        return True
    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == event.id,
        RegistrationDB.user_id == user.id
    ).first()
    if reg:
        roles = reg.roles.split(",") if reg.roles else []
        if "organizer" in roles or "admin" in roles:
            return True
    return False

@router.get("/events/{eventId}/programs")
def get_programs(
    eventId: str,
    from_: Optional[datetime] = Query(None, alias="from"),
    to: Optional[datetime] = Query(None, alias="to"),
    db: Session = Depends(get_db),
    current_user: Optional[UserDB] = Depends(get_optional_current_user)
):
    try:
        ev_uuid = uuid.UUID(eventId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    query = db.query(ProgramDB).filter(ProgramDB.event_id == ev_uuid)
    if from_:
        query = query.filter(ProgramDB.starts_at >= _to_naive_utc(from_))
    if to:
        query = query.filter(ProgramDB.ends_at <= _to_naive_utc(to))

    programs = query.order_by(ProgramDB.starts_at.asc()).all()

    user_reg_id = None
    if current_user:
        reg = db.query(RegistrationDB).filter(
            RegistrationDB.event_id == ev_uuid,
            RegistrationDB.user_id == current_user.id
        ).first()
        if reg:
            user_reg_id = reg.id

    items = [format_program(p, db, user_reg_id) for p in programs]
    return {"items": items}

@router.post("/events/{eventId}/programs", status_code=status.HTTP_201_CREATED)
def create_program(
    eventId: str,
    payload: ProgramInput,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    if not check_user_program_team_or_organizer(current_user, event, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only program team, organizer or admin can create programs")

    starts_at = _to_naive_utc(payload.startsAt)
    ends_at = _to_naive_utc(payload.endsAt)
    if starts_at >= ends_at:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="startsAt must be < endsAt")

    # Validate program time bounds within event start_date and end_date
    if starts_at < event.start_date or ends_at > event.end_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Program must be within event start and end dates")

    program = ProgramDB(
        id=uuid.uuid4(),
        event_id=ev_uuid,
        name=payload.name,
        description=payload.description,
        starts_at=starts_at,
        ends_at=ends_at,
        location=payload.location,
        capacity=payload.capacity,
        available_roles=",".join(payload.availableForRoles) if payload.availableForRoles else "",
    )
    db.add(program)
    db.commit()
    db.refresh(program)

    return format_program(program, db)

@router.get("/events/{eventId}/programs/occupancy")
def get_programs_occupancy(
    eventId: str,
    sort: str = Query("startsAt"),
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    if not check_user_program_team_or_organizer(current_user, event, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    programs = db.query(ProgramDB).filter(ProgramDB.event_id == ev_uuid).all()

    items = []
    total_capacity = 0
    total_signed_up = 0

    for p in programs:
        signed_up_count = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == p.id).count()
        free_spots = max(0, p.capacity - signed_up_count)
        fill_rate = round(signed_up_count / p.capacity, 2) if p.capacity > 0 else 0.0
        if fill_rate > 1.0: fill_rate = 1.0

        total_capacity += p.capacity
        total_signed_up += signed_up_count

        items.append({
            "programId": str(p.id),
            "name": p.name,
            "startsAt": _format_utc_iso(p.starts_at),
            "endsAt": _format_utc_iso(p.ends_at),
            "location": p.location,
            "capacity": p.capacity,
            "signedUpCount": signed_up_count,
            "freeSpots": free_spots,
            "fillRate": fill_rate,
        })

    if sort not in ["startsAt", "-startsAt", "fillRate", "-fillRate"]:
        sort = "startsAt"

    if sort == "startsAt":
        items.sort(key=lambda x: x["startsAt"])
    elif sort == "-startsAt":
        items.sort(key=lambda x: x["startsAt"], reverse=True)
    elif sort == "fillRate":
        items.sort(key=lambda x: (x["fillRate"], x["startsAt"]))
    elif sort == "-fillRate":
        items.sort(key=lambda x: (-x["fillRate"], x["startsAt"]))

    totals = {
        "programCount": len(programs),
        "capacity": total_capacity,
        "signedUpCount": total_signed_up,
    }

    return {
        "items": items,
        "totals": totals,
    }

@router.get("/events/{eventId}/programs/{programId}")
def get_program_detail(
    eventId: str,
    programId: str,
    current_user: Optional[UserDB] = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    program = db.query(ProgramDB).filter(ProgramDB.id == prog_uuid, ProgramDB.event_id == ev_uuid).first()
    if not program:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Program not found")

    user_reg_id = None
    if current_user:
        reg = db.query(RegistrationDB).filter(
            RegistrationDB.event_id == ev_uuid,
            RegistrationDB.user_id == current_user.id
        ).first()
        if reg:
            user_reg_id = reg.id

    return format_program(program, db, user_reg_id)

@router.patch("/events/{eventId}/programs/{programId}")
def patch_program(
    eventId: str,
    programId: str,
    payload: ProgramPatch,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    if not check_user_program_team_or_organizer(current_user, event, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    program = db.query(ProgramDB).filter(ProgramDB.id == prog_uuid, ProgramDB.event_id == ev_uuid).first()
    if not program:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Program not found")

    if payload.capacity is not None:
        if payload.capacity < 1:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Capacity cannot be below 1")
        signed_count = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == program.id).count()
        if payload.capacity < signed_count:
            return raise_program_problem(409, ErrorCode.CAPACITY_BELOW_SIGNUPS, "Capacity cannot be below current number of signups")

    if payload.name is not None: program.name = payload.name
    if payload.description is not None: program.description = payload.description
    if payload.startsAt is not None: program.starts_at = _to_naive_utc(payload.startsAt)
    if payload.endsAt is not None: program.ends_at = _to_naive_utc(payload.endsAt)
    if payload.location is not None: program.location = payload.location
    if payload.capacity is not None:
        program.capacity = payload.capacity
    if payload.availableForRoles is not None: program.available_roles = ",".join(payload.availableForRoles)

    if program.starts_at >= program.ends_at:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="startsAt must be < endsAt")

    if program.starts_at < event.start_date or program.ends_at > event.end_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Program must be within event start and end dates")

    db.commit()
    db.refresh(program)
    return format_program(program, db)

@router.delete("/events/{eventId}/programs/{programId}", status_code=status.HTTP_204_NO_CONTENT)
def delete_program(
    eventId: str,
    programId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    # DELETE program must be allowed only for organizer or admin
    if not check_user_organizer_or_admin(current_user, event, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organizer or admin can delete programs")

    program = db.query(ProgramDB).filter(ProgramDB.id == prog_uuid, ProgramDB.event_id == ev_uuid).first()
    if not program:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Program not found")

    db.delete(program)
    db.commit()
    return None

@router.post("/events/{eventId}/programs/{programId}/signups", status_code=status.HTTP_201_CREATED)
def signup_program(
    eventId: str,
    programId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        return raise_program_problem(404, ErrorCode.NOT_FOUND, "User registration not found for this event")

    if reg.status == "awaiting_group":
        return raise_program_problem(409, ErrorCode.REGISTRATION_NOT_COMPLETED, "Registration is not completed (awaiting group)")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if event.program_selection_starts_at and event.program_selection_closes_at:
        if now < event.program_selection_starts_at or now > event.program_selection_closes_at:
            return raise_program_problem(409, ErrorCode.PROGRAM_SELECTION_CLOSED, "Program selection window is closed")

    try:
        program = db.query(ProgramDB).filter(
            ProgramDB.id == prog_uuid,
            ProgramDB.event_id == ev_uuid
        ).with_for_update().first()

        if not program:
            return raise_program_problem(404, ErrorCode.NOT_FOUND, "Program not found")

        allowed_roles = program.available_roles.split(",") if program.available_roles else []
        allowed_roles = [r.strip() for r in allowed_roles if r.strip()]
        user_roles = reg.roles.split(",") if reg.roles else []
        user_roles = [r.strip() for r in user_roles if r.strip()]

        if allowed_roles and not any(r in allowed_roles for r in user_roles):
            return raise_program_problem(409, ErrorCode.PROGRAM_NOT_AVAILABLE_FOR_ROLE, "Program not available for user role")

        existing_signup = db.query(ProgramSignupDB).filter(
            ProgramSignupDB.program_id == program.id,
            ProgramSignupDB.registration_id == reg.id
        ).first()
        if existing_signup:
            return raise_program_problem(409, ErrorCode.ALREADY_SIGNED_UP, "Already signed up for this program")

        user_signups = db.query(ProgramSignupDB).filter(ProgramSignupDB.registration_id == reg.id).all()
        for s in user_signups:
            other_prog = db.query(ProgramDB).filter(ProgramDB.id == s.program_id).first()
            if other_prog:
                if max(program.starts_at, other_prog.starts_at) < min(program.ends_at, other_prog.ends_at):
                    return raise_program_problem(
                        409,
                        ErrorCode.PROGRAM_TIME_CONFLICT,
                        "Program time conflict with another signed-up program",
                        conflicting_program_id=str(other_prog.id)
                    )

        signed_count = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == program.id).count()
        if signed_count >= program.capacity:
            return raise_program_problem(409, ErrorCode.PROGRAM_FULL, "Program is full")

        signup = ProgramSignupDB(
            id=uuid.uuid4(),
            program_id=program.id,
            registration_id=reg.id,
        )
        db.add(signup)
        db.commit()
        db.refresh(signup)

        new_signed_count = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == program.id).count()
        free_spots = max(0, program.capacity - new_signed_count)

        return {
            "programId": str(program.id),
            "registrationId": str(reg.id),
            "createdAt": _format_utc_iso(signup.created_at),
            "freeSpots": free_spots,
        }

    except Exception as e:
        db.rollback()
        raise e

@router.delete("/events/{eventId}/programs/{programId}/signups/me", status_code=status.HTTP_204_NO_CONTENT)
def unsignup_program(
    eventId: str,
    programId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if event.program_selection_starts_at and event.program_selection_closes_at:
        if now < event.program_selection_starts_at or now > event.program_selection_closes_at:
            return raise_program_problem(409, ErrorCode.PROGRAM_SELECTION_CLOSED, "Program selection window is closed")

    signup = db.query(ProgramSignupDB).filter(
        ProgramSignupDB.program_id == prog_uuid,
        ProgramSignupDB.registration_id == reg.id
    ).first()
    if not signup:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signup not found")

    db.delete(signup)
    db.commit()
    return None

@router.get("/events/{eventId}/programs/{programId}/signups")
def get_program_signups_list(
    eventId: str,
    programId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        prog_uuid = uuid.UUID(programId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    # GET program signups list must be restricted ONLY to organizer or admin (program_team gets 403)
    if not check_user_organizer_or_admin(current_user, event, db):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only organizer or admin can view program signups list")

    program = db.query(ProgramDB).filter(ProgramDB.id == prog_uuid, ProgramDB.event_id == ev_uuid).first()
    if not program:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Program not found")

    signups = db.query(ProgramSignupDB).filter(ProgramSignupDB.program_id == prog_uuid).all()
    items = []
    for s in signups:
        r = db.query(RegistrationDB).filter(RegistrationDB.id == s.registration_id).first()
        if r:
            items.append({
                "registrationId": str(r.id),
                "code": r.code,
                "firstName": r.first_name,
                "lastName": r.last_name,
                "signedUpAt": _format_utc_iso(s.created_at),
            })

    return {
        "items": items,
        "total": len(items),
    }

@router.get("/events/{eventId}/registrations/me/schedule")
def get_my_schedule(
    eventId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found")

    signups = db.query(ProgramSignupDB).filter(ProgramSignupDB.registration_id == reg.id).all()
    items = []
    for s in signups:
        p = db.query(ProgramDB).filter(ProgramDB.id == s.program_id).first()
        if p:
            items.append({
                "programId": str(p.id),
                "name": p.name,
                "startsAt": _format_utc_iso(p.starts_at),
                "endsAt": _format_utc_iso(p.ends_at),
                "location": p.location,
            })

    items.sort(key=lambda x: x["startsAt"])

    return {
        "items": items,
    }
