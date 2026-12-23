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
import urllib.error
import urllib.request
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
        "example_answers": [
            "Ice cream causes drowning because both go up together.",
            "Hot weather drives both, so it is a confounder."],
        "misconception_cues": [
            r"ice.?cream (sales )?(causes?|leads? to|makes?)",
            r"causes? (people to )?drown", r"because (they|both) (rise|go up)",
            r"one causes the other", r"\bcausation\b.*\bproven\b"],
        "correct_cues": [
            r"confound", r"hot weather", r"temperature", r"third (factor|variable)",
            r"correlation (does not|doesn't|isn't|is not) (prove|mean|equal)",
            r"does ?n[o']t cause", r"both.*(summer|heat|weather)",
            r"common cause"],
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
        "example_answers": [
            "The bowling ball lands first because it is heavier.",
            "They land at the same time; gravity accelerates both equally."],
        "misconception_cues": [
            r"heavier.*(first|faster)", r"heavy.*(lands? first|falls? faster)",
            r"bowling ball.*first", r"more mass.*faster",
            r"weight makes it fall faster"],
        "correct_cues": [
            r"same time", r"land together", r"same rate",
            r"gravity accelerates both", r"air resistance",
            r"vacuum", r"apollo", r"mass does ?n[o']t matter"],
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
    "seasons_distance": {
        "label": "Seasons are caused by distance from the Sun?",
        "question": "Is it summer because Earth is closer to the Sun?",
        "misconception_label": "distance-causes-seasons",
        "answers": {"closer": True, "tilt": False},
        "diagnosis_wrong": "Learner said summer happens because Earth is "
                           "closer to the Sun: distance-causes-seasons "
                           "misconception.",
        "diagnosis_right": "Learner correctly identified axial tilt as "
                           "the cause of seasons.",
        "tutor_prompt": "Please explain what causes the seasons.",
        "example_answers": [
            "Summer happens because Earth is closer to the Sun.",
            "Axial tilt changes how directly sunlight hits each hemisphere."],
        "misconception_cues": [
            r"closer to the sun", r"distance.*(causes|makes).*season",
            r"nearer.*sun.*(hot|summer)"],
        "correct_cues": [
            r"axial tilt", r"tilt", r"angle of sunlight",
            r"direct(ly)? sunlight", r"hemisphere", r"opposite seasons"],
        "strategies": {
            "analogy": {"label": "Analogy first", "hint":
                "Shine a flashlight straight at a table, then tilt it: "
                "the same light spreads over a bigger patch and each spot "
                "gets less. Earth's tilt does the same with sunlight - "
                "what changes is the angle, not the distance."},
            "visual_counterexample": {"label": "Visual counterexample",
                "hint": "Earth is actually closest to the Sun in early "
                "January - northern winter. And when it is summer in "
                "Australia it is winter in Canada, at the same distance. "
                "Distance cannot explain opposite seasons; the 23.5 "
                "degree axial tilt can."},
            "socratic": {"label": "Socratic questioning", "hint":
                "If distance caused seasons, both hemispheres would have "
                "summer at once. They never do. What is different between "
                "the northern and southern hemisphere in July?"},
        },
    },
    "fractions_denominator": {
        "label": "Is 1/8 bigger than 1/4?",
        "question": "Which is bigger, 1/8 or 1/4 - or are they equal?",
        "misconception_label": "bigger-denominator-bigger-fraction",
        "answers": {"eighth_bigger": True, "quarter_bigger": False},
        "diagnosis_wrong": "Learner said 1/8 is bigger because 8 > 4: "
                           "bigger-denominator-bigger-fraction misconception.",
        "diagnosis_right": "Learner correctly said 1/4 is bigger because "
                           "the whole is split into fewer, larger parts.",
        "tutor_prompt": "Please explain comparing unit fractions.",
        "example_answers": [
            "1/8 is bigger because 8 is bigger than 4.",
            "1/4 is bigger; splitting into 4 gives larger pieces than 8."],
        "misconception_cues": [
            r"1/8.*(bigger|larger|greater)", r"eight.*bigger",
            r"8 is (bigger|larger) than 4"],
        "correct_cues": [
            r"1/4.*(bigger|larger|greater)", r"fewer.*(parts|pieces)",
            r"larger pieces", r"split into (4|four)",
            r"denominator.*(parts|pieces|split)"],
        "strategies": {
            "analogy": {"label": "Analogy first", "hint":
                "One pizza shared by 4 friends, or the same pizza shared "
                "by 8 friends: which slice would you rather get? The "
                "denominator is how many people share - more people, "
                "smaller slice."},
            "visual_counterexample": {"label": "Visual counterexample",
                "hint": "Draw two bars the same length. Shade 1 of 4 equal "
                "parts in the first and 1 of 8 in the second: the quarter "
                "shading is exactly twice as long. 1/4 = 2/8, so 1/4 is "
                "bigger even though 8 > 4."},
            "socratic": {"label": "Socratic questioning", "hint":
                "If 1/8 were bigger than 1/4, would 1/100 be bigger "
                "still? Keep splitting one cake among more and more "
                "people - what happens to your piece?"},
        },
    },
}
CONCEPT = "correlation_vs_causation"
STRATEGIES = CONCEPTS[CONCEPT]["strategies"]


def parse_free_text(concept: str, text: str) -> dict[str, Any]:
    """Classify a learner's typed answer with transparent cue matching.

    Deliberately inspectable (no black box): the matched cues are returned
    and written into the decision trace, so a teacher can see exactly why
    the Diagnostic Agent classified the answer the way it did. Answers with
    no clear cue are reported as "unclear" rather than guessed.
    """
    spec = CONCEPTS[concept]
    cleaned = " ".join(str(text or "").strip().lower().split())[:500]
    wrong_key, right_key = list(spec["answers"])
    def label(pat: str) -> str:
        """Human-readable cue label for traces/UI (never raw regex)."""
        text = pat.replace(r"\b", "").replace(".*", " … ")
        text = re.sub(r"\(\?:", "(", text)
        text = re.sub(r"\(([^)]*)\)\?", r"\1", text)
        text = text.replace("|", "/").replace("?", "").replace(".?", "-")
        text = text.replace("[o']", "o").replace("\\", "")
        text = text.replace("(", "").replace(")", "")
        return " ".join(text.split())

    wrong = [label(pat) for pat in spec["misconception_cues"]
             if re.search(pat, cleaned)]
    right = [label(pat) for pat in spec["correct_cues"]
             if re.search(pat, cleaned)]
    # Negated causation ("doesn't cause") is a correct cue even though it
    # also contains a misconception keyword; correct cues win ties.
    if right and len(right) >= len(wrong):
        return {"answer": right_key, "misconception": False,
                "classification": "correct", "matched_cues": right,
                "confidence": "high" if len(right) >= 2 else "medium"}
    if wrong:
        return {"answer": wrong_key, "misconception": True,
                "classification": "misconception", "matched_cues": wrong,
                "confidence": "high" if len(wrong) >= 2 else "medium"}
    return {"answer": None, "misconception": False,
            "classification": "unclear", "matched_cues": [],
            "confidence": "low"}


class OptionalLLM:
    """Optional OpenAI-compatible hint phrasing, OFF unless configured.

    StudyTrace never requires an LLM: memory, diagnosis, strategy choice
    and traces are deterministic and free to run. Judges who already have
    an OpenAI-compatible endpoint (local model, campus gateway, their own
    key) can set STUDYTRACE_LLM_BASE_URL / _API_KEY / _MODEL to get live
    tutor phrasing of the *same* memory-chosen strategy. Any failure
    silently falls back to the built-in hint.
    """

    def __init__(self, base_url: str, api_key: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model

    @classmethod
    def from_env(cls) -> "OptionalLLM | None":
        base = os.environ.get("STUDYTRACE_LLM_BASE_URL", "").strip()
        model = os.environ.get("STUDYTRACE_LLM_MODEL", "").strip()
        if not base or not model:
            return None
        return cls(base, os.environ.get("STUDYTRACE_LLM_API_KEY", "").strip(),
                   model)

    def phrase(self, concept_label: str, strategy_label: str,
               base_hint: str, learner_answer: str | None) -> str | None:
        prompt = (
            f"You are a tutor teaching '{concept_label}' using the "
            f"'{strategy_label}' strategy. Rephrase this hint in 2-3 warm, "
            f"concrete sentences. Keep the same strategy and facts; do not "
            f"give away a different method. Hint: {base_hint}")
        if learner_answer:
            prompt += f" The learner just wrote: {learner_answer!r}"
        body = json.dumps({"model": self.model, "temperature": 0.4,
                           "messages": [{"role": "user",
                                         "content": prompt}]}).encode()
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions", data=body, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                payload = json.loads(response.read().decode())
            text = payload["choices"][0]["message"]["content"].strip()
            return text[:1200] or None
        except (urllib.error.URLError, KeyError, IndexError, TypeError,
                ValueError, TimeoutError):
            return None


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
    def __init__(self, memory, llm: OptionalLLM | None = None):
        self.memory = memory
        self.llm = llm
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
                    concept: str = CONCEPT,
                    free_text: str | None = None) -> dict[str, Any]:
        """One full loop: diagnose -> tutor (memory-aware) -> plan.

        answer:    a key of CONCEPTS[concept]["answers"] (True = misconception)
        feedback:  'still_confused' or 'understood' after the tutor's hint
        free_text: the learner's typed answer; when given, the Diagnostic
                   Agent classifies it (see parse_free_text) and that
                   classification overrides `answer`.
        """
        spec = CONCEPTS[concept]
        diagnosis = None
        if free_text and str(free_text).strip():
            diagnosis = parse_free_text(concept, str(free_text))
            if diagnosis["answer"]:
                answer = diagnosis["answer"]
        strategies = spec["strategies"]
        session_id = f"{learner}-{uuid.uuid4().hex[:8]}"
        steps: list[dict[str, Any]] = []

        # 1) Diagnostic Agent
        misconception = bool(spec["answers"].get(answer, True))
        if diagnosis and diagnosis["classification"] == "unclear":
            misconception = False
            diag_text = ("Typed answer had no clear misconception or "
                         "correct-reasoning cue; teaching anyway and "
                         "recording the uncertainty instead of guessing.")
        else:
            diag_text = (spec["diagnosis_wrong"] if misconception
                         else spec["diagnosis_right"])
        diag = self._record(
            "diagnostic-agent", "diagnosis", learner, diag_text,
            concept=concept, misconception=misconception,
            learner_answer=(str(free_text)[:500] if free_text else None),
            classification=(diagnosis["classification"] if diagnosis
                            else "choice"),
            matched_cues=(diagnosis["matched_cues"] if diagnosis else []))
        if diagnosis:
            diag_why = (
                f"Typed answer classified '{diagnosis['classification']}' "
                f"({diagnosis['confidence']} confidence) by transparent "
                f"cue matching; matched cues: "
                f"{diagnosis['matched_cues'] or 'none'}.")
        else:
            diag_why = ("Answer choice maps to a known misconception "
                        f"pattern for '{spec['label']}'.")
        steps.append(self._trace(
            "Diagnostic Agent",
            f"Flagged {spec['misconception_label']} misconception"
            if misconception else
            ("Answer unclear - no cue matched"
             if diagnosis and diagnosis["classification"] == "unclear"
             else "No misconception detected"),
            diag_why, [diag], "Treating it as a vocabulary slip"))
        self.memory.trace_conversation(
            "diagnostic-agent", session_id,
            f"Answer: {free_text if free_text else answer}",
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
        hint_source = "built-in (deterministic, free)"
        if self.llm is not None:
            phrased = self.llm.phrase(
                spec["label"], strategies[strategy]["label"], hint,
                str(free_text)[:500] if free_text else None)
            if phrased:
                hint = phrased
                hint_source = f"optional LLM phrasing ({self.llm.model})"
            else:
                hint_source = ("built-in (optional LLM unreachable, "
                               "fell back automatically)")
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
            concept=concept, mastery=after, review_date=review_date,
            interval_days=interval)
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
                "hint": hint, "hint_source": hint_source,
                "learner_answer": (str(free_text)[:500]
                                   if free_text else None),
                "diagnosis": diagnosis,
                "understood": understood,
                "mastery": after, "review_date": review_date,
                "steps": steps, "metrics": self.metrics(retrieved)}

    def promote_pattern(self, learner: str,
                        concept: str | None = None) -> dict[str, Any]:
        """Promote an anonymised pattern to shared memory (consent-gated
        in the UI). No learner identifier is stored in the shared record.
        With concept=None every concept the learner has evidence for is
        promoted."""
        promoted = []
        existing = {(r.get("concept"), r.get("strategy"), r.get("outcome"))
                    for r in self._shared_patterns(concept)
                    } if concept else {
                    (r.get("concept"), r.get("strategy"), r.get("outcome"))
                    for cid in CONCEPTS
                    for r in self._shared_patterns(cid)}
        for cid in ([concept] if concept else list(CONCEPTS)):
            spec = CONCEPTS[cid]
            for kind, outcome in (("strategy_failed", "failed"),
                                  ("strategy_effective", "effective")):
                for r in self._learner_memories(learner, kind, cid):
                    key = (cid, r["strategy"], outcome)
                    if key in existing:
                        continue  # already shared; never duplicate patterns
                    existing.add(key)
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


    def review_queue(self) -> list[dict[str, Any]]:
        """Spaced-repetition queue: latest plan per learner x concept."""
        latest: dict[tuple[str, str], dict[str, Any]] = {}
        for r in self.memory.all():
            if r.get("kind") == "review_plan" and r.get("learner"):
                latest[(r["learner"], r.get("concept", CONCEPT))] = r
        rows = [{"learner": learner, "concept": cid,
                 "concept_label": CONCEPTS[cid]["label"],
                 "mastery": r.get("mastery"),
                 "interval_days": r.get("interval_days"),
                 "review_date": r.get("review_date")}
                for (learner, cid), r in latest.items()]
        return sorted(rows, key=lambda x: (x["review_date"] or "",
                                           x["learner"]))

    def replay(self, upto: int | None = None) -> dict[str, Any]:
        """Replay the decision trace up to step N (theme 07: replay).

        Returns the trace prefix, the memories those steps actually used,
        and whether the hash chain verifies up to that point - so a
        teacher can re-walk any decision exactly as it happened.
        """
        total = len(self.traces)
        n = total if upto is None else max(0, min(int(upto), total))
        prefix = self.traces[:n]
        used_ids = {mid for t in prefix
                    for mid in t["retrieved_memory_ids"]}
        prev, valid = "GENESIS", True
        for t in prefix:
            body = {k: v for k, v in t.items() if k != "hash"}
            digest = hashlib.sha256(json.dumps(
                body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            if t.get("prev_hash") != prev or digest != t.get("hash"):
                valid = False
                break
            prev = t["hash"]
        return {"step": n, "total_steps": total, "valid": valid,
                "traces": prefix,
                "memories_used": [m for m in self.memory.all()
                                  if m["id"] in used_ids]}

    def resume(self, learner: str,
               concept: str = CONCEPT) -> dict[str, Any]:
        """Resume where a learner left off, from memory alone.

        Read-only: writes nothing. This is what a returning session (or a
        different agent picking up the datapack) sees before teaching.
        """
        failed = sorted({r["strategy"] for r in self._learner_memories(
            learner, "strategy_failed", concept)})
        effective = sorted({r["strategy"] for r in self._learner_memories(
            learner, "strategy_effective", concept)})
        shared_failed = sorted({r["strategy"]
                                for r in self._shared_patterns(concept)
                                if r.get("outcome") == "failed"})
        avoid = set(failed) | set(shared_failed)
        if effective:
            nxt = next(s for s in STRATEGY_ORDER if s in effective)
        else:
            nxt = next((s for s in STRATEGY_ORDER if s not in avoid),
                       STRATEGY_ORDER[-1])
        queue = [q for q in self.review_queue()
                 if q["learner"] == learner and q["concept"] == concept]
        return {"learner": learner, "concept": concept,
                "mastery": self.mastery.get(learner, {}).get(concept),
                "failed_strategies": failed,
                "effective_strategies": effective,
                "shared_failed_strategies": shared_failed,
                "next_strategy": nxt,
                "next_strategy_label":
                    CONCEPTS[concept]["strategies"][nxt]["label"],
                "review": queue[0] if queue else None,
                "known_learner": bool(failed or effective or queue)}

    def learner_export(self, learner: str) -> dict[str, Any]:
        """Everything stored about one learner (data-portability view).
        Shared patterns are excluded: they contain no learner identifier
        by construction."""
        return {"learner": learner,
                "mastery": self.mastery.get(learner, {}),
                "private_memories": [m for m in self.memory.all()
                                     if m.get("learner") == learner],
                "review_queue": [q for q in self.review_queue()
                                 if q["learner"] == learner]}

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
        return {"backend": self.memory.name,
                "llm": ({"enabled": True, "model": self.llm.model}
                        if self.llm else {"enabled": False}),
                "mastery": self.mastery,
                "memories": self.memory.all(), "traces": self.traces,
                "chain": self.verify_chain(), "metrics": self.metrics([]),
                "cohort": self.cohort_patterns(),
                "review_queue": self.review_queue(),
                "concepts": [{"id": cid, "label": spec["label"],
                              "question": spec["question"],
                              "misconception": spec["misconception_label"],
                              "answers": list(spec["answers"]),
                              "example_answers": spec["example_answers"]}
                             for cid, spec in CONCEPTS.items()]}
