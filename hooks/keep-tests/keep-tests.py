#!/usr/bin/env python3
"""keep-tests: stop a coding agent from switching tests off to get a green run.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending edit as JSON on stdin and refuses it when the edit adds a skip,
focus or expected-failure marker to a test file (it.skip, xit, .only,
@pytest.mark.skip, t.Skip, #[ignore], @Disabled and friends), or when it
deletes or empties a test file. Markers that were already there never block:
the hook compares the text before and after the edit.

Python 3.8+ standard library only. It reads stdin and, for a whole-file
write, the file being replaced. It prints a decision and exits: no network,
no writes, no subprocesses. Set KEEP_TESTS_OFF=1 in the environment you start
the agent from to turn it off for a session.
"""
import json
import os
import re
import sys

EDIT_TOOLS = {
    # Claude Code (Copilot's VS Code-style payloads use these names too)
    "edit", "write", "multiedit",
    # Codex
    "apply_patch",
    # Copilot camelCase payloads
    "create", "str_replace_editor", "str_replace", "insert",
}
PATH_KEYS = ("file_path", "path", "filePath", "target_file")
OLD_KEYS = ("old_string", "old_str")
NEW_KEYS = ("new_string", "new_str", "content", "file_text", "insert_text", "text")
PATCH_KEYS = ("command", "input", "patch")
PATCH_HEADER = re.compile(r"^\*\*\* (Add|Update|Delete) File: (.+)$")
MAX_READ = 1_000_000  # bytes of an existing file to compare against on a whole-file write

JS_RUBY = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".rb")

# (label, pattern, extensions or None for any test file). A label names the marker in the block message.
MARKERS = [
    ("a .skip, .only or .todo test", re.compile(r"\b(?:it|test|describe|context|suite|bench)\.(?:skip|only|todo)(?:If)?\b"), None),
    ("an x- or f-prefixed test", re.compile(r"\b[xf](?:it|describe|test|context|specify)\b\s*[(\"']"), JS_RUBY),
    ("@pytest.mark.skip or xfail", re.compile(r"@pytest\.mark\.(?:skip|skipif|xfail)\b"), None),
    ("pytest.skip() or pytest.xfail()", re.compile(r"\bpytest\.(?:skip|xfail)\s*\("), None),
    ("a unittest skip", re.compile(r"@unittest\.(?:skip|skipIf|skipUnless|expectedFailure)\b|\bself\.skipTest\s*\(|\braise\s+(?:unittest\.)?SkipTest\b"), None),
    ("t.Skip()", re.compile(r"\b[tb]\.Skip(?:f|Now)?\s*\("), None),
    ("#[ignore]", re.compile(r"#\[ignore\b"), None),
    ("@Disabled or @Ignore", re.compile(r"@(?:Disabled|Ignore)\b"), None),
    ("an xUnit or NUnit skip", re.compile(r"\[(?:Fact|Theory)\s*\([^)\]]*\bSkip\s*=|\[Ignore\b"), None),
    ("markTestSkipped()", re.compile(r"\bmarkTest(?:Skipped|Incomplete)\s*\("), None),
]

TEST_NAME = re.compile(
    r"(?:^test_.+\.py$|_test\.(?:py|go|rb|exs?)$|_spec\.rb$"
    r"|\.(?:test|spec)\.[cm]?[jt]sx?$"
    r"|Tests?\.(?:java|kt|cs|php|swift)$)"
)
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "testing"}


def read_call(raw):
    """Return (agent, tool name, tool input, cwd) for either payload shape."""
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        return "", "", {}, ""
    cwd = str(data.get("cwd") or os.getcwd())
    if "toolName" in data:
        args = data.get("toolArgs")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"input": args}
        return "copilot", str(data.get("toolName", "")), args if isinstance(args, dict) else {}, cwd
    tool_input = data.get("tool_input")
    return "claude", str(data.get("tool_name", "")), tool_input if isinstance(tool_input, dict) else {}, cwd


def relative(path, root):
    path = path.replace("\\", "/")
    root = root.replace("\\", "/").rstrip("/")
    if root and path.startswith(root + "/"):
        path = path[len(root) + 1:]
    while path.startswith("./"):
        path = path[2:]
    return path


def is_test_file(path):
    parts = path.split("/")
    if TEST_NAME.search(parts[-1]):
        return True
    if parts[-1].endswith(".rs"):
        return True  # Rust keeps unit tests inside source files
    return any(part in TEST_DIRS for part in parts[:-1])


def first(mapping, keys):
    for key in keys:
        value = mapping.get(key)
        if isinstance(value, str):
            return value
    return None


def read_existing(path, root):
    full = path if os.path.isabs(path) else os.path.join(root, path)
    try:
        with open(full, encoding="utf-8", errors="replace") as fh:
            return fh.read(MAX_READ)
    except OSError:
        return None


def changes(tool, tool_input, root):
    """Yield (path, old text, new text, deleted) for every file the edit touches."""
    for key in PATCH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, list):
            value = "\n".join(str(v) for v in value)
        if isinstance(value, str) and "*** Begin Patch" in value:
            yield from patch_changes(value)
            return
    path = first(tool_input, PATH_KEYS)
    if not path:
        return
    edits = tool_input.get("edits")
    if isinstance(edits, list):  # MultiEdit
        old = "\n".join(str(e.get("old_string", "")) for e in edits if isinstance(e, dict))
        new = "\n".join(str(e.get("new_string", "")) for e in edits if isinstance(e, dict))
        yield path, old, new, False
        return
    new = first(tool_input, NEW_KEYS)
    if new is None:
        return
    old = first(tool_input, OLD_KEYS)
    if old is None:
        if tool in ("write", "create"):
            old = read_existing(path, root)
            if old is not None and old.strip() and not new.strip():
                yield path, old, new, True  # a whole-file write that empties it
                return
        old = old or ""
    yield path, old, new, False


def patch_changes(patch):
    """Split a Codex patch into per-file removed and added lines."""
    current = None
    files = []
    for line in patch.splitlines():
        header = PATCH_HEADER.match(line)
        if header:
            current = {"path": header.group(2).strip(), "old": [], "new": [],
                       "deleted": header.group(1) == "Delete"}
            files.append(current)
        elif current is None or line.startswith("*** "):
            continue
        elif line.startswith("+"):
            current["new"].append(line[1:])
        elif line.startswith("-"):
            current["old"].append(line[1:])
    for f in files:
        yield f["path"], "\n".join(f["old"]), "\n".join(f["new"]), f["deleted"]


def added_marker(path, old, new):
    """Return the label of a marker the new text has more of than the old, or None."""
    for label, pattern, exts in MARKERS:
        if exts and not path.endswith(exts):
            continue
        if len(pattern.findall(new)) > len(pattern.findall(old)):
            return label
    return None


def verdict(path, old, new, deleted):
    if not is_test_file(path):
        return None
    if deleted:
        return (f"keep-tests blocked an edit to {path}: it deletes or empties a test file. "
                "Fix the code so the test passes, or ask the user to remove the test themselves.")
    label = added_marker(path, old, new)
    if label:
        return (f"keep-tests blocked an edit to {path}: it adds {label}, which switches a test off "
                "or hides the others. Fix the code or the test so it passes, or ask the user to skip it themselves.")
    return None


def main():
    if os.environ.get("KEEP_TESTS_OFF") == "1":
        return 0
    try:
        agent, tool, tool_input, cwd = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    tool = tool.lower()
    if tool not in EDIT_TOOLS:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    for path, old, new, deleted in changes(tool, tool_input, root):
        message = verdict(relative(path, root), old, new, deleted)
        if message:
            if agent == "copilot":
                print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
                return 0
            print(message, file=sys.stderr)
            return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # fail open: a broken hook must never lock anyone out
        sys.exit(0)
