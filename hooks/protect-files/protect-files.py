#!/usr/bin/env python3
"""protect-files: keep a coding agent's edit tools off files it should never hand-edit.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending edit as JSON on stdin and refuses it when a target file is a
secret (.env, keys, certificates), a lockfile that the package manager owns,
or anything under .git/. Add your own globs, one per line, in a
.protected-paths file at the repo root.

Python 3.8+ standard library only. It reads stdin and .protected-paths,
prints a decision and exits: no network, no writes, no subprocesses.
"""
import fnmatch
import json
import os
import re
import sys

EDIT_TOOLS = {
    # Claude Code (also what Codex and Copilot report in Claude-style payloads)
    "edit", "write", "multiedit", "notebookedit",
    # Codex
    "apply_patch",
    # Copilot camelCase payloads
    "create", "str_replace_editor", "str_replace", "insert",
}
PATH_KEYS = ("file_path", "path", "filePath", "notebook_path", "target_file")
PATCH_KEYS = ("command", "input", "patch")
PATCH_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$|^\*\*\* Move to: (.+)$", re.M)

# (glob, why). Globs match the path from the repo root and the bare file name.
DEFAULTS = [
    (".env", "it holds secrets"),
    (".env.*", "it holds secrets"),
    ("*.pem", "it is a key or certificate"),
    ("*.key", "it is a private key"),
    ("*.p12", "it is a key store"),
    ("id_rsa*", "it is an SSH key"),
    ("id_ed25519*", "it is an SSH key"),
    (".git/*", "git owns it"),
    ("package-lock.json", "npm writes it: run npm install"),
    ("npm-shrinkwrap.json", "npm writes it: run npm install"),
    ("pnpm-lock.yaml", "pnpm writes it: run pnpm install"),
    ("yarn.lock", "yarn writes it: run yarn install"),
    ("bun.lock", "bun writes it: run bun install"),
    ("Cargo.lock", "cargo writes it: run cargo update"),
    ("poetry.lock", "poetry writes it: run poetry lock"),
    ("uv.lock", "uv writes it: run uv lock"),
    ("Pipfile.lock", "pipenv writes it: run pipenv lock"),
    ("Gemfile.lock", "bundler writes it: run bundle install"),
    ("composer.lock", "composer writes it: run composer update"),
    ("go.sum", "go writes it: run go mod tidy"),
]
# Examples and templates are meant to be edited.
ALLOWED = (".env.example", ".env.sample", ".env.template", ".env.dist")


def read_call(raw):
    """Return (agent, tool name, tool input) for either payload shape."""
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


def targets(tool_input):
    """Every file path the edit would touch."""
    found = [str(tool_input[k]) for k in PATH_KEYS if isinstance(tool_input.get(k), str)]
    for key in PATCH_KEYS:
        value = tool_input.get(key)
        if isinstance(value, list):
            value = "\n".join(str(v) for v in value)
        if isinstance(value, str):
            found += [(a or b).strip() for a, b in PATCH_FILE.findall(value)]
    return [f for f in found if f]


def relative(path, root):
    path = path.replace("\\", "/")
    root = root.replace("\\", "/").rstrip("/")
    if root and path.startswith(root + "/"):
        path = path[len(root) + 1:]
    while path.startswith("./"):
        path = path[2:]
    return path


def load_rules(root):
    rules = list(DEFAULTS)
    extra = os.path.join(root, ".protected-paths")
    try:
        with open(extra, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#"):
                    rules.append((line, "it is listed in .protected-paths"))
    except OSError:
        pass
    return rules


def protected(path, rules):
    """Return why the path is protected, or None."""
    name = path.rsplit("/", 1)[-1]
    if name in ALLOWED:
        return None
    for glob, why in rules:
        glob = glob.lstrip("/")
        if glob.endswith("/"):
            glob += "*"  # a folder protects everything under it
        if "/" in glob:
            if fnmatch.fnmatchcase(path, glob) or fnmatch.fnmatchcase("/" + path, "*/" + glob):
                return why
        elif fnmatch.fnmatchcase(name, glob):
            return why
    return None


def main():
    try:
        agent, tool, tool_input, cwd = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    if tool.lower() not in EDIT_TOOLS:
        return 0
    root = os.environ.get("CLAUDE_PROJECT_DIR") or cwd
    rules = load_rules(root)
    for target in targets(tool_input):
        path = relative(target, root)
        why = protected(path, rules)
        if why:
            message = (f"protect-files blocked an edit to {path}: {why}. "
                       "Leave it alone, or ask the user to change it.")
            if agent == "copilot":
                print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
                return 0
            print(message, file=sys.stderr)
            return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent
    return 0


if __name__ == "__main__":
    sys.exit(main())
