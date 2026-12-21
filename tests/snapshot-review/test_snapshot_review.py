"""Runs the script embedded in workflows/snapshot-review.yml against real git diffs."""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

WORKFLOW = pathlib.Path(__file__).resolve().parents[2] / "workflows" / "snapshot-review.yml"


def embedded_script():
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"<<'PY'\n(.*?)\n\s*PY\n", text, re.S)
    lines = m.group(1).splitlines()
    indent = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
    return "\n".join(l[indent:] for l in lines) + "\n"


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class SnapshotReviewTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.script = self.root / "_check.py"
        self.script.write_text(embedded_script(), encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.write({
            "src/render.js": "export const render = () => '<p>hi</p>';\n",
            "src/__snapshots__/render.test.js.snap": "exports[`render 1`] = `<p>hi</p>`;\n",
            "tests/test_report.py": "def test_report(snapshot): pass\n",
            "tests/__snapshots__/test_report.ambr": "# name: test_report\n  'total: 3'\n",
            "pkg/testdata/report.golden": "total: 3\n" * 300,
            "README.md": "# demo\n",
            "e2e/home.spec.ts-snapshots/home-chromium.png": b"\x89PNG\r\n\x1a\n\x00\x09\x09",
        })
        self.commit("base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        return subprocess.run(["git", *args], cwd=self.repo, env=env, check=True,
                              capture_output=True, text=True).stdout

    def write(self, files):
        for name, body in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(body, bytes):
                path.write_bytes(body)
            else:
                path.write_text(body, encoding="utf-8")

    def commit(self, message):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)

    def run_check(self, **env_extra):
        status, numstat = self.root / "status", self.root / "numstat"
        rng = f"{self.base}...HEAD"
        status.write_bytes(subprocess.run(["git", "diff", "-z", "-M", "--no-color", "--name-status", rng],
                                          cwd=self.repo, check=True, capture_output=True).stdout)
        numstat.write_bytes(subprocess.run(["git", "diff", "-z", "-M", "--no-color", "--numstat", rng],
                                           cwd=self.repo, check=True, capture_output=True).stdout)
        env = {k: v for k, v in os.environ.items()
               if k not in ("GITHUB_STEP_SUMMARY", "FAIL_ON", "LARGE_LINES", "SNAPSHOT_GLOBS", "SKIP")}
        env.update(env_extra)
        return subprocess.run([sys.executable, "-I", str(self.script), str(status), str(numstat)],
                              cwd=self.root, env=env, capture_output=True, text=True)

    def annotations(self, result, level):
        return re.findall(rf"^::{level} file=([^:]+)::", result.stdout, re.M)

    def test_snapshot_changed_with_its_source_is_listed_not_failed(self):
        self.write({"src/render.js": "export const render = () => '<p>hello</p>';\n",
                    "src/__snapshots__/render.test.js.snap": "exports[`render 1`] = `<p>hello</p>`;\n"})
        self.commit("change greeting")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.annotations(r, "warning"), ["src/__snapshots__/render.test.js.snap"])
        self.assertIn("| `src/__snapshots__/render.test.js.snap` | changed | +1 -1 |", r.stdout)
        self.assertNotIn("Unexplained", r.stdout)

    def test_snapshot_changed_alone_is_unexplained(self):
        self.write({"tests/__snapshots__/test_report.ambr": "# name: test_report\n  'total: 4'\n",
                    "README.md": "# demo\n\nNew words.\n"})
        self.commit("update snapshots")
        r = self.run_check()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("**Unexplained:**", r.stdout)
        self.assertIn("::warning title=Unexplained snapshot change::", r.stdout)
        self.assertEqual(self.run_check(FAIL_ON="unexplained").returncode, 1)
        self.assertEqual(self.run_check(FAIL_ON="none").returncode, 0)

    def test_leftover_review_files_fail_by_default(self):
        self.write({"src/__snapshots__/render.test.js.snap.new": "pending\n",
                    "tests/Report.received.txt": "total: 4\n",
                    "src/render.js": "export const render = () => '<p>hey</p>';\n"})
        self.commit("oops")
        r = self.run_check()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertEqual(sorted(self.annotations(r, "error")),
                         ["src/__snapshots__/render.test.js.snap.new", "tests/Report.received.txt"])
        self.assertEqual(self.run_check(FAIL_ON="none").returncode, 0)

    def test_new_snapshots_are_notices(self):
        self.write({"src/__snapshots__/list.test.js.snap": "exports[`list 1`] = `[]`;\n",
                    "src/list.test.js": "test('list', () => expect([]).toMatchSnapshot());\n"})
        self.commit("add list test")
        r = self.run_check(FAIL_ON="any")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.annotations(r, "notice"), ["src/__snapshots__/list.test.js.snap"])
        self.assertEqual(self.annotations(r, "warning"), [])

    def test_large_rename_delete_and_binary(self):
        self.git("mv", "pkg/testdata/report.golden", "pkg/testdata/summary.golden")
        self.write({"pkg/testdata/summary.golden": "total: 3\n" * 299 + "total: 4\n",
                    "pkg/report.go": "package pkg\n",
                    "e2e/home.spec.ts-snapshots/home-chromium.png": b"\x89PNG\r\n\x1a\n\x00\x01\x02"})
        (self.repo / "tests/__snapshots__/test_report.ambr").unlink()
        self.commit("rework")
        r = self.run_check(LARGE_LINES="1")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("| `pkg/testdata/summary.golden` | renamed | +1 -1 | from `pkg/testdata/report.golden`, large rewrite |",
                      r.stdout)
        self.assertIn("| `tests/__snapshots__/test_report.ambr` | deleted |", r.stdout)
        self.assertIn("| `e2e/home.spec.ts-snapshots/home-chromium.png` | changed | binary | image or binary: open it |",
                      r.stdout)
        self.assertEqual(self.run_check(FAIL_ON="any").returncode, 1)

    def test_custom_globs_and_skip(self):
        self.write({"fixtures/expected/out.json": "{}\n", "vendor/__snapshots__/x.snap": "x\n"})
        self.commit("base fixtures")
        self.base = self.git("rev-parse", "HEAD").strip()
        self.write({"fixtures/expected/out.json": '{"a": 1}\n', "vendor/__snapshots__/x.snap": "y\n",
                    "src/render.js": "export const render = () => '';\n"})
        self.commit("change")
        r = self.run_check(SNAPSHOT_GLOBS="fixtures/expected/*", SKIP="vendor/*")
        self.assertEqual(self.annotations(r, "warning"), ["fixtures/expected/out.json"])

    def test_no_snapshots(self):
        self.write({"src/render.js": "export const render = () => '<b>hi</b>';\n"})
        self.commit("plain change")
        r = self.run_check(FAIL_ON="any")
        self.assertEqual(r.returncode, 0)
        self.assertIn("No snapshot, golden or approved-output file changed.", r.stdout)


if __name__ == "__main__":
    unittest.main()
