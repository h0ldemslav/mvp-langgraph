from __future__ import annotations

import uuid
from datetime import datetime
from sqlalchemy import String, DateTime, Integer, ForeignKey, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID
from app.core.database import Base

class GroupDB(Base):
    __tablename__ = "groups"
    __table_args__ = (
        UniqueConstraint('event_id', 'join_code', name='uq_event_join_code'),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("events.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    join_code: Mapped[str] = mapped_column(String(6), index=True, nullable=False)
    leader_registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("registrations.id"), nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    event = relationship("EventDB", foreign_keys=[event_id])
    leader_registration = relationship("RegistrationDB", foreign_keys=[leader_registration_id], lazy="joined")
