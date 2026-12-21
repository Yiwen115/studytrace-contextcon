"""StudyTrace core: three learning agents sharing one governed memory.

Agents
------
1. Diagnostic Agent - detects the learner's misconception.
2. Tutor Agent      - picks a teaching strategy, avoiding ones that failed.
3. Planner Agent    - updates mastery and schedules spaced review.

Every decision records a trace: what was retrieved, what was decided, why,
and which alternative was rejected. That trace is the audit story
(ContextCon theme 07, "Show Your Work").

Memory backends
---------------
- LocalMemory: JSON file, zero setup, used for offline judging/demo.
- MekoMemory:  Meko Cloud datapack over MCP (context_search, memory_add,
  conversation traces, artifact_put). Enabled when MEKO_API_KEY and
  MEKO_DATAPACK_ID are set. Private learner memories stay private; only an
  anonymised misconception pattern is promoted to shared/collective memory,
  and only when the learner consents.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from meko_client import MekoClient, extract_texts, find_first

MEMORY_PREFIX = "STUDYTRACE_MEMORY "
# Order the tutor tries strategies in, before memory says otherwise.
STRATEGY_ORDER = ["analogy", "visual_counterexample", "socratic"]

CONCEPTS: dict[str, dict[str, Any]] = {
    "correlation_vs_causation": {
        "label": "Correlation vs causation",
        "question": "Ice-cream sales and drowning incidents rise together. "
                    "Does ice cream cause drowning?",
        "misconception_label": "correlation-as-causation",
        "answers": {"causes": True, "confounder": False},
        "diagnosis_wrong": "Learner said ice-cream sales cause drowning: "
                           "correlation-as-causation misconception.",
        "diagnosis_right": "Learner correctly identified a confounder "
                           "(hot weather).",
        "tutor_prompt": "Please explain correlation vs causation.",
        "strategies": {
            "analogy": {
                "label": "Analogy first",
                "hint": "Think of umbrellas and wet streets: they appear "
                        "together, but umbrellas do not cause rain. What "
                        "third factor could explain both ice-cream sales "
                        "and drowning incidents?",
            },
            "visual_counterexample": {
                "label": "Visual counterexample",
                "hint": "Plot both series against temperature. When "
                        "temperature is held fixed, the ice-cream/drowning "
                        "link disappears - a confounder (hot weather) "
                        "drives both. Correlation alone never proves "
                        "causation.",
            },
            "socratic": {
                "label": "Socratic questioning",
                "hint": "If ice cream caused drowning, what would happen "
                        "in winter when sales drop but pools are closed? "
                        "What else changes with the season?",
            },
        },
    },
    "heavier_falls_faster": {
        "label": "Heavier objects fall faster?",
        "question": "A bowling ball and a tennis ball are dropped from "
                    "the same height. Does the heavier ball land first?",
        "misconception_label": "heavier-falls-faster",
        "answers": {"heavier_first": True, "same_time": False},
        "diagnosis_wrong": "Learner said the heavier ball lands first: "
                           "heavier-falls-faster misconception.",
        "diagnosis_right": "Learner correctly said both land together "
                           "(ignoring air resistance).",
        "tutor_prompt": "Please explain why objects fall at the same rate.",
        "strategies": {
            "analogy": {
                "label": "Analogy first",
                "hint": "Think of two identical parachutes, one carrying a "
                        "brick and one carrying two bricks side by side. "
                        "Does doubling the load double the falling speed - "
                        "or does each brick still fall like one brick?",
            },
            "visual_counterexample": {
                "label": "Visual counterexample",
                "hint": "Watch the Apollo 15 hammer-and-feather drop frame "
                        "by frame: on the airless Moon they hit the ground "
                        "in the same frame. In a vacuum tube on Earth, a "
                        "coin and a feather do the same. Mass is not what "
                        "sets the fall rate - gravity accelerates both "
                        "equally; air resistance is the confounder.",
            },
            "socratic": {
                "label": "Socratic questioning",
                "hint": "Tie the heavy ball and the light ball together. "
                        "Is the bundle heavier, so it should fall faster - "
                        "or does the light ball hold the heavy one back, "
                        "so it falls slower? It cannot be both. What "
                        "assumption breaks?",
            },
        },
    },
}
CONCEPT = "correlation_vs_causation"
STRATEGIES = CONCEPTS[CONCEPT]["strategies"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def approx_tokens(text: str) -> int:
    return max(1, round(len(text.split()) * 1.3))


class LocalMemory:
    """Keyword-scored JSON memory with the same interface as MekoMemory."""

    name = "local (offline demo)"

    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.records: list[dict[str, Any]] = []
        if path.exists():
            self.records = json.loads(path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.records, ensure_ascii=False, indent=2),
                             encoding="utf-8")

    def add(self, record: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            self.records.append(record)
            self._save()
        return record

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        words = set(re.findall(r"[a-z0-9_]+", query.lower()))
        scored = []
        for r in self.records:
            hay = json.dumps(r, ensure_ascii=False).lower()
            score = sum(1 for w in words if w in hay)
            if score:
                scored.append((score, r))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [r for _, r in scored[:limit]]

    def all(self) -> list[dict[str, Any]]:
        return list(self.records)

    def reset(self) -> None:
        with self._lock:
            self.records = []
            self._save()

    def trace_conversation(self, agent_id: str, session_id: str,
                           user_text: str, agent_text: str,
                           reasoning: str, plan: list[str]) -> None:
        return None  # traces already live in the record stream locally

    def put_artifact(self, filename: str, markdown: str) -> str:
        return "local-only (set MEKO_API_KEY to store in Meko)"


class MekoMemory:
    """Meko Cloud backend. Records are stored as JSON-tagged memories so the
    structured fields survive semantic retrieval."""

    name = "Meko Cloud datapack"

    def __init__(self, client: MekoClient, promote_shared: bool = False):
        self.client = client
        self.promote_shared = promote_shared
        self._cache: list[dict[str, Any]] = []
        self._conversations: dict[str, str] = {}

    def _conversation_for(self, agent_id: str, session_id: str) -> str:
        """Meko requires conversation_id on (almost) every tool call, and a
        conversation belongs to the agent that created it, so each agent
        gets its own conversation per session."""
        key = f"{agent_id}:{session_id}"
        if key not in self._conversations:
            result = self.client.call_tool("conversation_create", {
                "agent_id": agent_id, "session_id": key,
                "title": f"StudyTrace {session_id} ({agent_id})"})
            conv_id = find_first(result, {"conversation_id", "id"})
            if not conv_id:
                raise RuntimeError(f"conversation_create returned no id: {result}")
            self._conversations[key] = str(conv_id)
        return self._conversations[key]

    def add(self, record: dict[str, Any]) -> dict[str, Any]:
        text = MEMORY_PREFIX + json.dumps(record, ensure_ascii=False)
        result = self.client.call_tool("memory_add", {
            "text": text,
            "agent_id": record["agent"],
            "conversation_id": self._conversation_for(
                record["agent"], "studytrace-main"),
            "metadata": {"kind": record["kind"], "concept": record.get("concept", CONCEPT),
                         "visibility": record["visibility"]},
        })
        record["meko_memory_id"] = find_first(
            result, {"memory_id", "id", "memoryId"})
        self._cache.append(record)
        if (record["visibility"] == "shared" and self.promote_shared
                and record.get("meko_memory_id")):
            # One-way promotion into collective memory; only ever called for
            # anonymised patterns after learner consent (see promote_pattern).
            self.client.call_tool("memory_promote", {
                "memory_ids": [record["meko_memory_id"]],
                "agent_id": record["agent"],
                "conversation_id": self._conversation_for(
                    record["agent"], "studytrace-main"),
            })
        return record

    def search(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        result = self.client.call_tool("context_search", {
            "query": query, "agent_id": "tutor-agent", "limit": limit,
            "conversation_id": self._conversation_for(
                "tutor-agent", "studytrace-main")})
        found: list[dict[str, Any]] = []
        for text in extract_texts(result):
            for match in re.findall(r"STUDYTRACE_MEMORY (\{.*?\})(?=\n|$)", text):
                try:
                    found.append(json.loads(match))
                except json.JSONDecodeError:
                    continue
        # Merge with this process's writes so a just-written memory is
        # visible even before indexing catches up.
        seen = {r["id"] for r in found}
        words = set(re.findall(r"[a-z0-9_]+", query.lower()))
        for r in self._cache:
            if r["id"] not in seen and words & set(
                    re.findall(r"[a-z0-9_]+", json.dumps(r).lower())):
                found.append(r)
        return found[:limit]

    def all(self) -> list[dict[str, Any]]:
        return list(self._cache)

    def reset(self) -> None:
        # Never bulk-delete a user's datapack from a demo button.
        self._cache = []

    def trace_conversation(self, agent_id: str, session_id: str,
                           user_text: str, agent_text: str,
                           reasoning: str, plan: list[str]) -> None:
        conv_id = self._conversation_for(agent_id, session_id)
        self.client.call_tool("conversation_add_message", {
            "conversation_id": conv_id, "agent_id": agent_id,
            "input": user_text, "output": agent_text,
            "reasoning": reasoning, "plan": plan,
            "seed": f"{session_id}-{uuid.uuid4().hex[:12]}"})

    def put_artifact(self, filename: str, markdown: str) -> str:
        result = self.client.call_tool("artifact_put", {
            "filename": filename,
            "content_base64": base64.b64encode(markdown.encode()).decode(),
            "content_type": "text/markdown",
            "agent_id": "planner-agent",
            "conversation_id": self._conversation_for(
                "planner-agent", "studytrace-main")})
        digest = find_first(result, {"content_hash", "hash", "id"})
        return f"Meko artifact {digest}" if digest else "stored in Meko"


def make_memory(data_dir: Path):
    api_key = os.environ.get("MEKO_API_KEY", "").strip()
    datapack_id = os.environ.get("MEKO_DATAPACK_ID", "").strip()
    if api_key and datapack_id:
        client = MekoClient(api_key, datapack_id,
                            os.environ.get("MEKO_MCP_URL",
                                           "https://mcp.mekodata.ai/mcp"))
        return MekoMemory(client,
                          promote_shared=os.environ.get(
                              "STUDYTRACE_PROMOTE", "") == "1")
    return LocalMemory(data_dir / "memory.json")


class StudyTrace:
    def __init__(self, memory):
        self.memory = memory
        self.traces: list[dict[str, Any]] = []
        self.mastery: dict[str, dict[str, float]] = {}  # learner -> concept -> score

    # -- helpers ---------------------------------------------------------
    def _record(self, agent: str, kind: str, learner: str | None,
                text: str, visibility: str = "private",
                concept: str = CONCEPT, **fields: Any) -> dict[str, Any]:
        record = {"id": uuid.uuid4().hex[:10], "agent": agent, "kind": kind,
                  "learner": learner, "concept": concept, "text": text,
                  "visibility": visibility, "created_at": now_iso(), **fields}
        return self.memory.add(record)

    def _trace(self, agent: str, decision: str, why: str,
               retrieved: list[dict[str, Any]], rejected: str) -> dict[str, Any]:
        prev = self.traces[-1]["hash"] if self.traces else "GENESIS"
        trace = {"agent": agent, "decision": decision, "why": why,
                 "retrieved_memory_ids": [r["id"] for r in retrieved],
                 "rejected_alternative": rejected, "at": now_iso(),
                 "prev_hash": prev}
        trace["hash"] = hashlib.sha256(json.dumps(
            trace, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        self.traces.append(trace)
        return trace

    def verify_chain(self) -> dict[str, Any]:
        """Tamper-evident audit: recompute every trace hash in order."""
        prev = "GENESIS"
        for i, t in enumerate(self.traces):
            body = {k: v for k, v in t.items() if k != "hash"}
            digest = hashlib.sha256(json.dumps(
                body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if t.get("prev_hash") != prev or digest != t.get("hash"):
                return {"valid": False, "broken_at": i, "traces": len(self.traces)}
            prev = t["hash"]
        return {"valid": True, "traces": len(self.traces),
                "head": prev[:16] if self.traces else None}

    def _learner_memories(self, learner: str, kind: str,
                          concept: str = CONCEPT) -> list[dict[str, Any]]:
        hits = self.memory.search(f"{concept} {kind} {learner}", limit=20)
        return [r for r in hits
                if r.get("kind") == kind and r.get("learner") == learner
                and r.get("concept", CONCEPT) == concept]

    def _shared_patterns(self, concept: str = CONCEPT) -> list[dict[str, Any]]:
        hits = self.memory.search(f"{concept} shared_pattern", limit=20)
        return [r for r in hits if r.get("kind") == "shared_pattern"
                and r.get("concept", CONCEPT) == concept]

    # -- the three agents -------------------------------------------------
    def run_session(self, learner: str, answer: str, feedback: str,
                    concept: str = CONCEPT) -> dict[str, Any]:
        """One full loop: diagnose -> tutor (memory-aware) -> plan.

        answer:   a key of CONCEPTS[concept]["answers"] (True = misconception)
        feedback: 'still_confused' or 'understood' after the tutor's hint
        """
        spec = CONCEPTS[concept]
        strategies = spec["strategies"]
        session_id = f"{learner}-{uuid.uuid4().hex[:8]}"
        steps: list[dict[str, Any]] = []

        # 1) Diagnostic Agent
        misconception = bool(spec["answers"].get(answer, True))
        diag = self._record(
            "diagnostic-agent", "diagnosis", learner,
            spec["diagnosis_wrong"] if misconception
            else spec["diagnosis_right"],
            concept=concept, misconception=misconception)
        steps.append(self._trace(
            "Diagnostic Agent",
            f"Flagged {spec['misconception_label']} misconception"
            if misconception else "No misconception detected",
            "Answer choice maps to a known misconception pattern for "
            f"'{spec['label']}'.",
            [diag], "Treating it as a vocabulary slip"))
        self.memory.trace_conversation(
            "diagnostic-agent", session_id, f"Answer: {answer}",
            diag["text"], steps[-1]["why"], ["diagnose", "hand off to tutor"])

        # 2) Tutor Agent - the shared-memory moment
        failed = {r["strategy"] for r in self._learner_memories(
            learner, "strategy_failed", concept)}
        effective = {r["strategy"] for r in self._learner_memories(
            learner, "strategy_effective", concept)}
        shared = self._shared_patterns(concept)
        shared_failed = {r["strategy"] for r in shared
                         if r.get("outcome") == "failed"}
        shared_effective = {r["strategy"] for r in shared
                            if r.get("outcome") == "effective"}

        retrieved = (self._learner_memories(learner, "strategy_failed", concept)
                     + self._learner_memories(
                         learner, "strategy_effective", concept)
                     + shared)
        if effective:
            strategy = next(s for s in STRATEGY_ORDER if s in effective)
            why = (f"Memory says '{strategies[strategy]['label']}' already "
                   f"worked for {learner}; reuse it instead of starting over.")
        else:
            avoid = failed | shared_failed
            strategy = next((s for s in STRATEGY_ORDER if s not in avoid),
                            STRATEGY_ORDER[-1])
            if failed:
                why = (f"Memory says {sorted(failed)} already failed for "
                       f"{learner}; switching to "
                       f"'{strategies[strategy]['label']}' instead of "
                       "repeating the same hint.")
            elif shared_failed:
                why = (f"No history for {learner} yet, but shared cohort "
                       f"memory says {sorted(shared_failed)} usually fails "
                       f"on this misconception; starting with "
                       f"'{strategies[strategy]['label']}'.")
            else:
                why = "No memory yet; starting with the default strategy."
        hint = strategies[strategy]["hint"]
        steps.append(self._trace(
            "Tutor Agent", f"Used strategy: {strategies[strategy]['label']}",
            why, retrieved,
            f"Repeating {sorted(failed | shared_failed)}"
            if (failed or shared_failed) else "Giving the answer directly"))
        self.memory.trace_conversation(
            "tutor-agent", session_id, spec["tutor_prompt"],
            hint, why, ["retrieve shared memory", "choose strategy", "hint"])

        understood = feedback == "understood"
        outcome = self._record(
            "tutor-agent",
            "strategy_effective" if understood else "strategy_failed",
            learner,
            f"Strategy '{strategy}' "
            + ("worked" if understood else "did not work")
            + f" for {learner} on {concept}.",
            concept=concept, strategy=strategy)

        # 3) Planner Agent
        per_concept = self.mastery.setdefault(learner, {})
        before = per_concept.get(concept, 0.30)
        after = min(0.95, before + 0.35) if understood else max(0.10, before - 0.05)
        per_concept[concept] = after
        interval = 7 if after >= 0.8 else 3 if after >= 0.55 else 1
        review_date = (datetime.now(timezone.utc)
                       + timedelta(days=interval)).date().isoformat()
        plan = self._record(
            "planner-agent", "review_plan", learner,
            f"Mastery ({spec['label']}) {before:.2f} -> {after:.2f}; next "
            f"spaced review in {interval} day(s) on {review_date}.",
            concept=concept, mastery=after, review_date=review_date)
        steps.append(self._trace(
            "Planner Agent",
            f"Mastery {before:.0%} -> {after:.0%}; review on {review_date}",
            "Interval follows the mastery estimate, which is grounded in "
            "the tutor's recorded outcome, not a guess.",
            [outcome, plan], "Fixed daily review for everyone"))
        self.memory.trace_conversation(
            "planner-agent", session_id, f"Feedback: {feedback}",
            plan["text"], steps[-1]["why"], ["update mastery", "schedule review"])

        return {"learner": learner, "concept": concept,
                "concept_label": spec["label"], "session_id": session_id,
                "misconception": misconception, "strategy": strategy,
                "strategy_label": strategies[strategy]["label"],
                "hint": hint, "understood": understood,
                "mastery": after, "review_date": review_date,
                "steps": steps, "metrics": self.metrics(retrieved)}

    def promote_pattern(self, learner: str,
                        concept: str | None = None) -> dict[str, Any]:
        """Promote an anonymised pattern to shared memory (consent-gated
        in the UI). No learner identifier is stored in the shared record.
        With concept=None every concept the learner has evidence for is
        promoted."""
        promoted = []
        for cid in ([concept] if concept else list(CONCEPTS)):
            spec = CONCEPTS[cid]
            for kind, outcome in (("strategy_failed", "failed"),
                                  ("strategy_effective", "effective")):
                for r in self._learner_memories(learner, kind, cid):
                    promoted.append(self._record(
                        "tutor-agent", "shared_pattern", None,
                        f"On {cid}, strategy '{r['strategy']}' {outcome} "
                        f"for a learner with the "
                        f"{spec['misconception_label']} misconception. "
                        "(Anonymised cohort pattern.)",
                        visibility="shared", concept=cid,
                        strategy=r["strategy"], outcome=outcome))
        return {"promoted": len(promoted),
                "records": [p["id"] for p in promoted]}

    def cohort_patterns(self) -> list[dict[str, Any]]:
        """Teacher view: aggregate teaching evidence per concept.

        Counts come from recorded outcomes (private, for the teacher who
        owns the datapack) plus how many anonymised patterns have been
        promoted to collective memory. No learner names are returned.
        """
        rows = []
        records = self.memory.all()
        for cid, spec in CONCEPTS.items():
            failed: dict[str, int] = {}
            effective: dict[str, int] = {}
            helped: set[str] = set()
            for r in records:
                if r.get("concept", CONCEPT) != cid:
                    continue
                if r.get("kind") == "strategy_failed":
                    failed[r["strategy"]] = failed.get(r["strategy"], 0) + 1
                elif r.get("kind") == "strategy_effective":
                    effective[r["strategy"]] = \
                        effective.get(r["strategy"], 0) + 1
                    if r.get("learner"):
                        helped.add(r["learner"])
            shared = [r for r in records
                      if r.get("kind") == "shared_pattern"
                      and r.get("concept", CONCEPT) == cid]
            def top(counts: dict[str, int]) -> str | None:
                if not counts:
                    return None
                best = max(counts, key=lambda s: counts[s])
                return spec["strategies"][best]["label"]
            rows.append({
                "concept": cid, "concept_label": spec["label"],
                "misconception": spec["misconception_label"],
                "failed_strategy": top(failed),
                "failed_count": sum(failed.values()),
                "effective_strategy": top(effective),
                "effective_count": sum(effective.values()),
                "learners_helped": len(helped),
                "shared_patterns": len(shared),
            })
        return rows

    def metrics(self, retrieved: list[dict[str, Any]]) -> dict[str, Any]:
        history = json.dumps(self.memory.all(), ensure_ascii=False)
        slice_text = json.dumps(retrieved, ensure_ascii=False)
        baseline = approx_tokens(history) if history != "[]" else 0
        sent = approx_tokens(slice_text) if retrieved else 0
        savings = round(100 * (1 - sent / baseline)) if baseline and sent else 0
        return {"history_tokens_if_stuffed": baseline,
                "retrieved_slice_tokens": sent,
                "token_savings_pct": savings,
                "memories_total": len(self.memory.all()),
                "backend": self.memory.name}

    def report_markdown(self) -> str:
        lines = ["# StudyTrace learning report", "",
                 f"Generated {now_iso()} · backend: {self.memory.name}", "",
                 "## Mastery"]
        for learner, per_concept in sorted(self.mastery.items()):
            for cid, score in sorted(per_concept.items()):
                lines.append(f"- {learner} · {CONCEPTS[cid]['label']}: {score:.0%}")
        lines += ["", "## Cohort patterns (teacher view)"]
        for row in self.cohort_patterns():
            lines.append(
                f"- {row['concept_label']}: failed={row['failed_strategy']} "
                f"({row['failed_count']}), effective="
                f"{row['effective_strategy']} ({row['effective_count']}), "
                f"learners helped={row['learners_helped']}, "
                f"shared patterns={row['shared_patterns']}")
        lines += ["", "## Decision traces (why each agent did what it did)"]
        for t in self.traces:
            lines.append(f"- **{t['agent']}** - {t['decision']}. "
                         f"Why: {t['why']} "
                         f"(memories: {', '.join(t['retrieved_memory_ids']) or 'none'}; "
                         f"rejected: {t['rejected_alternative']})")
        chain = self.verify_chain()
        lines += ["", f"Trace chain valid: {chain['valid']} "
                  f"({chain['traces']} traces, head {chain.get('head')})",
                  "", "## Memories"]
        for r in self.memory.all():
            lines.append(f"- [{r['visibility']}] {r['agent']} / {r['kind']}: {r['text']}")
        return "\n".join(lines) + "\n"

    def state(self) -> dict[str, Any]:
        return {"backend": self.memory.name, "mastery": self.mastery,
                "memories": self.memory.all(), "traces": self.traces,
                "chain": self.verify_chain(), "metrics": self.metrics([]),
                "cohort": self.cohort_patterns(),
                "concepts": [{"id": cid, "label": spec["label"],
                              "question": spec["question"],
                              "misconception": spec["misconception_label"],
                              "answers": list(spec["answers"])}
                             for cid, spec in CONCEPTS.items()]}
