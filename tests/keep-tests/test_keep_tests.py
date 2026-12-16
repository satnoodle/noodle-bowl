"""Runs hooks/keep-tests/keep-tests.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "keep-tests" / "keep-tests.py"


class KeepTestsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload, raw=None, **env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "KEEP_TESTS_OFF")}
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

    def test_blocks_new_skip_markers(self):
        cases = [
            ("tests/test_api.py", "def test_login():", "@pytest.mark.skip\ndef test_login():"),
            ("tests/test_api.py", "def test_x(self):\n    a()", "def test_x(self):\n    self.skipTest('flaky')\n    a()"),
            ("src/cart.test.ts", "it('adds', () => {", "it.skip('adds', () => {"),
            ("src/cart.spec.js", "test('adds', () => {", "test.only('adds', () => {"),
            ("web/__tests__/nav.jsx", "describe('nav', () => {", "xdescribe('nav', () => {"),
            ("pkg/store_test.go", "func TestPut(t *testing.T) {", "func TestPut(t *testing.T) {\n\tt.Skip(\"later\")"),
            ("src/lib.rs", "#[test]\nfn parses() {", "#[test]\n#[ignore]\nfn parses() {"),
            ("src/test/java/CartTest.java", "@Test\nvoid adds() {", "@Disabled\n@Test\nvoid adds() {"),
            ("Cart.Tests/CartTests.cs", "[Fact]", "[Fact(Skip = \"flaky\")]"),
            ("spec/cart_spec.rb", "it 'adds' do", "xit 'adds' do"),
            ("tests/CartTest.php", "$this->assertTrue($ok);", "$this->markTestSkipped('later');"),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                code, out, err = self.claude_edit(path, old, new)
                self.assertEqual(code, 2, err)
                self.assertIn(path, err)
                self.assertIn("keep-tests blocked", err)
                self.assertEqual(out, "")

    def test_allows_real_fixes_and_existing_skips(self):
        cases = [
            ("tests/test_api.py", "assert total == 3", "assert total == 4"),
            # moving an existing skip is not adding one
            ("tests/test_api.py", "@pytest.mark.skip\ndef test_a():\n    pass", "@pytest.mark.skip\ndef test_a():\n    assert True"),
            # removing a skip is welcome
            ("src/cart.test.ts", "it.skip('adds', () => {", "it('adds', () => {"),
            # not a test file
            ("src/app.py", "def run():", "@pytest.mark.skip\ndef run():"),
            # model.fit in a Python test is not a focused test
            ("tests/test_model.py", "model = Model()", "model = Model()\nmodel.fit(x, y)"),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                self.assertEqual(self.claude_edit(path, old, new), (0, "", ""))

    def test_whole_file_write_compares_with_disk(self):
        test_file = pathlib.Path(self.root, "tests", "test_db.py")
        test_file.parent.mkdir()
        test_file.write_text("import pytest\n\n@pytest.mark.skip\ndef test_old():\n    pass\n", encoding="utf-8")
        # keeps the existing skip and adds a real test: fine
        self.assertEqual(self.claude_write("tests/test_db.py", test_file.read_text() + "\ndef test_new():\n    assert 1\n"),
                         (0, "", ""))
        # adds a second skip: blocked
        code, _, err = self.claude_write("tests/test_db.py", test_file.read_text() + "\n@pytest.mark.xfail\ndef test_new():\n    pass\n")
        self.assertEqual(code, 2)
        self.assertIn("xfail", err)
        # empties the file: blocked
        code, _, err = self.claude_write("tests/test_db.py", "")
        self.assertEqual(code, 2)
        self.assertIn("deletes or empties", err)

    def test_codex_patch(self):
        update = ("*** Begin Patch\n*** Update File: src/a.py\n@@\n-x = 1\n+x = 2\n"
                  "*** Update File: tests/test_a.py\n@@\n def test_a():\n-    assert x == 1\n+    assert x == 2\n*** End Patch\n")
        self.assertEqual(self.codex_patch(update), (0, "", ""))
        skip = ("*** Begin Patch\n*** Update File: tests/test_a.py\n@@\n+@pytest.mark.skip(reason='flaky')\n def test_a():\n*** End Patch\n")
        code, _, err = self.codex_patch(skip)
        self.assertEqual(code, 2)
        self.assertIn("tests/test_a.py", err)
        delete = "*** Begin Patch\n*** Delete File: tests/test_a.py\n*** End Patch\n"
        code, _, err = self.codex_patch(delete)
        self.assertEqual(code, 2)
        self.assertIn("deletes or empties", err)
        self.assertEqual(self.codex_patch("*** Begin Patch\n*** Delete File: src/old.py\n*** End Patch\n"), (0, "", ""))

    def test_copilot_gets_a_json_deny(self):
        code, out, err = self.copilot("edit", {"path": "src/cart.test.ts", "old_str": "it('adds'", "new_str": "it.only('adds'"})
        self.assertEqual((code, err), (0, ""))
        decision = json.loads(out)
        self.assertEqual(decision["permissionDecision"], "deny")
        self.assertIn("src/cart.test.ts", decision["permissionDecisionReason"])
        self.assertEqual(self.copilot("create", {"path": "tests/test_new.py", "file_text": "def test_ok():\n    assert 1\n"}),
                         (0, "", ""))
        self.assertIn("deny", self.copilot("create", {"path": "tests/test_new.py", "file_text": "@pytest.mark.skip\ndef test_ok(): pass"})[1])

    def test_vs_code_style_copilot_payload(self):
        code, _, err = self.run_hook({"hook_event_name": "PreToolUse", "tool_name": "Edit", "cwd": self.root,
                                      "tool_input": {"path": "pkg/x_test.go", "old_str": "{", "new_str": "{\n\tt.Skipf(\"no\")"}})
        self.assertEqual(code, 2)
        self.assertIn("t.Skip()", err)

    def test_switch_off_and_fail_open(self):
        args = ("tests/test_api.py", "def test_a():", "@pytest.mark.skip\ndef test_a():")
        self.assertEqual(self.claude_edit(*args, KEEP_TESTS_OFF="1"), (0, "", ""))
        self.assertEqual(self.run_hook(None, raw="{oops"), (0, "", ""))
        self.assertEqual(self.run_hook(None, raw="[1, 2]"), (0, "", ""))
        self.assertEqual(self.run_hook({"tool_name": "Bash", "tool_input": {"command": "pytest"}}), (0, "", ""))
        self.assertEqual(self.run_hook({"tool_name": "Edit", "tool_input": {"file_path": 3, "edits": "x"}}), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
