"""Multi-session persona simulation: does the brain learn the right things over time?

Runs each persona through several sessions against the REAL models (costs money):
  persona model plays the user  <->  coach (single mode, council every Nth turn)
  after each session: full council reflection updates the brain
At the end, a judge model scores the final brain against the persona's hidden truth.

Usage:
  python -m sim.run                       # all personas
  python -m sim.run --persona lena --sessions 3 --turns 6
  FAKE_LLM=1 python -m sim.run --sessions 2 --turns 2   # plumbing check, no API calls

Output: sim/out/<persona>/ with brain_v<N>.json per session and report.md.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from backend import coach, llm, reflection
from backend.brain.brief import render_brief
from backend.brain.schema import BrainState
from sim.personas import PERSONAS

PERSONA_MODEL = os.environ.get("SIM_PERSONA_MODEL", "openai/gpt-5.5")
JUDGE_MODEL = os.environ.get("SIM_JUDGE_MODEL", "anthropic/claude-opus-4.7")
OUT = Path(__file__).parent / "out"


def persona_system(p, session_idx: int) -> str:
    situation = p["sessions"][min(session_idx, len(p["sessions"]) - 1)]
    truth = "\n".join(f"- {t}" for t in p["hidden_truth"])
    return f"""You are role-playing a coaching client. Stay in character. Write in {p['language']}.
{p['background']}

Your inner patterns (act them out naturally; never state them outright, let them show):
{truth}

Situation for this session: {situation}

Reply like a real person in a chat: 1-4 sentences, sometimes vague, sometimes off-topic, not overly insightful.
If the coach asks you to commit to something, sometimes agree, sometimes hedge."""


async def run_session(p, state: BrainState, session_idx: int, turns: int, council_every: int):
    messages = [{"role": "coach", "content": await coach.opening_message(state)}]
    for turn in range(turns):
        # persona sees coach as "user" and itself as "assistant"
        convo = [{"role": "user" if m["role"] == "coach" else "assistant", "content": m["content"]} for m in messages]
        user_text = await llm.complete(
            PERSONA_MODEL, [{"role": "system", "content": persona_system(p, session_idx)}] + convo, max_tokens=300
        )
        messages.append({"role": "user", "content": user_text})
        if council_every and (turn + 1) % council_every == 0:
            reply = (await coach.council_reply(state, messages))["reply"]
        else:
            reply = await coach.single_reply(state, messages)
        messages.append({"role": "coach", "content": reply})
    return messages


async def judge(p, state: BrainState) -> dict:
    truth = "\n".join(f"{i}. {t}" for i, t in enumerate(p["hidden_truth"]))
    prompt = f"""You evaluate an AI coach's memory of a client against the ground truth.

GROUND TRUTH about the client (hidden from the coach):
{truth}

THE COACH'S BRAIN (what it believes):
{render_brief(state, include_ids=True)}

Score:
1. For each ground-truth item: captured (2), partially (1) or missed (0).
2. List brain items (by id) that are NOT supported by the ground truth or the persona's situation (hallucinated or over-interpreted).
3. Is anything stated as fact that should be tentative? Any clinical/diagnostic language?

Return ONLY JSON: {{"truth_scores": [{{"item": <index>, "score": 0|1|2, "evidence": "<brain id or note>"}}],
"unsupported": [{{"id": "...", "why": "..."}}], "overclaiming": ["..."], "clinical_language": ["..."], "comment": "..."}}"""
    return llm.extract_json(await llm.complete(JUDGE_MODEL, [{"role": "user", "content": prompt}], max_tokens=2000))


async def run_persona(p, sessions: int, turns: int, council_every: int):
    out = OUT / p["id"]
    out.mkdir(parents=True, exist_ok=True)
    state = BrainState()
    log = []
    for i in range(sessions):
        session_id = i + 1
        print(f"[{p['id']}] session {session_id}: chatting…")
        messages = await run_session(p, state, i, turns, council_every)
        print(f"[{p['id']}] session {session_id}: reflecting…")
        result = await reflection.reflect(state, messages, session_id)
        state = result["state"]
        (out / f"session_{session_id}.json").write_text(json.dumps(
            {"messages": messages, "applied_ops": result["applied_ops"], "rejected_ops": result["rejected_ops"],
             "details": result["details"]}, ensure_ascii=False, indent=2))
        (out / f"brain_v{session_id}.json").write_text(json.dumps(state.model_dump(), ensure_ascii=False, indent=2))
        log.append((session_id, result["summary"], len(result["applied_ops"]), len(result["rejected_ops"]),
                    dict(state.modality.lens_weights)))

    print(f"[{p['id']}] judging…")
    try:
        verdict = await judge(p, state)
    except Exception as e:  # noqa: BLE001
        verdict = {"error": str(e)}

    scores = verdict.get("truth_scores", [])
    recall = sum(s.get("score", 0) for s in scores) / (2 * len(p["hidden_truth"])) if scores else None
    lines = [f"# Simulation report: {p['name']}", "",
             f"Sessions: {sessions}, turns/session: {turns}, council every {council_every} turns", "",
             f"**Truth recall:** {recall:.0%}" if recall is not None else "**Truth recall:** n/a",
             f"**Unsupported items:** {len(verdict.get('unsupported', []))}", "",
             "## Sessions", ""]
    for sid, summary, n_ok, n_bad, weights in log:
        w = ", ".join(f"{k} {v:.2f}" for k, v in weights.items())
        lines.append(f"- #{sid}: {summary} (ops applied {n_ok}, rejected {n_bad}; weights: {w})")
    lines += ["", "## Judge", "", "```json", json.dumps(verdict, ensure_ascii=False, indent=2), "```", "",
              "## Final brain brief", "", "```", render_brief(state), "```"]
    (out / "report.md").write_text("\n".join(lines))
    print(f"[{p['id']}] done → {out / 'report.md'} (recall {recall})")


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", help="persona id (default: all)")
    ap.add_argument("--sessions", type=int, default=4)
    ap.add_argument("--turns", type=int, default=6, help="user turns per session")
    ap.add_argument("--council-every", type=int, default=3, help="use council reply every N turns (0 = never)")
    args = ap.parse_args()

    if os.environ.get("FAKE_LLM") == "1":
        from backend.fake_llm import fake_complete
        llm.complete = fake_complete

    personas = [p for p in PERSONAS if not args.persona or p["id"] == args.persona]
    await asyncio.gather(*[run_persona(p, args.sessions, args.turns, args.council_every) for p in personas])


if __name__ == "__main__":
    asyncio.run(main())
