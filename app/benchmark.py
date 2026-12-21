"""Reproducible benchmark: memory tutor vs no-memory tutor.

12 synthetic learners, each with one teaching strategy that actually works
for them (4 analogy / 5 visual counterexample / 3 socratic). Both arms get
at most 3 sessions per learner. The no-memory arm always repeats the
analogy hint. The StudyTrace arm remembers failures, promotes anonymised
patterns after each learner (consent assumed in simulation), and reuses
cohort evidence for new learners.

Synthetic and deterministic on purpose: it proves the memory loop changes
behaviour, it does not claim real-world learning gains.

Run: python3 app/benchmark.py   (writes docs/BENCHMARK.md + data/benchmark.json)
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from studytrace import CONCEPT, LocalMemory, StudyTrace

ROOT = Path(__file__).resolve().parent.parent
LEARNERS = ([f"learner-{i:02d}" for i in range(12)],
            ["analogy"] * 4 + ["visual_counterexample"] * 5 + ["socratic"] * 3)


def run() -> dict:
    names, effective = LEARNERS
    # Baseline: no memory, always the same hint.
    base_sessions = base_repeats = base_success = 0
    base_detail = []
    for eff in effective:
        tried = []
        for _ in range(3):
            base_sessions += 1
            if "analogy" in tried:
                base_repeats += 1
            tried.append("analogy")
            if eff == "analogy":
                base_success += 1
                break
        base_detail.append({"effective_strategy": eff,
                            "understood": eff == "analogy"})
    # StudyTrace arm.
    with tempfile.TemporaryDirectory() as tmp:
        app = StudyTrace(LocalMemory(Path(tmp) / "m.json"))
        st_sessions = st_repeats = st_success = 0
        last_metrics = {}
        st_detail = []
        for name, eff in zip(names, effective):
            tried = []
            for _ in range(3):
                # Peek at the strategy the tutor will pick by running the
                # session with the feedback that strategy would produce.
                # Two-pass: first discover strategy via a probe is wasteful,
                # so instead infer from memory state the same way the tutor
                # does, then run once with the true feedback.
                failed = {r["strategy"] for r in
                          app._learner_memories(name, "strategy_failed", CONCEPT)}
                shared_failed = {r["strategy"] for r in app._shared_patterns(CONCEPT)
                                 if r.get("outcome") == "failed"}
                order = ["analogy", "visual_counterexample", "socratic"]
                strategy = next((s for s in order
                                 if s not in failed | shared_failed), order[-1])
                feedback = "understood" if strategy == eff else "still_confused"
                result = app.run_session(name, "causes", feedback)
                assert result["strategy"] == strategy
                st_sessions += 1
                if strategy in tried:
                    st_repeats += 1
                tried.append(strategy)
                last_metrics = result["metrics"]
                if feedback == "understood":
                    st_success += 1
                    break
            st_detail.append({"learner": name, "effective_strategy": eff,
                              "sessions": len(tried),
                              "strategies_tried": tried,
                              "understood": feedback == "understood"})
            app.promote_pattern(name, CONCEPT)
        chain = app.verify_chain()
    return {
        "learners": 12, "max_sessions_each": 3,
        "no_memory_tutor": {"success": f"{base_success}/12",
                            "total_sessions": base_sessions,
                            "repeated_failed_hints": base_repeats},
        "studytrace": {"success": f"{st_success}/12",
                       "total_sessions": st_sessions,
                       "repeated_failed_hints": st_repeats,
                       "token_savings_pct_last_session":
                           last_metrics.get("token_savings_pct"),
                       "trace_chain_valid": chain["valid"],
                       "traces": chain["traces"]},
        "learner_detail": {"no_memory_tutor": base_detail,
                           "studytrace": st_detail},
    }


if __name__ == "__main__":
    result = run()
    (ROOT / "data" / "benchmark.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8")
    b, s = result["no_memory_tutor"], result["studytrace"]
    md = f"""# Benchmark (synthetic, reproducible)

12 synthetic learners, one effective teaching strategy each
(4 analogy / 5 visual counterexample / 3 socratic), max 3 sessions each.
Reproduce with `python3 app/benchmark.py`. This proves the memory loop
changes behaviour; it is not a claim about real-world learning gains.

| Arm | Learners who understood | Total sessions | Repeated failed hints |
|---|---|---:|---:|
| No-memory tutor (always analogy) | {b['success']} | {b['total_sessions']} | {b['repeated_failed_hints']} |
| StudyTrace (shared memory) | {s['success']} | {s['total_sessions']} | {s['repeated_failed_hints']} |

- Token savings in the final session vs stuffing all history into the
  prompt: **{s['token_savings_pct_last_session']}%** (retrieved slice only).
- Decision-trace hash chain valid: **{s['trace_chain_valid']}**
  ({s['traces']} traces, tamper-evident).
"""
    (ROOT / "docs" / "BENCHMARK.md").write_text(md, encoding="utf-8")
    print(md)
