# StudyTrace demo video — narration script

Rebuilt 2026-12-23: first-30-seconds hook leads with the benchmark numbers (12/12, 0 repeats, 88% fewer tokens), Mia types her own answer on screen, four concepts and trace replay mentioned. English narration, burned-in subtitles, 1920×1080, 30fps, under 5:00.

Honesty note: the recording runs the offline demo backend and the badge says so (`memory backend: local (offline demo)`) in every segment; the closing segment states this and gives live Meko datapack counts re-verified 2026-12-23 via `datapack_describe` (2 memories, 1 collective, 2 learnings, 1 knowledge file, 6 chunks). All on-screen data comes from running the app API end to end with typed free-text answers; headless-browser screenshots were unavailable, so the real UI is re-rendered as a scrolling page in a browser frame with a visible cursor (hover/press/click ripples, typing, dropdown, smooth scrolling, animated feed/bars/graph/counters, address-bar navigation to the repo). Every frame rendered at 30fps.

## Title + hook (numbers first)

Twelve of twelve learners understood. Zero repeated failed hints. Eighty eight percent fewer context tokens. A tutor with no memory: four of twelve, sixteen repeats. That gap is shared memory. AI tutors forget, repeat the hint that already failed, and no teacher can audit why. StudyTrace fixes this: three agents, Diagnostic, Tutor, and Planner, share one governed Meko datapack, and every decision answers one question: why did the agent do that?

## Mia session 1 — typed answer, analogy fails

Meet Mia. She types her own answer: ice cream causes drowning because both go up together. The Diagnostic Agent reads her words, shows the cues it matched, and flags the real problem: a correlation as causation misconception. With no memory yet, the Tutor tries its default analogy: umbrellas and wet streets appear together, but umbrellas do not cause rain. Mia is still confused. That failure is written into memory, mastery drops to twenty five percent, review is set for tomorrow.

## Mia session 2 — strategy switch

Session two. Before teaching, the Tutor retrieves memory and finds the failed analogy, so it refuses to repeat it. It switches to a visual counterexample: plot both series against temperature, hold temperature fixed, and the link disappears. Hot weather drives both. Mia understands, mastery rises to sixty percent, and the retrieved slice used eighty four percent fewer tokens than stuffing all history into the prompt. The agents did not get smarter. They remembered.

## Consent-gated promotion + Leo

Now sharing, the part most systems get wrong. Mia's private memory stays private; names live only on the left. Only with her consent does StudyTrace promote an anonymised pattern to shared memory: analogy failed, visual counterexample worked. Then Leo arrives, a brand new learner with no history. The Tutor reads the shared pattern, skips the dead end on day one, and Leo reaches sixty five percent mastery in one session. One learner's experience becomes every learner's advantage, without exposing anyone.

## Memory graph

This is the memory graph, live from the datapack. Learners, misconceptions, teaching strategies, and collective memory. Red edges failed. Green edges worked. The dashed teal edge is the anonymised pattern, promoted with consent, flowing into shared memory for the next learner and the next agent. The shared memory is not chat logs. It is teaching evidence: which strategy fixed which misconception.

## Four concepts — heavier objects fall faster

Four misconceptions ship in the same loop. Watch the second: heavier objects fall faster. A bowling ball and a tennis ball, dropped together. The analogy fails, the failure is remembered, scoped to this concept so evidence never leaks across topics. The Tutor switches to the Apollo fifteen hammer and feather drop: on the airless Moon, they land in the same frame. Mia understands, and the pattern is promoted too. Same loop, new topic.

## Teacher dashboard

Teachers get a dashboard over the same evidence, with no learner names. Per concept: which strategy failed, which worked, how many learners were helped, how many patterns were shared. Correlation versus causation: analogy failed once, visual counterexample helped two learners. Heavier falls faster: the same pattern, independently confirmed. Cohort-level teaching evidence from governed memory, not surveillance of individual students.

## Decision trace + replay

Every step shows its work. The trace timeline records what each agent retrieved, decided, why, and which alternative it rejected. Repeating the failed analogy was explicitly rejected. Each trace commits to the previous one with a hash, so the audit log is tamper evident and replayable step by step: fifteen traces from this demo, chain verified clean. Why did the agent do that? Answerable in under two minutes.

## Live cohort benchmark

Does the loop change behaviour? One click re-runs twelve synthetic learners live against both tutors. Watch them light up: every StudyTrace learner understands, most in one session, as shared patterns accumulate. Final counters: twelve of twelve, versus four of twelve with no memory. Zero repeated failed hints, versus sixteen. Fourteen sessions, versus twenty eight. Eighty eight percent fewer context tokens in the final session.

## Live Meko proof + repo

This recording runs the offline demo backend, shown honestly in the badge, so judges can run it anywhere. The same code runs against the live Meko Cloud datapack, studytrace contextcon, verified today: conversations, memory, context search, promotion, knowledge base upload, and a report artifact. It holds two memories, one collective memory, two learnings, and six indexed knowledge chunks. Teachers can replay any trace, resume any learner, and export the report. StudyTrace: agents that remember how you learn, and can show their work. Open source at github dot com slash Yiwen115 slash studytrace dash contextcon.
