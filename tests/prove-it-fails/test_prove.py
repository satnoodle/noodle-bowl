import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "prove-it-fails" / "scripts"))
import prove  # noqa: E402

PY = sys.executable

BUGGY = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
GOOD_TEST = "from calc import add\nassert add(2, 2) == 4, 'add is wrong'\nprint('ok')\n"
TAUTOLOGY = "from calc import add\nassert add(2, 0) == 2\nprint('ok')\n"


def sh(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class Repo:
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        sh("git", "init", "-q", cwd=self.root)
        sh("git", "config", "user.email", "t@example.com", cwd=self.root)
        sh("git", "config", "user.name", "t", cwd=self.root)
        self.write("calc.py", BUGGY)
        self.write("README.txt", "calc\n")
        sh("git", "add", ".", cwd=self.root)
        sh("git", "commit", "-qm", "init", cwd=self.root)

    def write(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def read(self, rel):
        return (self.root / rel).read_text()


class ProveTest(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.addCleanup(self.repo.tmp.cleanup)
        self.old = os.getcwd()
        os.chdir(self.repo.root)
        self.addCleanup(os.chdir, self.old)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = prove.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_proven_when_test_fails_without_fix(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", GOOD_TEST)
        code, out, _ = self.run_main("run", "--", PY, "test_calc.py")
        self.assertEqual(code, 0, out)
        self.assertIn("Verdict: PROVEN", out)
        self.assertEqual(self.repo.read("calc.py"), FIXED)

    def test_tautological_test_is_caught(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", TAUTOLOGY)
        code, out, _ = self.run_main("run", "--", PY, "test_calc.py")
        self.assertEqual(code, 1)
        self.assertIn("PASSES_WITHOUT_FIX", out)
        self.assertEqual(self.repo.read("calc.py"), FIXED)

    def test_fails_with_fix(self):
        self.repo.write("calc.py", "def add(a, b):\n    return a * b + 1\n")
        self.repo.write("test_calc.py", GOOD_TEST)
        code, out, _ = self.run_main("run", "--", PY, "test_calc.py")
        self.assertEqual(code, 1)
        self.assertIn("FAILS_WITH_FIX", out)

    def test_red_for_wrong_reason_when_new_module_is_missing(self):
        self.repo.write("mathx.py", "def mul(a, b):\n    return a * b\n")
        self.repo.write("test_mathx.py", "from mathx import mul\nassert mul(2, 3) == 6\n")
        code, out, _ = self.run_main("run", "--", PY, "test_mathx.py")
        self.assertEqual(code, 1)
        self.assertIn("RED_FOR_WRONG_REASON", out)
        self.assertTrue((self.repo.root / "mathx.py").exists())

    def test_added_and_deleted_files_are_restored(self):
        self.repo.write("calc.py", "from helper import plus as add\n")
        self.repo.write("helper.py", "def plus(a, b):\n    return a + b\n")
        (self.repo.root / "README.txt").unlink()
        self.repo.write("test_calc.py", GOOD_TEST)
        code, out, _ = self.run_main("run", "--json", "--", PY, "test_calc.py")
        report = json.loads(out)
        self.assertEqual(report["verdict"], "PROVEN")
        self.assertEqual(sorted(report["fix"]), ["README.txt", "calc.py", "helper.py"])
        self.assertTrue((self.repo.root / "helper.py").exists())
        self.assertFalse((self.repo.root / "README.txt").exists())
        self.assertEqual(code, 0)

    def test_staged_changes_count_and_index_is_untouched(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", GOOD_TEST)
        sh("git", "add", "calc.py", cwd=self.repo.root)
        before = subprocess.run(["git", "diff", "--cached"], cwd=self.repo.root, capture_output=True).stdout
        code, _, _ = self.run_main("run", "--", PY, "test_calc.py")
        after = subprocess.run(["git", "diff", "--cached"], cwd=self.repo.root, capture_output=True).stdout
        self.assertEqual(code, 0)
        self.assertEqual(before, after)

    def test_base_ref_compares_committed_work(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", GOOD_TEST)
        sh("git", "add", ".", cwd=self.repo.root)
        sh("git", "commit", "-qm", "fix", cwd=self.repo.root)
        code, out, _ = self.run_main("run", "--base", "HEAD~1", "--", PY, "test_calc.py")
        self.assertEqual(code, 0, out)
        self.assertEqual(self.repo.read("calc.py"), FIXED)

    def test_custom_test_globs(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("checks/calc_check.py", GOOD_TEST)
        code, out, _ = self.run_main("plan", "--tests", "checks/*")
        self.assertEqual(code, 0)
        self.assertIn("A checks/calc_check.py", out)
        self.assertIn("M calc.py", out.split("Fix")[1])

    def test_plan_needs_a_test_change(self):
        self.repo.write("calc.py", FIXED)
        code, out, _ = self.run_main("plan")
        self.assertEqual(code, 1)
        self.assertIn("No test changes", out)

    def test_run_needs_a_command(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", GOOD_TEST)
        code, _, err = self.run_main("run")
        self.assertEqual(code, 2)
        self.assertIn("give the test runner", err)

    def test_interrupted_run_is_recovered(self):
        self.repo.write("calc.py", FIXED)
        self.repo.write("test_calc.py", GOOD_TEST)
        root = prove.repo_root()
        store = prove.state_dir(root)
        _, fix = prove.split(root, "HEAD", prove.DEFAULT_TEST_GLOBS)
        prove.set_aside(root, "HEAD", fix, store)
        self.assertEqual(self.repo.read("calc.py"), BUGGY)
        code, _, err = self.run_main("run", "--", PY, "test_calc.py")
        self.assertEqual(code, 2)
        self.assertIn("restore", err)
        code, out, _ = self.run_main("restore")
        self.assertEqual(code, 0)
        self.assertIn("restored calc.py", out)
        self.assertEqual(self.repo.read("calc.py"), FIXED)
        self.assertFalse(store.exists())

    def test_restore_when_nothing_to_do(self):
        code, out, _ = self.run_main("restore")
        self.assertEqual(code, 0)
        self.assertIn("Nothing to restore", out)

    def test_bad_base(self):
        code, _, err = self.run_main("plan", "--base", "no-such-ref")
        self.assertEqual(code, 2)
        self.assertIn("prove-it-fails:", err)

    def test_default_globs(self):
        for path in ["tests/a.py", "src/foo/__tests__/x.ts", "pkg/a_test.go", "web/a.spec.ts",
                     "test_a.py", "app/src/test/java/FooTest.java"]:
            self.assertTrue(prove.is_test(path, prove.DEFAULT_TEST_GLOBS), path)
        for path in ["src/calc.py", "README.md", "latest.py", "contest/main.go"]:
            self.assertFalse(prove.is_test(path, prove.DEFAULT_TEST_GLOBS), path)


if __name__ == "__main__":
    unittest.main()
