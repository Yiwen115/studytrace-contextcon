# StudyTrace — agents that remember how you learn

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)
![Tests](https://img.shields.io/badge/tests-13%20passing-brightgreen)
![License](https://img.shields.io/badge/license-MIT-lightgrey)
![Meko](https://img.shields.io/badge/memory-Meko%20Cloud-teal)

**ContextCon: Remember Everything** · Theme 07 *Show Your Work* (auditability),
built for **Best Use of Shared Memory**.

> One learner's dead end becomes every learner's shortcut — without any
> private history ever leaving the learner.

![StudyTrace loop](docs/demo.svg)

## The problem
AI tutors forget. Every session starts from zero, so the tutor repeats the
exact hint that already failed yesterday, a new learner pays full price for
dead ends the cohort already explored, and nobody can answer *"why did the
agent teach it that way?"* Teachers cannot audit it. Learners cannot trust it.

## What StudyTrace does
Three agents share **one Meko datapack** as their context layer:

| Agent | Job | Writes to memory | Reads from memory |
|---|---|---|---|
| Diagnostic | Classifies the learner's **typed answer** and detects the misconception behind it | diagnosis + matched cues | curriculum knowledge base |
| Tutor | Chooses a teaching strategy | strategy outcome (worked / failed) | this learner's history + anonymised cohort patterns |
| Planner | Updates mastery, schedules spaced review | mastery + review plan | tutor outcome, past plans |

The demo loop, in under a minute:

1. **Mia types** *"Ice cream causes drowning because both go up together."*
   The Diagnostic Agent classifies her own words (transparent cue matching —
   the matched cues are shown and traced, never a black box), flags the
   correlation-as-causation misconception, and the tutor tries an analogy.
   It fails, and **the failure is remembered**.
2. **Mia, session 2** — before teaching, the tutor retrieves the failure and
   switches to a visual counterexample instead of repeating itself. It works;
   mastery and the spaced-review schedule update from the recorded outcome.
3. **Promotion (consent-gated, idempotent)** — only an anonymised pattern
   (*concept + strategy + outcome*, no learner identifier) moves from private
   memory to shared/collective memory. Promoting twice never duplicates it.
4. **Leo, day one** — a brand-new learner skips the failed analogy entirely,
   because the cohort already learned that lesson.

**Four misconceptions** ship in the same loop, each with three strategies and
per-concept memory scoping (evidence never leaks across topics):
correlation vs causation · "heavier objects fall faster" (Apollo
hammer-and-feather) · seasons caused by distance from the Sun (axial tilt) ·
1/8 vs 1/4 (bigger denominator ≠ bigger fraction).

## Why shared memory is the whole point
Most "memory" demos store chat logs. StudyTrace stores **teaching evidence**:
which strategy fixed which misconception, for whom it failed, and what the
cohort learned. That evidence is:

- **Governed** — private learner memory never leaves the learner; only
  de-identified patterns are promoted, only with consent, and the shared
  record structurally cannot contain a name (`learner: null`).
- **Reusable by other agents** — the teacher dashboard, the planner and the
  next learner's tutor all read the same datapack; a returning learner can
  be *resumed* read-only from memory alone (`/api/resume`).
- **Auditable** — every decision is a hash-chained trace (retrieved,
  decided, why, rejected alternative), replayable step by step
  (`/api/replay?upto=N`) and verifiable at `/api/verify`.
- **Cheaper** — the tutor sends only the retrieved slice, not the whole
  history: **88% fewer context tokens** in the benchmark's final session,
  measured live in the UI.

## Measured proof (synthetic, reproducible)
`python3 app/benchmark.py` — 12 synthetic learners, max 3 sessions each:

| Arm | Understood | Total sessions | Repeated failed hints |
|---|---|---:|---:|
| No-memory tutor | 4/12 | 28 | 16 |
| StudyTrace | 12/12 | 14 | 0 |

Final-session token savings vs prompt-stuffing all history: **88%**.
Method and caveats in `docs/BENCHMARK.md` — it proves the memory loop
changes behaviour; it is not a claim about real-world learning gains.

## How it maps to the scoring criteria
| Criterion | Weight | Where StudyTrace earns it |
|---|---:|---|
| Use of Meko | 30% | One datapack shared by 3 agents; `context_search` before every teaching decision; consent-gated `memory_promote` to collective memory; conversation traces with reasoning + plan; curriculum in the knowledge base; report stored via `artifact_put`; live-verified against Meko Cloud |
| Impact & usefulness | 25% | New learners skip known dead ends on day one; teachers get cohort teaching evidence without names; spaced-repetition queue; learner data export; works offline for any classroom |
| Technical execution | 20% | Zero dependencies, 13 unit tests, hash-chained tamper-evident traces with replay/resume, idempotent promotion, per-concept scoping, graceful LLM fallback, input validation and payload limits |
| Innovation | 15% | Shared memory as *governed teaching evidence*, not chat logs; transparent typed-answer diagnosis with cues in the trace; privacy by construction |
| Presentation | 10% | 2-minute guided tour, animated agent feed, memory graph, mastery/token charts, trace timeline with replay slider, teacher dashboard, live cohort re-run, <5 min demo video |

## What the demo UI shows
Zero-dependency, offline-capable, no CDNs or web fonts, mobile-responsive,
keyboard-focus visible, `prefers-reduced-motion` respected:

- **2-minute guided tour** — one click walks Mia's failure, the memory-driven
  switch, anonymised promotion and Leo's shortcut, spotlighting each panel
  and triggering the real actions (no canned screenshots).
- **Type your own answer** — example answers per concept, live classification
  with confidence and matched cues.
- **Animated agent activity feed** — Diagnostic → Tutor retrieve → decide →
  Planner, revealed step by step.
- **Memory graph** (SVG) — learners → misconception → strategies →
  collective memory; green = worked, red = failed, dashed = promoted.
- **Mastery bars**, **token chart**, **spaced-repetition queue**.
- **Decision-trace timeline + replay slider** with hash-chain links.
- **Private vs shared memory panels** — names exist only on the private side.
- **Teacher dashboard** — cohort evidence per concept, no learner names.
- **Live cohort simulation** — one click re-runs the 12-learner benchmark.
- **Exports** — learning report (`.md`), decision traces (`.json`), and each
  learner's own data (`.json`).

## Architecture
![Architecture](docs/architecture.svg)

```
Browser UI (app/index.html, vanilla JS + SVG)
   │  /api/session /api/promote /api/state /api/verify /api/replay
   │  /api/resume /api/export /api/benchmark /api/cohort /api/report
Demo server (app/server.py, stdlib http.server)
   │
StudyTrace core (app/studytrace.py)
   ├─ Diagnostic / Tutor / Planner agents
   ├─ typed-answer classification (transparent cues)
   ├─ hash-chained decision traces + replay
   ├─ optional LLM phrasing (off by default, auto-fallback)
   └─ memory backend ── MekoMemory (Meko Cloud over MCP)  [submission mode]
                      └ LocalMemory (JSON file)           [offline judging]
```

## How it uses Meko
- `context_search` — tutor retrieves private memory + shared knowledge +
  past conversations in one call before choosing a strategy.
- `memory_add` / `memory_search` — diagnoses, strategy outcomes, mastery.
- `memory_promote` — consent-gated, anonymised patterns into collective
  memory (private → shared, governed, idempotent).
- `conversation_create` / `conversation_add_message` — each agent's turn is
  saved with `reasoning` and `plan`, i.e. the decision trace.
- `knowledgebase_upload_document` / `knowledgebase_search` — the curriculum
  seed (`data/curriculum.md`, four misconception maps) lives in the datapack.
- `artifact_put` — the versioned learning report is stored back into the
  datapack for teachers and the next agent.

**Live-verified against a real Meko Cloud datapack** (`studytrace-contextcon`,
re-checked 2026-12-23): 2 memories, 1 collective memory, 2 learnings,
1 knowledge-base file, 6 indexed chunks; conversation creation, memory add,
context search, decision-trace turns, anonymised promotion, knowledge-base
upload/indexing and report artifact storage all work end to end. One API
detail matters: Meko requires `conversation_id` on nearly every tool call,
and each agent needs its own conversation. The client handles both.

## Run it (one command)
Zero dependencies, no paid APIs, Python 3.10+:

```bash
python3 app/server.py          # http://127.0.0.1:8765 (offline demo mode)
python3 -m unittest discover -s tests -v   # 13 tests
python3 app/benchmark.py       # reproduce the numbers above
```

With a Meko datapack (the real submission mode):

```bash
export MEKO_API_KEY=...        # Meko portal → Settings → API Keys
export MEKO_DATAPACK_ID=...    # your datapack's ID
python3 app/seed_knowledge.py  # upload the curriculum to the knowledge base
python3 app/server.py          # badge now reads "Meko Cloud datapack"
```

Optional live tutor phrasing — **off by default, never required**. If you
already have an OpenAI-compatible endpoint (local model, campus gateway, your
own key), the tutor rephrases the *same memory-chosen strategy* live, and
falls back to the built-in hint automatically on any failure:

```bash
export STUDYTRACE_LLM_BASE_URL=http://127.0.0.1:11434/v1
export STUDYTRACE_LLM_MODEL=<your-model>
# export STUDYTRACE_LLM_API_KEY=...   # only if your endpoint needs one
python3 app/server.py
```

Keys are read from the environment only, sent only to their own endpoint,
and never logged or committed (`.env` is git-ignored).

## Roadmap
More misconception maps, self-learning replay (`selflearning_verify`) to
prove retrieval improves as patterns accumulate, LMS export of the report
artifact, and a teacher-approved promotion queue for classroom deployment.

## License
MIT — see `LICENSE`.
