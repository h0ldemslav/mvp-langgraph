from __future__ import annotations

import os
from datetime import datetime, date
from typing import Optional, List
from sqlalchemy import String, DateTime, Integer, Date, ForeignKey, Text, Boolean, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from sqlalchemy.dialects.postgresql import UUID
import uuid

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/junak_events")

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

class UserDB(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    person_id: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

class EventDB(Base):
    __tablename__ = "events"
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    registration_starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    registration_ends_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    program_selection_starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    program_selection_closes_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    max_capacity: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    max_group_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    main_organizer_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)
    allowed_roles: Mapped[str] = mapped_column(String(255), default="participant,group_leader")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    main_organizer = relationship("UserDB", foreign_keys=[main_organizer_user_id])

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
