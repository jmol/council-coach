"""Council Coach API."""

import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import coach, reflection
from .auth import create_access_token, get_current_user, get_password_hash, verify_password
from .brain.patch import apply_ops
from .brain.schema import BrainState
from .brain.store import latest_version, load_state, save_state
from .database import BrainVersion, CoachSession, Message, SessionLocal, User, get_db, init_db
from .llm import LLMError
from .safety import SAFETY_RESPONSE, check_message


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    if os.environ.get("FAKE_LLM") == "1":
        from . import llm
        from .fake_llm import fake_complete

        llm.complete = fake_complete
        print("FAKE_LLM=1: using canned model responses")
    yield


app = FastAPI(title="Council Coach API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=True, allow_methods=["*"], allow_headers=["*"],
)


# ---------- Schemas ----------

class SignupRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class MessageRequest(BaseModel):
    content: str
    mode: Literal["single", "council"] = "single"


class BrainEditRequest(BaseModel):
    ops: List[Dict[str, Any]]
    note: Optional[str] = None


def _msg(m: Message) -> Dict[str, Any]:
    return {"id": m.id, "role": m.role, "content": m.content, "mode": m.mode,
            "details": m.details, "created_at": m.created_at.isoformat()}


def _session(s: CoachSession, with_messages: bool = False) -> Dict[str, Any]:
    out = {"id": s.id, "status": s.status, "started_at": s.started_at.isoformat(),
           "ended_at": s.ended_at.isoformat() if s.ended_at else None, "summary": s.summary}
    if with_messages:
        out["messages"] = [_msg(m) for m in s.messages]
    return out


def _version(v: BrainVersion, with_state: bool = True) -> Dict[str, Any]:
    out = {"version": v.version, "author": v.author, "note": v.note, "ops": v.ops,
           "source_session_id": v.source_session_id, "created_at": v.created_at.isoformat()}
    if with_state:
        out["state"] = v.state
    return out


def _own_session(db: Session, user: User, session_id: int) -> CoachSession:
    s = db.query(CoachSession).filter(CoachSession.id == session_id, CoachSession.user_id == user.id).first()
    if not s:
        raise HTTPException(404, "Session not found")
    return s


# ---------- Auth ----------

@app.post("/api/auth/signup")
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == req.email.lower()).first():
        raise HTTPException(400, "Email already registered")
    user = User(email=req.email.lower(), hashed_password=get_password_hash(req.password), full_name=req.full_name)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name}}


@app.post("/api/auth/login")
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == req.email.lower()).first()
    if not user or not user.hashed_password or not verify_password(req.password, user.hashed_password):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_access_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "email": user.email, "full_name": user.full_name}}


@app.get("/api/auth/me")
def me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "full_name": user.full_name}


# ---------- Sessions ----------

@app.get("/api/sessions")
def list_sessions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sessions = (db.query(CoachSession).filter(CoachSession.user_id == user.id)
                .order_by(CoachSession.started_at.desc()).all())
    return [_session(s) for s in sessions]


@app.post("/api/sessions")
async def start_session(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    active = db.query(CoachSession).filter(CoachSession.user_id == user.id, CoachSession.status == "active").first()
    if active:
        return _session(active, with_messages=True)
    s = CoachSession(user_id=user.id)
    db.add(s)
    db.commit()
    db.refresh(s)
    try:
        opening = await coach.opening_message(load_state(db, user))
    except LLMError:
        opening = "Welcome back. What would you like to work on today?"
    db.add(Message(session_id=s.id, role="coach", content=opening))
    db.commit()
    db.refresh(s)
    return _session(s, with_messages=True)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _session(_own_session(db, user, session_id), with_messages=True)


@app.post("/api/sessions/{session_id}/messages")
async def send_message(session_id: int, req: MessageRequest, db: Session = Depends(get_db),
                       user: User = Depends(get_current_user)):
    s = _own_session(db, user, session_id)
    if s.status != "active":
        raise HTTPException(400, "Session has ended")

    user_msg = Message(session_id=s.id, role="user", content=req.content, mode=req.mode)
    db.add(user_msg)
    db.commit()

    # Safety first: no model sees a crisis message; fixed response instead.
    safety = check_message(req.content)
    if safety.triggered:
        reply = Message(session_id=s.id, role="coach", content=SAFETY_RESPONSE, mode="safety",
                        details={"safety_match": safety.match})
        db.add(reply)
        details = dict(s.reflection_details or {})
        details["safety_event"] = True
        s.reflection_details = details
        db.commit()
        db.refresh(reply)
        return _msg(reply)

    db.refresh(s)
    history = [{"role": m.role, "content": m.content} for m in s.messages if m.mode != "safety"]
    state = load_state(db, user)
    try:
        if req.mode == "council":
            result = await coach.council_reply(state, history)
            reply = Message(session_id=s.id, role="coach", content=result["reply"], mode="council",
                            details={"drafts": result["drafts"], "fallback": result["fallback"]})
        else:
            reply = Message(session_id=s.id, role="coach", content=await coach.single_reply(state, history))
    except LLMError as e:
        raise HTTPException(502, f"Model call failed: {e}")
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return _msg(reply)


def _run_reflection(session_id: int):
    """Background job: reflect on a finished session and save a new brain version."""
    import asyncio

    db = SessionLocal()
    try:
        s = db.get(CoachSession, session_id)
        user = s.user
        history = [{"role": m.role, "content": m.content} for m in s.messages if m.mode != "safety"]
        if (s.reflection_details or {}).get("safety_event"):
            # Don't let automated reflection process crisis sessions.
            s.status = "closed"
            s.summary = "Session included a safety event; automatic reflection skipped."
            db.commit()
            return
        if sum(1 for m in history if m["role"] == "user") == 0:
            s.status = "closed"
            s.summary = "Empty session."
            db.commit()
            return
        state = load_state(db, user)
        result = asyncio.run(reflection.reflect(state, history, session_id))
        save_state(db, user, result["state"], result["applied_ops"], author="reflector",
                   session_id=session_id, note=result["summary"])
        s.summary = result["summary"]
        s.reflection_details = result["details"]
        s.status = "closed"
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        s = db.get(CoachSession, session_id)
        s.status = "reflection_failed"
        s.reflection_details = {**(s.reflection_details or {}), "error": str(e)[:1000]}
        db.commit()
    finally:
        db.close()


@app.post("/api/sessions/{session_id}/end")
def end_session(session_id: int, background: BackgroundTasks, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    s = _own_session(db, user, session_id)
    if s.status not in ("active", "reflection_failed"):
        raise HTTPException(400, f"Session is {s.status}")
    s.status = "reflecting"
    s.ended_at = s.ended_at or datetime.utcnow()
    db.commit()
    background.add_task(_run_reflection, s.id)
    return _session(s)


# ---------- Brain (inspector) ----------

@app.get("/api/brain")
def get_brain(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return _version(latest_version(db, user))


@app.get("/api/brain/versions")
def brain_versions(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    versions = (db.query(BrainVersion).filter(BrainVersion.user_id == user.id)
                .order_by(BrainVersion.version.desc()).all())
    return [_version(v, with_state=False) for v in versions]


@app.get("/api/brain/versions/{version}")
def brain_version(version: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    v = db.query(BrainVersion).filter(BrainVersion.user_id == user.id, BrainVersion.version == version).first()
    if not v:
        raise HTTPException(404, "Version not found")
    return _version(v)


@app.post("/api/brain/edit")
def edit_brain(req: BrainEditRequest, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """User corrections from the inspector. Same op format as the reflector."""
    state = load_state(db, user)
    new_state, applied, rejected = apply_ops(state, req.ops, default_source="user")
    if rejected:
        raise HTTPException(400, {"rejected": rejected})
    v = save_state(db, user, new_state, applied, author="user", note=req.note or "edited by user")
    return _version(v)


@app.post("/api/brain/restore/{version}")
def restore_brain(version: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    old = db.query(BrainVersion).filter(BrainVersion.user_id == user.id, BrainVersion.version == version).first()
    if not old:
        raise HTTPException(404, "Version not found")
    v = save_state(db, user, BrainState.model_validate(old.state), [], author="user",
                   note=f"restored version {version}")
    return _version(v)


# ---------- Frontend ----------

_static = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(_static):
    app.mount("/assets", StaticFiles(directory=os.path.join(_static, "assets")), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        return FileResponse(os.path.join(_static, "index.html"))
