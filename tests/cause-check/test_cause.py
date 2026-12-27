import contextlib
import io
import json
import os
import pathlib
import sys
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "cause-check" / "scripts"))
import cause  # noqa: E402

PY = sys.executable
# Fails with "wrong total" only when the first argument is "round".
FOLLOWS = "import sys\nif sys.argv[1] == 'round': sys.exit('wrong total')\nprint('ok')\n"
# Fails every time, whatever the switch says.
ALWAYS = "import sys\nsys.exit('wrong total')\n"


class CauseTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)

    def script(self, text, name="repro.py"):
        path = self.root / name
        path.write_text(text)
        return str(path)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cause.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def trial(self, text, *options, values=("round", "exact")):
        code, out, err = self.run_main(
            "trial", f"--with={values[0]}", f"--without={values[1]}", "--json", *options,
            "--", PY, self.script(text), "{}")
        self.assertEqual(err, "")
        data = json.loads(out)
        return code, data["verdict"], data

    def test_symptom_that_follows_the_suspect(self):
        code, verdict, data = self.trial(FOLLOWS, "--symptom", "wrong total")
        self.assertEqual((code, verdict), (0, "FOLLOWS"))
        self.assertEqual(data["tally"]["with"]["seen"], 5)
        self.assertEqual(data["tally"]["without"]["clear"], 5)

    def test_suspect_that_changes_nothing(self):
        self.assertEqual(self.trial(ALWAYS, "--symptom", "wrong total")[:2], (1, "NO_EFFECT"))

    def test_repro_that_cannot_fail(self):
        self.assertEqual(self.trial("print('ok')\n")[:2], (1, "NOT_REPRODUCED"))

    def test_crash_without_the_suspect_is_not_a_cure(self):
        text = "import sys\nsys.exit('wrong total' if sys.argv[1] == 'round' else 'no such module')\n"
        self.assertEqual(self.trial(text, "--symptom", "wrong total")[:2], (1, "DIFFERENT_FAILURE"))

    def test_any_exit_accepts_a_failing_exit_without_the_symptom(self):
        text = "import sys\nsys.exit('wrong total' if sys.argv[1] == 'round' else 'lint warnings')\n"
        self.assertEqual(self.trial(text, "--symptom", "wrong total", "--any-exit")[1], "FOLLOWS")

    def test_swapped_sides(self):
        self.assertEqual(self.trial(FOLLOWS, values=("exact", "round"))[:2], (1, "BACKWARDS"))

    def test_two_rounds_are_never_enough(self):
        code, verdict, data = self.trial(FOLLOWS, "--rounds", "2")
        self.assertEqual((code, verdict), (1, "NOT_ENOUGH_RUNS"))
        self.assertIn("--rounds 3", data["why"])

    def test_value_that_starts_with_a_dash(self):
        text = "import sys\nsys.exit(1 if sys.argv[1] == '--cache' else 0)\n"
        self.assertEqual(self.trial(text, values=("--cache", "--no-cache"))[1], "FOLLOWS")

    def test_env_switch_and_empty_value_unsets(self):
        path = self.script("import os, sys\nsys.exit(1 if 'ND_CACHE' in os.environ else 0)\n")
        code, out, _ = self.run_main("trial", "--env", "ND_CACHE", "--with", "on", "--without", "",
                                     "--rounds", "3", "--", PY, path)
        self.assertEqual(code, 0, out)
        self.assertIn("without (unset): symptom in 0 of 3 runs", out)
        self.assertIn("Name it with --symptom", out)
        self.assertNotIn("ND_CACHE", os.environ)

    def test_env_switch_puts_the_variable_back(self):
        os.environ["ND_CACHE"] = "mine"
        self.addCleanup(os.environ.pop, "ND_CACHE", None)
        path = self.script("import os\nprint('cache=' + os.environ.get('ND_CACHE', 'none'))\n")
        code, out, _ = self.run_main("trial", "--env", "ND_CACHE", "--with", "on", "--without", "",
                                     "--symptom", "cache=on", "--rounds", "3", "--", PY, path)
        self.assertEqual(code, 0, out)
        self.assertIn("clear | cache=none", out)
        self.assertEqual(os.environ["ND_CACHE"], "mine")

    def test_folder_switch(self):
        for name, body in (("mine", "raise SystemExit(1)\n"), ("changed", "print('ok')\n")):
            (self.root / name).mkdir()
            (self.root / name / "run.py").write_text(body)
        code, out, _ = self.run_main("trial", "--as-dir", "--with", str(self.root / "mine"),
                                     "--without", str(self.root / "changed"), "--", PY, "run.py")
        self.assertEqual(code, 0, out)

    def test_sides_take_turns_going_first(self):
        log = self.root / "log"
        self.trial(f"import sys\nopen({str(log)!r}, 'a').write(sys.argv[1][0])\n", "--rounds", "4")
        self.assertEqual(log.read_text(), "re" "er" "re" "er")

    def test_hang_is_the_symptom_only_when_asked(self):
        text = "import sys, time\nif sys.argv[1] == 'round': time.sleep(30)\n"
        options = ("--timeout", "1", "--rounds", "3")
        self.assertEqual(self.trial(text, *options)[1], "DIFFERENT_FAILURE")
        self.assertEqual(self.trial(text, "--hang", *options)[1], "FOLLOWS")

    @unittest.skipUnless(os.name == "posix", "process groups are POSIX only")
    def test_timeout_stops_children_too(self):
        marker = self.root / "late"
        child = f"import time; time.sleep(2); open({str(marker)!r}, 'w').close()"
        text = f"import subprocess, sys\nsubprocess.run([sys.executable, '-c', {child!r}])\n"
        self.trial(text, "--timeout", "0.5", "--rounds", "1")
        time.sleep(2.5)
        self.assertFalse(marker.exists())

    def test_clue_verdicts(self):
        path = self.script("import sys\nprint('hidden window' if sys.argv[1] in 'ab' else 'none')\n")
        for broken, working, expected in (("a", "b", "ORDINARY"), ("a", "c", "ONLY_WHEN_BROKEN"),
                                          ("c", "a", "ONLY_WHEN_WORKING"), ("c", "d", "NOT_SEEN")):
            code, out, _ = self.run_main("clue", "--broken", broken, "--working", working,
                                         "--finding", "hidden window", "--", PY, path, "{}")
            self.assertIn(f"Verdict: {expected}\n", out)
            self.assertEqual(code, 0 if expected == "ONLY_WHEN_BROKEN" else 1)

    def test_clue_probe_that_fails_proves_nothing(self):
        path = self.script("import sys\nprint('odd') if sys.argv[1] == 'a' else sys.exit('cannot open')\n")
        _, out, _ = self.run_main("clue", "--broken", "a", "--working", "b", "--finding", "odd",
                                  "--", PY, path, "{}")
        self.assertIn("DIFFERENT_FAILURE", out)

    def test_setups_that_could_not_tell_anything(self):
        for argv, message in (
            (("trial", "--with", "a", "--without", "b", "--", PY, "x.py"), "nothing would differ"),
            (("trial", "--with", "a", "--without", "a", "--", PY, "{}"), "same value"),
            (("trial", "--with", "a", "--without", "b"), "after --"),
            (("trial", "--with", "a", "--without", "b", "--symptom", "(", "--", PY, "{}"), "bad pattern"),
            (("trial", "--with", "a", "--without", "b", "--", "no-such-program-here", "{}"), "could not start"),
            (("trial", "--as-dir", "--with", "/no/a", "--without", "/no/b", "--", PY), "not a folder"),
        ):
            code, _, err = self.run_main(*argv)
            self.assertEqual(code, 2, argv)
            self.assertIn(message, err)


class JudgeTest(unittest.TestCase):
    @staticmethod
    def verdict(w, wo, rounds):
        return cause.judge_trial({"with": {"seen": w, "other": 0}, "without": {"seen": wo, "other": 0}}, rounds)

    def test_bugs_that_come_and_go(self):
        self.assertEqual(self.verdict(3, 0, 10)[0], "NOT_ENOUGH_RUNS")
        self.assertEqual(self.verdict(5, 0, 10)[0], "FOLLOWS")
        self.assertEqual(self.verdict(10, 4, 10)[0], "PARTLY")
        self.assertEqual(self.verdict(5, 5, 10)[0], "NOT_ENOUGH_RUNS")
        self.assertIn("nothing points at the suspect", self.verdict(5, 5, 10)[1])

    def test_suggested_rounds_would_settle_it(self):
        need = cause.rounds_needed(3, 0, 10)
        self.assertLessEqual(cause.luck(3 * need // 10, 0, need), cause.CHANCE)
        self.assertIn(f"--rounds {need}", self.verdict(3, 0, 10)[1])

    def test_luck_matches_known_values(self):
        self.assertAlmostEqual(cause.luck(3, 0, 3), 1 / 20)
        self.assertAlmostEqual(cause.luck(5, 5, 5), 1.0)


if __name__ == "__main__":
    unittest.main()
