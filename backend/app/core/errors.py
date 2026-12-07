from __future__ import annotations

from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field


class ErrorCode(str, Enum):
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    REGISTRATION_CLOSED = "REGISTRATION_CLOSED"
    ROLE_NOT_OPEN = "ROLE_NOT_OPEN"
    ALREADY_REGISTERED = "ALREADY_REGISTERED"
    LEADER_MUST_BE_ADULT = "LEADER_MUST_BE_ADULT"
    GROUP_CODE_INVALID = "GROUP_CODE_INVALID"
    GROUP_FULL = "GROUP_FULL"
    EVENT_FULL = "EVENT_FULL"
    ALREADY_IN_GROUP = "ALREADY_IN_GROUP"
    ALREADY_HAS_GROUP = "ALREADY_HAS_GROUP"
    LEADER_HAS_MEMBERS = "LEADER_HAS_MEMBERS"
    REGISTRATION_NOT_COMPLETED = "REGISTRATION_NOT_COMPLETED"
    PROGRAM_SELECTION_CLOSED = "PROGRAM_SELECTION_CLOSED"
    PROGRAM_NOT_AVAILABLE_FOR_ROLE = "PROGRAM_NOT_AVAILABLE_FOR_ROLE"
    ALREADY_SIGNED_UP = "ALREADY_SIGNED_UP"
    PROGRAM_TIME_CONFLICT = "PROGRAM_TIME_CONFLICT"
    PROGRAM_FULL = "PROGRAM_FULL"
    CAPACITY_BELOW_SIGNUPS = "CAPACITY_BELOW_SIGNUPS"
    NO_COLUMNS_SELECTED = "NO_COLUMNS_SELECTED"


class ProblemDetails(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: Optional[str] = None
    code: ErrorCode
    errors: Optional[list[dict[str, Any]]] = None
    existingRegistrationId: Optional[str] = None
    conflictingProgramId: Optional[str] = None
