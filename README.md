# Council Coach

An AI coach that **remembers you** and gets better at coaching *you* over time,
backed by a council of coaching perspectives running on different models.

## How it works

```
 user message ──► safety check ──► coach (one voice, Brain Brief in context)
                     │                 └─ "Council" toggle: 4 lenses draft in parallel,
                     │                    chair writes one reply, weighted by what works
                     └─ crisis → fixed response with helplines, no model involved

 end of session ──► reflection council
                     1. each lens proposes brain updates (patch ops) from its method
                     2. lenses peer-review each other's ops (flag unsupported ones)
                     3. chair merges ops, writes summary, scores lens resonance, plans next session
                  ──► validated ops applied ──► new brain version
```

**The brain** is a structured, versioned model of the client: goals, commitments
(followed up next session), people, values, themes (pattern / strength / blind spot),
working hypotheses (tentative, with evidence and confidence), and **modality**: which
coaching lens works for this person. Lens weights shift after each session based on
how the user responded, and the coach leans on what works.

**Lenses** (one model each, configurable): GROW (action), solution-focused,
values & acceptance (ACT-inspired), challenger (anti-sycophancy).

**The inspector** ("What my coach knows about me") shows everything the coach
believes, lets the user correct or remove items, and shows/restores every version.

## Run locally

```bash
cp .env.example .env              # add OPENROUTER_API_KEY, SECRET_KEY
pip install -r requirements-dev.txt
uvicorn backend.main:app --reload # http://localhost:8000/api

cd frontend && npm install && npm run dev   # http://localhost:5173
```

No API key yet? `FAKE_LLM=1 uvicorn backend.main:app --reload` uses canned responses.

## Test

```bash
python -m pytest -q                                   # unit + API tests, no network
python -m sim.run --persona lena --sessions 4 --turns 6   # real models, costs money
```

The simulator plays synthetic clients over several sessions and has a judge model
score the final brain against each persona's hidden truth (recall, unsupported
items, over-claiming). Reports go to `sim/out/<persona>/report.md`.

## Deploy (Cloud Run)

```bash
gcloud run deploy council-coach --source . --region europe-west3 \
  --set-env-vars OPENROUTER_API_KEY=...,SECRET_KEY=...,DATABASE_URL=...
```

See `CLAUDE.md` for architecture details, guardrails and known gaps.
