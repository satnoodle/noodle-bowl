#!/usr/bin/env python3
"""shell-guard: stop a coding agent's shell commands that destroy work.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending tool call as JSON on stdin and refuses shell commands that wipe
whole directories, rewrite shared history, throw away uncommitted work, skip
git hooks or pipe a download straight into a shell. Everything else passes.

Python 3.8+ standard library only. It reads stdin, prints a decision and
exits: no network, no files, no subprocesses.

Skip rules for one repo or session with SHELL_GUARD_ALLOW, a comma-separated
list of rule ids, e.g. SHELL_GUARD_ALLOW=hard-reset,clean.
"""
import json
import os
import re
import shlex
import sys

SHELL_TOOLS = {"bash", "shell", "powershell", "exec_command", "local_shell"}

REASONS = {
    "rm-root": "a recursive rm on /, ~, $HOME, ., .. or * deletes far more than one task needs. "
               "Delete the specific paths instead.",
    "force-push": "force-pushing rewrites shared history. Use --force-with-lease on your own branch, "
                  "or ask the user first.",
    "hard-reset": "git reset --hard throws away uncommitted work. Run git stash first, or ask the user.",
    "clean": "git clean -f deletes untracked files for good. Run git clean -n to list them, then ask the user.",
    "no-verify": "--no-verify skips the repo's git hooks (tests, lint, secret scans). Fix what the hook reports instead.",
    "pipe-to-shell": "piping a download into a shell runs code nobody has read. Download it, read it, then run it.",
    "chmod-777": "chmod 777 makes files writable by every user. Grant only the bit you need, such as u+x.",
    "disk-wipe": "this writes straight to a disk device.",
}

WIDE_TARGETS = {"/", "/*", "~", "~/", "~/*", "$HOME", "${HOME}", "$HOME/", "$HOME/*",
                ".", "./", "./*", "..", "../", "../*", "*"}
PREFIXES = {"sudo", "doas", "command", "exec", "nohup", "time", "env", "xargs"}
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
SKIPS_HOOKS = {"commit", "push", "merge", "rebase", "am", "cherry-pick", "revert"}

SEGMENT = re.compile(r"&&|\|\||[;\n|&]")
PIPE_TO_SHELL = re.compile(
    r"\b(?:curl|wget)\b[^;&\n]*\|\s*(?:sudo\s+)?(?:ba|z|da|k|fi)?sh\b"
    r"|\b(?:curl|wget)\b[^;&\n]*\|\s*(?:sudo\s+)?python3?\b"
    r"|\b(?:iex|Invoke-Expression)\b",
    re.I,
)
CHMOD_777 = re.compile(r"\bchmod\s+(?:-\S+\s+)*(?:0?777|a\+rwx)(?=\s|$)")
DISK = re.compile(r"\bmkfs(?:\.\w+)?\b|\bdd\b[^;&|\n]*\bof=/dev/(?!null\b|zero\b)|>\s*/dev/(?:sd[a-z]|nvme\d|disk\d)")


def read_call(raw):
    """Return (agent, tool name, tool input) for either payload shape.

    Claude Code and Codex send snake_case: tool_name and tool_input.
    Copilot's camelCase events send toolName and toolArgs, where toolArgs
    is usually a JSON string.
    """
    data = json.loads(raw) if raw.strip() else {}
    if not isinstance(data, dict):
        return "", "", {}
    if "toolName" in data:
        args = data.get("toolArgs")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"command": args}
        return "copilot", str(data.get("toolName", "")), args if isinstance(args, dict) else {}
    tool_input = data.get("tool_input")
    return "claude", str(data.get("tool_name", "")), tool_input if isinstance(tool_input, dict) else {}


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


def check_rm(args):
    recursive = "--recursive" in args or any(c in short_flags(args) for c in "rR")
    targets = [a for a in args if not a.startswith("-")]
    return recursive and any(t in WIDE_TARGETS for t in targets)


def check_git(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTS_WITH_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    flags = short_flags(rest)
    if sub == "push":
        if "--force" in rest or "f" in flags or any(a.startswith("+") for a in rest):
            return "force-push"
    if sub == "reset" and "--hard" in rest:
        return "hard-reset"
    if sub == "clean" and ("--force" in rest or "f" in flags):
        return "clean"
    if sub in SKIPS_HOOKS and ("--no-verify" in rest or (sub == "commit" and "n" in flags)):
        return "no-verify"
    return None


def check(command, allow=()):
    """Return the id of the first rule the command breaks, or None."""
    hits = []
    if PIPE_TO_SHELL.search(command):
        hits.append("pipe-to-shell")
    if CHMOD_777.search(command):
        hits.append("chmod-777")
    if DISK.search(command):
        hits.append("disk-wipe")
    for segment in SEGMENT.split(command):
        tokens = words(segment)
        if not tokens:
            continue
        if tokens[0] == "rm" and check_rm(tokens[1:]):
            hits.append("rm-root")
        elif tokens[0] == "git":
            rule = check_git(tokens[1:])
            if rule:
                hits.append(rule)
    for rule in hits:
        if rule not in allow:
            return rule
    return None


def main():
    try:
        agent, tool, tool_input = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    if tool.lower() not in SHELL_TOOLS:
        return 0
    allow = {a.strip() for a in os.environ.get("SHELL_GUARD_ALLOW", "").split(",") if a.strip()}
    rule = check(command_of(tool_input), allow)
    if not rule:
        return 0
    message = f"shell-guard blocked this command ({rule}): {REASONS[rule]}"
    if agent == "copilot":
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent


if __name__ == "__main__":
    sys.exit(main())
