"""Runs the script embedded in workflows/nth-fix.yml inside small throwaway git repos."""
import datetime
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

WORKFLOW = pathlib.Path(__file__).resolve().parents[2] / "workflows" / "nth-fix.yml"


def embedded_script():
    text = WORKFLOW.read_text(encoding="utf-8")
    lines = re.search(r"<<'PY'\n(.*?)\n\s*PY\n", text, re.S).group(1).splitlines()
    indent = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
    return "\n".join(l[indent:] for l in lines) + "\n"


def body(**changed):
    """A 30-line file; body(l10="x") replaces line 10."""
    return "".join(changed.get(f"l{n}", f"line {n}") + "\n" for n in range(1, 31))


class NthFixTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.commit("feat: start", body(), days=200)

    def git(self, *args, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        base.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, **env)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       cwd=self.repo, env=base, check=True, capture_output=True)

    def commit(self, title, text, days=10, path="app.py"):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        when = (datetime.datetime.now() - datetime.timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", title, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)

    def two_fixes(self, days=10):
        self.commit("fix: handle empty input", body(l10="a"), days=days + 1)
        self.commit("fix(app): handle empty input again", body(l10="b"), days=days)

    def pull_request(self, text, path="app.py", title="fix: third time"):
        """Commit on a branch, then check out the test merge the way GitHub does."""
        self.git("switch", "-q", "-c", "pr")
        self.commit(title, text, days=0, path=path)
        self.git("switch", "-q", "--detach", "main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge pr into main", "pr")

    def run_check(self, **extra):
        script = self.root / "check.py"
        script.write_text(embedded_script(), encoding="utf-8")
        self.summary = self.root / "summary.md"
        env = {k: v for k, v in os.environ.items() if k not in ("DAYS", "MIN_FIXES", "FAIL_ON_FINDINGS", "SKIP")}
        env.update(GITHUB_STEP_SUMMARY=str(self.summary), **extra)
        r = subprocess.run([sys.executable, "-I", str(script)], cwd=self.repo, env=env, capture_output=True, text=True)
        self.assertEqual(r.stderr, "")
        return r

    def warnings(self, r):
        return re.findall(r"^::warning file=([^,]+),line=(\d+)::(\d+) fix", r.stdout, re.M)

    def test_warns_on_lines_fixed_twice_and_lists_the_fixes(self):
        self.two_fixes()
        self.pull_request(body(l10="c"))
        r = self.run_check()
        self.assertEqual(self.warnings(r), [("app.py", "10", "2")])
        self.assertEqual(r.returncode, 0)
        text = self.summary.read_text(encoding="utf-8")
        self.assertIn("handle empty input again", text)
        self.assertNotIn("third time", text)

    def test_other_lines_in_the_same_file_stay_quiet(self):
        self.two_fixes()
        self.pull_request(body(l10="b", l25="c"))
        self.assertEqual(self.warnings(self.run_check()), [])

    def test_line_numbers_follow_code_that_moved(self):
        self.two_fixes()
        self.commit("feat: header", "new\n" * 5 + body(l10="b"), days=5)
        self.pull_request("new\n" * 5 + body(l10="c"))
        self.assertEqual(self.warnings(self.run_check()), [("app.py", "15", "2")])

    def test_added_lines_are_traced_through_their_neighbours(self):
        self.two_fixes()
        self.pull_request(body(l10="b\nif not x: return"))
        self.assertEqual(self.warnings(self.run_check()), [("app.py", "11", "2")])

    def test_lines_added_at_either_end_of_a_file(self):
        self.pull_request("top\n" + body() + "bottom\n")
        self.assertIn("Traced 2 changed place(s)", self.run_check().stdout)

    def test_one_fix_features_and_cosmetic_fixes_do_not_count(self):
        self.commit("feat: a", body(l10="a"))
        self.commit("fix: real one", body(l10="b"), days=9)
        self.commit("fix: typo in message", body(l10="c"), days=8)
        self.commit("prefix the key", body(l10="d"), days=7)
        self.pull_request(body(l10="e"))
        self.assertEqual(self.warnings(self.run_check()), [])
        self.assertEqual(self.warnings(self.run_check(MIN_FIXES="1")), [("app.py", "10", "1")])

    def test_reverts_and_plain_titles_count(self):
        self.commit("Fixed the crash", body(l10="a"))
        self.commit('Revert "Fixed the crash"', body(), days=9)
        self.pull_request(body(l10="b"))
        self.assertEqual(self.warnings(self.run_check()), [("app.py", "10", "2")])

    def test_old_fixes_fall_out_of_the_window(self):
        self.two_fixes(days=120)
        self.pull_request(body(l10="c"))
        self.assertEqual(self.warnings(self.run_check()), [])
        self.assertEqual(len(self.warnings(self.run_check(DAYS="150"))), 1)

    def test_renamed_file_is_traced_under_its_old_name(self):
        self.two_fixes()
        self.git("mv", "app.py", "core.py")
        self.pull_request(body(l10="c"), path="core.py")
        self.assertEqual(self.warnings(self.run_check()), [("core.py", "10", "2")])

    def test_new_deleted_and_skipped_files_are_left_alone(self):
        for n, text in enumerate(("a", "b")):
            self.commit("fix: notes", text + "\n", path="notes.md", days=9 - n)
        self.commit("fix: gone", "x\n", path="gone.py", days=5)
        self.commit("fix: gone again", "y\n", path="gone.py", days=4)
        (self.repo / "gone.py").unlink()
        (self.repo / "fresh.py").write_text("z\n", encoding="utf-8")
        self.pull_request("c\n", path="notes.md")
        r = self.run_check()
        self.assertEqual(self.warnings(r), [])
        self.assertIn("Traced 0", r.stdout)

    def test_version_lines_are_left_alone(self):
        for n in range(3):
            self.commit("fix: something else", body(l10=f'  "version": "1.0.{n}",'), days=9 - n)
        self.pull_request(body(l10='  "version": "1.0.9",'))
        self.assertEqual(self.warnings(self.run_check()), [])

    def test_file_without_a_final_newline(self):
        self.commit("fix: a", "x\na")
        self.commit("fix: b", "x\nb", days=9)
        self.pull_request("x\nc")
        self.assertEqual(self.warnings(self.run_check()), [("app.py", "2", "2")])

    def test_big_rewrites_are_reported_as_not_traced(self):
        self.commit("fix: a", "a\n" * 50)
        self.commit("fix: b", "b\n" * 50, days=9)
        self.pull_request("c\n" * 50)
        r = self.run_check()
        self.assertEqual(self.warnings(r), [])
        self.assertIn("1 changed place(s) not traced", r.stdout)
        self.assertIn("Traced 0", r.stdout)

    def test_can_fail_the_check_and_skip_paths(self):
        self.two_fixes()
        self.pull_request(body(l10="c"))
        self.assertEqual(self.run_check(FAIL_ON_FINDINGS="true").returncode, 1)
        r = self.run_check(FAIL_ON_FINDINGS="true", SKIP="app.*")
        self.assertEqual((r.returncode, self.warnings(r)), (0, []))

    def test_commit_titles_cannot_inject_markup_or_commands(self):
        self.commit("fix: a <img src=x> [y](http://z)", body(l10="a"))
        self.commit("fix: ##[error]boom | `b`", body(l10="b"), days=9)
        self.pull_request(body(l10="c"))
        r = self.run_check()
        for raw in (r"(?<!\\)<img", r"(?<!\\)\[y", r"##\[", r"(?<!\\)`"):
            self.assertNotRegex(r.stdout, raw)

    def test_content_that_looks_like_a_diff_header(self):
        self.two_fixes()
        self.pull_request(body(l10="c", l20="++ b/evil.py", l28="d"))
        self.assertEqual(self.warnings(self.run_check()), [("app.py", "10", "2")])

    def test_workflow_can_only_read(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertRegex(text, r"permissions:\n  contents: read\n\njobs:")
        self.assertNotIn("pull_request_target", text)
        self.assertNotIn("${{", text)


if __name__ == "__main__":
    unittest.main()
