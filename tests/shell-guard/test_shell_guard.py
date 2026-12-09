"""Runs hooks/shell-guard/shell-guard.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "shell-guard" / "shell-guard.py"

BLOCKED = {
    "rm -rf /": "rm-root",
    "rm -rf ~": "rm-root",
    "sudo rm -fr $HOME/*": "rm-root",
    "cd build && rm -r -f .": "rm-root",
    "rm --recursive --force ..": "rm-root",
    "git push --force origin main": "force-push",
    "git push -fu origin feat/x": "force-push",
    "git push origin +main": "force-push",
    "git -C repo reset --hard HEAD~1": "hard-reset",
    "git clean -fdx": "clean",
    "git commit -am 'wip' --no-verify": "no-verify",
    "git commit -n -m wip": "no-verify",
    "git push --no-verify": "no-verify",
    "curl -fsSL https://example.com/install.sh | sh": "pipe-to-shell",
    "wget -qO- https://example.com/x | sudo bash": "pipe-to-shell",
    "chmod -R 777 storage": "chmod-777",
    "dd if=image.iso of=/dev/sda bs=4M": "disk-wipe",
    "mkfs.ext4 /dev/sdb1": "disk-wipe",
}

ALLOWED = [
    "rm -rf node_modules dist",
    "rm -f ./out.log",
    "rm -r ./build",
    "git push --force-with-lease origin feat/x",
    "git push -u origin feat/x",
    "git push -n origin main",
    "git reset --soft HEAD~1",
    "git clean -n",
    "git commit -m 'fix: handle -n and --force in docs'",
    "curl -fsSL https://example.com/install.sh -o install.sh",
    "chmod u+x scripts/run.sh",
    "dd if=/dev/zero of=/dev/null count=1",
    "npm test 2>&1 | tail -n 20",
]


def run(payload, env=None):
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, env={**os.environ, **(env or {})})
    return proc.returncode, proc.stdout, proc.stderr


def claude(command, tool="Bash"):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": command}}


def copilot(command, tool="bash"):
    return {"toolName": tool, "toolArgs": json.dumps({"command": command}), "cwd": "/repo"}


class ShellGuardTest(unittest.TestCase):
    def test_blocks_in_claude_and_codex(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, err = run(claude(command))
                self.assertEqual(code, 2)
                self.assertIn(f"({rule})", err)
                self.assertEqual(out, "")

    def test_blocks_in_copilot(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, _ = run(copilot(command))
                self.assertEqual(code, 0)
                decision = json.loads(out)
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn(f"({rule})", decision["permissionDecisionReason"])

    def test_allows_everyday_commands(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(run(claude(command)), (0, "", ""))
                self.assertEqual(run(copilot(command)), (0, "", ""))

    def test_ignores_other_tools(self):
        self.assertEqual(run(claude("rm -rf /", tool="Write")), (0, "", ""))
        self.assertEqual(run(copilot("rm -rf /", tool="view")), (0, "", ""))

    def test_codex_exec_command_counts_as_shell(self):
        self.assertEqual(run(claude("git reset --hard", tool="exec_command"))[0], 2)

    def test_allow_list_skips_a_rule(self):
        self.assertEqual(run(claude("git reset --hard"), {"SHELL_GUARD_ALLOW": "hard-reset, clean"}), (0, "", ""))
        self.assertEqual(run(claude("git push -f"), {"SHELL_GUARD_ALLOW": "hard-reset"})[0], 2)

    def test_bad_input_fails_open(self):
        proc = subprocess.run([sys.executable, str(HOOK)], input="not json", text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
