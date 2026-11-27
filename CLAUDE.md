# Council Coach — notes for Claude

AI coaching app with a persistent "coaching brain" per user and a council of
coaching lenses (one method per lens, one model per lens). Separate from the
LLMCouncil prototype (github.com/jmol/LLMCouncil); a few modules were copied from it.

## Product guardrails (non-negotiable)
- **Coaching, not therapy.** No diagnoses, clinical labels or treatment language in
  prompts, brain content or UI. CBT/ACT lenses are "inspired by". IFS is out of scope.
- **Safety layer is deterministic and runs first** (`backend/safety.py`). No model
  sees a message that triggers it. Crisis sessions are not auto-reflected.
- **The brain never stores** suicide/self-harm, abuse, crime or health conditions.
- **Themes and hypotheses are tentative**: they carry evidence + confidence and are
  never presented to the user as facts.
- User text goes to several providers via OpenRouter. Treat GDPR (Art. 9) as a
  design constraint: wire in `backend/anonymizer.py` and EU/zero-retention routing
  before real users.

## Architecture
- `backend/brain/schema.py` — `BrainState` (pydantic). Sections: profile/facts, people,
  values, goals, commitments, themes, hypotheses, modality (lens weights, challenge
  level, what-works notes), coaching_plan, session_log.
- `backend/brain/patch.py` — models never rewrite the brain; they emit small ops
  (`add|update|remove|set`). Ops are validated one by one; bad ops are rejected, not
  applied. `update_lens_weights` shifts weights by per-session lens resonance.
- `backend/brain/brief.py` — compact text view of the brain for prompts (with ids for
  the reflector, without ids for the coach).
- `backend/brain/store.py` — every change is a new immutable `BrainVersion` (author:
  reflector | user | system). Restore = new version with an old state.
- `backend/coach.py` — hot path. `single` mode: one model + brief. `council` mode:
  lenses draft in parallel, chair writes one reply weighted by lens weights.
- `backend/reflection.py` — after a session: lenses propose ops → lenses peer-review
  (flag unsupported ops) → chair merges, writes summary, resonance and plan.
- `backend/lenses.py` — lens definitions (GROW, solution-focused, ACT-inspired,
  challenger). Models per lens in `backend/config.py`.
- `backend/llm.py` — all model calls go through `llm.complete`; tests and `FAKE_LLM=1`
  swap it for `backend/fake_llm.py`.
- `frontend/` — React/Vite/Tailwind. Chat + "What my coach knows about me" inspector
  (edit status, remove items, version history, restore).
- `sim/` — synthetic personas run multi-session against real models; a judge scores
  the final brain against hidden ground truth (recall + unsupported items).

## Commands
- Backend: `pip install -r requirements-dev.txt` then `uvicorn backend.main:app --reload`
- Frontend: `cd frontend && npm install && npm run dev` (proxies /api to :8000)
- No API key: `FAKE_LLM=1 uvicorn backend.main:app --reload`
- Tests: `python -m pytest -q` (uses the fake LLM; no network)
- Simulation (costs money): `python -m sim.run --persona lena --sessions 4 --turns 6`
- Lint frontend: `cd frontend && npx eslint src`

## Conventions
- Keep prompts in the module that uses them; keep model ids in `config.py` only.
- Any change to the brain schema needs: schema update, `OPS_SPEC` in reflection.py,
  brief rendering, inspector UI, and a test in `tests/test_brain.py`.
- Run tests before committing. Add a test for every new op type or safety pattern.

## Known gaps / next steps
- No DB migrations yet (SQLAlchemy `create_all`). Add Alembic before Postgres in prod.
- Reflection runs as a FastAPI background task (in-process). Move to Cloud Tasks /
  a worker before scale.
- No streaming replies; council mode takes ~10-30 s.
- Safety: add an LLM classifier as second layer; have patterns reviewed by a professional.
- Anonymizer copied but not wired in.
- Episodic retrieval (quoting past sessions) not implemented; only the brief is used.
