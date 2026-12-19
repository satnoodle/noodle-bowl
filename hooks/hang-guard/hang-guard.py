#!/usr/bin/env python3
"""hang-guard: stop a coding agent's shell commands that never finish.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. An agent's
shell has no keyboard and waits for each command to exit. A test runner in
watch mode, a dev server in the foreground, `tail -f`, an editor or an
interactive git command never exits there, so the session sits frozen until a
timeout. This hook refuses those commands before they start and tells the
agent how to run them so they end.

Python 3.8+ standard library only. It reads stdin, prints a decision and
exits: no network, no files, no subprocesses.

Skip rules for one repo or session with HANG_GUARD_ALLOW, a comma-separated
list of rule ids, e.g. HANG_GUARD_ALLOW=server,follow.
"""
import json
import os
import re
import shlex
import sys

SHELL_TOOLS = {"bash", "shell", "powershell", "exec_command", "local_shell"}

REASONS = {
    "watch": "watch mode waits for file changes and never exits. Run the tests or build once "
             "(for example vitest run, jest without --watch, tsc without -w).",
    "server": "a dev server in the foreground never exits. Start it in the background with its output "
              "in a log file (cmd > server.log 2>&1 &), use your tool's background option, "
              "or wrap it in timeout.",
    "follow": "following a log never exits. Read the last lines instead (tail -n 100, logs --tail 100).",
    "editor": "editors and full-screen tools need a terminal and a keyboard the agent doesn't have. "
              "Read files with cat or sed -n, and edit them with your edit tool.",
    "git-editor": "this git command opens an editor, which waits or fails without a terminal. Pass the message with -m, use --no-edit, "
                  "or for a rebase set GIT_SEQUENCE_EDITOR to a script.",
    "git-interactive": "interactive git (-i, -p) waits for keystrokes the agent can't send. Stage or reset named files, "
                       "or ask the user to do this step.",
}

PREFIXES = {"sudo", "doas", "command", "exec", "nohup", "time", "env"}
RUNNERS = {"npx", "bunx", "pnpx"}
PKG = {"npm", "pnpm", "yarn", "bun"}
SERVER_SCRIPTS = {"dev", "start", "serve", "preview", "develop", "server"}
GIT_OPTS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}

# Tools whose watch flag is --watch / --watchAll, and which also take -w for it.
WATCH_TOOLS = {"jest", "vitest", "tsc", "webpack", "rollup", "esbuild", "babel", "sass",
               "tailwindcss", "mocha", "node", "deno", "bun", "ava", "karma", "parcel", "tsup"}
SHORT_W = {"tsc", "mocha", "rollup", "babel", "webpack", "vitest", "sass", "tailwindcss"}
ALWAYS_WATCH = {"nodemon", "ptw", "pytest-watch", "watchexec", "watchman-make", "chokidar"}

SERVERS = {"webpack-dev-server", "http-server", "live-server", "uvicorn", "gunicorn",
           "hypercorn", "daphne", "json-server"}
SERVER_SUB = {  # tool -> subcommands that start a server
    "next": {"dev", "start"}, "nuxt": {"dev", "preview"}, "nuxi": {"dev", "preview"},
    "astro": {"dev", "preview"}, "remix": {"dev"}, "ng": {"serve", "s"}, "vue-cli-service": {"serve"},
    "webpack": {"serve"}, "hugo": {"server", "serve"}, "jekyll": {"serve", "s"},
    "flask": {"run"}, "rails": {"server", "s"}, "fastapi": {"dev", "run"}, "wrangler": {"dev"},
    "netlify": {"dev"}, "vercel": {"dev"}, "firebase": {"serve", "emulators:start"},
    "supabase": {"start"}, "streamlit": {"run"}, "storybook": {"dev"}, "docusaurus": {"start"},
    "gatsby": {"develop"}, "expo": {"start"}, "mkdocs": {"serve"},
}
# Pagers (less, more, man) are left out: with no terminal they print and exit.
EDITORS = {"vim", "vi", "nvim", "nano", "pico", "emacs", "top", "htop", "btop", "watch",
           "tig", "lazygit", "mc", "ranger"}

# A lone & ends a backgrounded command; the & in 2>&1, &> and |& does not.
SEPARATOR = re.compile(r"(&&|\|\||\|&|[;\n|]|(?<![<>&|])&(?![>&]))")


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


def runs_in_background(tool_input):
    """True when the tool itself was asked not to wait for the command."""
    return (tool_input.get("run_in_background") is True
            or tool_input.get("detach") is True
            or str(tool_input.get("mode", "")).lower() == "async")


def split_segments(command):
    """Yield (segment, backgrounded) pairs. A segment ending in a lone & runs in the background."""
    parts = SEPARATOR.split(command)
    for i in range(0, len(parts), 2):
        sep = parts[i + 1] if i + 1 < len(parts) else ""
        yield parts[i], sep == "&"


def words(segment):
    """Tokens of one simple command, with env assignments and wrappers peeled off.

    Returns None when the command is wrapped in timeout, which ends it anyway.
    """
    try:
        tokens = shlex.split(segment, comments=True)
    except ValueError:
        tokens = segment.split()
    env = {}
    while tokens:
        head = tokens[0].rsplit("/", 1)[-1]
        match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", tokens[0])
        if match:
            env[match.group(1)] = match.group(2)
            tokens = tokens[1:]
        elif head in ("timeout", "gtimeout"):
            return None, env
        elif head in PREFIXES or head in RUNNERS:
            tokens = tokens[1:]
            while tokens and tokens[0].startswith("-"):
                tokens = tokens[1:]
        elif head in ("python", "python3") and len(tokens) > 2 and tokens[1] == "-m":
            tokens = tokens[2:]
        elif head in PKG and len(tokens) > 1 and tokens[1] in ("exec", "x", "dlx"):
            tokens = tokens[2:]
        elif head == "bundle" and len(tokens) > 1 and tokens[1] == "exec":
            tokens = tokens[2:]
        else:
            break
    if tokens:
        tokens[0] = tokens[0].rsplit("/", 1)[-1]
    return tokens, env


def has_watch_flag(tool, args):
    for a in args:
        if a in ("--no-watch", "--watch=false", "--watchAll=false"):
            return False
    for a in args:
        if a in ("--watch", "--watchAll", "--watch=true", "--watchAll=true") or a.startswith("--watch-"):
            return True
        if a == "-w" and tool in SHORT_W:
            return True
    return False


def check_pkg(tool, args):
    """npm/pnpm/yarn/bun: a script named like a server or a watcher."""
    if not args:
        return None
    script = args[0]
    rest = args[1:]
    if script in ("run", "run-script") and rest:
        script, rest = rest[0], rest[1:]
    elif tool == "npm" and script not in ("start", "test", "t"):
        return None  # npm runs only these bare; other script names need `npm run`
    if script in ("test", "t") and has_watch_flag("jest", rest):
        return "watch"
    if "watch" in script.split(":") or script.endswith("watch"):
        return "watch"
    if script in SERVER_SCRIPTS or script.split(":")[0] in SERVER_SCRIPTS:
        return "server"
    return None


def check_git(args, env, command):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in GIT_OPTS_WITH_VALUE else 1
    if i >= len(args):
        return None
    sub, rest = args[i], args[i + 1:]
    flags = "".join(a[1:] for a in rest if re.match(r"^-[A-Za-z]+$", a))
    if sub == "rebase" and ("--interactive" in rest or "i" in flags):
        if "GIT_SEQUENCE_EDITOR" in env or "sequence.editor" in command:
            return None
        return "git-editor"
    if sub in ("add", "checkout", "reset", "restore", "stash", "commit") and (
            "--patch" in rest or "--interactive" in rest or (sub != "commit" and "p" in flags)
            or (sub == "add" and "i" in flags)):
        return "git-interactive"
    if "GIT_EDITOR" in env or "EDITOR" in env or "core.editor" in command:
        return None
    if sub == "commit":
        gives_message = any(
            a in ("-m", "-F", "-C", "--no-edit", "--fixup", "--squash", "--message", "--file",
                  "--reuse-message", "--allow-empty-message")
            or a.startswith(("--message=", "--file=", "--reuse-message=", "--fixup=", "--squash=", "-m"))
            for a in rest) or any(c in flags for c in "mFC")
        if not gives_message:
            return "git-editor"
    if sub == "tag" and any(a in ("-a", "-s", "--annotate", "--sign") for a in rest):
        if not any(a in ("-m", "-F", "--message", "--file") or a.startswith(("-m", "--message="))
                   for a in rest):
            return "git-editor"
    return None


def check_tokens(tokens, env, command):
    tool, args = tokens[0], tokens[1:]
    if tool == "git":
        return check_git(args, env, command)
    if tool in PKG:
        return check_pkg(tool, args)
    if tool in ALWAYS_WATCH or (tool == "cargo" and args[:1] == ["watch"]):
        return "watch"
    if tool == "vitest" and args[:1] in (["watch"], ["dev"]):
        return "watch"
    if tool in WATCH_TOOLS and has_watch_flag(tool, args):
        return "watch"
    if tool in SERVERS:
        return "server"
    if tool in SERVER_SUB and args[:1] and args[0] in SERVER_SUB[tool]:
        return "server"
    if tool == "vite" and (not args or args[0].startswith("-") or args[0] in ("dev", "serve", "preview")):
        return "server"
    if tool == "manage.py" and args[:1] == ["runserver"]:
        return "server"
    if tool in ("python", "python3") and args[:2] == ["manage.py", "runserver"]:
        return "server"
    if tool == "http.server":
        return "server"
    if tool == "php" and args[:2] == ["artisan", "serve"]:
        return "server"
    if tool in ("docker", "podman") and args[:2] == ["compose", "up"]:
        return None if any(a in ("-d", "--detach", "--wait") for a in args) else "server"
    if tool in ("docker-compose", "podman-compose") and args[:1] == ["up"]:
        return None if any(a in ("-d", "--detach", "--wait") for a in args) else "server"
    if tool == "tail" and any(a.startswith("--follow") or (re.match(r"^-[a-zA-Z]+$", a) and ("f" in a or "F" in a))
                              for a in args):
        return "follow"
    if tool in ("kubectl", "oc") and args[:1] == ["port-forward"]:
        return "server"
    if tool in ("docker", "podman", "kubectl", "oc") and "logs" in args and any(
            a in ("-f", "--follow") for a in args):
        return "follow"
    if tool == "journalctl" and any(a in ("-f", "--follow") for a in args):
        return "follow"
    if tool == "emacs" and any(a in ("--batch", "-batch", "--script") for a in args):
        return None
    if tool in ("vim", "vi", "nvim") and any(a in ("-es", "-Es", "--headless") for a in args):
        return None
    if tool in EDITORS:
        return "editor"
    return None


def check(command, allow=()):
    """Return the id of the first rule the command breaks, or None."""
    for segment, backgrounded in split_segments(command):
        if backgrounded:
            continue
        tokens, env = words(segment)
        if not tokens:
            continue
        rule = check_tokens(tokens, env, command)
        if rule and rule not in allow:
            return rule
    return None


def main():
    try:
        agent, tool, tool_input = read_call(sys.stdin.read())
    except ValueError:
        return 0  # not a tool call we understand: stay out of the way
    if tool.lower() not in SHELL_TOOLS or runs_in_background(tool_input):
        return 0
    allow = {a.strip() for a in os.environ.get("HANG_GUARD_ALLOW", "").split(",") if a.strip()}
    try:
        rule = check(command_of(tool_input), allow)
    except Exception:  # noqa: BLE001 - a guard must never lock the agent out
        return 0
    if not rule:
        return 0
    message = f"hang-guard blocked this command ({rule}): {REASONS[rule]}"
    if agent == "copilot":
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent


if __name__ == "__main__":
    sys.exit(main())
