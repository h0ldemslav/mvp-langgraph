from __future__ import annotations

import uuid
from datetime import datetime, date
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db, UserDB
from app.core.auth import create_access_token, get_current_user, REVOKED_TOKENS, security
from fastapi.security import HTTPAuthorizationCredentials

router = APIRouter(tags=["auth"])

SEED_PERSONS = [
    {
        "personId": "11111111-1111-4111-8111-111111111111",
        "firstName": "Jan",
        "lastName": "Novák",
        "birthDate": "1990-05-15",
        "email": "jan.novak@skaut.cz",
        "phone": "+420123456789",
        "unit": "Středisko Skautů Praha",
        "isAdmin": True,
    },
    {
        "personId": "22222222-2222-4222-8222-222222222222",
        "firstName": "Marie",
        "lastName": "Skautská",
        "birthDate": "1995-08-20",
        "email": "marie.skautska@skaut.cz",
        "phone": "+420987654321",
        "unit": "1. skautský oddíl Brno",
        "isAdmin": False,
    },
    {
        "personId": "33333333-3333-4333-8333-333333333333",
        "firstName": "Petr",
        "lastName": "Mladý",
        "birthDate": "2010-02-10",
        "email": "petr.mlady@skaut.cz",
        "phone": None,
        "unit": "1. skautský oddíl Brno",
        "isAdmin": False,
    }
]

def is_user_admin(user: UserDB) -> bool:
    return user.is_admin

class SkautisMockPerson(BaseModel):
    personId: str
    firstName: str
    lastName: str
    birthDate: str
    email: str
    phone: Optional[str] = None
    unit: Optional[str] = None
    isAdmin: bool = False

class SkautisPersonsResponse(BaseModel):
    items: List[SkautisMockPerson]

class LoginRequest(BaseModel):
    personId: str

class BasicDataSchema(BaseModel):
    firstName: str
    lastName: str
    birthDate: Optional[date] = None
    unit: Optional[str] = None

class ContactDataSchema(BaseModel):
    email: str
    phone: Optional[str] = None

class PrefillSchema(BaseModel):
    basic: BasicDataSchema
    contact: ContactDataSchema

class AuthResponse(BaseModel):
    token: str
    user: dict
    prefill: PrefillSchema

@router.get("/auth/skautis-mock/persons", response_model=SkautisPersonsResponse)
def get_skautis_mock_persons(db: Session = Depends(get_db)) -> SkautisPersonsResponse:
    items = []
    for p in SEED_PERSONS:
        items.append(SkautisMockPerson(**p))
    return SkautisPersonsResponse(items=items)

@router.post("/auth/skautis-mock/login", response_model=AuthResponse)
def skautis_mock_login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    person_data = next((p for p in SEED_PERSONS if p["personId"] == payload.personId), None)
    if not person_data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Person not found")

    user = db.query(UserDB).filter(UserDB.person_id == person_data["personId"]).first()
    b_date = datetime.strptime(person_data["birthDate"], "%Y-%m-%d").date()
    
    if not user:
        user = UserDB(
            id=uuid.uuid4(),
            person_id=person_data["personId"],
            first_name=person_data["firstName"],
            last_name=person_data["lastName"],
            birth_date=b_date,
            email=person_data["email"],
            phone=person_data["phone"],
            unit=person_data["unit"],
            is_admin=person_data.get("isAdmin", False),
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
        "birthDate": user.birth_date.isoformat() if user.birth_date else None,
        "email": user.email,
        "phone": user.phone,
        "unit": user.unit,
        "roles": ["admin"] if user.is_admin else ["participant"],
    }

    prefill = PrefillSchema(
        basic=BasicDataSchema(firstName=user.first_name, lastName=user.last_name, birthDate=user.birth_date, unit=user.unit),
        contact=ContactDataSchema(email=user.email, phone=user.phone),
    )

    return AuthResponse(token=token, user=user_dict, prefill=prefill)

@router.get("/auth/me", response_model=dict)
def get_auth_me(current_user: UserDB = Depends(get_current_user)) -> dict:
    user_dict = {
        "id": str(current_user.id),
        "personId": current_user.person_id,
        "firstName": current_user.first_name,
        "lastName": current_user.last_name,
        "birthDate": current_user.birth_date.isoformat() if current_user.birth_date else None,
        "email": current_user.email,
        "phone": current_user.phone,
        "unit": current_user.unit,
        "roles": ["admin"] if current_user.is_admin else ["participant"],
    }
    return {"user": user_dict, "registrations": []}

@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    current_user: UserDB = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> None:
    REVOKED_TOKENS.add(credentials.credentials)
    return None
