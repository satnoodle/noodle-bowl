#!/usr/bin/env python3
"""no-swallowed-errors: stop a coding agent from hiding a failure it couldn't fix.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending edit as JSON on stdin and refuses it when the edit adds code that
catches an error and then does nothing with it:

- Python: a bare `except:` or `except Exception:` whose only body is `pass`,
  `...` or `continue`, and `contextlib.suppress(Exception)`,
- JavaScript, TypeScript, Java, Kotlin, C#, PHP, Swift, Dart and friends:
  an empty `catch { }` block (comments don't count as handling), and a
  promise `.catch(() => {})` or `.catch(() => null)`,
- Go: `_ = err`, and an empty `if err != nil { }`,
- Rust: an `Err(_) => {}` or `Err(_) => ()` match arm,
- Ruby: an empty `rescue ... end` block, and the `rescue nil` modifier.

Only what the edit adds counts: the hook compares the text before and after,
so code that already swallowed an error never blocks. Docs, examples and
fixtures are left alone.

Python 3.8+ standard library only. It reads stdin and, for a whole-file write,
the file being replaced. It prints a decision and exits: no network, no
writes, no subprocesses. Set NO_SWALLOWED_ERRORS_OFF=1 in the environment you
start the agent from to turn it off for a session.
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

SKIP_DIRS = {"docs", "doc", "example", "examples", "sample", "samples", "fixtures", "__fixtures__", "testdata"}

C_LIKE = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".java", ".kt", ".kts",
          ".scala", ".cs", ".php", ".swift", ".dart", ".groovy", ".c", ".cc", ".cpp", ".cxx",
          ".hpp", ".h", ".m", ".mm", ".vue", ".svelte")
COMMENTS = r"(?:\s|//[^\n]*|/\*.*?\*/)*"

ADVICE = ("Handle it: catch only the error you expect, and log it with context, return it or re-raise it. "
          "If ignoring it really is right, stop and ask the user.")

# (extensions, label, pattern). Each pattern is counted in the text before and after the edit.
RULES = [
    ((".py", ".pyi"), "an except that only passes",
     re.compile(r"^[ \t]*except(?:[ \t]*\(?[ \t]*(?:Base)?Exception[ \t]*\)?(?:[ \t]+as[ \t]+\w+)?)?[ \t]*:"
                r"[ \t]*(?:#[^\n]*)?(?:\n[ \t]*(?:#[^\n]*)?)*?[ \t]*(?:pass|\.\.\.|continue)[ \t]*(?:#[^\n]*)?$",
                re.MULTILINE)),
    ((".py", ".pyi"), "suppress(Exception)",
     re.compile(r"\bsuppress\(\s*(?:Base)?Exception\s*\)")),
    (C_LIKE, "an empty catch block",
     re.compile(r"\bcatch\b\s*(?:\([^()]*\))?\s*\{" + COMMENTS + r"\}", re.DOTALL)),
    ((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte"),
     "a .catch() that drops the error",
     re.compile(r"\.catch\(\s*(?:async\s+)?(?:\(\s*\w*\s*(?::\s*\w+\s*)?\)|\w+)\s*=>\s*"
                r"(?:\{" + COMMENTS + r"\}|null|undefined|void\s+0|\(\s*\)|false|\[\s*\])\s*\)"
                r"|\.catch\(\s*(?:async\s+)?function\s*\w*\s*\([^()]*\)\s*\{" + COMMENTS + r"\}\s*\)"
                r"|\.catch\(\s*(?:noop|_\.noop|\(\)\s*=>\s*\{\s*\})\s*\)", re.DOTALL)),
    ((".go",), "a discarded err",
     re.compile(r"^[ \t]*_[ \t]*=[ \t]*err\b|\bif[ \t]+err[ \t]*!=[ \t]*nil[ \t]*\{" + COMMENTS + r"\}",
                re.MULTILINE | re.DOTALL)),
    ((".rs",), "an Err(_) arm that does nothing",
     re.compile(r"\bErr\(\s*_\w*\s*\)\s*=>\s*(?:\{\s*\}|\(\s*\))")),
    ((".rb", ".rake"), "an empty rescue",
     re.compile(r"\brescue\b[^\n]*\n(?:[ \t]*(?:#[^\n]*|nil)?\n)*?[ \t]*end\b|\brescue[ \t]+nil\b")),
]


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
    """Split a Codex patch into per-file old and new text, keeping context lines on both sides."""
    current = None
    files = []
    for line in patch.splitlines():
        header = PATCH_HEADER.match(line)
        if header:
            current = {"path": header.group(2).strip(), "old": [], "new": []}
            files.append(current)
        elif current is None or line.startswith("*** ") or line.startswith("@@"):
            continue
        elif line.startswith("+"):
            current["new"].append(line[1:])
        elif line.startswith("-"):
            current["old"].append(line[1:])
        else:
            text = line[1:] if line.startswith(" ") else line
            current["old"].append(text)
            current["new"].append(text)
    for f in files:
        yield f["path"], "\n".join(f["old"]), "\n".join(f["new"])


def verdict(path, old, new):
    parts = path.split("/")
    if any(part.lower() in SKIP_DIRS for part in parts[:-1]):
        return None
    name = parts[-1].lower()
    for exts, label, pattern in RULES:
        if name.endswith(exts) and len(pattern.findall(new)) > len(pattern.findall(old)):
            return f"no-swallowed-errors blocked an edit to {path}: it adds {label}, which hides the failure. {ADVICE}"
    return None


def main():
    if os.environ.get("NO_SWALLOWED_ERRORS_OFF") == "1":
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
