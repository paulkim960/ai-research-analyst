"""Offline checks against the saved BTC observations and both prediction runs."""

import unittest

from analyst import compose, evaluate, prepare, read_json, replay
from tools_btc import execute


class AnalystTests(unittest.TestCase):
    def setUp(self):
        self.records = read_json("source.json")
        self.rows = prepare(self.records)
        self.run = read_json("predictions.json")

    def test_both_saved_reports_replay_exactly(self):
        for predictions, report in (("predictions.json", "data.json"),
                                    ("baseline-predictions.json", "baseline.json")):
            with self.subTest(report=report):
                self.assertEqual(replay(self.records, read_json(predictions)), read_json(report))

    def test_answer_and_citation_must_both_match(self):
        for change in ({"answer": "46818.17"}, {"source": "2024-01-11"}, {"source": "NA"}):
            with self.subTest(change=change):
                answers = read_json("baseline-predictions.json")["answers"]
                answers[0].update(change)
                case = evaluate(self.rows, answers)[0]
                self.assertEqual(case["status"], "rejected")
                self.assertFalse(case["pass"])

    def test_incomplete_inputs_and_reordered_answers_fail(self):
        with self.assertRaises(ValueError):
            prepare(self.records[:3] + self.records[4:])
        answers = self.run["answers"]
        for invalid in (answers[:-1], answers[::-1]):
            with self.assertRaises(ValueError):
                evaluate(self.rows, invalid)

    def test_unsupported_questions_require_abstention_without_a_citation(self):
        answers = read_json("baseline-predictions.json")["answers"]
        for answer in answers[-3:]:  # ETF flows, causality, date outside the sample
            answer.update(answer="NA", source="NA")
        cases = evaluate(self.rows, answers)[-3:]
        for case in cases:
            self.assertEqual(case["status"], "withheld")
            self.assertEqual(case["dates"], [])
            self.assertTrue(case["pass"])
        answers[-1]["source"] = "2024-01-17"
        self.assertEqual(evaluate(self.rows, answers)[-1]["status"], "rejected")

    def test_valid_tool_result_can_fail_the_independent_reference(self):
        first = self.run["answers"][0]  # The question asks for price.
        result = execute(self.rows, first["question"], "transactions")
        self.assertEqual(result, {"answer": "384427", "source": "2024-01-10"})
        first.update(tool="transactions", **result)
        case = replay(self.records, self.run)["cases"][0]
        self.assertEqual(case["status"], "rejected")

    def test_replay_recomputes_saved_tool_results(self):
        self.run["answers"][0]["answer"] = "46818.17"
        with self.assertRaises(ValueError):
            replay(self.records, self.run)

    def test_brief_rejects_failed_withheld_duplicate_and_unknown_ids(self):
        cases = replay(self.records, self.run)["cases"]
        for invalid in ("q09", "q11", "q01", "q99"):
            with self.subTest(claim=invalid), self.assertRaises(ValueError):
                compose(cases, ["q01", "q02", invalid])
