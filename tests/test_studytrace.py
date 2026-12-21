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


if __name__ == "__main__":
    unittest.main()
