import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import skill_eval_summary as gate  # noqa: E402


def report(score=85.0, status="passed", critical=0, high=0):
    return {
        "overall_status": status,
        "severity_counts": {"critical": critical, "high": high, "medium": 3},
        "results": [{"quality": {}}, {"quality": {"overall_score": score, "grade": "B"}}],
    }


class GateTest(unittest.TestCase):
    def run_gate(self, reports, min_score=80):
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in reports.items():
                folder = pathlib.Path(tmp, name)
                folder.mkdir()
                if data is not None:
                    (folder / "skillevaluator-tier1.json").write_text(json.dumps(data))
            return gate.evaluate(tmp, min_score)

    def test_passes_at_threshold(self):
        markdown, failed = self.run_gate({"a": report(80), "b": report(85)})
        self.assertEqual(failed, [])
        self.assertIn("| `a` | ✅", markdown)

    def test_fails_below_threshold(self):
        markdown, failed = self.run_gate({"a": report(79.5), "b": report(90)})
        self.assertEqual(failed, ["a"])
        self.assertIn("quality 79.5 < 80", markdown)

    def test_fails_on_critical_or_high(self):
        _, failed = self.run_gate({"c": report(critical=1), "h": report(high=2), "ok": report()})
        self.assertEqual(failed, ["c", "h"])

    def test_fails_when_tier1_not_passed(self):
        _, failed = self.run_gate({"a": report(status="incomplete")})
        self.assertEqual(failed, ["a"])

    def test_fails_without_report_or_score(self):
        no_score = report()
        no_score["results"] = []
        _, failed = self.run_gate({"missing": None, "noscore": no_score})
        self.assertEqual(failed, ["missing", "noscore"])

    def test_exit_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp, "a")
            folder.mkdir()
            (folder / "skillevaluator-tier1.json").write_text(json.dumps(report(70)))
            self.assertEqual(gate.main([tmp, "--min-score", "80"]), 1)
            self.assertEqual(gate.main([tmp, "--min-score", "70"]), 0)


if __name__ == "__main__":
    unittest.main()
