"""Runs hooks/protect-files/protect-files.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "protect-files" / "protect-files.py"


class ProtectFilesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                              capture_output=True, env=env, cwd=self.root)
        return proc.returncode, proc.stdout, proc.stderr

    def claude(self, path, tool="Edit"):
        return self.run_hook({"tool_name": tool, "cwd": self.root,
                              "tool_input": {"file_path": os.path.join(self.root, path)}})

    def codex_patch(self, *paths):
        patch = "*** Begin Patch\n" + "".join(f"*** Update File: {p}\n@@\n-a\n+b\n" for p in paths) + "*** End Patch\n"
        return self.run_hook({"tool_name": "apply_patch", "cwd": self.root, "tool_input": {"command": patch}})

    def copilot(self, path, tool="edit"):
        return self.run_hook({"toolName": tool, "cwd": self.root, "toolArgs": json.dumps({"path": path})})

    def test_blocks_secrets_lockfiles_and_git(self):
        for path in [".env", "app/.env.local", "certs/server.pem", "id_ed25519", ".git/config",
                     "package-lock.json", "web/pnpm-lock.yaml", "Cargo.lock", "go.sum"]:
            with self.subTest(path=path):
                code, out, err = self.claude(path)
                self.assertEqual(code, 2)
                self.assertIn(path, err)
                self.assertEqual(out, "")

    def test_allows_source_and_examples(self):
        for path in ["src/app.py", ".env.example", "README.md", "package.json", "docs/lock.md"]:
            with self.subTest(path=path):
                self.assertEqual(self.claude(path, tool="Write"), (0, "", ""))

    def test_codex_patch_checks_every_file(self):
        self.assertEqual(self.codex_patch("src/a.py", "src/b.py")[0], 0)
        code, _, err = self.codex_patch("src/a.py", "yarn.lock")
        self.assertEqual(code, 2)
        self.assertIn("yarn.lock", err)

    def test_copilot_gets_a_json_deny(self):
        code, out, _ = self.copilot("uv.lock")
        self.assertEqual(code, 0)
        decision = json.loads(out)
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("uv.lock", decision["permissionDecisionReason"])
        self.assertEqual(self.copilot("src/main.go", tool="create"), (0, "", ""))

    def test_protected_paths_file_adds_globs(self):
        pathlib.Path(self.root, ".protected-paths").write_text(
            "# generated\nsrc/generated/\nmigrations/*.sql\n", encoding="utf-8")
        self.assertEqual(self.claude("src/generated/api.ts")[0], 2)
        self.assertEqual(self.claude("migrations/0001_init.sql")[0], 2)
        self.assertEqual(self.claude("src/api.ts")[0], 0)

    def test_ignores_other_tools_and_bad_input(self):
        self.assertEqual(self.claude(".env", tool="Read"), (0, "", ""))
        proc = subprocess.run([sys.executable, str(HOOK)], input="{oops", text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0)


if __name__ == "__main__":
    unittest.main()
