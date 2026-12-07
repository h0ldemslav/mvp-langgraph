from __future__ import annotations

import uuid
from datetime import datetime, date
from typing import Optional, List
from sqlalchemy import String, DateTime, Integer, Date, ForeignKey, Text, Boolean, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.core.database import Base

class RegistrationDB(Base):
    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint('event_id', 'user_id', name='uq_event_user_registration'),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(8), unique=True, index=True, nullable=False)
    
    roles: Mapped[str] = mapped_column(String(255), nullable=False, default="participant") # comma-separated
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="completed") # completed, awaiting_group
    blocking_reasons: Mapped[Optional[str]] = mapped_column(String(255), nullable=True) # comma-separated, e.g. MINOR_REQUIRES_GROUP
    group_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

    # Basic data
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Contact data
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Health data
    health_conditions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    health_allergies: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    health_medications: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Diet data
    diet_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = relationship("UserDB", foreign_keys=[user_id])
    event = relationship("EventDB", foreign_keys=[event_id])
