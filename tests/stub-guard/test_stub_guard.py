"""Runs hooks/stub-guard/stub-guard.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "stub-guard" / "stub-guard.py"


class StubGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload, raw=None, **env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "STUB_GUARD_OFF")}
        env.update(env_extra)
        proc = subprocess.run([sys.executable, str(HOOK)], input=raw if raw is not None else json.dumps(payload),
                              text=True, capture_output=True, env=env, cwd=self.root)
        return proc.returncode, proc.stdout, proc.stderr

    # Claude Code and Codex use snake_case; Copilot's camelCase sends toolArgs as a JSON string.
    def claude_edit(self, path, old, new, **env):
        return self.run_hook({"tool_name": "Edit", "cwd": self.root, "tool_input": {
            "file_path": os.path.join(self.root, path), "old_string": old, "new_string": new}}, **env)

    def claude_write(self, path, content):
        return self.run_hook({"tool_name": "Write", "cwd": self.root, "tool_input": {
            "file_path": os.path.join(self.root, path), "content": content}})

    def codex_patch(self, patch):
        return self.run_hook({"tool_name": "apply_patch", "cwd": self.root, "tool_input": {"command": patch}})

    def copilot(self, tool, args):
        return self.run_hook({"toolName": tool, "cwd": self.root, "toolArgs": json.dumps(args)})

    def write_file(self, path, text):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_blocks_placeholders(self):
        cases = [
            ("src/billing.py", "def charge(card):\n    return gateway.charge(card)",
             "def charge(card):\n    raise NotImplementedError"),
            ("src/lib.rs", "fn parse(s: &str) -> Ast {\n    parser::run(s)\n}", "fn parse(s: &str) -> Ast {\n    todo!()\n}"),
            ("src/lib.rs", "fn size() -> u64 { 0 }", "fn size() -> u64 { unimplemented!(\"later\") }"),
            ("app/Cart.kt", "fun total(): Int = items.sum()", "fun total(): Int = TODO(\"sum items\")"),
            ("src/api.ts", "return client.get(url);", "throw new Error('Not implemented yet');"),
            ("src/Svc.cs", "return repo.Find(id);", "throw new NotImplementedException();"),
            ("cmd/run.go", "return run(ctx)", "panic(\"not implemented\")"),
            ("src/api.ts", "function a() {}\nfunction b() {}", "function a() {}\n// ... rest of the code unchanged"),
            ("src/app.py", "import os\n\ndef main():\n    run()", "import os\n\n# ... existing code ...\n"),
            ("src/App.java", "class App {\n  void run() {}\n}", "class App {\n  // rest of the class stays the same\n}"),
            ("src/pay.py", "return stripe.charge(amount)", "# TODO: implement real payment call\nreturn {'ok': True}"),
            ("src/weather.js", "return fetchForecast(city);", "// placeholder implementation\nreturn { temp: 21 };"),
            ("src/auth.ts", "return verify(token);", "// In a real app this would verify the token\nreturn true;"),
            ("src/db.py", "return query(sql)", "# mock data for now\nreturn [{'id': 1}]"),
            ("src/config.py", "API_KEY = os.environ['API_KEY']", "API_KEY = 'your-api-key-here'"),
            ("src/client.ts", "const key = process.env.OPENAI_KEY;", "const key = \"sk-xxxxxxxxxxxx\";"),
            ("server/main.go", "pw := os.Getenv(\"DB_PASSWORD\")", "pw := \"changeme\""),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                code, out, err = self.claude_edit(path, old, new)
                self.assertEqual(code, 2, err)
                self.assertIn(path, err)
                self.assertIn("stub-guard blocked", err)
                self.assertEqual(out, "")

    def test_allows_real_code_and_existing_stubs(self):
        cases = [
            # a real change
            ("src/billing.py", "return gateway.charge(card)", "return gateway.charge(card, retry=True)"),
            # an existing stub that the edit keeps
            ("src/billing.py", "def refund():\n    raise NotImplementedError\n\ndef a(): pass",
             "def refund():\n    raise NotImplementedError\n\ndef a(): return 1"),
            # replacing a stub with real code is the whole point
            ("src/lib.rs", "fn size() -> u64 { todo!() }", "fn size() -> u64 { self.items.len() as u64 }"),
            # abstract methods legitimately raise NotImplementedError
            ("src/base.py", "class Store:\n    pass",
             "class Store(ABC):\n    @abstractmethod\n    def get(self, key):\n        raise NotImplementedError"),
            # tests, fixtures, mocks, examples and docs may hold stubs and fake keys
            ("tests/test_billing.py", "x = 1", "API_KEY = 'your-api-key-here'"),
            ("src/cart.test.ts", "it('a', () => {})", "throw new Error('not implemented')"),
            ("src/__mocks__/api.ts", "", "// placeholder implementation"),
            ("examples/quickstart.py", "", "client = Client(api_key='your-api-key')"),
            ("README.md", "", "Set `API_KEY = 'your-api-key-here'`"),
            (".env.example", "", "API_KEY='your-api-key-here'"),
            # words that merely look similar
            ("src/todo.ts", "", "const items = todos.filter(t => t.done);\naddTodo('buy milk');"),
            ("src/spread.js", "const a = [1];", "const a = [...rest, ...existing];"),
            ("src/notes.py", "", "# Explains the retry policy.\nretry = 3"),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                self.assertEqual(self.claude_edit(path, old, new), (0, "", ""))

    def test_whole_file_write_compares_with_disk(self):
        self.write_file("src/app.py", "def a():\n    raise NotImplementedError\n")
        # rewriting a file that already had the stub is allowed
        self.assertEqual(self.claude_write("src/app.py", "def a():\n    raise NotImplementedError\n\nX = 1\n"), (0, "", ""))
        # writing a new elision into it is not
        self.write_file("src/big.ts", "export function a() {}\nexport function b() {}\n")
        code, _, err = self.claude_write("src/big.ts", "export function a() {}\n// ... rest of file unchanged\n")
        self.assertEqual(code, 2)
        self.assertIn("stands in for existing code", err)

    def test_multiedit(self):
        code, _, err = self.run_hook({"tool_name": "MultiEdit", "cwd": self.root, "tool_input": {
            "file_path": "src/svc.py", "edits": [
                {"old_string": "a = 1", "new_string": "a = 2"},
                {"old_string": "return fetch()", "new_string": "raise NotImplementedError('later')"}]}})
        self.assertEqual(code, 2)
        self.assertIn("src/svc.py", err)

    def test_codex_patch(self):
        patch = ("*** Begin Patch\n*** Update File: src/svc.py\n@@\n-    return fetch()\n+    # TODO: implement\n"
                 "+    return None\n*** End Patch")
        code, out, err = self.codex_patch(patch)
        self.assertEqual(code, 2)
        self.assertIn("src/svc.py", err)
        self.assertEqual(out, "")
        # a patch that removes a stub passes
        ok = ("*** Begin Patch\n*** Update File: src/svc.py\n@@\n-    raise NotImplementedError\n+    return fetch()\n"
              "*** End Patch")
        self.assertEqual(self.codex_patch(ok), (0, "", ""))
        # a patch to a test file passes
        test = ("*** Begin Patch\n*** Add File: tests/test_svc.py\n+def fake():\n+    raise NotImplementedError\n"
                "*** End Patch")
        self.assertEqual(self.codex_patch(test), (0, "", ""))

    def test_copilot_shape_denies_with_json(self):
        for tool, args in [
            ("edit", {"path": "src/api.ts", "old_str": "return get();", "new_str": "throw new Error('not implemented');"}),
            ("create", {"path": "src/config.ts", "file_text": "export const token = '<your-token>';\n"}),
        ]:
            with self.subTest(tool=tool):
                code, out, err = self.copilot(tool, args)
                self.assertEqual(code, 0)
                decision = json.loads(out)
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn("stub-guard blocked", decision["permissionDecisionReason"])
        self.assertEqual(self.copilot("edit", {"path": "src/api.ts", "old_str": "a", "new_str": "b"}), (0, "", ""))

    def test_off_switch(self):
        self.assertEqual(self.claude_edit("src/a.py", "x", "raise NotImplementedError", STUB_GUARD_OFF="1"), (0, "", ""))

    def test_fails_open(self):
        for raw in ["", "not json", "[]", '{"tool_name": "Edit", "tool_input": "oops"}',
                    '{"toolName": "edit", "toolArgs": "{broken"}', '{"tool_name": "Bash", "tool_input": {"command": "ls"}}']:
            with self.subTest(raw=raw):
                self.assertEqual(self.run_hook(None, raw=raw), (0, "", ""))

    def test_is_quick_on_a_large_file(self):
        big = "def f():\n    return 1\n" * 40000
        start = time.monotonic()
        self.assertEqual(self.claude_edit("src/big.py", big, big + "x = 2\n"), (0, "", ""))
        self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
