"""Runs hooks/discard-guard/discard-guard.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "discard-guard" / "discard-guard.py"

BLOCKED = {
    "git checkout -- src/app.py": "checkout-paths",
    "git checkout .": "checkout-paths",
    "git checkout HEAD -- .": "checkout-paths",
    "git checkout main src/app.py": "checkout-paths",
    "git checkout README.md": "checkout-paths",
    "git checkout '*.py'": "checkout-paths",
    "git -C sub checkout notes.txt": "checkout-paths",
    "git checkout -f main": "force-switch",
    "git checkout --force feat/x": "force-switch",
    "git switch --discard-changes main": "force-switch",
    "git switch -f main": "force-switch",
    "git restore src/app.py": "restore-worktree",
    "git restore .": "restore-worktree",
    "git restore --source=HEAD~2 -- README.md": "restore-worktree",
    "git restore --staged --worktree README.md": "restore-worktree",
    "git restore -SW README.md": "restore-worktree",
    "git stash drop": "stash-drop",
    "git stash drop stash@{2}": "stash-drop",
    "git stash clear": "stash-drop",
    "git branch -D feat/old": "branch-force-delete",
    "git branch --delete --force feat/old": "branch-force-delete",
    "git branch -df feat/old": "branch-force-delete",
    "git worktree remove --force ../wt": "worktree-force-remove",
    "git worktree remove -f ../wt": "worktree-force-remove",
    "git rm -f src/app.py": "rm-force",
    "git rm -rf --force build": "rm-force",
    "npm test && git checkout -- .": "checkout-paths",
    "sudo git stash clear": "stash-drop",
}

ALLOWED = [
    "git checkout main",
    "git checkout feat/login",
    "git checkout -b feat/new",
    "git checkout -B feat/new origin/main",
    "git checkout --orphan gh-pages",
    "git checkout -",
    "git switch main",
    "git switch -c feat/new",
    "git restore --staged src/app.py",
    "git restore -S .",
    "git stash",
    "git stash push -- src/app.py",
    "git stash pop",
    "git stash list",
    "git branch -d feat/merged",
    "git branch -f feat/x origin/main",
    "git worktree remove ../wt",
    "git rm --cached secrets.env",
    "git rm -f --cached secrets.env",
    "git rm src/old.py",
    "git status && git diff",
    "git reset --hard",  # shell-guard's job, not this hook's
    "echo 'git checkout -- .'",
    "grep -rn 'git stash drop' docs",
]


def run(payload, env=None):
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, env={**os.environ, **(env or {})})
    return proc.returncode, proc.stdout, proc.stderr


class DiscardGuardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        repo = pathlib.Path(cls.tmp.name)
        (repo / "src").mkdir()
        (repo / "src" / "app.py").write_text("print('hi')\n")
        (repo / "README.md").write_text("# demo\n")
        (repo / "sub").mkdir()
        (repo / "sub" / "notes.txt").write_text("notes\n")
        cls.cwd = str(repo)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def claude(self, command, tool="Bash"):
        return {"hook_event_name": "PreToolUse", "tool_name": tool,
                "tool_input": {"command": command}, "cwd": self.cwd}

    def copilot(self, command, tool="bash"):
        return {"toolName": tool, "toolArgs": json.dumps({"command": command}), "cwd": self.cwd}

    def test_blocks_in_claude_and_codex(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, err = run(self.claude(command))
                self.assertEqual(code, 2)
                self.assertIn(f"({rule})", err)
                self.assertIn("ask the user", err)
                self.assertEqual(out, "")

    def test_blocks_in_copilot(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, _ = run(self.copilot(command))
                self.assertEqual(code, 0)
                decision = json.loads(out)
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn(f"({rule})", decision["permissionDecisionReason"])

    def test_allows_safe_commands_in_both_shapes(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(run(self.claude(command)), (0, "", ""))
                self.assertEqual(run(self.copilot(command)), (0, "", ""))

    def test_copilot_powershell_and_list_commands(self):
        code, out, _ = run(self.copilot("git stash clear", tool="powershell"))
        self.assertEqual(json.loads(out)["permissionDecision"], "deny")
        payload = {"tool_name": "exec_command", "tool_input": {"command": ["git", "stash", "drop"]},
                   "cwd": self.cwd}
        self.assertEqual(run(payload)[0], 2)

    def test_ignores_other_tools(self):
        payload = {"tool_name": "Write", "tool_input": {"file_path": "x.md", "content": "git checkout -- ."}}
        self.assertEqual(run(payload), (0, "", ""))
        self.assertEqual(run({"toolName": "edit", "toolArgs": "{}"}), (0, "", ""))

    def test_fails_open_on_bad_input(self):
        for raw in ["not json", "[]", "", '{"toolName": "bash", "toolArgs": 5}']:
            with self.subTest(raw=raw):
                proc = subprocess.run([sys.executable, str(HOOK)], input=raw, text=True, capture_output=True)
                self.assertEqual((proc.returncode, proc.stdout), (0, ""))

    def test_allow_list_skips_named_rules(self):
        env = {"DISCARD_GUARD_ALLOW": "stash-drop, rm-force"}
        self.assertEqual(run(self.claude("git stash clear"), env)[0], 0)
        self.assertEqual(run(self.claude("git rm -f src/app.py"), env)[0], 0)
        self.assertEqual(run(self.claude("git checkout -- ."), env)[0], 2)


if __name__ == "__main__":
    unittest.main()
