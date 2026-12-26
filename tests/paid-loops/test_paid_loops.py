"""Runs the example loop in instructions/paid-loops.md against fake paid APIs."""
import contextlib
import io
import pathlib
import re
import tempfile
import unittest

DOC = pathlib.Path(__file__).resolve().parents[2] / "instructions" / "paid-loops.md"


def example():
    code = re.search(r"```python\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S).group(1)
    names = {"__name__": "example"}  # keeps the __main__ block from running
    exec(compile(code, str(DOC), "exec"), names)
    return names


class PaidLoopsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = str(pathlib.Path(self.tmp.name) / "ledger.jsonl")
        self.ex = example()
        self.sent = []

    def run_loop(self, items, api, go=True):
        def call(item):
            self.sent.append(item)
            return api(item)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            result = self.ex["run"](items, call, ledger=self.ledger, go=go)
        self.output = out.getvalue()
        return result

    def always_fails(self, item):
        raise RuntimeError("job failed")

    def test_dry_run_sends_nothing(self):
        self.assertEqual(self.run_loop(range(400), str, go=False), "dry run")
        self.assertEqual(self.sent, [])
        self.assertIn("400 to send", self.output)
        self.assertFalse(pathlib.Path(self.ledger).exists())

    def test_finished_items_are_never_paid_for_twice(self):
        self.assertEqual(self.run_loop(["a", "b"], str.upper), "finished")
        self.assertEqual(self.run_loop(["a", "b", "c"], str.upper), "finished")
        self.assertEqual(self.sent, ["a", "b", "c"])

    def test_stops_at_the_call_limit(self):
        limit = self.ex["MAX_CALLS"]
        self.assertEqual(self.run_loop(range(limit + 50), str), "call limit")
        self.assertEqual(len(self.sent), limit)
        self.assertIn("25 calls, 25 done, 0 failed", self.output)

    def test_item_that_always_fails_is_given_up_on(self):
        for _ in range(10):
            self.run_loop(["bad"], self.always_fails)
        self.assertEqual(len(self.sent), self.ex["MAX_ATTEMPTS"])
        self.assertIn("given up on: ['bad']", self.output)

    def test_stops_after_failures_in_a_row(self):
        self.assertEqual(self.run_loop(range(100), self.always_fails), "too many failures in a row")
        self.assertEqual(len(self.sent), 3)

    def test_refused_account_stops_the_run(self):
        def api(item):
            if item == 5:
                raise self.ex["AccountRefused"]("no balance")
            return item
        self.assertEqual(self.run_loop(range(34), api), "account refused")
        self.assertEqual(self.sent, [0, 1, 2, 3, 4, 5])
        # a refusal isn't the item's fault, so it never uses up its attempts
        for _ in range(4):
            self.run_loop(range(34), api)
        self.assertEqual(self.run_loop(range(34), str), "finished")
        self.assertEqual(sorted(set(self.sent)), list(range(34)))

    def test_crash_during_a_call_still_counts(self):
        def crash(item):
            raise KeyboardInterrupt
        for _ in range(3):
            with self.assertRaises(KeyboardInterrupt):
                self.run_loop(["x"], crash)
        self.assertEqual(self.run_loop(["x"], str), "finished")
        self.assertEqual(len(self.sent), 3)


if __name__ == "__main__":
    unittest.main()
