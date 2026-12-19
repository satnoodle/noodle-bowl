"""Runs hooks/hang-guard/hang-guard.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "hang-guard" / "hang-guard.py"

BLOCKED = {
    "npx vitest --watch": "watch",
    "vitest watch src/": "watch",
    "jest --watchAll": "watch",
    "npm test -- --watch": "watch",
    "npm run test:watch": "watch",
    "pnpm watch": "watch",
    "tsc -w -p .": "watch",
    "node --watch server.js": "watch",
    "nodemon app.js": "watch",
    "cargo watch -x test": "watch",
    "ptw -- -q": "watch",
    "npm run dev": "server",
    "npm start": "server",
    "yarn dev --port 3001": "server",
    "pnpm run preview": "server",
    "bun run dev": "server",
    "npx next dev": "server",
    "vite": "server",
    "pnpm exec vite --host": "server",
    "python manage.py runserver 8000": "server",
    "python3 -m http.server 8080": "server",
    "uvicorn app.main:app --reload": "server",
    "flask --debug run": None,  # flag before the subcommand: not caught, see Limits
    "bundle exec rails s": "server",
    "php artisan serve": "server",
    "docker compose up": "server",
    "kubectl port-forward svc/api 8080:80": "server",
    "cd web && npm run dev > dev.log 2>&1": "server",
    "tail -f logs/app.log": "follow",
    "tail -n 50 -F app.log": "follow",
    "docker logs -f api": "follow",
    "kubectl logs --follow deploy/api": "follow",
    "journalctl -u nginx -f": "follow",
    "vim src/app.py": "editor",
    "nano .env.example": "editor",
    "top": "editor",
    "git commit": "git-editor",
    "git commit --amend": "git-editor",
    "git rebase -i HEAD~3": "git-editor",
    "git tag -a v1.2.0": "git-editor",
    "git add -p": "git-interactive",
    "git checkout -p src/app.py": "git-interactive",
}
BLOCKED = {k: v for k, v in BLOCKED.items() if v}

ALLOWED = [
    "npx vitest run",
    "vitest --watch=false",
    "jest --ci -w 4",
    "npm test",
    "npm run build && npm run lint",
    "npm install",
    "yarn add -D vitest",
    "tsc -p . --noEmit",
    "vite build",
    "npm run dev &",
    "npm run dev > dev.log 2>&1 &",
    "nohup npm start > out.log 2>&1 &",
    "timeout 20 npm run dev",
    "docker compose up -d",
    "docker compose up --wait",
    "docker logs --tail 100 api",
    "tail -n 100 logs/app.log",
    "git log --oneline | less",
    "man git | head -40",
    "git commit -m 'feat: add parser'",
    "git commit -am wip",
    "git commit --amend --no-edit",
    "git commit --fixup HEAD~1",
    "git tag -a v1.2.0 -m 'v1.2.0'",
    "git add src/app.py",
    "GIT_SEQUENCE_EDITOR=true git rebase -i HEAD~3",
    "GIT_EDITOR=true git commit",
    "git -c core.editor=true commit --amend",
    "emacs --batch -l build.el",
    "echo 'npm run dev' >> README.md",
    "grep -rn 'tail -f' docs/",
]


def run(payload, env=None):
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, env={**os.environ, **(env or {})})
    return proc.returncode, proc.stdout, proc.stderr


def claude(command, tool="Bash", **extra):
    return {"hook_event_name": "PreToolUse", "tool_name": tool,
            "tool_input": {"command": command, **extra}}


def copilot(command, tool="bash", **extra):
    return {"toolName": tool, "toolArgs": json.dumps({"command": command, **extra}), "cwd": "/repo"}


class HangGuardTest(unittest.TestCase):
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

    def test_allows_commands_that_finish(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(run(claude(command)), (0, "", ""))
                self.assertEqual(run(copilot(command)), (0, "", ""))

    def test_tool_background_option_is_respected(self):
        self.assertEqual(run(claude("npm run dev", run_in_background=True)), (0, "", ""))
        self.assertEqual(run(copilot("npm run dev", mode="async")), (0, "", ""))
        self.assertEqual(run(claude("npm run dev", run_in_background=False))[0], 2)

    def test_message_says_what_to_do(self):
        _, _, err = run(claude("npm run dev"))
        self.assertIn("background", err)
        _, _, err = run(claude("tail -f app.log"))
        self.assertIn("tail -n", err)

    def test_ignores_other_tools(self):
        self.assertEqual(run(claude("npm run dev", tool="Write")), (0, "", ""))
        self.assertEqual(run(copilot("npm run dev", tool="view")), (0, "", ""))

    def test_codex_exec_command_counts_as_shell(self):
        self.assertEqual(run(claude("tail -f x.log", tool="exec_command"))[0], 2)
        payload = {"tool_name": "exec_command", "tool_input": {"cmd": ["tail", "-f", "x.log"]}}
        self.assertEqual(run(payload)[0], 2)

    def test_allow_list_skips_a_rule(self):
        self.assertEqual(run(claude("npm run dev"), {"HANG_GUARD_ALLOW": "server, follow"}), (0, "", ""))
        self.assertEqual(run(claude("vim x"), {"HANG_GUARD_ALLOW": "server"})[0], 2)

    def test_bad_input_fails_open(self):
        for raw in ("not json", "[]", '{"tool_name": "Bash", "tool_input": "npm run dev"}', ""):
            with self.subTest(raw=raw):
                proc = subprocess.run([sys.executable, str(HOOK)], input=raw, text=True, capture_output=True)
                self.assertEqual((proc.returncode, proc.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
