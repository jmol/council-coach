"""Render the Brain Brief: a compact text view of the brain for prompts.

Ids are included so models can reference items in patch ops. Keep it short
(target well under ~1,000 tokens); only active/open and high-signal items.
"""

from typing import List

from ..config import BRIEF_RECENT_SESSIONS
from ..lenses import LENS_BY_ID
from .schema import BrainState


def _conf(c: float) -> str:
    return f"{c:.1f}"


def render_brief(state: BrainState, include_ids: bool = True) -> str:
    def tag(item) -> str:
        return f"[{item.id}] " if include_ids else ""

    lines: List[str] = []

    if state.profile.summary:
        lines.append(f"PROFILE: {state.profile.summary}")
    if state.profile.facts:
        lines.append("FACTS: " + "; ".join(f"{tag(f)}{f.text}" for f in state.profile.facts[:12]))
    if state.people:
        lines.append(
            "PEOPLE: " + "; ".join(f"{tag(p)}{p.name} ({p.text})" for p in state.people[:10])
        )
    if state.values:
        lines.append("VALUES: " + "; ".join(f"{tag(v)}{v.text}" for v in state.values[:8]))

    goals = [g for g in state.goals if g.status in ("active", "paused")]
    if goals:
        lines.append("GOALS:")
        lines += [
            f"- {tag(g)}{g.text} ({g.status}{'; ' + g.progress_note if g.progress_note else ''})"
            for g in goals
        ]

    commits = [c for c in state.commitments if c.status in ("open", "partial", "stalled")]
    if commits:
        lines.append("OPEN COMMITMENTS (follow up on these):")
        lines += [
            f"- {tag(c)}{c.text} ({c.status}{', due ' + c.due if c.due else ''})" for c in commits
        ]

    themes = sorted(state.themes, key=lambda t: -t.confidence)[:8]
    if themes:
        lines.append("THEMES (observed, not facts):")
        lines += [
            f"- {tag(t)}{t.kind}: {t.title} - {t.text} (conf {_conf(t.confidence)}, "
            f"sessions {t.evidence})"
            for t in themes
        ]

    hyps = [h for h in state.hypotheses if h.status in ("open", "supported")]
    if hyps:
        lines.append("WORKING HYPOTHESES (tentative, test them, never state as fact):")
        lines += [
            f"- {tag(h)}{h.text} ({h.status}, conf {_conf(h.confidence)})" for h in hyps[:6]
        ]

    m = state.modality
    weights = ", ".join(
        f"{LENS_BY_ID[k].name if k in LENS_BY_ID else k} {v:.2f}"
        for k, v in sorted(m.lens_weights.items(), key=lambda kv: -kv[1])
    )
    lines.append(f"WHAT WORKS: lens weights: {weights}; challenge level {m.challenge_level:.1f}")
    if m.notes:
        lines += [f"- {tag(n)}{n.text}" for n in m.notes[:6]]

    recent = state.session_log[-BRIEF_RECENT_SESSIONS:]
    if recent:
        lines.append("RECENT SESSIONS:")
        lines += [f"- #{s.session_id} ({s.date}): {s.summary}" for s in recent]

    plan = state.coaching_plan
    if plan.next_focus or plan.open_questions:
        lines.append(f"PLAN: next focus: {plan.next_focus or '-'}")
        if plan.open_questions:
            lines.append("Open questions: " + "; ".join(plan.open_questions[:5]))

    if not lines or (len(lines) == 1 and lines[0].startswith("WHAT WORKS")):
        return "(New client. Nothing known yet. Get to know them: what brings them here, what they want to change.)\n" + "\n".join(lines)
    return "\n".join(lines)
