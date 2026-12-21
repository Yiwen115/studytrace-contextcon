# StudyTrace — agents that remember how you learn

**ContextCon: Remember Everything** · Theme 07 *Show Your Work* (auditability),
with shared-memory and token-efficiency proof points.

> One agent's learning becomes every agent's advantage — including the
> learner's own past sessions.

## The problem
AI tutors forget. Every session starts from zero, so the tutor repeats the
exact hint that already failed yesterday, and nobody can answer *"why did the
agent teach it that way?"* Teachers cannot audit it, learners cannot trust it,
and every new learner pays the full cost of the same dead ends.

## What StudyTrace does
Three agents share **one Meko datapack** as their context layer:

| Agent | Job | Writes to memory | Reads from memory |
|---|---|---|---|
| Diagnostic | Detects the misconception behind a wrong answer | diagnosis | curriculum knowledge base |
| Tutor | Chooses a teaching strategy | strategy outcome (worked / failed) | this learner's history + anonymised cohort patterns |
| Planner | Updates mastery, schedules spaced review | mastery + review plan | tutor outcome, past plans |

The demo loop, in under a minute:

1. **Mia, session 1** — she says ice-cream sales cause drowning. The tutor
   tries an analogy. It fails, and the failure is remembered.
2. **Mia, session 2** — the tutor retrieves the failure and switches to a
   visual counterexample instead of repeating itself. It works; mastery and
   the review schedule update from the recorded outcome.
3. **Promotion (consent-gated)** — only an anonymised pattern
   (*concept + strategy + outcome*, no learner identifier) moves from private
   memory to shared/collective memory.
4. **Leo, day one** — a brand-new learner skips the failed analogy entirely,
   because the cohort already learned that lesson.

A second misconception ships in the same loop — *"heavier objects fall
faster"* (analogy / Apollo hammer-and-feather counterexample / Galileo's
tied-balls paradox) — selectable in the UI. Memory, mastery and shared
patterns are scoped per concept, so evidence never leaks across topics.

Every step lands in a **decision trace**: what was retrieved, what was
decided, why, and which alternative was rejected. Traces are hash-chained
(each trace commits to the previous one), so the audit log is
tamper-evident and verifiable at `/api/verify`. Anyone can answer
"why did the agent do that?" in under two minutes.

## What the demo UI shows
Zero-dependency, offline-capable, no CDNs or web fonts:

- **Animated agent activity feed** — Diagnostic → Tutor retrieve → decide →
  Planner, revealed step by step as a session runs.
- **Memory graph** (SVG) — learners → misconception → strategies →
  collective memory; green = worked, red = failed, dashed = anonymised
  pattern promoted with consent.
- **Mastery bars** per learner and concept, and a **token chart**
  (all-history prompt-stuffing vs the retrieved slice, measured live).
- **Decision-trace timeline** with hash-chain links (`prev → hash`),
  verifiable at `/api/verify`.
- **Private vs shared memory panels** — names exist only on the private side.
- **Teacher dashboard** — cohort patterns per concept: which strategy
  failed, which worked, how many learners were helped, how many patterns
  were shared. No learner names.
- **Live cohort simulation** — one click re-runs the 12-learner benchmark
  against both tutors and animates the result learner by learner
  (`POST /api/cohort`, deterministic, runs in a throwaway datapack so it
  never touches demo memory).

## Architecture
```
Browser UI (app/index.html, vanilla JS + SVG)
   │  /api/session /api/promote /api/state /api/verify
   │  /api/benchmark /api/cohort /api/report /api/artifact
Demo server (app/server.py, stdlib http.server)
   │
StudyTrace core (app/studytrace.py)
   ├─ Diagnostic / Tutor / Planner agents
   ├─ hash-chained decision traces
   └─ memory backend ── MekoMemory (Meko Cloud over MCP)  [submission mode]
                      └ LocalMemory (JSON file)           [offline judging]
```

## Measured proof (synthetic, reproducible)
`python3 app/benchmark.py` — 12 synthetic learners, max 3 sessions each:

| Arm | Understood | Total sessions | Repeated failed hints |
|---|---|---:|---:|
| No-memory tutor | 4/12 | 28 | 16 |
| StudyTrace | 12/12 | 14 | 0 |

Final-session token savings vs prompt-stuffing all history: 72%.
Full method and caveats in `docs/BENCHMARK.md`.

## How it uses Meko (30% of the score)
- `context_search` — tutor retrieves private memory + shared knowledge +
  past conversations in one call before choosing a strategy.
- `memory_add` / `memory_search` — diagnoses, strategy outcomes, mastery.
- `memory_promote` — consent-gated, anonymised patterns into collective
  memory (private → shared, governed).
- `conversation_create` / `conversation_add_message` — each agent's turn is
  saved with `reasoning` and `plan`, i.e. the decision trace.
- `knowledgebase_upload_document` / `knowledgebase_search` — the curriculum
  seed (`data/curriculum.md`) lives in the datapack knowledge base.
- `artifact_put` — the versioned learning report is stored back into the
  datapack for teachers and the next agent.
- Token metrics compare prompt-stuffing the whole history vs. sending only
  the retrieved slice (measured locally, shown in the UI).

## Run it
Zero dependencies, no paid APIs. Python 3.10+.

```bash
python3 app/server.py          # http://127.0.0.1:8765 (offline demo mode)
python3 -m unittest discover -s tests -v
```

With a Meko datapack (the real submission mode):

```bash
export MEKO_API_KEY=...        # Meko portal → Settings → API Keys
export MEKO_DATAPACK_ID=...    # your datapack's ID
python3 app/seed_knowledge.py  # upload the curriculum to the knowledge base
python3 app/server.py          # backend badge now reads "Meko Cloud datapack"
```

The API key is read from the environment only, sent only to the Meko MCP
endpoint, and never logged or committed (`.env` is git-ignored).

**Live-verified 2026-12-21** against a real Meko Cloud datapack:
conversation creation, memory add, context search, decision-trace turns,
anonymised memory promotion, curriculum knowledge-base upload and
indexing, and report artifact storage all work end to end. One API
detail matters: Meko requires `conversation_id` on nearly every tool
call, and each agent needs its own conversation. The client handles
both.

## Why this matters beyond the demo
- **Impact:** misconception-aware tutoring that improves with every learner,
  without leaking any learner's private history.
- **Innovation:** the shared memory is not chat logs — it is *teaching
  evidence* (which strategy fixed which misconception), promoted under
  consent and governance.
- **Auditability:** teachers see the trace, not a black box.

## Roadmap
More concepts and misconception maps, self-learning replay
(`selflearning_verify`) to prove retrieval improves as patterns
accumulate, and LMS export of the report artifact.

## License
MIT.
