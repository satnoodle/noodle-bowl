"""Runs hooks/bulk-edit-guard/bulk-edit-guard.py the way each agent calls it."""
import json
import os
import pathlib
import subprocess
import sys
import time
import unittest

HOOK = pathlib.Path(__file__).resolve().parents[2] / "hooks" / "bulk-edit-guard" / "bulk-edit-guard.py"

PY_SWEEP = """python3 - <<'PY'
from pathlib import Path
for p in Path("src").rglob("*.py"):
    p.write_text(p.read_text().replace("old", "new"))
PY"""
PY_OPEN_SWEEP = """python3 -c "
import glob
for f in glob.glob('src/*.c'):
    s = open(f).read()
    open(f, 'w').write(s.replace('a', 'b'))
" """
NODE_SWEEP = ("node -e \"const fs=require('fs');for(const f of fs.readdirSync('.')){"
              "fs.writeFileSync(f, fs.readFileSync(f,'utf8').replace('a','b'))}\"")

BLOCKED = {
    "sed -i 's/foo/bar/g' src/*.ts": "bulk-inplace",
    "sed -i 's/foo/bar/g' **/*.ts": "bulk-inplace",
    "sed -i '' 's/foo/bar/' src/*.ts": "bulk-inplace",
    "sed -Ei 's/foo/bar/' $(git ls-files '*.py')": "bulk-inplace",
    "sed --in-place -e 's/a/b/' lib/*.rb": "bulk-inplace",
    "cd web && sed -i 's/a/b/' a.ts b.ts c.ts d.ts e.ts f.ts": "bulk-inplace",
    "perl -pi -e 's/foo/bar/' src/*.go": "bulk-inplace",
    "perl -0pi -e 's/foo/bar/' `git ls-files`": "bulk-inplace",
    "gawk -i inplace '{print $1}' data/*.txt": "bulk-inplace",
    "grep -rl foo src | xargs sed -i 's/foo/bar/g'": "bulk-inplace",
    "git grep -lz foo | xargs -0 -n 1 perl -pi -e 's/foo/bar/'": "bulk-inplace",
    "find . -name '*.py' -exec sed -i 's/foo/bar/' {} +": "bulk-inplace",
    "fd -e ts -x sed -i 's/a/b/'": "bulk-inplace",
    'for f in src/*.ts; do sed -i "s/a/b/" "$f"; done': "bulk-inplace",
    'for f in $(git ls-files); do\n  sed -i "s/a/b/" "$f"\ndone': "bulk-inplace",
    'grep -rl foo . | while read -r f; do sed -i "s/foo/bar/" "${f}"; done': "bulk-inplace",
    "Get-ChildItem -Recurse *.cs | ForEach-Object { (Get-Content $_) -replace 'a','b' | Set-Content $_ }":
        "bulk-inplace",
    PY_SWEEP: "script-rewrite",
    PY_OPEN_SWEEP: "script-rewrite",
    NODE_SWEEP: "script-rewrite",
    "sort names.txt > names.txt": "self-overwrite",
    "jq '.version = \"2\"' package.json > ./package.json": "self-overwrite",
    "cat config.yml | sed 's/a/b/' > config.yml": "self-overwrite",
    "sed 's/a/b/' < app.conf > app.conf": "self-overwrite",
    "grep -v DEBUG .env.example 2>/dev/null > .env.example": "self-overwrite",
    "python3 -c \"p='a.c'; open(p, 'w').write(open(p).read().upper())\"": "self-overwrite",
}

ALLOWED = [
    "sed -i 's/foo/bar/' src/app.ts",
    "sed -i 's/a.*/b/' src/app.ts src/util.ts",
    "sed -i -e 's/a*/b/' -e 's/c?/d/' src/app.ts",
    "sed -i.bak 's/foo/bar/' src/*.ts",
    "sed -i .bak 's/foo/bar/' src/*.ts",
    "sed -i 's/a/b/' /tmp/work/*.txt",
    "sed -n '1,40p' src/*.ts",
    "sed 's/a/b/' src/*.ts | head",
    "perl -ne 'print if /foo/' src/*.go",
    "perl -Ilib -e 'print 1' *.txt",
    "grep -rl foo src | xargs grep -n bar",
    "find . -name '*.py' -exec wc -l {} +",
    'for f in a.ts b.ts; do sed -i "s/a/b/" "$f"; done',
    'for f in src/*.ts; do wc -l "$f"; done; sed -i "s/a/b/" src/app.ts',
    "sort names.txt > sorted.txt && mv sorted.txt names.txt",
    "sort -u names.txt >> names.txt",
    "grep config settings.json > config",
    "grep '>' notes.md",
    "echo notes.md > notes.md",
    "cat a.txt > /dev/null",
    "npm test > test.log 2>&1; tail -20 test.log",
    "cat log.txt; echo done > log.txt",
    "cat > src/app.py <<'EOF'\nsed -i 's/a/b/' src/*.ts\nEOF",
    "git commit -m \"stop running sed -i 's/a/b/' src/*.ts\"",
    "echo \"sort f > f\"",
    "# sed -i 's/a/b/' *.ts\nls",
    "python3 -c \"import glob, json; json.dump(glob.glob('*.py'), open('out.json', 'w'))\"",
    "python3 -c \"from pathlib import Path; p = Path('a.py'); p.write_text(p.read_text().upper())\"",
    "python3 scripts/build_index.py",
    "npx prettier --write 'src/**/*.ts'",
    "echo 'unclosed",
    "cat <<",
    "",
]


def run(payload, env=None):
    proc = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload), text=True,
                          capture_output=True, env={**os.environ, **(env or {})})
    return proc.returncode, proc.stdout, proc.stderr


def claude(command, tool="Bash"):
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"command": command}}


def copilot(command, tool="bash"):
    return {"toolName": tool, "toolArgs": json.dumps({"command": command}), "cwd": "/repo"}


class BulkEditGuardTest(unittest.TestCase):
    def test_blocks_in_claude_and_codex(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, err = run(claude(command))
                self.assertEqual((code, out), (2, ""))
                self.assertIn(f"({rule})", err)

    def test_blocks_in_copilot(self):
        for command, rule in BLOCKED.items():
            with self.subTest(command=command):
                code, out, _ = run(copilot(command))
                self.assertEqual(code, 0)
                decision = json.loads(out)
                self.assertEqual(decision["permissionDecision"], "deny")
                self.assertIn(f"({rule})", decision["permissionDecisionReason"])

    def test_allows_targeted_edits_and_reads(self):
        for command in ALLOWED:
            with self.subTest(command=command):
                self.assertEqual(run(claude(command)), (0, "", ""))
                self.assertEqual(run(copilot(command)), (0, "", ""))

    def test_message_says_what_to_do(self):
        self.assertIn("grep -rn", run(claude("sed -i 's/a/b/' *.ts"))[2])
        self.assertIn("move it into place", run(claude("sort a > a"))[2])

    def test_ignores_other_tools(self):
        self.assertEqual(run(claude("sort a > a", tool="Write")), (0, "", ""))
        self.assertEqual(run(copilot("sort a > a", tool="view")), (0, "", ""))

    def test_command_given_as_a_list(self):
        payload = {"tool_name": "shell", "tool_input": {"command": ["bash", "-lc", "sed -i 's/a/b/' *.ts"]}}
        self.assertEqual(run(payload)[0], 2)

    def test_allow_list_skips_a_rule(self):
        env = {"BULK_EDIT_GUARD_ALLOW": "bulk-inplace, script-rewrite"}
        self.assertEqual(run(claude("sed -i 's/a/b/' *.ts"), env), (0, "", ""))
        self.assertEqual(run(claude("sort a > a"), env)[0], 2)

    def test_bad_input_fails_open(self):
        for raw in ("not json", "[]", "", '{"tool_name": "Bash", "tool_input": "sort a > a"}', '{"toolName": null}'):
            with self.subTest(raw=raw):
                proc = subprocess.run([sys.executable, str(HOOK)], input=raw, text=True, capture_output=True)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, "", ""))

    def test_long_commands_stay_quick(self):
        write = "python3 -c \"" + "open(p,'w').write(" * 2_500 + "\""
        for command in ("echo " + "a" * 200_000, "echo " + "a" * 49_000, "ls | " * 9_000 + "wc", "$(" * 20_000,
                        "ls | % { " * 5_000, "cat <<A\n" * 6_000, write):
            start = time.monotonic()
            with self.subTest(command=command[:20]):
                run(claude(command))
                self.assertLess(time.monotonic() - start, 5)


if __name__ == "__main__":
    unittest.main()
