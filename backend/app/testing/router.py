from __future__ import annotations

import os
import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException, status, Depends
from pydantic import BaseModel, Field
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
        raise HTTPException(status_code=403, detail="Not in test environment")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    
    # Re-seed default event with wide open registration window
    def_id = uuid.UUID("11111111-1111-4111-8111-111111111111")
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
    
    token = create_access_token(str(user.id), user.email)
    return {"token": token, "user": {"id": str(user.id), "email": user.email}}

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
