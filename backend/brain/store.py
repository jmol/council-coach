"""Load and save brain versions."""

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from ..database import BrainVersion, User
from .schema import BrainState


def latest_version(db: Session, user: User) -> BrainVersion:
    """Return the latest version, creating an empty v0 on first use."""
    v = (
        db.query(BrainVersion)
        .filter(BrainVersion.user_id == user.id)
        .order_by(BrainVersion.version.desc())
        .first()
    )
    if v is None:
        v = BrainVersion(
            user_id=user.id, version=0, state=BrainState().model_dump(),
            ops=[], author="system", note="empty brain",
        )
        db.add(v)
        db.commit()
        db.refresh(v)
    return v


def load_state(db: Session, user: User) -> BrainState:
    return BrainState.model_validate(latest_version(db, user).state)


def save_state(
    db: Session,
    user: User,
    state: BrainState,
    ops: List[Dict[str, Any]],
    author: str,
    session_id: Optional[int] = None,
    note: Optional[str] = None,
) -> BrainVersion:
    current = latest_version(db, user)
    v = BrainVersion(
        user_id=user.id,
        version=current.version + 1,
        state=state.model_dump(),
        ops=ops,
        author=author,
        source_session_id=session_id,
        note=note,
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return v
