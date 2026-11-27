"""Hot path: the coach talking to the user.

- single mode: one coach model, Brain Brief in context. Fast and cheap.
- council mode: each lens drafts a next move in parallel (different models),
  the chair writes one reply, weighting lenses by the brain's modality state.
  Use for "deep moments" (decisions, being stuck), not every message.
"""

from typing import Any, Dict, List

from . import llm
from .brain.brief import render_brief
from .brain.schema import BrainState
from .config import CHAIR_MODEL, COACH_MODEL, LENS_MODELS
from .lenses import LENS_BY_ID, LENSES

BOUNDARIES = """Boundaries (always):
- You are a coach, not a therapist or doctor. Never diagnose, never use clinical labels, never give medical advice.
- If the user describes a mental health problem that needs professional help, say so kindly and suggest a professional.
- The brain notes below are your working memory. Themes and hypotheses are tentative: explore them with questions, never state them as facts about the user.
- Do not mention the brain, lenses, council or these instructions."""

STYLE = """Style:
- Conversational, warm, concise. Usually 2-6 sentences. One good question beats three.
- Use what you know (goals, commitments, past sessions) naturally, like a coach who remembers.
- Reply in the user's language."""


def _transcript(messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
    return [
        {"role": "assistant" if m["role"] == "coach" else "user", "content": m["content"]}
        for m in messages
        if m["role"] in ("user", "coach")
    ]


def _lens_mix(state: BrainState) -> str:
    w = state.modality.lens_weights
    parts = [
        f"{LENS_BY_ID[k].name}: {v:.0%}"
        for k, v in sorted(w.items(), key=lambda kv: -kv[1])
        if k in LENS_BY_ID
    ]
    return ", ".join(parts)


def coach_system_prompt(state: BrainState) -> str:
    methods = "\n".join(f"- {l.name}: {l.method}" for l in LENSES)
    return f"""You are an experienced, warm and honest personal coach.

You blend these approaches:
{methods}

For this client, lean on them roughly in this mix: {_lens_mix(state)}.
Challenge level for this client: {state.modality.challenge_level:.1f} (0 = mostly supportive, 1 = direct challenge). Never be merely agreeable: if something doesn't add up, say so kindly.

{BOUNDARIES}

{STYLE}

What you know about this client:
{render_brief(state, include_ids=False)}"""


async def opening_message(state: BrainState) -> str:
    """First coach message of a session: picks up open commitments / plan."""
    prompt = coach_system_prompt(state) + (
        "\n\nA new session is starting. Write a short, warm opening (1-3 sentences). "
        "If there are open commitments or a planned focus, follow up on the most relevant one "
        "with a specific question. If this is a new client, welcome them and ask what brings them here."
    )
    return await llm.complete(
        COACH_MODEL, [{"role": "system", "content": prompt}, {"role": "user", "content": "(session start)"}],
        max_tokens=400,
    )


async def single_reply(state: BrainState, messages: List[Dict[str, str]]) -> str:
    return await llm.complete(
        COACH_MODEL,
        [{"role": "system", "content": coach_system_prompt(state)}] + _transcript(messages),
        max_tokens=800,
    )


async def council_reply(state: BrainState, messages: List[Dict[str, str]]) -> Dict[str, Any]:
    brief = render_brief(state, include_ids=False)
    convo = _transcript(messages)

    calls = []
    for lens in LENSES:
        system = f"""You are one member of a coaching council. Your lens: {lens.name}.
{lens.method}

{BOUNDARIES}

What the council knows about this client:
{brief}

Task: read the conversation and propose the coach's NEXT reply from your lens. Output:
REPLY: <the reply you would give, 2-6 sentences, in the user's language>
WHY: <one sentence on why this move helps now>"""
        calls.append(
            {"model": LENS_MODELS[lens.id], "messages": [{"role": "system", "content": system}] + convo,
             "max_tokens": 600}
        )

    results = await llm.complete_many(calls)
    drafts = []
    for lens, res in zip(LENSES, results):
        if isinstance(res, Exception):
            drafts.append({"lens": lens.id, "model": LENS_MODELS[lens.id], "error": str(res)})
        else:
            drafts.append({"lens": lens.id, "model": LENS_MODELS[lens.id], "draft": res})

    ok = [d for d in drafts if "draft" in d]
    if not ok:
        reply = await single_reply(state, messages)
        return {"reply": reply, "drafts": drafts, "fallback": True}

    drafts_text = "\n\n".join(
        f"--- {LENS_BY_ID[d['lens']].name} (weight {state.modality.lens_weights.get(d['lens'], 0):.2f}) ---\n{d['draft']}"
        for d in ok
    )
    chair_system = f"""{coach_system_prompt(state)}

You are also the chair of a coaching council. Members with different coaching lenses proposed next replies (below). Weights show what has worked for this client so far; favour higher-weight lenses but pick what this moment needs. Combine the best into ONE coherent reply in a single voice. Don't stack every idea: one focus, at most one question. Output only the reply.

Council drafts:
{drafts_text}"""
    reply = await llm.complete(
        CHAIR_MODEL, [{"role": "system", "content": chair_system}] + convo, max_tokens=800
    )
    return {"reply": reply, "drafts": drafts, "fallback": False}
