"""The structured client model ("brain").

Design principles:
- Everything the coach believes about the user is an explicit, inspectable item.
- Inferences (themes, hypotheses) carry evidence (session ids) and a confidence.
  They are hypotheses, never facts, and can be weakened or retired.
- `modality` is the adaptive core: it records which coaching lens works for
  this user, and the chair weights lenses accordingly.
- Coaching language only. No diagnoses, no clinical labels.
"""

from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from ..lenses import LENS_IDS


class Item(BaseModel):
    """Base for every list entry. `id` is stable so ops can reference it."""

    id: str
    text: str
    evidence: List[int] = Field(default_factory=list, description="session ids supporting this")
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    source: Optional[str] = Field(default=None, description="lens or 'user' that proposed it")


class Person(Item):
    """Someone important in the user's life. `text` = who they are to the user."""

    name: str


class Goal(Item):
    status: Literal["active", "achieved", "paused", "dropped"] = "active"
    progress_note: Optional[str] = None


class Commitment(Item):
    """Something the user agreed to try or do. Followed up next session."""

    status: Literal["open", "done", "partial", "stalled", "avoided", "dropped"] = "open"
    due: Optional[str] = None
    follow_up_note: Optional[str] = None


class Theme(Item):
    """A recurring pattern, strength or blind spot observed across sessions."""

    kind: Literal["pattern", "strength", "blind_spot"] = "pattern"
    title: str


class Hypothesis(Item):
    """Tentative explanation of what drives a theme. Tested over time."""

    status: Literal["open", "supported", "weakened", "retired"] = "open"


def _default_weights() -> Dict[str, float]:
    return {lens: round(1.0 / len(LENS_IDS), 4) for lens in LENS_IDS}


class Modality(BaseModel):
    """What works for this user."""

    lens_weights: Dict[str, float] = Field(default_factory=_default_weights)
    challenge_level: float = Field(
        default=0.4, ge=0.0, le=1.0,
        description="0 = mostly validation/support, 1 = direct challenge",
    )
    notes: List[Item] = Field(default_factory=list)


class SessionEntry(BaseModel):
    session_id: int
    date: str
    summary: str
    takeaways: List[str] = Field(default_factory=list)
    mood_shift: Optional[str] = None


class CoachingPlan(BaseModel):
    next_focus: Optional[str] = None
    open_questions: List[str] = Field(default_factory=list)


class Profile(BaseModel):
    summary: Optional[str] = None
    facts: List[Item] = Field(default_factory=list)


class BrainState(BaseModel):
    profile: Profile = Field(default_factory=Profile)
    people: List[Person] = Field(default_factory=list)
    values: List[Item] = Field(default_factory=list)
    goals: List[Goal] = Field(default_factory=list)
    commitments: List[Commitment] = Field(default_factory=list)
    themes: List[Theme] = Field(default_factory=list)
    hypotheses: List[Hypothesis] = Field(default_factory=list)
    modality: Modality = Field(default_factory=Modality)
    coaching_plan: CoachingPlan = Field(default_factory=CoachingPlan)
    session_log: List[SessionEntry] = Field(default_factory=list)
    id_counter: int = 0


# Sections that hold lists of items, mapped to (model, id prefix, accessor path).
LIST_SECTIONS = {
    "facts": (Item, "f", ("profile", "facts")),
    "people": (Person, "p", ("people",)),
    "values": (Item, "v", ("values",)),
    "goals": (Goal, "g", ("goals",)),
    "commitments": (Commitment, "c", ("commitments",)),
    "themes": (Theme, "t", ("themes",)),
    "hypotheses": (Hypothesis, "h", ("hypotheses",)),
    "modality_notes": (Item, "m", ("modality", "notes")),
}

# Scalar/object fields that can be replaced with a "set" op.
SET_FIELDS = {"profile_summary", "challenge_level", "coaching_plan"}
