# Benchmark (synthetic, reproducible)

12 synthetic learners, one effective teaching strategy each
(4 analogy / 5 visual counterexample / 3 socratic), max 3 sessions each.
Reproduce with `python3 app/benchmark.py`. This proves the memory loop
changes behaviour; it is not a claim about real-world learning gains.

| Arm | Learners who understood | Total sessions | Repeated failed hints |
|---|---|---:|---:|
| No-memory tutor (always analogy) | 4/12 | 28 | 16 |
| StudyTrace (shared memory) | 12/12 | 14 | 0 |

- Token savings in the final session vs stuffing all history into the
  prompt: **72%** (retrieved slice only).
- Decision-trace hash chain valid: **True**
  (42 traces, tamper-evident).
