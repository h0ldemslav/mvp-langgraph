from __future__ import annotations

import re
from datetime import date
from typing import Optional, List, Any
from pydantic import BaseModel, Field, EmailStr, model_validator

class BasicDataInput(BaseModel):
    firstName: str = Field(..., min_length=1, max_length=100)
    lastName: str = Field(..., min_length=1, max_length=100)
    birthDate: date

    @model_validator(mode="after")
    def validate_birth_date(self) -> BasicDataInput:
        if self.birthDate and self.birthDate > date.today():
            raise ValueError("Datum narození musí být v minulosti (nemůže být v budoucnosti)")
        return self

class ContactDataInput(BaseModel):
    email: EmailStr
    phone: Optional[str] = Field(None, pattern=r"^\+?[0-9 ]{9,20}$", description="Telefonní číslo ve formátu např. +420123456789 (9 až 20 znaků)")

class HealthDataInput(BaseModel):
    conditions: Optional[str] = Field(None, max_length=1000)
    allergies: Optional[str] = Field(None, max_length=1000)
    medications: Optional[str] = Field(None, max_length=1000)

class DietDataInput(BaseModel):
    notes: Optional[str] = Field(None, max_length=1000)

class RegistrationDataInput(BaseModel):
    basic: BasicDataInput
    contact: ContactDataInput
    health: Optional[HealthDataInput] = None
    diet: Optional[DietDataInput] = None

class RegistrationCreateRequest(BaseModel):
    role: str = Field(..., description="participant or group_leader")
    groupCode: Optional[str] = None
    data: RegistrationDataInput

class BasicDataPatch(BaseModel):
    firstName: Optional[str] = Field(None, min_length=1, max_length=100)
    lastName: Optional[str] = Field(None, min_length=1, max_length=100)
    birthDate: Optional[date] = None

    @model_validator(mode="after")
    def validate_birth_date(self) -> BasicDataPatch:
        if self.birthDate and self.birthDate > date.today():
            raise ValueError("Datum narození musí být v minulosti (nemůže být v budoucnosti)")
        return self

class ContactDataPatch(BaseModel):
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(None, pattern=r"^\+?[0-9 ]{9,20}$", description="Telefonní číslo ve formátu např. +420123456789 (9 až 20 znaků)")

class RegistrationDataPatch(BaseModel):
    basic: Optional[BasicDataPatch] = None
    contact: Optional[ContactDataPatch] = None
    health: Optional[HealthDataInput] = None
    diet: Optional[DietDataInput] = None

class RegistrationPatchRequest(BaseModel):
    data: RegistrationDataPatch
