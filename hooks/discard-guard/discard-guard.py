#!/usr/bin/env python3
"""discard-guard: stop a coding agent from quietly throwing away uncommitted edits.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending shell command as JSON on stdin and refuses the git commands that
overwrite or drop work git has no copy of: checking out or restoring files
over local edits, forced switches, dropping stashes, force-deleting branches,
force-removing worktrees and force-removing modified files. Everything else
passes. It pairs with shell-guard, which covers git reset --hard and git clean.

Python 3.8+ standard library only. It reads stdin, prints a decision and
exits: no network, no subprocesses, and it never opens a file. To tell a file
from a branch name it only asks whether that path exists (os.path.exists).

Skip rules with DISCARD_GUARD_ALLOW, a comma-separated list of rule ids set in
the shell the agent starts from, e.g. DISCARD_GUARD_ALLOW=stash-drop.
"""
import json
import os
import re
import shlex
import sys

SHELL_TOOLS = {"bash", "shell", "powershell", "exec_command", "local_shell"}

SAVE_FIRST = "Save a copy first with git stash push -- <paths> (or commit to a branch), or ask the user."

REASONS = {
    "checkout-paths": "git checkout onto file paths overwrites their uncommitted edits with no undo. " + SAVE_FIRST,
    "restore-worktree": "git restore on the working tree overwrites uncommitted edits with no undo. "
                        "Use git restore --staged to only unstage, or " + SAVE_FIRST[0].lower() + SAVE_FIRST[1:],
    "force-switch": "a forced checkout or switch throws away every uncommitted edit that is in the way. "
                    "Switch without --force and deal with what git reports, or ask the user.",
    "stash-drop": "dropping or clearing stashes deletes saved work. Leave the stash, or show it with "
                  "git stash show -p and ask the user.",
    "branch-force-delete": "git branch -D deletes a branch even when its commits are merged nowhere. "
                           "Use git branch -d, which refuses unmerged work, or ask the user.",
    "worktree-force-remove": "git worktree remove --force deletes a worktree with its uncommitted edits. "
                             "Commit or stash in that worktree first, or ask the user.",
    "rm-force": "git rm --force deletes files even when they have uncommitted edits. "
                "Use git rm --cached to only untrack them, or ask the user.",
}

PREFIXES = {"sudo", "doas", "command", "exec", "nohup", "time", "env", "xargs"}
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
CHECKOUT_OPTS_WITH_VALUE = {"--conflict", "--pathspec-from-file", "--recurse-submodules"}
NEW_BRANCH = {"-b", "-B", "--orphan"}
SEGMENT = re.compile(r"&&|\|\||[;\n|&]")


def read_call(raw):
    """Return (agent, tool name, tool input, cwd) for either payload shape.

    Claude Code and Codex send snake_case tool_name and tool_input. Copilot's
    camelCase events send toolName and toolArgs, where toolArgs is usually a
    JSON string. All three send cwd.
    """
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        return "", "", {}, ""
    cwd = str(data.get("cwd") or "")
    if "toolName" in data:
        args = data.get("toolArgs")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"command": args}
        return "copilot", str(data.get("toolName", "")), args if isinstance(args, dict) else {}, cwd
    tool_input = data.get("tool_input")
    return "claude", str(data.get("tool_name", "")), tool_input if isinstance(tool_input, dict) else {}, cwd


def command_of(tool_input):
    cmd = tool_input.get("command", tool_input.get("cmd", ""))
    if isinstance(cmd, list):
        cmd = " ".join(shlex.quote(str(c)) for c in cmd)
    return str(cmd)


def words(segment):
    try:
        tokens = shlex.split(segment)
    except ValueError:
        tokens = segment.split()
    while tokens and (tokens[0] in PREFIXES or re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[0])):
        tokens = tokens[1:]
    if tokens:
        tokens[0] = tokens[0].rsplit("/", 1)[-1]
    return tokens


def short_flags(tokens):
    return "".join(t[1:] for t in tokens if re.match(r"^-[A-Za-z]+$", t))


def has(rest, long_name, short=""):
    return long_name in rest or bool(short and short in short_flags(rest))


def looks_like_path(arg, base):
    """True for a pathspec git would treat as files: '.', a glob, ':/' or an existing path."""
    if arg in {".", "./", ":/", ":."} or any(c in arg for c in "*?[") or arg.startswith(":("):
        return True
    path = arg if os.path.isabs(arg) else os.path.join(base, arg)
    return os.path.exists(path)


def positional(rest, with_value=()):
    out, i = [], 0
    while i < len(rest):
        a = rest[i]
        if a == "--":
            break
        if a.startswith("-"):
            i += 2 if a in with_value else 1
            continue
        out.append(a)
        i += 1
    return out


def check_checkout(rest, base):
    if has(rest, "--force", "f") or "--discard-changes" in rest:
        return "force-switch"
    if any(a in NEW_BRANCH for a in rest) or set(short_flags(rest)) & {"b", "B"}:
        return None  # creating a branch keeps local edits
    if "--" in rest and rest[rest.index("--") + 1:]:
        return "checkout-paths"
    args = positional(rest, CHECKOUT_OPTS_WITH_VALUE)
    if args and any(looks_like_path(a, base) for a in args):
        return "checkout-paths"
    return None


def check_restore(rest):
    staged = has(rest, "--staged", "S")
    worktree = has(rest, "--worktree", "W")
    if staged and not worktree:
        return None
    return "restore-worktree"


def check_git(args, base):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] == "-C" and i + 1 < len(args):
            base = args[i + 1] if os.path.isabs(args[i + 1]) else os.path.join(base, args[i + 1])
        i += 2 if args[i] in GIT_OPTS_WITH_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    if sub == "checkout":
        return check_checkout(rest, base)
    if sub == "switch" and (has(rest, "--force", "f") or "--discard-changes" in rest):
        return "force-switch"
    if sub == "restore":
        return check_restore(rest)
    if sub == "stash" and rest[:1] in (["drop"], ["clear"]):
        return "stash-drop"
    if sub == "branch":
        flags = short_flags(rest)
        if "D" in flags or (("--delete" in rest or "d" in flags) and ("--force" in rest or "f" in flags)):
            return "branch-force-delete"
    if sub == "worktree" and rest[:1] == ["remove"] and has(rest[1:], "--force", "f"):
        return "worktree-force-remove"
    if sub == "rm" and has(rest, "--force", "f") and not has(rest, "--cached"):
        return "rm-force"
    return None


def check(command, base=".", allow=()):
    """Return the id of the first rule the command breaks, or None."""
    for segment in SEGMENT.split(command):
        tokens = words(segment)
        if tokens and tokens[0] == "git":
            rule = check_git(tokens[1:], base)
            if rule and rule not in allow:
                return rule
    return None


def main():
    try:
        agent, tool, tool_input, cwd = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    if tool.lower() not in SHELL_TOOLS:
        return 0
    allow = {a.strip() for a in os.environ.get("DISCARD_GUARD_ALLOW", "").split(",") if a.strip()}
    try:
        rule = check(command_of(tool_input), cwd or os.getcwd(), allow)
    except Exception:  # a hook must never lock the agent out, so any surprise passes
        return 0
    if not rule:
        return 0
    message = f"discard-guard blocked this command ({rule}): {REASONS[rule]}"
    if agent == "copilot":
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent


if __name__ == "__main__":
    sys.exit(main())
