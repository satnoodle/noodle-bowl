"""Runs the script embedded in workflows/narrated-comments.yml against sample diffs."""
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest

WORKFLOW = pathlib.Path(__file__).resolve().parents[2] / "workflows" / "narrated-comments.yml"


def embedded_script():
    text = WORKFLOW.read_text(encoding="utf-8")
    m = re.search(r"<<'PY'\n(.*?)\n\s*PY\n", text, re.S)
    lines = m.group(1).splitlines()
    indent = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
    return "\n".join(l[indent:] for l in lines) + "\n"


def diff(path, *added, start=1):
    """A unified diff (-U0) that adds the given lines to path."""
    head = f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +{start},{len(added)} @@\n"
    return head + "".join(f"+{line}\n" for line in added)


class NarratedCommentsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.script = self.root / "_check.py"
        self.script.write_text(embedded_script(), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, text, **env_extra):
        patch = self.root / "pr.diff"
        patch.write_text(text, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_STEP_SUMMARY", "FAIL_ON_FINDINGS", "SKIP")}
        env.update(env_extra)
        return subprocess.run([sys.executable, "-I", str(self.script), str(patch)],
                              cwd=self.root, env=env, capture_output=True, text=True)

    def warnings(self, result):
        return re.findall(r"^::warning file=([^,]+),line=(\d+)::", result.stdout, re.M)

    def test_flags_narration_in_python_and_typescript(self):
        text = diff("app/cache.py",
                    "def get(key):",
                    "    # Added a retry here because the cache was flaky",
                    "    value = load(key)  # now uses the shared pool",
                    "    return value",
                    start=10)
        text += diff("web/api.ts",
                     "// Changed as requested in review",
                     "const x = 1; // previously this was 2",
                     "/* The old implementation leaked sockets */")
        r = self.run_check(text)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.warnings(r), [("app/cache.py", "11"), ("app/cache.py", "12"),
                                            ("web/api.ts", "1"), ("web/api.ts", "2"), ("web/api.ts", "3")])
        self.assertIn("5 added comment(s)", r.stdout)

    def test_comments_about_the_code_pass(self):
        text = diff("svc/retry.go",
                    "// Retry three times: the upstream drops about 1% of connections.",
                    "// Keys are case-insensitive, so normalise before lookup.",
                    'url := "https://example.com/now uses"  // TTL in seconds',
                    "x := a // b")
        text += diff("tools/build.sh", "#!/usr/bin/env bash", "# Exit on the first error.", "set -e")
        r = self.run_check(text)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.warnings(r), [])
        self.assertIn("No added comment narrates the change.", r.stdout)

    def test_markers_inside_strings_are_not_comments(self):
        r = self.run_check(diff("a.py", 'msg = "# Added by the agent"', "s = 'x' + \"# now uses y\""))
        self.assertEqual(self.warnings(r), [])

    def test_docs_changelogs_and_skip_globs_are_ignored(self):
        text = diff("README.md", "# Added a quick start")
        text += diff("CHANGELOG.md", "- Added retries")
        text += diff("gen/client.py", "# Updated by the generator")
        r = self.run_check(text, SKIP="gen/*")
        self.assertEqual(self.warnings(r), [])

    def test_removed_lines_and_deleted_files_are_ignored(self):
        text = ("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\n@@ -3 +2,0 @@\n-# Added a retry\n"
                "diff --git a/y.py b/y.py\n--- a/y.py\n+++ /dev/null\n@@ -1 +0,0 @@\n-# Changed this\n")
        r = self.run_check(text)
        self.assertEqual(self.warnings(r), [])

    def test_line_numbers_follow_hunks(self):
        text = ("diff --git a/m.rb b/m.rb\n--- a/m.rb\n+++ b/m.rb\n"
                "@@ -1,0 +2,1 @@\n+x = 1\n"
                "@@ -9,0 +40,2 @@\n+y = 2\n+# Fixed the off-by-one from before\n")
        r = self.run_check(text)
        self.assertEqual(self.warnings(r), [("m.rb", "41")])

    def test_block_comment_across_lines(self):
        r = self.run_check(diff("lib.c", "/*", " * Parses the header.", " * Refactored to avoid a copy.", " */", "int x;"))
        self.assertEqual(self.warnings(r), [("lib.c", "3")])

    def test_one_word_headings_in_strings_are_ignored(self):
        r = self.run_check(diff("t.py", 'NOTES = """', "### Added", "- A thing.", '"""'))
        self.assertEqual(self.warnings(r), [])

    def test_opt_out_marker(self):
        r = self.run_check(diff("a.py", "# Previously returned None; callers rely on the empty list. narration-ok"))
        self.assertEqual(self.warnings(r), [])

    def test_fail_on_findings(self):
        text = diff("a.py", "# Updated to handle the new format")
        self.assertEqual(self.run_check(text).returncode, 0)
        self.assertEqual(self.run_check(text, FAIL_ON_FINDINGS="true").returncode, 1)
        self.assertEqual(self.run_check(diff("a.py", "# Handles both formats."), FAIL_ON_FINDINGS="true").returncode, 0)

    def test_paths_are_escaped_in_annotations(self):
        r = self.run_check(diff("odd,name:x.py", "# Added this"))
        self.assertIn("::warning file=odd%2Cname%3Ax.py,line=1::", r.stdout)

    def test_summary_is_written(self):
        out = self.root / "summary.md"
        self.run_check(diff("a.py", "# Switched to the new parser"), GITHUB_STEP_SUMMARY=str(out))
        body = out.read_text(encoding="utf-8")
        self.assertIn("## Narrated comments", body)
        self.assertIn("| `a.py` | 1 |", body)


if __name__ == "__main__":
    unittest.main()
