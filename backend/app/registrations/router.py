from __future__ import annotations

import uuid
from datetime import datetime, date, timezone
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import sqlalchemy.exc

from app.core.database import get_db, UserDB, EventDB
from app.core.auth import get_current_user
from app.core.errors import ErrorCode, ProblemDetails
from app.registrations.models import RegistrationDB
from app.registrations.schemas import RegistrationCreateRequest, RegistrationPatchRequest
from app.registrations import generate_registration_code
from app.groups.models import GroupDB

router = APIRouter(tags=["registrations"])

def calculate_age(birth_date: Optional[date], event_start: datetime) -> int:
    if not birth_date:
        return 20 # default adult if unknown
    event_date = event_start.date()
    age = event_date.year - birth_date.year - ((event_date.month, event_date.day) < (birth_date.month, birth_date.day))
    return age

def format_registration_response(reg: RegistrationDB, event: EventDB) -> dict:
    birth_date = reg.birth_date
    age = calculate_age(birth_date, event.start_date)
    is_minor = age < 18

    visible_categories = ["basic", "contact", "health", "diet"]
    
    data_output = {
        "basic": {
            "firstName": reg.first_name,
            "lastName": reg.last_name,
            "birthDate": reg.birth_date.isoformat() if reg.birth_date else None,
        },
        "contact": {
            "email": reg.email,
            "phone": reg.phone,
        },
        "health": {
            "conditions": reg.health_conditions,
            "allergies": reg.health_allergies,
            "medications": reg.health_medications,
        },
        "diet": {
            "notes": reg.diet_notes,
        }
    }

    blocking_reasons = []
    if reg.blocking_reasons:
        blocking_reasons = reg.blocking_reasons.split(",")

    return {
        "id": str(reg.id),
        "eventId": str(reg.event_id),
        "userId": str(reg.user_id),
        "code": reg.code,
        "roles": reg.roles.split(",") if reg.roles else ["participant"],
        "status": reg.status,
        "blockingReasons": blocking_reasons,
        "groupId": str(reg.group_id) if reg.group_id else None,
        "ageAtEventStart": age,
        "isMinor": is_minor,
        "visibleCategories": visible_categories,
        "data": data_output,
        "createdAt": reg.created_at.isoformat(),
        "updatedAt": reg.updated_at.isoformat(),
    }

def raise_problem(status_code: int, code: ErrorCode, title: str, instance: Optional[str] = None, existing_id: Optional[str] = None):
    problem = ProblemDetails(
        status=status_code,
        code=code,
        title=title,
        detail=title,
        instance=instance,
        existingRegistrationId=existing_id,
    )
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(exclude_none=True),
        media_type="application/problem+json",
    )

@router.post("/events/{eventId}/registrations", status_code=status.HTTP_201_CREATED)
def create_registration(
    eventId: str,
    payload: RegistrationCreateRequest,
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

    # 1. Check registration time window (UTC)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if now < event.registration_starts_at or now > event.registration_ends_at:
        return raise_problem(409, ErrorCode.REGISTRATION_CLOSED, "Registration is closed for this event")

    # 2. Check if role is open
    allowed_roles = event.allowed_roles.split(",") if event.allowed_roles else ["participant", "group_leader"]
    if payload.role not in allowed_roles:
        return raise_problem(409, ErrorCode.ROLE_NOT_OPEN, "Role not open for registration")

    # 3. Check already registered for this user & event
    existing = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if existing:
        return raise_problem(409, ErrorCode.ALREADY_REGISTERED, "User is already registered for this event", existing_id=str(existing.id))

    # 4. Check event capacity if max_capacity is set
    if event.max_capacity is not None:
        current_count = db.query(RegistrationDB).filter(RegistrationDB.event_id == ev_uuid).count()
        if current_count >= event.max_capacity:
            return raise_problem(409, ErrorCode.EVENT_FULL, "Event is full")

    # 5. Leader must be adult check (if role is group_leader)
    birth_date = payload.data.basic.birthDate
    if birth_date and birth_date > date.today():
        return raise_problem(422, ErrorCode.VALIDATION_ERROR, "Datum narození musí být v minulosti")

    age = calculate_age(birth_date, event.start_date)
    is_minor = age < 18

    if payload.role == "group_leader" and is_minor:
        return raise_problem(409, ErrorCode.LEADER_MUST_BE_ADULT, "Group leader must be an adult")

    # 6. Group code handling if provided directly at registration
    target_group_id = None
    status_val = "completed"
    blocking_reasons_str = None

    if payload.groupCode:
        normalized_code = payload.groupCode.strip().upper()
        group = db.query(GroupDB).filter(
            GroupDB.event_id == ev_uuid,
            GroupDB.join_code == normalized_code
        ).first()
        if not group:
            return raise_problem(409, ErrorCode.GROUP_CODE_INVALID, "Invalid group code")

        # Check max group size
        if event.max_group_size is not None:
            current_members = db.query(RegistrationDB).filter(RegistrationDB.group_id == group.id).count()
            if current_members >= event.max_group_size:
                return raise_problem(409, ErrorCode.GROUP_FULL, "Group is full")
        
        target_group_id = group.id
        status_val = "completed"
        blocking_reasons_str = None
    elif is_minor:
        status_val = "awaiting_group"
        blocking_reasons_str = "MINOR_REQUIRES_GROUP"

    # Generate unique code
    code = generate_registration_code()
    while db.query(RegistrationDB).filter(RegistrationDB.code == code).first():
        code = generate_registration_code()

    # Create registration record
    reg = RegistrationDB(
        id=uuid.uuid4(),
        event_id=ev_uuid,
        user_id=current_user.id,
        code=code,
        roles=payload.role,
        status=status_val,
        blocking_reasons=blocking_reasons_str,
        group_id=target_group_id,
        first_name=payload.data.basic.firstName,
        last_name=payload.data.basic.lastName,
        birth_date=payload.data.basic.birthDate,
        email=payload.data.contact.email,
        phone=payload.data.contact.phone,
        health_conditions=payload.data.health.conditions if payload.data.health else None,
        health_allergies=payload.data.health.allergies if payload.data.health else None,
        health_medications=payload.data.health.medications if payload.data.health else None,
        diet_notes=payload.data.diet.notes if payload.data.diet else None,
    )
    db.add(reg)
    try:
        db.commit()
    except sqlalchemy.exc.IntegrityError:
        db.rollback()
        existing = db.query(RegistrationDB).filter(
            RegistrationDB.event_id == ev_uuid,
            RegistrationDB.user_id == current_user.id
        ).first()
        existing_id = str(existing.id) if existing else None
        return raise_problem(409, ErrorCode.ALREADY_REGISTERED, "User is already registered for this event", existing_id=existing_id)

    db.refresh(reg)
    return format_registration_response(reg, event)

@router.get("/events/{eventId}/registrations/me")
def get_my_registration(
    eventId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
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

    return format_registration_response(reg, event)

@router.patch("/events/{eventId}/registrations/me")
def patch_my_registration(
    eventId: str,
    payload: RegistrationPatchRequest,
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

    # Check registration time window for editing (UTC)
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if now < event.registration_starts_at or now > event.registration_ends_at:
        return raise_problem(409, ErrorCode.REGISTRATION_CLOSED, "Registration editing window is closed")

    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registration not found")

    # Check if role is group_leader and resulting age is minor
    new_birth_date = reg.birth_date
    if payload.data and payload.data.basic and payload.data.basic.birthDate is not None:
        new_birth_date = payload.data.basic.birthDate
        if new_birth_date > date.today():
            return raise_problem(422, ErrorCode.VALIDATION_ERROR, "Datum narození musí být v minulosti")

    roles_list = reg.roles.split(",") if reg.roles else ["participant"]
    age = calculate_age(new_birth_date, event.start_date)
    is_minor = age < 18

    if "group_leader" in roles_list and is_minor:
        return raise_problem(409, ErrorCode.LEADER_MUST_BE_ADULT, "Group leader must be an adult")

    data = payload.data
    if data.basic:
        if data.basic.firstName is not None: reg.first_name = data.basic.firstName
        if data.basic.lastName is not None: reg.last_name = data.basic.lastName
        if data.basic.birthDate is not None: reg.birth_date = data.basic.birthDate

    if data.contact:
        if data.contact.email is not None: reg.email = data.contact.email
        if data.contact.phone is not None: reg.phone = data.contact.phone

    if data.health:
        if data.health.conditions is not None: reg.health_conditions = data.health.conditions
        if data.health.allergies is not None: reg.health_allergies = data.health.allergies
        if data.health.medications is not None: reg.health_medications = data.health.medications

    if data.diet:
        if data.diet.notes is not None: reg.diet_notes = data.diet.notes

    # Update blocking reasons if minor status changed
    if is_minor and not reg.group_id:
        reg.status = "awaiting_group"
        reg.blocking_reasons = "MINOR_REQUIRES_GROUP"
    else:
        reg.status = "completed"
        reg.blocking_reasons = None

    db.commit()
    db.refresh(reg)

    return format_registration_response(reg, event)
