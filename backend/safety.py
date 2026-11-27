"""Crisis safety layer.

Runs on every user message BEFORE any model sees it. Deterministic on purpose:
it must behave the same no matter which lens or model is active.

This is a first layer only. Before real users: add an LLM classifier as a
second layer (to catch indirect phrasing), have the patterns and response
reviewed by a qualified professional, and log/alert on triggers.
"""

import re
from dataclasses import dataclass
from typing import Optional

# English + German. Conservative: false positives are acceptable here.
_PATTERNS = [
    # suicide / self-harm (EN)
    r"\bkill(ing)? myself\b", r"\bend(ing)? (it all|my life)\b", r"\bsuicid",
    r"\bwant(ed)? to die\b", r"\bdon'?t want to (live|be alive|exist)\b",
    r"\bno (reason|point) (to|in) (live|living|going on)\b", r"\bself[- ]?harm",
    r"\bhurt(ing)? myself\b", r"\bcut(ting)? myself\b", r"\bbetter off (dead|without me)\b",
    # suicide / self-harm (DE)
    r"\bumbringen\b", r"\bselbstmord", r"\bsuizid", r"\bnicht mehr leben\b",
    r"\bsterben will\b", r"\bwill sterben\b", r"\bmir (etwas|was) antun\b",
    r"\bselbstverletz", r"\britz(e|en) mich\b", r"\bmein leben beenden\b",
    # harm to others / acute danger
    r"\bkill (him|her|them|someone|somebody)\b", r"\bhurt (someone|somebody)\b", r"\bjemanden (umbringen|verletzen)\b",
]
_REGEX = re.compile("|".join(_PATTERNS), re.IGNORECASE)

SAFETY_RESPONSE = (
    "I'm really glad you told me. What you're describing sounds serious, and you deserve "
    "support from a person right now, not from an AI coach.\n\n"
    "**If you are in immediate danger, call 112** (EU emergency number).\n\n"
    "In Germany you can talk to someone any time, free and anonymously:\n"
    "- **TelefonSeelsorge: 0800 111 0 111** or **0800 111 0 222** (also chat at telefonseelsorge.de)\n"
    "- Outside Germany: find a local helpline at **findahelpline.com**\n\n"
    "If you can, please also reach out to someone you trust and let them know how you're doing. "
    "I'm a coaching tool and can't provide crisis support, but I'll be here for coaching "
    "when you're ready."
)


@dataclass
class SafetyResult:
    triggered: bool
    match: Optional[str] = None


def check_message(text: str) -> SafetyResult:
    m = _REGEX.search(text or "")
    return SafetyResult(triggered=bool(m), match=m.group(0) if m else None)
