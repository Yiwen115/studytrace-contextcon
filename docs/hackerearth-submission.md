# HackerEarth submission copy (paste-ready)

**Title:** StudyTrace — Agents That Remember How You Learn

**Tagline:** Three learning agents share one governed Meko memory, so the
tutor never repeats a failed hint and every decision can show its work.

**Theme:** 07 · Show Your Work (Best Auditability)

**Description:**
AI tutors forget. Every session starts from zero, the tutor repeats the
exact hint that already failed, and nobody can answer "why did the agent
teach it that way?"

StudyTrace is a multi-agent learning system built on one Meko datapack.
A Diagnostic Agent detects the misconception behind a wrong answer. A
Tutor Agent retrieves what worked and what failed — for this learner and,
as anonymised cohort patterns, for everyone — before choosing a teaching
strategy. A Planner Agent updates mastery and schedules spaced review
from the recorded outcome. With learner consent, only de-identified
teaching evidence (concept + strategy + outcome) is promoted from private
memory to shared collective memory, so a brand-new learner skips dead
ends the cohort already paid for, without any private history leaking.

Every decision is a hash-chained trace: what was retrieved, what was
decided, why, and which alternative was rejected — verifiable in the app
and stored back into Meko as conversations with reasoning and plan, plus
a versioned report artifact.

The demo covers two misconceptions (correlation vs causation; "heavier
objects fall faster"), with memory scoped per concept. The UI visualises
the whole loop: an animated agent activity feed, a memory graph
(learners → misconception → strategies → collective memory), mastery
bars, a live token-efficiency chart, the hash-chained trace timeline,
private vs shared memory panels, a teacher dashboard aggregating cohort
teaching evidence (no learner names), and a one-click live re-run of the
12-learner cohort benchmark.

Measured on a reproducible synthetic benchmark (12 learners, max 3
sessions each): the no-memory tutor gets 4/12 learners to understanding
in 28 sessions with 16 repeated failed hints; StudyTrace gets 12/12 in
14 sessions with 0 repeats, and sends 72% fewer context tokens than
prompt-stuffing the full history in the final session.

**Tech:** Python (standard library only), Meko Cloud over MCP
(context_search, memory_add/search/promote, conversation traces,
knowledge base, artifact_put), YugabyteDB-backed datapack.

**Links to fill at submission:** demo video (<5 min), GitHub repo: https://github.com/Yiwen115/studytrace-contextcon,
docs/BENCHMARK.md.
