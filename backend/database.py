"""Database models.

The brain is stored as versioned JSON snapshots (BrainVersion). Every change,
whether from the reflector or from the user editing in the inspector, creates
a new version with its diff, so the brain's evolution is inspectable and any
version can be restored.
"""

import os
from datetime import datetime

from sqlalchemy import (
    JSON, Column, DateTime, ForeignKey, Integer, String, Text, create_engine,
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./coach.db")

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args=_connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True)
    hashed_password = Column(String, nullable=True)
    full_name = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    sessions = relationship("CoachSession", back_populates="user", cascade="all, delete-orphan")
    brain_versions = relationship("BrainVersion", back_populates="user", cascade="all, delete-orphan")


class CoachSession(Base):
    """One coaching conversation. Reflection runs when it ends."""

    __tablename__ = "coach_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    started_at = Column(DateTime, default=datetime.utcnow)
    ended_at = Column(DateTime, nullable=True)
    status = Column(String, default="active")  # active | reflecting | closed | reflection_failed
    summary = Column(Text, nullable=True)  # written by the reflection chair
    reflection_details = Column(JSON, nullable=True)  # full council output, for debugging

    user = relationship("User", back_populates="sessions")
    messages = relationship(
        "Message", back_populates="session", cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("coach_sessions.id"), index=True)
    role = Column(String)  # user | coach | system
    content = Column(Text)
    mode = Column(String, default="single")  # single | council | safety
    details = Column(JSON, nullable=True)  # lens outputs in council mode
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("CoachSession", back_populates="messages")


class BrainVersion(Base):
    """Immutable snapshot of a user's brain state."""

    __tablename__ = "brain_versions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    version = Column(Integer, nullable=False)
    state = Column(JSON, nullable=False)  # BrainState as dict
    ops = Column(JSON, nullable=True)  # the patch ops that produced this version
    author = Column(String, default="reflector")  # reflector | user | system
    source_session_id = Column(Integer, ForeignKey("coach_sessions.id"), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="brain_versions")


def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
