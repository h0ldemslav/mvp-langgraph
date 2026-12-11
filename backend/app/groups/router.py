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
from app.registrations.router import calculate_age, format_registration_response
from app.groups.models import GroupDB
from app.groups import generate_group_code

router = APIRouter(tags=["groups"])

def raise_group_problem(status_code: int, code: ErrorCode, title: str):
    problem = ProblemDetails(
        status=status_code,
        code=code,
        title=title,
        detail=title,
    )
    return JSONResponse(
        status_code=status_code,
        content=problem.model_dump(exclude_none=True),
        media_type="application/problem+json",
    )

@router.post("/events/{eventId}/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    eventId: str,
    payload: dict,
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

    name = payload.get("name")
    if not name or len(name.strip()) == 0 or len(name) > 100:
        return raise_group_problem(422, ErrorCode.VALIDATION_ERROR, "Invalid group name")

    # 1. User must have a registration for this event in role 'group_leader'
    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        return raise_group_problem(404, ErrorCode.NOT_FOUND, "User registration not found for this event")

    roles = reg.roles.split(",") if reg.roles else []
    if "group_leader" not in roles:
        return raise_group_problem(403, ErrorCode.FORBIDDEN, "User is not a group leader")

    # 2. Leader must be adult (age >= 18 at event start)
    age = calculate_age(reg.birth_date, event.start_date)
    if age < 18:
        return raise_group_problem(409, ErrorCode.LEADER_MUST_BE_ADULT, "Leader must be an adult")

    # 3. User cannot already have a group
    if reg.group_id is not None:
        return raise_group_problem(409, ErrorCode.ALREADY_HAS_GROUP, "User already belongs to a group")

    # Generate unique group join code
    join_code = generate_group_code()
    while db.query(GroupDB).filter(GroupDB.event_id == ev_uuid, GroupDB.join_code == join_code).first():
        join_code = generate_group_code()

    group = GroupDB(
        id=uuid.uuid4(),
        event_id=ev_uuid,
        name=name.strip(),
        join_code=join_code,
        leader_registration_id=reg.id,
    )
    db.add(group)
    db.commit()
    db.refresh(group)

    # Assign group to leader registration
    reg.group_id = group.id
    reg.status = "completed"
    reg.blocking_reasons = None
    db.commit()

    # Calculate members count including leader
    member_count = db.query(RegistrationDB).filter(RegistrationDB.group_id == group.id).count()

    return {
        "id": str(group.id),
        "eventId": str(group.event_id),
        "name": group.name,
        "joinCode": group.join_code,
        "leaderRegistrationId": str(group.leader_registration_id),
        "leaderName": f"{reg.first_name} {reg.last_name}",
        "memberCount": member_count,
        "members": get_group_members_list(group.id, db, event)
    }

def get_group_members_list(group_id: uuid.UUID, db: Session, event: EventDB) -> list:
    regs = db.query(RegistrationDB).filter(RegistrationDB.group_id == group_id).all()
    group = db.query(GroupDB).filter(GroupDB.id == group_id).first()
    members = []
    for r in regs:
        age = calculate_age(r.birth_date, event.start_date)
        is_minor = age < 18
        is_leader = group and group.leader_registration_id == r.id
        roles = r.roles.split(",") if r.roles else []
        
        visible_categories = ["basic", "contact", "health", "diet"]
        data_output = {
            "basic": {
                "firstName": r.first_name,
                "lastName": r.last_name,
                "birthDate": r.birth_date.isoformat() if r.birth_date else None,
            },
            "contact": {
                "email": r.email,
                "phone": r.phone,
            },
            "health": {
                "conditions": r.health_conditions,
                "allergies": r.health_allergies,
                "medications": r.health_medications,
            },
            "diet": {
                "notes": r.diet_notes,
            }
        }

        members.append({
            "registrationId": str(r.id),
            "code": r.code,
            "firstName": r.first_name,
            "lastName": r.last_name,
            "ageAtEventStart": age,
            "isMinor": is_minor,
            "isLeader": is_leader,
            "data": data_output,
        })
    return members

@router.get("/events/{eventId}/groups")
def get_groups(
    eventId: str,
    page: int = Query(1, ge=1),
    pageSize: int = Query(50, ge=1, le=200),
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

    # Organizer / Admin can see all groups; others see only their own group
    query = db.query(GroupDB).filter(GroupDB.event_id == ev_uuid)
    if not current_user.is_admin and current_user.id != event.main_organizer_user_id:
        # Find user registration for this event
        user_reg = db.query(RegistrationDB).filter(
            RegistrationDB.event_id == ev_uuid,
            RegistrationDB.user_id == current_user.id
        ).first()
        if not user_reg or not user_reg.group_id:
            return {"items": [], "page": page, "pageSize": pageSize, "total": 0}
        query = query.filter(GroupDB.id == user_reg.group_id)

    total = query.count()
    groups = query.offset((page - 1) * pageSize).limit(pageSize).all()

    items = []
    for g in groups:
        member_count = db.query(RegistrationDB).filter(RegistrationDB.group_id == g.id).count()
        leader_reg = db.query(RegistrationDB).filter(RegistrationDB.id == g.leader_registration_id).first()
        leader_name = f"{leader_reg.first_name} {leader_reg.last_name}" if leader_reg else "Neznámý"
        
        items.append({
            "id": str(g.id),
            "eventId": str(g.event_id),
            "name": g.name,
            "joinCode": g.join_code,
            "leaderRegistrationId": str(g.leader_registration_id),
            "leaderName": leader_name,
            "memberCount": member_count,
        })

    return {
        "items": items,
        "page": page,
        "pageSize": pageSize,
        "total": total,
    }

@router.post("/events/{eventId}/groups/join")
def join_group(
    eventId: str,
    payload: dict,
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

    code = payload.get("code")
    if not code:
        return raise_group_problem(409, ErrorCode.GROUP_CODE_INVALID, "Group code is required")

    normalized_code = code.strip().upper()

    group = db.query(GroupDB).filter(
        GroupDB.event_id == ev_uuid,
        GroupDB.join_code == normalized_code
    ).first()
    if not group:
        return raise_group_problem(409, ErrorCode.GROUP_CODE_INVALID, "Invalid group code")

    # Get user registration for this event
    reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()
    if not reg:
        return raise_group_problem(404, ErrorCode.NOT_FOUND, "User registration not found for this event")

    if reg.group_id == group.id:
        return raise_group_problem(409, ErrorCode.ALREADY_IN_GROUP, "Already in this group")

    if reg.group_id is not None:
        return raise_group_problem(409, ErrorCode.ALREADY_HAS_GROUP, "Already in another group")

    # Check max group size
    if event.max_group_size is not None:
        current_members = db.query(RegistrationDB).filter(RegistrationDB.group_id == group.id).count()
        if current_members >= event.max_group_size:
            return raise_group_problem(409, ErrorCode.GROUP_FULL, "Group is full")

    # Assign group to registration
    reg.group_id = group.id
    reg.status = "completed"
    reg.blocking_reasons = None
    db.commit()
    db.refresh(reg)

    return format_registration_response(reg, event)

@router.get("/events/{eventId}/groups/{groupId}")
def get_group_detail(
    eventId: str,
    groupId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        grp_uuid = uuid.UUID(groupId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    group = db.query(GroupDB).filter(GroupDB.id == grp_uuid, GroupDB.event_id == ev_uuid).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")

    # Check permissions: organizer/admin or leader of this group or member of this group
    user_reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()

    is_organizer_or_admin = current_user.is_admin or current_user.id == event.main_organizer_user_id
    is_group_leader = user_reg and group.leader_registration_id == user_reg.id
    is_group_member = user_reg and user_reg.group_id == group.id

    if not (is_organizer_or_admin or is_group_leader or is_group_member):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

    member_count = db.query(RegistrationDB).filter(RegistrationDB.group_id == group.id).count()
    leader_reg = db.query(RegistrationDB).filter(RegistrationDB.id == group.leader_registration_id).first()
    leader_name = f"{leader_reg.first_name} {leader_reg.last_name}" if leader_reg else "Neznámý"

    members = get_group_members_list(group.id, db, event)

    return {
        "id": str(group.id),
        "eventId": str(group.event_id),
        "name": group.name,
        "joinCode": group.join_code,
        "leaderRegistrationId": str(group.leader_registration_id),
        "leaderName": leader_name,
        "memberCount": member_count,
        "members": members,
    }

@router.delete("/events/{eventId}/groups/{groupId}/members/{registrationId}", status_code=status.HTTP_204_NO_CONTENT)
def remove_group_member(
    eventId: str,
    groupId: str,
    registrationId: str,
    current_user: UserDB = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        ev_uuid = uuid.UUID(eventId)
        grp_uuid = uuid.UUID(groupId)
        reg_uuid = uuid.UUID(registrationId)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")

    event = db.query(EventDB).filter(EventDB.id == ev_uuid).first()
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")

    group = db.query(GroupDB).filter(GroupDB.id == grp_uuid, GroupDB.event_id == ev_uuid).first()
    if not group:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found")

    # Check authorization: leader of the group, event organizer, or admin
    user_reg = db.query(RegistrationDB).filter(
        RegistrationDB.event_id == ev_uuid,
        RegistrationDB.user_id == current_user.id
    ).first()

    is_organizer_or_admin = current_user.is_admin or current_user.id == event.main_organizer_user_id
    is_group_leader = user_reg and group.leader_registration_id == user_reg.id

    if not (is_organizer_or_admin or is_group_leader):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only group leader or organizer can remove members")

    target_reg = db.query(RegistrationDB).filter(RegistrationDB.id == reg_uuid, RegistrationDB.group_id == grp_uuid).first()
    if not target_reg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member registration not found in this group")

    # Cannot remove group leader if there are other members or if leader tries to remove themselves while members exist
    if group.leader_registration_id == target_reg.id:
        member_count = db.query(RegistrationDB).filter(RegistrationDB.group_id == group.id).count()
        if member_count > 1:
            return raise_group_problem(409, ErrorCode.LEADER_HAS_MEMBERS, "Cannot remove leader while group has members")

    # Remove member from group
    target_reg.group_id = None
    
    # Check if target is minor -> if so, revert status to awaiting_group and set blockingReasons
    age = calculate_age(target_reg.birth_date, event.start_date)
    is_minor = age < 18
    if is_minor:
        target_reg.status = "awaiting_group"
        target_reg.blocking_reasons = "MINOR_REQUIRES_GROUP"
    else:
        target_reg.status = "completed"
        target_reg.blocking_reasons = None

    db.commit()
    return None
