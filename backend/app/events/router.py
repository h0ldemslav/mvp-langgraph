from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone, date
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field, ConfigDict, model_validator
from sqlalchemy.orm import Session

from app.core.database import get_db, UserDB, EventDB
from app.core.auth import get_current_user
from app.auth.router import is_user_admin

router = APIRouter(tags=["events"])

class EventModel(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    startDate: str
    endDate: str
    registrationOpensAt: str
    registrationClosesAt: str
    programSelectionOpensAt: Optional[str] = None
    programSelectionClosesAt: Optional[str] = None
    capacity: Optional[int] = None
    maxGroupSize: Optional[int] = None
    organizerUserIds: List[str] = []
    openRoles: List[str] = ["participant", "group_leader"]
    createdAt: str

    model_config = ConfigDict(from_attributes=True)

class EventInput(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    startDate: datetime
    endDate: datetime
    registrationOpensAt: datetime
    registrationClosesAt: datetime
    programSelectionOpensAt: Optional[datetime] = None
    programSelectionClosesAt: Optional[datetime] = None
    capacity: Optional[int] = Field(None, ge=1)
    maxGroupSize: Optional[int] = Field(None, ge=1)
    organizerUserIds: List[str] = Field(..., min_length=1)
    openRoles: List[str] = ["participant", "group_leader"]

    @model_validator(mode="after")
    def validate_dates_and_organizers(self) -> EventInput:
        if self.startDate > self.endDate:
            raise ValueError("startDate must be <= endDate")
        if self.registrationOpensAt >= self.registrationClosesAt:
            raise ValueError("registrationOpensAt must be < registrationClosesAt")
        if self.registrationClosesAt > self.endDate:
            raise ValueError("registrationClosesAt cannot be after endDate")
        if self.programSelectionOpensAt and self.programSelectionClosesAt:
            if self.programSelectionOpensAt >= self.programSelectionClosesAt:
                raise ValueError("programSelectionOpensAt must be < programSelectionClosesAt")
        
        # Validate organizerUserIds are valid UUIDs
        for org_id in self.organizerUserIds:
            try:
                uuid.UUID(org_id)
            except ValueError:
                raise ValueError(f"Invalid UUID in organizerUserIds: {org_id}")
        return self

class EventPatch(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    startDate: Optional[datetime] = None
    endDate: Optional[datetime] = None
    registrationOpensAt: Optional[datetime] = None
    registrationClosesAt: Optional[datetime] = None
    programSelectionOpensAt: Optional[datetime] = None
    programSelectionClosesAt: Optional[datetime] = None
    capacity: Optional[int] = Field(None, ge=1)
    maxGroupSize: Optional[int] = Field(None, ge=1)
    organizerUserIds: Optional[List[str]] = Field(None, min_length=1)
    openRoles: Optional[List[str]] = None

    @model_validator(mode="after")
    def validate_organizer_uuids(self) -> EventPatch:
        if self.organizerUserIds is not None:
            if len(self.organizerUserIds) == 0:
                raise ValueError("organizerUserIds cannot be empty")
            for org_id in self.organizerUserIds:
                try:
                    uuid.UUID(org_id)
                except ValueError:
                    raise ValueError(f"Invalid UUID in organizerUserIds: {org_id}")
        return self

def _to_naive_utc(dt: datetime) -> datetime:
    """Normalize an aware or naive datetime to naive UTC for PostgreSQL DateTime storage."""
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _format_utc_iso(dt: datetime) -> str:
    """Serialize a stored naive-UTC (or aware) datetime with explicit 'Z' UTC marker."""
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return dt.isoformat() + "Z"


def event_to_dict(e: EventDB) -> dict:
    return {
        "id": str(e.id),
        "name": e.name,
        "description": e.description,
        "startDate": _format_utc_iso(e.start_date),
        "endDate": _format_utc_iso(e.end_date),
        "registrationOpensAt": _format_utc_iso(e.registration_starts_at),
        "registrationClosesAt": _format_utc_iso(e.registration_ends_at),
        "programSelectionOpensAt": _format_utc_iso(e.program_selection_starts_at) if e.program_selection_starts_at else None,
        "programSelectionClosesAt": _format_utc_iso(e.program_selection_closes_at) if e.program_selection_closes_at else None,
        "capacity": e.max_capacity,
        "maxGroupSize": e.max_group_size,
        "organizerUserIds": [str(e.main_organizer_user_id)] if e.main_organizer_user_id else [],
        "openRoles": e.allowed_roles.split(",") if e.allowed_roles else ["participant", "group_leader"],
        "createdAt": _format_utc_iso(e.created_at),
    }

@router.get("/events", response_model=dict)
def get_events(
    page: int = Query(1, ge=1),
    pageSize: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(EventDB)
    total = query.count()
    events = query.offset((page - 1) * pageSize).limit(pageSize).all()
    return {
        "items": [event_to_dict(e) for e in events],
        "page": page,
        "pageSize": pageSize,
        "total": total,
    }

@router.post("/events", response_model=EventModel, status_code=status.HTTP_201_CREATED)
def create_event(
    payload: EventInput,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not is_user_admin(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only administrators can create events")

    start_utc = _to_naive_utc(payload.startDate)
    end_utc = _to_naive_utc(payload.endDate)
    reg_opens_utc = _to_naive_utc(payload.registrationOpensAt)
    reg_closes_utc = _to_naive_utc(payload.registrationClosesAt)
    prog_opens_utc = _to_naive_utc(payload.programSelectionOpensAt) if payload.programSelectionOpensAt else None
    prog_closes_utc = _to_naive_utc(payload.programSelectionClosesAt) if payload.programSelectionClosesAt else None

    if reg_closes_utc > end_utc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="registrationClosesAt cannot be after endDate")

    organizer_id = uuid.UUID(payload.organizerUserIds[0]) if payload.organizerUserIds else current_user.id
    event = EventDB(
        name=payload.name,
        description=payload.description,
        start_date=start_utc,
        end_date=end_utc,
        registration_starts_at=reg_opens_utc,
        registration_ends_at=reg_closes_utc,
        program_selection_starts_at=prog_opens_utc,
        program_selection_closes_at=prog_closes_utc,
        max_capacity=payload.capacity,
        max_group_size=payload.maxGroupSize,
        main_organizer_user_id=organizer_id,
        allowed_roles=",".join(payload.openRoles),
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event_to_dict(event)

@router.get("/events/{eventId}", response_model=EventModel)
def get_event_detail(eventId: str, db: Session = Depends(get_db)) -> dict:
    try:
        ev_uuid = uuid.UUID(eventId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return event_to_dict(event)

@router.patch("/events/{eventId}", response_model=EventModel)
def patch_event(
    eventId: str,
    payload: EventPatch,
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
    
    if not (current_user.is_admin or current_user.id == event.main_organizer_user_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to edit this event")
    
    if payload.organizerUserIds is not None and not current_user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only admins can change organizers")
    
    # Combined values check for date validation on patch (normalized to naive UTC)
    new_start = _to_naive_utc(payload.startDate) if payload.startDate is not None else event.start_date
    new_end = _to_naive_utc(payload.endDate) if payload.endDate is not None else event.end_date
    if new_start > new_end:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="startDate must be <= endDate")

    new_reg_opens = _to_naive_utc(payload.registrationOpensAt) if payload.registrationOpensAt is not None else event.registration_starts_at
    new_reg_closes = _to_naive_utc(payload.registrationClosesAt) if payload.registrationClosesAt is not None else event.registration_ends_at
    if new_reg_opens >= new_reg_closes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="registrationOpensAt must be < registrationClosesAt")
    if new_reg_closes > new_end:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="registrationClosesAt cannot be after endDate")

    if payload.name is not None: event.name = payload.name
    if payload.description is not None: event.description = payload.description
    if payload.startDate is not None: event.start_date = new_start
    if payload.endDate is not None: event.end_date = new_end
    if payload.registrationOpensAt is not None: event.registration_starts_at = new_reg_opens
    if payload.registrationClosesAt is not None: event.registration_ends_at = new_reg_closes
    if payload.programSelectionOpensAt is not None: event.program_selection_starts_at = _to_naive_utc(payload.programSelectionOpensAt)
    if payload.programSelectionClosesAt is not None: event.program_selection_closes_at = _to_naive_utc(payload.programSelectionClosesAt)
    if payload.capacity is not None: event.max_capacity = payload.capacity
    if payload.maxGroupSize is not None: event.max_group_size = payload.maxGroupSize
    if payload.openRoles is not None: event.allowed_roles = ",".join(payload.openRoles)
    if payload.organizerUserIds is not None and payload.organizerUserIds:
        event.main_organizer_user_id = uuid.UUID(payload.organizerUserIds[0])
        
    db.commit()
    db.refresh(event)
    return event_to_dict(event)
