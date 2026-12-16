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
sys.path.insert(0, str(HERE.parents[1] / "skills" / "diff-vs-ask" / "scripts"))
import diff_vs_ask  # noqa: E402


def sh(*args, cwd):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


class Repo(unittest.TestCase):
    def setUp(self):
        self.old = os.getcwd()
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        sh("git", "init", "-q", cwd=self.dir)
        sh("git", "config", "user.email", "t@example.com", cwd=self.dir)
        sh("git", "config", "user.name", "t", cwd=self.dir)
        self.write("app.py", "def total(x):\n    return round(x, 1)\n\n\ndef other( y ):\n    return y\n")
        self.write("package.json", '{"name": "demo"}\n')
        self.write("old_name.py", "VALUE = 1\n")
        sh("git", "add", "-A", cwd=self.dir)
        sh("git", "commit", "-qm", "init", cwd=self.dir)
        os.chdir(self.dir)

    def tearDown(self):
        os.chdir(self.old)
        self.tmp.cleanup()

    def write(self, name, text):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def run_main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = diff_vs_ask.main(list(argv))
        return code, buf.getvalue()

    def hunks(self):
        code, out = self.run_main("hunks", "--json")
        self.assertEqual(code, 0)
        return json.loads(out)["hunks"]

    def change(self):
        self.write("app.py", "def total(x):\n    return round(x, 2)\n\n\ndef other(y):\n    return y\n")
        self.write("package.json", '{"name": "demo", "dependencies": {"left-pad": "1"}}\n')
        self.write("tests/test_app.py", "def test_total():\n    assert True\n")

    def by_path(self, hunks):
        out = {}
        for h in hunks:
            out.setdefault(h["path"], []).append(h)
        return out


class HunksTest(Repo):
    def test_lists_tracked_and_untracked_with_hints(self):
        self.change()
        got = self.by_path(self.hunks())
        self.assertEqual(len(got["app.py"]), 2)
        hints = [h["hints"] for h in got["app.py"]]
        self.assertIn(["whitespace-only"], hints)
        self.assertIn([], hints)
        self.assertIn("dependencies", got["package.json"][0]["hints"])
        test_hints = got["tests/test_app.py"][0]["hints"]
        for hint in ("new-file", "test", "untracked"):
            self.assertIn(hint, test_hints)

    def test_ids_are_stable_when_another_hunk_goes(self):
        self.change()
        before = {h["id"] for h in self.hunks()}
        sh("git", "checkout", "package.json", cwd=self.dir)
        after = {h["id"] for h in self.hunks()}
        self.assertTrue(after < before)
        self.assertEqual(len(before - after), 1)

    def test_rename_delete_and_lockfile(self):
        sh("git", "mv", "old_name.py", "new_name.py", cwd=self.dir)
        self.write("package-lock.json", "{}\n")
        got = self.by_path(self.hunks())
        self.assertIn("rename", got["new_name.py"][0]["hints"])
        self.assertIn("lockfile", got["package-lock.json"][0]["hints"])
        (self.dir / "new_name.py").unlink()
        got = self.by_path(self.hunks())
        self.assertIn("deleted-file", got["old_name.py"][0]["hints"])

    def test_staged_changes_count(self):
        self.write("app.py", "def total(x):\n    return round(x, 3)\n\n\ndef other( y ):\n    return y\n")
        sh("git", "add", "app.py", cwd=self.dir)
        self.assertEqual(len(self.hunks()), 1)

    def test_template_lists_every_id(self):
        self.change()
        ids = {h["id"] for h in self.hunks()}
        code, out = self.run_main("hunks", "--template")
        self.assertEqual(code, 0)
        for hid in ids:
            self.assertIn(f"{hid} ?", out)

    def test_bad_base_is_an_error(self):
        code, _ = self.run_main("hunks", "--base", "no-such-ref")
        self.assertEqual(code, 2)

    def test_runs_from_a_subfolder(self):
        self.change()
        os.chdir(self.dir / "tests")
        paths = {h["path"] for h in self.hunks()}
        self.assertIn("tests/test_app.py", paths)
        self.assertIn("app.py", paths)


class CheckTest(Repo):
    def ids(self):
        got = self.by_path(self.hunks())
        app = {("ws" if h["hints"] else "fix"): h["id"] for h in got["app.py"]}
        return app["fix"], app["ws"], got["package.json"][0]["id"], got["tests/test_app.py"][0]["id"]

    def check(self, text):
        path = self.dir / ".git" / "map.txt"
        path.write_text(text)
        code, out = self.run_main("check", str(path), "--json")
        return code, json.loads(out)

    def test_off_task_then_reverted_is_on_task(self):
        self.change()
        fix, ws, dep, test = self.ids()
        text = (
            "A1: fix rounding\nA2: add a test\n"
            f"{fix} A1\n{test} A2\n{ws} off: editor reformatted\n{dep} off: unasked dependency\n"
        )
        code, r = self.check(text)
        self.assertEqual((code, r["verdict"]), (1, "OFF_TASK"))
        self.assertEqual({o["id"] for o in r["off"]}, {ws, dep})
        sh("git", "checkout", "package.json", cwd=self.dir)
        self.write("app.py", "def total(x):\n    return round(x, 2)\n\n\ndef other( y ):\n    return y\n")
        code, r = self.check(text)
        self.assertEqual((code, r["verdict"]), (0, "ON_TASK"))
        self.assertEqual(set(r["reverted"]), {ws, dep})

    def test_unmapped_hunk(self):
        self.change()
        fix, ws, dep, test = self.ids()
        code, r = self.check(f"A1: fix rounding\n{fix} A1\n{test} A1\n{ws} A1\n")
        self.assertEqual((code, r["verdict"]), (1, "INCOMPLETE_MAP"))
        self.assertEqual([u["id"] for u in r["unmapped"]], [dep])

    def test_ask_with_no_hunk(self):
        self.change()
        fix, ws, dep, test = self.ids()
        text = f"A1: fix rounding\nA2: update the docs\n{fix} A1\n{ws} A1\n{dep} A1\n{test} A1\n"
        code, r = self.check(text)
        self.assertEqual((code, r["verdict"]), (1, "ASK_NOT_DONE"))
        self.assertEqual(r["missing"], ["A2"])

    def test_changed_hunk_is_stale(self):
        self.change()
        fix, ws, dep, test = self.ids()
        text = f"A1: fix rounding\n{fix} A1\n{ws} A1\n{dep} A1\n{test} A1\n"
        self.write("app.py", "def total(x):\n    return round(x, 4)\n\n\ndef other(y):\n    return y\n")
        code, r = self.check(text)
        self.assertEqual(r["verdict"], "INCOMPLETE_MAP")
        self.assertEqual(r["stale"], [fix])

    def test_map_mistakes(self):
        self.change()
        fix, ws, dep, test = self.ids()
        text = f"A1:\n{fix} A9\n{ws} off\nnot a line\n{dep} A1\n{dep} A1\n{test} A1\n"
        code, r = self.check(text)
        self.assertEqual(r["verdict"], "INCOMPLETE_MAP")
        joined = " ".join(r["problems"])
        for part in ("has no text", "A9", "no reason", "can't read", "listed twice"):
            self.assertIn(part, joined)

    def test_map_inside_the_repo_is_ignored(self):
        self.change()
        fix, ws, dep, test = self.ids()
        path = self.dir / "scope-map.txt"
        path.write_text(f"A1: all of it\n{fix} A1\n{ws} A1\n{dep} A1\n{test} A1\n")
        code, out = self.run_main("check", str(path))
        self.assertEqual(code, 0, out)
        self.assertIn("Verdict: ON_TASK", out)

    def test_missing_map_file(self):
        code, _ = self.run_main("check", str(self.dir / "nope.txt"))
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
