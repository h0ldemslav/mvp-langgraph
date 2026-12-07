from __future__ import annotations

import uuid
import os
from datetime import datetime
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy.orm import Session
from app.core.database import get_db, UserDB, EventDB, Base, engine
from app.core.auth import create_access_token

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
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    
    Base.metadata.create_all(bind=engine)
    
    db.query(EventDB).delete()
    db.query(UserDB).delete()
    
    default_event = EventDB(
        id=uuid.UUID("11111111-1111-4111-8111-111111111111"),
        name="Výchozí akce",
        description="Výchozí celostátní skautská akce pro testování a ověření systému.",
        start_date=datetime(2025, 6, 1, 9, 0, 0),
        end_date=datetime(2025, 6, 5, 17, 0, 0),
        registration_starts_at=datetime(2025, 1, 1, 0, 0, 0),
        registration_ends_at=datetime(2025, 5, 31, 23, 59, 59),
        max_capacity=100,
        max_group_size=15,
        allowed_roles="participant,group_leader,organizer",
    )
    db.add(default_event)
    db.commit()
    return {"status": "ok"}

@router.post("/test/login-as")
def login_as(payload: LoginAsRequest, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV") != "test":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    
    user = db.query(UserDB).filter(UserDB.email == payload.email).first()
    if not user:
        user = UserDB(
            id=uuid.uuid4(),
            person_id=str(uuid.uuid4()),
            first_name="Test",
            last_name="User",
            email=payload.email,
            is_admin=False,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    
    token = create_access_token(user_id=str(user.id), email=user.email)
    
    user_dict = {
        "id": str(user.id),
        "personId": user.person_id,
        "firstName": user.first_name,
        "lastName": user.last_name,
        "email": user.email,
        "roles": ["admin"] if user.is_admin else ["participant"],
    }
    
    return {"token": token, "user": user_dict}

@router.post("/test/bulk-users")
def bulk_users(payload: BulkUsersRequest, db: Session = Depends(get_db)):
    if os.getenv("APP_ENV") != "test":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND)
    
    created_items = []
    for i in range(payload.count):
        uid = uuid.uuid4()
        user = UserDB(
            id=uid,
            person_id=str(uuid.uuid4()),
            first_name=f"BulkUser{i}",
            last_name="Test",
            email=f"bulkuser{i}@example.com",
            is_admin=False,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        
        token = create_access_token(user_id=str(user.id), email=user.email)
        
        created_items.append({
            "userId": str(user.id),
            "registrationId": None,
            "email": user.email,
            "token": token,
        })
    
    return {"items": created_items}
