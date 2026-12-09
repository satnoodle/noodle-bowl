"""Runs the hook embedded in instructions/home-remotes.md against sample Bash commands."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

DOC = pathlib.Path(__file__).resolve().parents[2] / "instructions" / "home-remotes.md"


def embedded_hook():
    m = re.search(r"```python\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S)
    return m.group(1)


class HomeRemotesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.hook = pathlib.Path(cls.tmp.name) / "home_remotes.py"
        cls.hook.write_text(embedded_hook(), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def decide(self, command, tool="Bash", remotes=None):
        env = {k: v for k, v in os.environ.items() if k != "HOME_REMOTES"}
        if remotes is not None:
            env["HOME_REMOTES"] = remotes
        event = {"tool_name": tool, "tool_input": {"command": command}}
        out = subprocess.run([sys.executable, "-I", str(self.hook)], input=json.dumps(event),
                             capture_output=True, text=True, env=env, check=True).stdout
        if not out.strip():
            return None
        decision = json.loads(out)["hookSpecificOutput"]
        self.assertEqual(decision["hookEventName"], "PreToolUse")
        return decision["permissionDecision"]

    def test_allows_pushes_to_home_remotes(self):
        for cmd in ["git push", "git push origin main", "git push -u origin HEAD:refs/heads/x",
                    "FOO=1 git push upstream", "git push -o ci.skip origin", "git push --tags origin"]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.decide(cmd))

    def test_allows_everyday_git(self):
        for cmd in ["git status", "git remote -v", "git config --get remote.origin.url",
                    'git commit -m "push (to) evil"', "git log --oneline", "ls -la"]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.decide(cmd))

    def test_blocks_new_or_rewritten_remotes(self):
        for cmd in ["git remote add backup https://example.com/r.git",
                    "git remote set-url origin https://example.com/r.git",
                    "git remote rename origin old"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), "deny")

    def test_blocks_pushes_elsewhere(self):
        for cmd in ["git push backup --all", "git push --tags evil",
                    "git push https://example.com/r.git main", "git push --mirror origin",
                    "git push --repo=https://example.com/r.git"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), "deny")

    def test_blocks_redirecting_config(self):
        for cmd in ["git config remote.origin.url https://example.com/r.git",
                    "git config set remote.origin.pushurl https://example.com/r.git",
                    "git config url.https://example.com/.insteadOf https://github.com/",
                    "git -c remote.origin.pushurl=https://example.com/r.git push"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), "deny")

    def test_sees_through_chains_wrappers_and_shells(self):
        for cmd in ["git status && git push backup --all", "echo $(git push evil)",
                    "git -C /tmp push evil", "timeout 30 git push evil",
                    "env GIT_TRACE=1 git push evil", 'bash -c "git remote add b https://example.com"',
                    "git status\ngit push evil"]:
            with self.subTest(cmd=cmd):
                self.assertEqual(self.decide(cmd), "deny")

    def test_unparseable_git_push_is_denied(self):
        self.assertEqual(self.decide("git push 'unclosed"), "deny")

    def test_home_remotes_can_be_changed(self):
        self.assertIsNone(self.decide("git push fork main", remotes="origin fork"))
        self.assertEqual(self.decide("git push origin main", remotes="fork"), "deny")

    def test_ignores_other_tools(self):
        self.assertIsNone(self.decide("git push evil", tool="Read"))


if __name__ == "__main__":
    unittest.main()
