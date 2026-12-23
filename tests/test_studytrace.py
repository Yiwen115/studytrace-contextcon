import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
from studytrace import LocalMemory, StudyTrace  # noqa: E402


class StudyTraceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = StudyTrace(LocalMemory(Path(self.tmp.name) / "m.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_tutor_never_repeats_failed_hint(self):
        first = self.app.run_session("Mia", "causes", "still_confused")
        self.assertEqual(first["strategy"], "analogy")
        second = self.app.run_session("Mia", "causes", "understood")
        self.assertEqual(second["strategy"], "visual_counterexample")
        self.assertIn("already failed", second["steps"][1]["why"])
        self.assertGreater(second["mastery"], first["mastery"])

    def test_new_learner_benefits_from_shared_pattern(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.app.run_session("Mia", "causes", "understood")
        promoted = self.app.promote_pattern("Mia")
        self.assertEqual(promoted["promoted"], 2)
        shared = [m for m in self.app.memory.all()
                  if m["visibility"] == "shared"]
        self.assertTrue(all(m["learner"] is None for m in shared))
        leo = self.app.run_session("Leo", "causes", "understood")
        self.assertEqual(leo["strategy"], "visual_counterexample")
        self.assertIn("shared cohort memory", leo["steps"][1]["why"])

    def test_trace_answers_why(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.assertEqual(len(self.app.traces), 3)
        for trace in self.app.traces:
            self.assertTrue(trace["why"])
            self.assertTrue(trace["rejected_alternative"])


    def test_hash_chain_detects_tampering(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.assertTrue(self.app.verify_chain()["valid"])
        self.app.traces[0]["decision"] = "tampered"
        self.assertFalse(self.app.verify_chain()["valid"])

    def test_second_concept_full_loop(self):
        first = self.app.run_session("Mia", "heavier_first",
                                     "still_confused", "heavier_falls_faster")
        self.assertEqual(first["strategy"], "analogy")
        self.assertTrue(first["misconception"])
        second = self.app.run_session("Mia", "heavier_first",
                                      "understood", "heavier_falls_faster")
        self.assertEqual(second["strategy"], "visual_counterexample")
        self.assertIn("Apollo", second["hint"])
        self.assertGreater(second["mastery"], first["mastery"])

    def test_concepts_do_not_leak_into_each_other(self):
        # Analogy failing on concept 1 must not block analogy on concept 2,
        # and shared patterns stay scoped to their concept.
        self.app.run_session("Mia", "causes", "still_confused")
        self.app.promote_pattern("Mia", "correlation_vs_causation")
        leo = self.app.run_session("Leo", "heavier_first",
                                   "still_confused", "heavier_falls_faster")
        self.assertEqual(leo["strategy"], "analogy")
        self.assertIn("No memory yet", leo["steps"][1]["why"])

    def test_promote_scoped_to_concept(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.app.run_session("Mia", "heavier_first", "still_confused",
                             "heavier_falls_faster")
        promoted = self.app.promote_pattern("Mia", "heavier_falls_faster")
        self.assertEqual(promoted["promoted"], 1)
        shared = [m for m in self.app.memory.all()
                  if m["visibility"] == "shared"]
        self.assertEqual(shared[0]["concept"], "heavier_falls_faster")
        self.assertIsNone(shared[0]["learner"])

    def test_cohort_patterns_teacher_view(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.app.run_session("Mia", "causes", "understood")
        self.app.promote_pattern("Mia")
        self.app.run_session("Leo", "causes", "understood")
        rows = {r["concept"]: r for r in self.app.cohort_patterns()}
        row = rows["correlation_vs_causation"]
        self.assertEqual(row["failed_strategy"], "Analogy first")
        self.assertEqual(row["effective_strategy"], "Visual counterexample")
        self.assertEqual(row["learners_helped"], 2)
        self.assertEqual(row["shared_patterns"], 2)
        self.assertNotIn("Mia", str(rows))  # no learner names leak



class FreeTextAndReplayTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = StudyTrace(LocalMemory(Path(self.tmp.name) / "m.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_parse_free_text_all_concepts(self):
        from studytrace import parse_free_text
        cases = [
            ("correlation_vs_causation",
             "Ice cream causes drowning, both rise together", True),
            ("correlation_vs_causation",
             "Hot weather is a confounder; correlation does not prove it",
             False),
            ("heavier_falls_faster",
             "The bowling ball lands first because it is heavier", True),
            ("heavier_falls_faster",
             "They land at the same time, gravity accelerates both", False),
            ("seasons_distance",
             "Summer is because Earth is closer to the Sun", True),
            ("seasons_distance",
             "Axial tilt changes how directly sunlight hits us", False),
            ("fractions_denominator",
             "1/8 is bigger because 8 is bigger than 4", True),
            ("fractions_denominator",
             "1/4 is bigger, fewer parts means larger pieces", False),
        ]
        for concept, text, misconception in cases:
            result = parse_free_text(concept, text)
            self.assertEqual(result["misconception"], misconception, text)
            self.assertTrue(result["matched_cues"], text)
        unclear = parse_free_text("correlation_vs_causation", "I am not sure")
        self.assertEqual(unclear["classification"], "unclear")
        self.assertIsNone(unclear["answer"])

    def test_free_text_session_and_strategy_switch(self):
        first = self.app.run_session(
            "Mia", "confounder", "still_confused",
            free_text="Ice cream causes drowning because both go up")
        self.assertTrue(first["misconception"])  # typed answer overrides
        self.assertEqual(first["diagnosis"]["classification"], "misconception")
        second = self.app.run_session(
            "Mia", "causes", "understood",
            free_text="Hot weather drives both, it is a confounder")
        self.assertFalse(second["misconception"])
        self.assertEqual(second["strategy"], "visual_counterexample")
        private = [m for m in self.app.memory.all()
                   if m["visibility"] == "private"]
        self.assertTrue(any(m.get("learner_answer") for m in private))

    def test_promote_is_idempotent(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.assertEqual(self.app.promote_pattern("Mia")["promoted"], 1)
        self.assertEqual(self.app.promote_pattern("Mia")["promoted"], 0)

    def test_replay_resume_review_and_export(self):
        self.app.run_session("Mia", "causes", "still_confused")
        self.app.run_session("Mia", "causes", "understood")
        replay = self.app.replay(upto=3)
        self.assertEqual(replay["step"], 3)
        self.assertTrue(replay["valid"])
        self.assertTrue(replay["memories_used"])
        resume = self.app.resume("Mia")
        self.assertTrue(resume["known_learner"])
        self.assertEqual(resume["failed_strategies"], ["analogy"])
        self.assertEqual(resume["next_strategy"], "visual_counterexample")
        queue = self.app.review_queue()
        self.assertEqual(len(queue), 1)
        self.assertTrue(queue[0]["review_date"])
        export = self.app.learner_export("Mia")
        self.assertTrue(export["private_memories"])
        self.assertTrue(all(m["learner"] == "Mia"
                            for m in export["private_memories"]))

    def test_optional_llm_phrasing_and_fallback(self):
        class FakeLLM:
            model = "fake-model"
            def phrase(self, *args):
                return "A warmer rephrasing of the same hint."
        app = StudyTrace(LocalMemory(Path(self.tmp.name) / "llm.json"),
                         llm=FakeLLM())
        result = app.run_session("Mia", "causes", "still_confused")
        self.assertIn("warmer rephrasing", result["hint"])
        self.assertIn("optional LLM", result["hint_source"])

        class BrokenLLM:
            model = "broken"
            def phrase(self, *args):
                return None
        app2 = StudyTrace(LocalMemory(Path(self.tmp.name) / "llm2.json"),
                          llm=BrokenLLM())
        result2 = app2.run_session("Mia", "causes", "still_confused")
        self.assertIn("umbrellas", result2["hint"])  # built-in fallback
        self.assertIn("fell back", result2["hint_source"])


if __name__ == "__main__":
    unittest.main()
