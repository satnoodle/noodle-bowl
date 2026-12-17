"""Runs the script embedded in workflows/dangling-refs.yml against small git repos."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

WORKFLOW = pathlib.Path(__file__).resolve().parents[2] / "workflows" / "dangling-refs.yml"


def embedded_script():
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"<<'PY'\n(.*?)\n\s*PY\n", text, re.S)
    lines = m.group(1).splitlines()
    indent = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
    return "\n".join(l[indent:] for l in lines) + "\n"


class DanglingRefsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.script = self.root / "_check.py"
        self.script.write_text(embedded_script(), encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.com")
        self.git("config", "user.name", "test")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True, text=True).stdout

    def write(self, files):
        for path, body in files.items():
            target = self.repo / path
            if body is None:
                target.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(body, encoding="utf-8")

    def commit(self, files, message):
        self.write(files)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD").strip()

    def move(self, old, new):
        (self.repo / new).parent.mkdir(parents=True, exist_ok=True)
        self.git("mv", old, new)

    def run_check(self, base, **env_extra):
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "FAIL_ON_FINDINGS", "SKIP")}
        env.update(env_extra)
        return subprocess.run([sys.executable, "-I", str(self.script), base],
                              cwd=self.repo, env=env, capture_output=True, text=True)

    def warnings(self, result):
        return re.findall(r"^::warning file=([^,]+),line=(\d+)::still points at (\S+?),", result.stdout, re.M)

    def test_deleted_script_still_named_in_config_docs_and_dockerfile(self):
        base = self.commit({
            "scripts/old_build.sh": "echo build\n",
            "Makefile": "build:\n\tbash scripts/old_build.sh\n",
            "Dockerfile": "FROM alpine\nCOPY ./scripts/old_build.sh /app/\n",
            "docs/setup.md": "Run [the build](../scripts/old_build.sh) first.\n",
            "ci/run.sh": 'bash "$ROOT/tools/old_build.sh"\n',
        }, "base")
        self.commit({"scripts/old_build.sh": None}, "drop the old build script")
        r = self.run_check(base)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sorted(self.warnings(r)), [
            ("Dockerfile", "2", "scripts/old_build.sh"),
            ("Makefile", "2", "scripts/old_build.sh"),
            ("ci/run.sh", "1", "scripts/old_build.sh"),
            ("docs/setup.md", "1", "scripts/old_build.sh"),
        ])
        self.assertIn("deleted", r.stdout)

    def test_renamed_module_with_relative_imports(self):
        base = self.commit({
            "web/legacy/auth.ts": "export const login = 1;\n",
            "web/app.ts": "import { login } from './legacy/auth';\nimport x from './other';\n",
            "web/other.ts": "export default 2;\n",
            "web/pages/home.tsx": 'import { login } from "../legacy/auth";\n',
        }, "base")
        self.move("web/legacy/auth.ts", "web/session/auth.ts")
        self.commit({"web/pages/home.tsx": 'import { login } from "../session/auth";\n'}, "move auth")
        r = self.run_check(base)
        self.assertEqual(self.warnings(r), [("web/app.ts", "1", "web/legacy/auth.ts")])
        self.assertIn("renamed to web/session/auth.ts", r.stdout)

    def test_python_module_paths(self):
        base = self.commit({
            "src/shop/pricing.py": "RATE = 1\n",
            "src/shop/cart.py": "from shop.pricing import RATE\nfrom shop import pricing\nfrom shop import cart_tools\n",
            "tests/test_cart.py": "import shop.pricing as p\nmock.patch('shop.pricing.RATE')\nshop.pricing_v2 = 1\n",
        }, "base")
        self.commit({"src/shop/pricing.py": None}, "remove pricing")
        r = self.run_check(base)
        self.assertEqual(self.warnings(r), [
            ("src/shop/cart.py", "1", "src/shop/pricing.py"),
            ("src/shop/cart.py", "2", "src/shop/pricing.py"),
            ("tests/test_cart.py", "1", "src/shop/pricing.py"),
            ("tests/test_cart.py", "2", "src/shop/pricing.py"),
        ])

    def test_emptied_folder_is_reported(self):
        base = self.commit({
            "tools/gen/a.py": "x = 1\n",
            "tools/gen/b.py": "y = 2\n",
            "tools/keep.py": "z = 3\n",
            "pyproject.toml": '[tool.ruff]\nexclude = ["tools/gen/"]\n',
        }, "base")
        self.commit({"tools/gen/a.py": None, "tools/gen/b.py": None}, "drop generator")
        r = self.run_check(base)
        self.assertEqual(self.warnings(r), [("pyproject.toml", "2", "tools/gen/")])
        self.assertIn("removed with its whole folder", r.stdout)

    def test_clean_pull_request_passes(self):
        base = self.commit({
            "lib/util.js": "module.exports = 1;\n",
            "lib/main.js": "const u = require('./util');\n",
            "README.md": "See lib/main.js.\n",
        }, "base")
        self.move("lib/util.js", "lib/util.ts")
        self.commit({}, "convert util to TypeScript")
        r = self.run_check(base)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.warnings(r), [])
        self.assertIn("nothing in the repo still points at them", r.stdout)

    def test_no_removed_files(self):
        base = self.commit({"a.txt": "a\n"}, "base")
        self.commit({"b.txt": "b\n"}, "add b")
        r = self.run_check(base)
        self.assertEqual(r.returncode, 0)
        self.assertIn("deletes or renames no files", r.stdout)

    def test_lookalike_paths_and_urls_are_not_references(self):
        base = self.commit({
            "app/config.py": "A = 1\n",
            "app/config_test.py": "B = 2\n",
            "notes.md": ("vendor/app/config.py is theirs\n"
                         "https://example.com/app/config.py\n"
                         "app/config.pyc\napp/config_test.py\n"),
        }, "base")
        self.commit({"app/config.py": None}, "remove config")
        r = self.run_check(base)
        self.assertEqual(self.warnings(r), [])

    def test_skip_changelog_and_marker(self):
        base = self.commit({
            "old/thing.rb": "1\n",
            "CHANGELOG.md": "- Removed old/thing.rb\n",
            "Rakefile": "load 'old/thing.rb' # dangling-ok: loaded only on old installs\n",
            "docs/notes.txt": "old/thing.rb\n",
        }, "base")
        self.commit({"old/thing.rb": None}, "remove thing")
        r = self.run_check(base, SKIP="docs/*")
        self.assertEqual(self.warnings(r), [])

    def test_fail_on_findings(self):
        base = self.commit({"a/gone.sh": "x\n", "run.sh": "bash a/gone.sh\n"}, "base")
        self.commit({"a/gone.sh": None}, "remove")
        summary = self.root / "summary.md"
        r = self.run_check(base, FAIL_ON_FINDINGS="true", GITHUB_STEP_SUMMARY=str(summary))
        self.assertEqual(r.returncode, 1)
        self.assertIn("| `run.sh` | 1 | `a/gone.sh` | deleted |", summary.read_text())
        self.assertEqual(self.run_check(base).returncode, 0)


if __name__ == "__main__":
    unittest.main()
