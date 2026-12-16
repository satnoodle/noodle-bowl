#!/usr/bin/env python3
"""stub-guard: stop a coding agent from passing off a placeholder as finished code.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending edit as JSON on stdin and refuses it when the edit adds, to a
source file, one of the things agents leave behind when they run out of road:

- a "not implemented" body (raise NotImplementedError, todo!(), TODO(),
  throw new Error("not implemented") and friends),
- a comment that stands in for code ("// ... rest of the code unchanged"),
  which in a whole-file write deletes the code it describes,
- a comment that admits the code is a stand-in ("placeholder implementation",
  "TODO: implement", "in a real app this would ..."),
- a made-up credential ("your-api-key-here", "sk-xxxxxxxx", "changeme").

Only what the edit adds counts: the hook compares the text before and after,
so stubs that were already there never block. Test files, fixtures, mocks,
examples and docs are left alone.

Python 3.8+ standard library only. It reads stdin and, for a whole-file write,
the file being replaced. It prints a decision and exits: no network, no
writes, no subprocesses. Set STUB_GUARD_OFF=1 in the environment you start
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

SOURCE_EXTS = (
    ".py", ".pyi", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts",
    ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".cs", ".fs", ".rb", ".php",
    ".swift", ".m", ".mm", ".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh",
    ".dart", ".ex", ".exs", ".lua", ".vue", ".svelte",
)
TEST_NAME = re.compile(
    r"(?:^test_.+\.py$|^conftest\.py$|_test\.(?:py|go|rb|exs?|dart)$|_spec\.rb$"
    r"|\.(?:test|spec)\.[cm]?[jt]sx?$"
    r"|Tests?\.(?:java|kt|cs|php|swift)$)"
)
SKIP_DIRS = {
    "test", "tests", "__tests__", "spec", "specs", "testing", "testdata",
    "fixtures", "__fixtures__", "mocks", "__mocks__", "stubs",
    "example", "examples", "sample", "samples", "docs", "doc",
}

COMMENT = r"(?:#|//|/\*|--|<!--|\*)"

# (label, pattern, advice). Each pattern is counted in the text before and after the edit.
RULES = [
    ("a 'not implemented' body",
     re.compile(r"\bNotImplemented(?:Error|Exception)\b|\b(?:todo|unimplemented)!\s*\(|(?-i:\bTODO)\s*\(\s*[\"')]"
                r"|\b(?:throw|raise|panic|fatalError|abort)\b[^\n]{0,80}?\bnot\s+(?:yet\s+)?implemented\b",
                re.IGNORECASE),
     "Write the real implementation. If you can't yet, stop and tell the user what is missing."),
    ("a comment that stands in for existing code",
     re.compile(COMMENT + r"[ \t]*(?:\.\.\.|…)[ \t]*[(\[]?[ \t]*(?:the[ \t]+)?"
                r"(?:rest|existing|remaining|previous|other|same|unchanged|more|original)\b"
                r"|" + COMMENT + r"[ \t]*(?:the[ \t]+)?rest[ \t]+of[ \t]+(?:the[ \t]+)?"
                r"(?:code|file|implementation|function|class|method|logic|component)\b"
                r"|" + COMMENT + r"[ \t]*(?:\.\.\.[ \t]*)?(?:existing|unchanged|original)[ \t]+"
                r"(?:code|logic|implementation|methods?|functions?)\b",
                re.IGNORECASE),
     "Write out the full code. An elision comment in place of code deletes the code it stands for."),
    ("a comment that says the code is a stand-in",
     re.compile(COMMENT + r"[^\n]*?\b(?:TODO|FIXME)\b[:\s-]*(?:implement|add[ \t]+(?:the[ \t]+)?(?:real|actual)"
                r"|replace[ \t]+(?:this|with)|wire[ \t]+(?:this[ \t]+)?up|hook[ \t]+(?:this[ \t]+)?up)\b"
                r"|" + COMMENT + r"[^\n]*?\b(?:placeholder|stub(?:bed)?|dummy|fake|mock(?:ed)?|simulated)[ \t]+"
                r"(?:implementation|logic|response|data|value|result|version|for[ \t]+now)\b"
                r"|" + COMMENT + r"[^\n]*?\bin[ \t]+a[ \t]+real[ \t]+(?:implementation|app|application|system|scenario|world|project)\b",
                re.IGNORECASE),
     "Write the real code, or stop and tell the user what you couldn't build and why."),
    ("a made-up credential",
     re.compile(r"[\"'`](?:<?your[-_ ]?(?:api[-_ ]?|access[-_ ]?|secret[-_ ]?)?(?:key|token|secret|password)"
                r"(?:[-_ ]?here)?>?|<your[-_ ][^>\"'`\n]{1,40}>|sk-(?:x{6,}|\.{3}|your)[^\"'`\n]{0,40}"
                r"|replace[-_ ]?me|change[-_ ]?me|x{8,})[\"'`]",
                re.IGNORECASE),
     "Read the value from configuration or an environment variable, and ask the user if you don't know where it lives."),
]
ABSTRACT_NEAR = re.compile(r"abstract", re.IGNORECASE)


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


def in_scope(path):
    """Source files only, and not tests, fixtures, mocks, examples or docs."""
    parts = path.split("/")
    name = parts[-1]
    if not name.endswith(SOURCE_EXTS) or TEST_NAME.search(name):
        return False
    return not any(part.lower() in SKIP_DIRS for part in parts[:-1])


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
    """Yield (path, old text, new text) for every file the edit touches."""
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
        yield path, old, new
        return
    new = first(tool_input, NEW_KEYS)
    if new is None:
        return
    old = first(tool_input, OLD_KEYS)
    if old is None and tool in ("write", "create"):
        old = read_existing(path, root)
    yield path, old or "", new


def patch_changes(patch):
    """Split a Codex patch into per-file removed and added lines."""
    current = None
    files = []
    for line in patch.splitlines():
        header = PATCH_HEADER.match(line)
        if header:
            current = {"path": header.group(2).strip(), "old": [], "new": []}
            files.append(current)
        elif current is None or line.startswith("*** "):
            continue
        elif line.startswith("+"):
            current["new"].append(line[1:])
        elif line.startswith("-"):
            current["old"].append(line[1:])
    for f in files:
        yield f["path"], "\n".join(f["old"]), "\n".join(f["new"])


def count(pattern, text, label):
    """Count matches; a 'not implemented' inside an abstract method is fine."""
    total = 0
    for match in pattern.finditer(text):
        if label == RULES[0][0]:
            before = text[max(0, match.start() - 300):match.start()]
            if ABSTRACT_NEAR.search("\n".join(before.splitlines()[-4:])):
                continue
        total += 1
    return total


def verdict(path, old, new):
    if not in_scope(path):
        return None
    for label, pattern, advice in RULES:
        if count(pattern, new, label) > count(pattern, old, label):
            return f"stub-guard blocked an edit to {path}: it adds {label}. {advice}"
    return None


def main():
    if os.environ.get("STUB_GUARD_OFF") == "1":
        return 0
    try:
        agent, tool, tool_input, cwd = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    tool = tool.lower()
    if tool not in EDIT_TOOLS:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    for path, old, new in changes(tool, tool_input, root):
        message = verdict(relative(path, root), old, new)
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
