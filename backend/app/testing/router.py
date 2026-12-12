from __future__ import annotations

import os
import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db, UserDB, EventDB, Base, engine
from app.core.auth import create_access_token
from app.auth.router import SEED_PERSONS

router = APIRouter(tags=["test-support"])

class LoginAsRequest(BaseModel):
    email: str

class BulkUsersRequest(BaseModel):
    count: int = Field(..., ge=1)
    eventId: str | None = None
    registered: bool | None = False

@router.post("/test/reset", status_code=status.HTTP_200_OK)
def reset_db(db: Session = Depends(get_db)):
    if os.getenv("APP_ENV") != "test":
        raise HTTPException(status_code=403, detail="Not in test environment")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    # Ensure seed users (especially jan.novak@skaut.cz as admin) are present
    for p in SEED_PERSONS:
        existing_user = db.query(UserDB).filter(UserDB.person_id == p["personId"]).first()
        b_date = datetime.strptime(p["birthDate"], "%Y-%m-%d").date() if p.get("birthDate") else None
        is_admin = p.get("isAdmin", False)
        if p["email"] == "jan.novak@skaut.cz":
            is_admin = True
        
        if not existing_user:
            user = UserDB(
                id=uuid.UUID(p["personId"]),
                person_id=p["personId"],
                first_name=p["firstName"],
                last_name=p["lastName"],
                birth_date=b_date,
                email=p["email"],
                phone=p.get("phone"),
                unit=p.get("unit"),
                is_admin=is_admin,
            )
            db.add(user)
        else:
            existing_user.is_admin = is_admin
        db.commit()

    # Re-seed default event with wide open registration window
    def_id = uuid.UUID("11111111-1111-4111-8111-111111111111")
    existing_event = db.query(EventDB).filter(EventDB.id == def_id).first()
    if not existing_event:
        default_event = EventDB(
            id=def_id,
            name="Výchozí akce",
            description="Výchozí celostátní skautská akce pro testování a ověření systému.",
            start_date=datetime(2025, 6, 1, 9, 0, 0),
            end_date=datetime(2036, 12, 31, 23, 59, 59),
            registration_starts_at=datetime(2020, 1, 1, 0, 0, 0),
            registration_ends_at=datetime(2035, 12, 31, 23, 59, 59),
            max_capacity=100,
            max_group_size=15,
            allowed_roles="participant,group_leader,organizer",
        )
        db.add(default_event)
        db.commit()
    return {"status": "reset"}

@router.post("/test/login-as")
def login_as(payload: LoginAsRequest, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV") != "test":
        raise HTTPException(status_code=403, detail="Not in test environment")
    
    # Check if this email matches any SEED_PERSONS
    seed_person = next((p for p in SEED_PERSONS if p["email"] == payload.email), None)
    is_admin = seed_person.get("isAdmin", False) if seed_person else (payload.email == "jan.novak@skaut.cz")
    if payload.email == "jan.novak@skaut.cz":
        is_admin = True

    person_id = seed_person.get("personId") if seed_person else str(uuid.uuid4())
    first_name = seed_person.get("firstName") if seed_person else "Test"
    last_name = seed_person.get("lastName") if seed_person else "User"

    user = db.query(UserDB).filter(UserDB.email == payload.email).first()
    if not user:
        user = UserDB(
            id=uuid.UUID(person_id) if seed_person and len(person_id) == 36 else uuid.uuid4(),
            person_id=person_id,
            first_name=first_name,
            last_name=last_name,
            email=payload.email,
            is_admin=is_admin,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        if is_admin and not user.is_admin:
            user.is_admin = True
            db.commit()
            db.refresh(user)

    token = create_access_token(str(user.id), user.email)
    return {"token": token, "user": {"id": str(user.id), "email": user.email, "isAdmin": user.is_admin}}

@router.post("/test/bulk-users")
def bulk_users(payload: BulkUsersRequest, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV") != "test":
        raise HTTPException(status_code=403, detail="Not in test environment")
    
    items = []
    for i in range(payload.count):
        email = f"bulkuser{i+1}@example.com"
        user = db.query(UserDB).filter(UserDB.email == email).first()
        if not user:
            user = UserDB(
                id=uuid.uuid4(),
                person_id=str(uuid.uuid4()),
                first_name=f"Bulk{i+1}",
                last_name="User",
                email=email,
                is_admin=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        token = create_access_token(str(user.id), user.email)
        items.append({
            "userId": str(user.id),
            "token": token,
            "email": user.email,
        })
    return {"items": items}
