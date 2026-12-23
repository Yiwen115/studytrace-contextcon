# HackerEarth submission copy (paste-ready)

**Title:** StudyTrace — Agents That Remember How You Learn

**Tagline:** Three learning agents share one governed Meko memory: the tutor
never repeats a failed hint, a new learner inherits the cohort's lessons,
and every decision can show its work.

**Theme:** 07 · Show Your Work (Best Auditability) — also built for
**Best Use of Shared Memory**.

**Description (lead with shared memory + proof):**

12 of 12 learners understood, 0 repeated failed hints, 88% fewer context
tokens. A no-memory tutor on the same reproducible benchmark: 4 of 12,
16 repeats. The difference is one governed Meko datapack shared by three
agents.

AI tutors forget. Every session starts from zero, the tutor repeats the
exact hint that already failed, a new learner pays full price for dead ends
the cohort already explored, and nobody can answer "why did the agent teach
it that way?"

StudyTrace stores teaching evidence, not chat logs. A Diagnostic Agent
classifies the learner's own typed answer — transparent cue matching, with
the matched cues written into the trace — and detects the misconception
behind it. A Tutor Agent retrieves what worked and what failed, for this
learner and as anonymised cohort patterns for everyone, before choosing a
teaching strategy. A Planner Agent updates mastery and schedules spaced
review from the recorded outcome. With learner consent, only de-identified
evidence (concept + strategy + outcome, structurally no name) is promoted
from private memory to shared collective memory — idempotently, so a
brand-new learner skips dead ends on day one without any private history
leaking. Four misconceptions ship in the loop (correlation vs causation;
heavier falls faster; seasons and distance; 1/8 vs 1/4), memory scoped per
concept so evidence never leaks across topics.

Every decision is a hash-chained trace: what was retrieved, what was
decided, why, and which alternative was rejected. Teachers can replay the
audit log step by step, resume any learner read-only from memory alone,
export the report and traces, and see cohort patterns on a dashboard with
no learner names. Traces are stored back into Meko as conversations with
reasoning and plan, the curriculum lives in the datapack knowledge base,
and the learning report is saved as a versioned artifact.

Why it scores: Meko use (30%) — one datapack, three agents,
context_search before every decision, consent-gated memory_promote,
conversation traces, knowledge base, artifact_put, live-verified on Meko
Cloud. Impact (25%) — new learners skip known dead ends; teachers get
evidence, not surveillance; runs offline in any classroom. Technical (20%)
— zero dependencies, 13 tests, tamper-evident replayable traces, graceful
optional-LLM fallback. Innovation (15%) — shared memory as governed
teaching evidence with privacy by construction. Presentation (10%) —
animated agent feed, memory graph, mastery and token charts,
spaced-repetition queue, trace replay, live 12-learner cohort re-run.

Measured on a reproducible synthetic benchmark (12 learners, max 3
sessions each): no-memory tutor 4/12 understood in 28 sessions with 16
repeated failed hints; StudyTrace 12/12 in 14 sessions with 0 repeats and
88% fewer context tokens in the final session. Synthetic on purpose: it
proves the memory loop changes behaviour, not real-world learning gains.

Optional live tutor phrasing via any OpenAI-compatible endpoint is
supported and off by default; the demo is fully free and deterministic
without it.

**Tech:** Python standard library only (zero dependencies), Meko Cloud over
MCP (context_search, memory_add/search/promote, conversation traces,
knowledge base, artifact_put), YugabyteDB-backed datapack, vanilla JS + SVG
UI, MIT license.

**Links to fill at submission:** demo video (<5 min), GitHub repo:
https://github.com/Yiwen115/studytrace-contextcon, docs/BENCHMARK.md.
