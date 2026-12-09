import contextlib
import io
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "context-handoff" / "scripts"))
import handoff  # noqa: E402

FILLED = {
    "Goal": "- Upload client retries on 5xx.",
    "State": "- `src/upload.py` has the retry loop; one test fails.",
    "Decisions": "- Exponential backoff, because the API rate-limits bursts.",
    "Session rules": "- Don't change the public `upload()` signature.",
    "Open threads": "- none",
    "Next step": "- Fix the timeout test.",
}


def sh(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


def run(argv):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = handoff.main(argv)
    return code, buf.getvalue()


def fill(text):
    for name, body in FILLED.items():
        text = text.replace(f"## {name}\n\n", f"## {name}\n\n{body}\n", 1)
    return "\n".join(l for l in text.splitlines() if handoff.PLACEHOLDER not in l) + "\n"


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.old = os.getcwd()
        os.chdir(self.root)
        sh("git", "init", "-q", "-b", "main", cwd=self.root)
        sh("git", "config", "user.email", "t@example.com", cwd=self.root)
        sh("git", "config", "user.name", "t", cwd=self.root)
        (self.root / "src").mkdir()
        (self.root / "src" / "upload.py").write_text("x = 1\n")
        sh("git", "add", ".", cwd=self.root)
        sh("git", "commit", "-qm", "init", cwd=self.root)
        self.file = self.root / ".handoff" / "HANDOFF.md"

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def new_filled(self):
        self.assertEqual(run(["new", "--goal", "retry uploads"])[0], 0)
        self.file.write_text(fill(self.file.read_text()))

    def test_new_writes_facts_and_ignores_folder(self):
        code, _ = run(["new"])
        self.assertEqual(code, 0)
        facts = handoff.read_facts(self.file.read_text())
        self.assertEqual(facts["branch"], "main")
        self.assertEqual(facts["dirty"], [])
        self.assertIn("/.handoff/", (self.root / ".git" / "info" / "exclude").read_text())
        self.assertEqual(handoff.git("status", "--porcelain"), "")

    def test_new_refuses_overwrite_then_archives_with_force(self):
        run(["new"])
        self.assertEqual(run(["new"])[0], 1)
        self.assertEqual(run(["new", "--force"])[0], 0)
        self.assertEqual(len(list((self.root / ".handoff" / "archive").glob("*.md"))), 1)

    def test_skeleton_fails_lint(self):
        run(["new"])
        code, out = run(["lint"])
        self.assertEqual(code, 1)
        self.assertIn("placeholder", out)

    def test_filled_handoff_passes_lint(self):
        self.new_filled()
        code, out = run(["lint"])
        self.assertEqual(code, 0, out)

    def test_lint_catches_secret_empty_section_and_length(self):
        text = fill(handoff.skeleton(handoff.repo_facts(), "g"))
        text = text.replace("- none", "token = ghp_" + "a" * 30)
        text = text.replace(FILLED["Decisions"], "")
        problems = handoff.lint(text + "- filler\n" * 90, 80)
        joined = "\n".join(problems)
        self.assertIn("GitHub token", joined)
        self.assertIn("'## Decisions' is empty", joined)
        self.assertIn("budget is 80", joined)

    def test_lint_flags_long_next_step(self):
        text = fill(handoff.skeleton(handoff.repo_facts(), "g"))
        text = text.replace(FILLED["Next step"], "- a\n- b\n- c\n- d")
        self.assertTrue(any("Next step" in p for p in handoff.lint(text, 80)))

    def test_check_clean(self):
        self.new_filled()
        code, out = run(["check"])
        self.assertEqual(code, 0, out)
        self.assertIn("repo matches", out)

    def test_check_reports_new_commit_dirty_file_and_missing_path(self):
        self.new_filled()
        (self.root / "README.md").write_text("hi\n")
        sh("git", "add", "README.md", cwd=self.root)
        sh("git", "commit", "-qm", "docs", cwd=self.root)
        (self.root / "src" / "upload.py").unlink()
        code, out = run(["check"])
        self.assertEqual(code, 1)
        self.assertIn("1 new commit(s)", out)
        self.assertIn("newly uncommitted: src/upload.py", out)
        self.assertIn("missing: src/upload.py", out)

    def test_check_reports_branch_switch_and_rewritten_history(self):
        self.new_filled()
        sh("git", "checkout", "-q", "--orphan", "other", cwd=self.root)
        sh("git", "commit", "-qm", "fresh", cwd=self.root)
        _, out = run(["check"])
        self.assertIn("branch was `main`, now `other`", out)
        self.assertIn("no longer in this branch's history", out)

    def test_missing_file_is_usage_error(self):
        self.assertEqual(run(["check", "--file", "nope.md"])[0], 2)


if __name__ == "__main__":
    unittest.main()
