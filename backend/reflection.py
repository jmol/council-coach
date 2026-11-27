"""Reflection path: the council updates the brain after a session.

Stage 1  Each lens (own model) reads the brief + transcript and proposes
         observations and patch ops from its method's point of view.
Stage 2  Each lens reviews the other proposals (anonymized) and flags ops the
         transcript doesn't support. This is the anti-hallucination step.
Stage 3  The chair merges everything into one final set of ops, a session
         summary, lens resonance scores and the plan for next session.
Then     Ops are validated and applied, lens weights updated, and a new brain
         version saved.
"""

import json
from datetime import datetime
from typing import Any, Dict, List

from . import llm
from .brain.brief import render_brief
from .brain.patch import apply_ops, update_lens_weights
from .brain.schema import BrainState, SessionEntry
from .config import CHAIR_MODEL, LENS_MODELS
from .lenses import LENS_BY_ID, LENS_IDS, LENSES

OPS_SPEC = """Patch op format (JSON). Sections: facts, people, values, goals, commitments, themes, hypotheses, modality_notes.
- {"op":"add","section":"<section>","value":{...},"reason":"<quote or paraphrase from transcript>"}
- {"op":"update","section":"<section>","id":"<existing id>","value":{<only changed fields>},"reason":"..."}
- {"op":"remove","section":"<section>","id":"<existing id>","reason":"..."}
- {"op":"set","field":"challenge_level","value":<0..1>,"reason":"..."}
Value fields: all items have "text" and optional "confidence" (0..1).
people also need "name" ("text" = who they are to the user). goals: "status" active|achieved|paused|dropped, "progress_note".
commitments: "status" open|done|partial|stalled|avoided|dropped, "due", "follow_up_note".
themes need "title" and "kind" pattern|strength|blind_spot. hypotheses: "status" open|supported|weakened|retired.
modality_notes: what works / doesn't work in coaching this person (style, tone, question types).
Rules:
- Only record what the transcript supports. Every op needs a "reason" grounded in the transcript.
- Prefer updating existing items (by id) over adding duplicates.
- Themes and hypotheses are tentative; start new ones at confidence <= 0.5, raise confidence only with repeated evidence.
- Coaching language only: no diagnoses, no clinical labels, no health conditions.
- Do NOT record anything about suicide, self-harm, abuse or crime."""


def _transcript_text(messages: List[Dict[str, str]]) -> str:
    return "\n".join(
        f"{'USER' if m['role'] == 'user' else 'COACH'}: {m['content']}"
        for m in messages
        if m["role"] in ("user", "coach")
    )


async def _stage1(brief: str, transcript: str) -> List[Dict[str, Any]]:
    calls = []
    for lens in LENSES:
        prompt = f"""You are a member of a coaching supervision council. Your lens: {lens.name}.
{lens.method}

When reviewing a session, you focus on: {lens.reflection_focus}

CURRENT BRAIN (what the coach knew before this session; ids in brackets):
{brief}

SESSION TRANSCRIPT:
{transcript}

{OPS_SPEC}

Return ONLY JSON:
{{"observations": ["<short observation from your lens>", ...],
  "ops": [<patch ops>]}}"""
        calls.append({"model": LENS_MODELS[lens.id], "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": 2500})
    results = await llm.complete_many(calls)

    proposals = []
    for lens, res in zip(LENSES, results):
        entry: Dict[str, Any] = {"lens": lens.id, "model": LENS_MODELS[lens.id]}
        if isinstance(res, Exception):
            entry["error"] = str(res)
        else:
            try:
                data = llm.extract_json(res)
                entry["observations"] = data.get("observations", [])
                entry["ops"] = [op for op in data.get("ops", []) if isinstance(op, dict)]
            except Exception as e:  # noqa: BLE001
                entry["error"] = f"bad JSON: {e}"
                entry["raw"] = res[:2000]
        proposals.append(entry)
    return proposals


async def _stage2(transcript: str, proposals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    valid = [p for p in proposals if "ops" in p]
    if len(valid) < 2:
        return []
    labels = {p["lens"]: f"Proposal {chr(65 + i)}" for i, p in enumerate(valid)}
    calls, reviewers = [], []
    for reviewer in valid:
        others = [p for p in valid if p["lens"] != reviewer["lens"]]
        body = "\n\n".join(
            f"{labels[p['lens']]}:\n" + "\n".join(f"  op {i}: {json.dumps(op, ensure_ascii=False)}" for i, op in enumerate(p["ops"]))
            for p in others
        )
        prompt = f"""You review other council members' proposed updates to a client's coaching notes.

SESSION TRANSCRIPT:
{transcript}

PROPOSED OPS:
{body}

Flag ops that are NOT supported by the transcript, over-interpret it, use clinical/diagnostic language, record sensitive crisis content, or duplicate existing items. Be strict but fair; do not flag ops just because you'd phrase them differently.

Return ONLY JSON: {{"flags": [{{"proposal": "Proposal X", "op": <index>, "reason": "..."}}]}}"""
        calls.append({"model": LENS_MODELS[reviewer["lens"]], "messages": [{"role": "user", "content": prompt}],
                      "max_tokens": 1200})
        reviewers.append(reviewer["lens"])

    results = await llm.complete_many(calls)
    label_to_lens = {v: k for k, v in labels.items()}
    flags = []
    for reviewer, res in zip(reviewers, results):
        if isinstance(res, Exception):
            continue
        try:
            for f in llm.extract_json(res).get("flags", []):
                lens = label_to_lens.get(f.get("proposal"))
                if lens:
                    flags.append({"reviewer": reviewer, "lens": lens, "op": f.get("op"), "reason": f.get("reason")})
        except Exception:  # noqa: BLE001
            continue
    return flags


async def _stage3(brief: str, transcript: str, proposals, flags, state: BrainState) -> Dict[str, Any]:
    props_text = "\n\n".join(
        f"--- {LENS_BY_ID[p['lens']].name} ---\nObservations: {json.dumps(p.get('observations', []), ensure_ascii=False)}\n"
        + "\n".join(f"op {i}: {json.dumps(op, ensure_ascii=False)}" for i, op in enumerate(p.get("ops", [])))
        for p in proposals if "ops" in p
    )
    flags_text = "\n".join(
        f"- {LENS_BY_ID[f['lens']].name} op {f['op']} flagged by {LENS_BY_ID[f['reviewer']].name}: {f['reason']}"
        for f in flags
    ) or "(none)"
    lens_list = ", ".join(LENS_IDS)
    prompt = f"""You are the chair of a coaching supervision council. Merge the council's proposals into the final update of the client's coaching notes.

CURRENT BRAIN (ids in brackets):
{brief}

SESSION TRANSCRIPT:
{transcript}

COUNCIL PROPOSALS:
{props_text}

PEER REVIEW FLAGS:
{flags_text}

{OPS_SPEC}

Your job:
1. Choose the final ops: keep well-supported ones, merge duplicates, drop flagged ops unless the flag is clearly wrong. Fewer, better ops beat many weak ones.
2. Write a 1-2 sentence session summary and up to 3 takeaways (in the user's language).
3. Score how well each lens's style landed with the user THIS session ("resonance", -1 = user pushed back or disengaged, 0 = neutral/not used, 1 = user clearly engaged and moved forward). Lenses: {lens_list}.
4. Set the plan for next session.

Return ONLY JSON:
{{"summary": "...", "takeaways": ["..."], "mood_shift": "<e.g. 'tense -> calmer' or null>",
  "ops": [<final patch ops>],
  "resonance": {{{', '.join(f'"{l}": 0' for l in LENS_IDS)}}},
  "coaching_plan": {{"next_focus": "...", "open_questions": ["..."]}}}}"""
    raw = await llm.complete(CHAIR_MODEL, [{"role": "user", "content": prompt}], max_tokens=4000)
    return llm.extract_json(raw)


async def reflect(state: BrainState, messages: List[Dict[str, str]], session_id: int) -> Dict[str, Any]:
    """Run the full reflection. Returns the new state plus everything for auditing."""
    brief = render_brief(state, include_ids=True)
    transcript = _transcript_text(messages)

    proposals = await _stage1(brief, transcript)
    flags = await _stage2(transcript, proposals)
    final = await _stage3(brief, transcript, proposals, flags, state)

    new_state, applied, rejected = apply_ops(
        state, final.get("ops", []), session_id=session_id, default_source="council"
    )
    new_state = update_lens_weights(new_state, final.get("resonance") or {})

    plan = final.get("coaching_plan")
    if isinstance(plan, dict):
        new_state, plan_applied, plan_rejected = apply_ops(
            new_state, [{"op": "set", "field": "coaching_plan", "value": plan}]
        )
        rejected += plan_rejected

    new_state.session_log.append(
        SessionEntry(
            session_id=session_id,
            date=datetime.utcnow().strftime("%Y-%m-%d"),
            summary=str(final.get("summary") or ""),
            takeaways=[str(t) for t in (final.get("takeaways") or [])][:5],
            mood_shift=final.get("mood_shift"),
        )
    )
    new_state.session_log = new_state.session_log[-30:]

    return {
        "state": new_state,
        "summary": final.get("summary"),
        "applied_ops": applied,
        "rejected_ops": rejected,
        "details": {
            "proposals": proposals,
            "flags": flags,
            "chair": {k: v for k, v in final.items() if k != "ops"},
            "rejected_ops": rejected,
        },
    }
