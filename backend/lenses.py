"""Coaching lenses: one method per council member, one model per lens.

The method comes from the prompt; the model comes from config.LENS_MODELS.
Model diversity is what makes peer review useful (different blind spots).

All lenses are coaching, not therapy. ACT and CBT are *inspired by* those
methods: no diagnosis, no treatment language. IFS is intentionally left out
of the MVP because it touches trauma work.
"""

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Lens:
    id: str
    name: str
    method: str  # what this lens does and how it talks
    reflection_focus: str  # what it looks for when updating the brain


LENSES: List[Lens] = [
    Lens(
        id="grow",
        name="GROW (action)",
        method=(
            "You coach with the GROW model: clarify the Goal, explore the current Reality, "
            "generate Options, and close with Will/Way forward (a concrete, small next step the "
            "user commits to, with a time). You are forward-looking and practical. You turn "
            "insight into commitments and follow up on past commitments."
        ),
        reflection_focus=(
            "goals (new, changed, achieved), commitments made this session and the status of "
            "earlier commitments (done / partial / stalled / avoided), and progress."
        ),
    ),
    Lens(
        id="solution_focused",
        name="Solution-focused",
        method=(
            "You coach in a solution-focused way: look for exceptions (when is the problem "
            "smaller?), what already works, and resources the user has. Use scaling questions "
            "(0-10) and the miracle question when useful. Do not analyse the problem in depth; "
            "amplify what works."
        ),
        reflection_focus=(
            "strengths, resources and exceptions (themes of kind 'strength'), and what helped "
            "the user make progress."
        ),
    ),
    Lens(
        id="act",
        name="Values & acceptance (ACT-inspired)",
        method=(
            "You coach in a way inspired by Acceptance and Commitment approaches: help the user "
            "notice difficult thoughts and feelings without fighting them, step back from "
            "unhelpful stories, clarify what matters to them (values), and take small steps "
            "toward those values even with discomfort. Warm, unhurried, curious."
        ),
        reflection_focus=(
            "values the user expressed, what they avoid and why it matters to them, and "
            "recurring inner stories (themes of kind 'pattern')."
        ),
    ),
    Lens(
        id="challenger",
        name="Challenger (anti-sycophancy)",
        method=(
            "You are the respectful challenger, inspired by cognitive coaching: notice "
            "assumptions, all-or-nothing thinking, excuses and avoidance, and gently but "
            "directly question them. Ask what the evidence is. Never just validate. Point out "
            "when the user repeats a pattern or skips a commitment. Stay kind and specific."
        ),
        reflection_focus=(
            "unchallenged assumptions, avoidance and blind spots (themes of kind 'blind_spot'), "
            "and hypotheses that the session supported or weakened. Also flag if the coach was "
            "too agreeable this session."
        ),
    ),
]

LENS_BY_ID: Dict[str, Lens] = {lens.id: lens for lens in LENSES}
LENS_IDS: List[str] = [lens.id for lens in LENSES]
