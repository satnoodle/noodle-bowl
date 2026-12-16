"""Runs hooks/no-swallowed-errors/no-swallowed-errors.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "no-swallowed-errors" / "no-swallowed-errors.py"


class NoSwallowedErrorsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, payload, raw=None, **env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_PROJECT_DIR", "NO_SWALLOWED_ERRORS_OFF")}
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

    def test_blocks_swallowed_errors(self):
        cases = [
            ("src/sync.py", "data = fetch()", "try:\n    data = fetch()\nexcept:\n    pass"),
            ("src/sync.py", "data = fetch()", "try:\n    data = fetch()\nexcept Exception as e:  # ignore\n    pass"),
            ("src/sync.py", "save(row)", "try:\n    save(row)\nexcept BaseException: ..."),
            ("src/loop.py", "for r in rows:\n    save(r)",
             "for r in rows:\n    try:\n        save(r)\n    except Exception:\n        # skip bad rows\n        continue"),
            ("src/sync.py", "os.remove(p)", "with suppress(Exception):\n    os.remove(p)"),
            ("src/api.ts", "const user = await load(id);", "let user;\ntry { user = await load(id); } catch (e) {}"),
            ("src/api.ts", "parse(body);", "try {\n  parse(body);\n} catch {\n  // ignore\n}"),
            ("src/App.java", "conn.close();", "try { conn.close(); } catch (IOException e) { /* nothing */ }"),
            ("src/Svc.cs", "File.Delete(p);", "try { File.Delete(p); } catch (Exception) { }"),
            ("app/Repo.kt", "db.save(x)", "try { db.save(x) } catch (e: Exception) {}"),
            ("src/client.js", "await send(msg);", "send(msg).catch(() => {});"),
            ("src/client.ts", "return get(url);", "return get(url).catch((_err: unknown) => null);"),
            ("src/client.js", "return post(x);", "return post(x).catch(function (e) { });"),
            ("cmd/main.go", "if err := run(); err != nil {\n\treturn err\n}", "err := run()\n_ = err"),
            ("cmd/main.go", "return run()", "if err != nil {\n}\nreturn nil"),
            ("src/lib.rs", "let v = parse(s)?;", "match parse(s) {\n    Ok(v) => use_it(v),\n    Err(_) => {}\n}"),
            ("app/sync.rb", "push!", "begin\n  push!\nrescue => e\nend"),
            ("app/sync.rb", "value = fetch", "value = fetch rescue nil"),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                code, out, err = self.claude_edit(path, old, new)
                self.assertEqual(code, 2, f"expected a block: {err}")
                self.assertIn("no-swallowed-errors blocked", err)
                self.assertIn(path, err)
                self.assertEqual(out, "")

    def test_allows_handled_errors_and_existing_code(self):
        cases = [
            ("src/sync.py", "data = fetch()",
             "try:\n    data = fetch()\nexcept TimeoutError as e:\n    log.warning('fetch timed out: %s', e)\n    raise"),
            # a narrow except is a choice, not a swallow
            ("src/cfg.py", "v = d['k']", "try:\n    v = d['k']\nexcept KeyError:\n    pass"),
            # pass elsewhere is fine
            ("src/base.py", "", "class Plugin:\n    pass"),
            # an existing swallow that the edit keeps
            ("src/old.py", "try:\n    a()\nexcept:\n    pass\nx = 1", "try:\n    a()\nexcept:\n    pass\nx = 2"),
            # removing a swallow is the point
            ("src/api.ts", "try { a(); } catch (e) {}", "try { a(); } catch (e) { logger.error('a failed', e); throw e; }"),
            ("src/api.ts", "", "try { a(); } catch (e) { report(e); }"),
            ("src/client.js", "", "send(msg).catch((err) => log.error(err));"),
            ("cmd/main.go", "", "if err != nil {\n\treturn fmt.Errorf(\"run: %w\", err)\n}"),
            ("src/lib.rs", "", "match parse(s) {\n    Ok(v) => v,\n    Err(e) => return Err(e.into()),\n}"),
            ("app/sync.rb", "", "begin\n  push!\nrescue Timeout::Error => e\n  retry_later(e)\nend"),
            # docs, examples and fixtures may show bad code on purpose
            ("docs/errors.py", "", "try:\n    a()\nexcept:\n    pass"),
            ("examples/demo.ts", "", "try { a(); } catch {}"),
            ("README.md", "", "Never write `catch (e) {}`."),
            # words that merely look similar
            ("src/net.ts", "", "const catchAll = { };\nfunction catcher() { return 1; }"),
        ]
        for path, old, new in cases:
            with self.subTest(path=path, new=new):
                self.assertEqual(self.claude_edit(path, old, new), (0, "", ""))

    def test_whole_file_write_compares_with_disk(self):
        full = os.path.join(self.root, "src", "app.py")
        os.makedirs(os.path.dirname(full))
        with open(full, "w", encoding="utf-8") as fh:
            fh.write("try:\n    a()\nexcept:\n    pass\n")
        self.assertEqual(self.claude_write("src/app.py", "try:\n    a()\nexcept:\n    pass\nX = 1\n"), (0, "", ""))
        code, _, err = self.claude_write("src/app.py", "try:\n    a()\nexcept:\n    pass\ntry:\n    b()\nexcept:\n    pass\n")
        self.assertEqual(code, 2)
        self.assertIn("except", err)

    def test_multiedit(self):
        code, _, err = self.run_hook({"tool_name": "MultiEdit", "cwd": self.root, "tool_input": {
            "file_path": "src/svc.ts", "edits": [
                {"old_string": "a = 1", "new_string": "a = 2"},
                {"old_string": "await save();", "new_string": "await save().catch(() => {});"}]}})
        self.assertEqual(code, 2)
        self.assertIn("src/svc.ts", err)

    def test_codex_patch(self):
        patch = ("*** Begin Patch\n*** Update File: src/svc.py\n@@ def sync():\n     try:\n         push()\n"
                 "-    except Exception as e:\n-        raise SyncError(e)\n+    except Exception:\n+        pass\n*** End Patch")
        code, out, err = self.codex_patch(patch)
        self.assertEqual(code, 2)
        self.assertIn("src/svc.py", err)
        self.assertEqual(out, "")
        ok = ("*** Begin Patch\n*** Update File: src/svc.py\n@@\n     except Exception:\n-        pass\n"
              "+        log.exception('sync failed')\n+        raise\n*** End Patch")
        self.assertEqual(self.codex_patch(ok), (0, "", ""))

    def test_copilot_shape_denies_with_json(self):
        for tool, args in [
            ("edit", {"path": "src/api.ts", "old_str": "load();", "new_str": "try { load(); } catch {}"}),
            ("create", {"path": "cmd/tool.go", "file_text": "package main\n\nfunc main() {\n\terr := run()\n\t_ = err\n}\n"}),
        ]:
            with self.subTest(tool=tool):
                code, out, err = self.copilot(tool, args)
                self.assertEqual(code, 0)
                decision = json.loads(out)
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn("no-swallowed-errors blocked", decision["permissionDecisionReason"])
        self.assertEqual(self.copilot("edit", {"path": "src/api.ts", "old_str": "a", "new_str": "b"}), (0, "", ""))

    def test_off_switch(self):
        self.assertEqual(self.claude_edit("src/a.ts", "x", "try { x } catch {}", NO_SWALLOWED_ERRORS_OFF="1"),
                         (0, "", ""))

    def test_fails_open(self):
        for raw in ["", "not json", "[]", '{"tool_name": "Edit", "tool_input": "oops"}',
                    '{"toolName": "edit", "toolArgs": "{broken"}', '{"tool_name": "Bash", "tool_input": {"command": "ls"}}']:
            with self.subTest(raw=raw):
                self.assertEqual(self.run_hook(None, raw=raw), (0, "", ""))

    def test_is_quick_on_a_large_file(self):
        big = "function f() {\n  try { a(); } catch (e) { log(e); }\n}\n" * 30000
        start = time.monotonic()
        self.assertEqual(self.claude_edit("src/big.ts", big, big + "const x = 2;\n"), (0, "", ""))
        self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
