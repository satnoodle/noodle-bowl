#!/usr/bin/env python3
"""bulk-edit-guard: stop a coding agent rewriting many files blind from the shell.

A PreToolUse hook for Claude Code, OpenAI Codex and GitHub Copilot. It reads
the pending tool call as JSON on stdin and refuses three things: in-place
edits over a set of files nobody listed, inline scripts that walk a folder and
rewrite what they find, and commands that empty a file before reading it.

Python 3.8+ standard library only. It reads stdin, prints a decision and
exits: no network, no files, no subprocesses.

Skip rules for one repo or session with BULK_EDIT_GUARD_ALLOW, a
comma-separated list of rule ids, e.g. BULK_EDIT_GUARD_ALLOW=bulk-inplace.
"""
import json
import os
import re
import shlex
import sys

SHELL_TOOLS = {"bash", "shell", "powershell", "exec_command", "local_shell"}
MAX_FILES = 5  # an in-place edit may name this many files
MAX_LENGTH = 50_000  # longer commands pass unchecked, to stay quick

REASONS = {
    "bulk-inplace": "this edits every file a pattern happens to match, and nothing shows what changed. List the "
                    f"matches first (grep -rn), then use your edit tool or name up to {MAX_FILES} files per command. "
                    "If it really needs a sweep across the repo, ask the user.",
    "script-rewrite": "this inline script walks a folder and rewrites the files it finds, so one mistake lands in all "
                      "of them. Print the files and the planned changes without writing, then edit the ones you "
                      "need by name, or ask the user.",
    "self-overwrite": "this empties the file before reading it, so its contents are lost. Read it first, write the "
                      "result to a new file, check that, then move it into place.",
}

# Words that can come before the real command.
LEADERS = {"sudo", "doas", "command", "exec", "nohup", "time", "env", "do", "then", "else", "if", "while", "!", "{"}
INPLACE_TOOLS = {"sed", "gsed", "perl", "ruby", "gawk", "awk"}
READERS = {"cat", "sort", "uniq", "head", "tail", "cut", "tac", "nl", "fmt", "column", "paste", "iconv",
           "sed", "gsed", "awk", "gawk", "grep", "egrep", "fgrep", "rg", "jq", "yq"}
# These take a script or pattern before the file names.
PATTERN_FIRST = {"sed", "gsed", "awk", "gawk", "grep", "egrep", "fgrep", "rg", "jq", "yq", "perl", "ruby"}
INTERPRETERS = re.compile(r"^(?:python[\d.]*|node|bun|deno|ruby)$")

WALKS = re.compile(r"\b(?:r?glob|iglob|walk|listdir|scandir|iterdir|readdir|readdirSync|globSync)\s*\(|ls-files|Dir\[")
ARG = r"([^\s,()]+)"
REWRITES = [  # the same variable is read and written
    (re.compile(r"\b" + ARG + r"\.write_(?:text|bytes)\("), r"(?<!\w){}\.(?:read_text|read_bytes|open)\("),
    (re.compile(r"\bopen\(\s*" + ARG + r"\s*,\s*(?:mode\s*=\s*)?['\"]w"),
     r"\bopen\(\s*{}\s*(?:\)|,\s*(?:mode\s*=\s*)?['\"]r|,\s*encoding)|(?<!\w){}\.read_"),
    (re.compile(r"\bwriteFile(?:Sync)?\(\s*" + ARG), r"\breadFile(?:Sync)?\(\s*{}\b"),
    (re.compile(r"\bFile\.write\(\s*" + ARG), r"\bFile\.read\(\s*{}\b"),
]
OPENS_THEN_READS = re.compile(
    r"\bopen\(\s*" + ARG + r"\s*,\s*(?:mode\s*=\s*)?['\"]w[^)\n]*\)\s*\.write\([^\n]*\bopen\(\s*\1\s*[,)]")
# A PowerShell sweep: list files, loop, read each one, write it back. Looked for in this order.
POWERSHELL_SWEEP = [re.compile(p, re.I) for p in (
    r"\b(?:Get-ChildItem|gci|dir|ls)\b", r"\|\s*(?:ForEach-Object|foreach|%)\s*\{",
    r"\b(?:Get-Content|gc)\b", r"\b(?:Set-Content|Out-File)\b")]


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
        # ["bash", "-lc", "..."] carries the real command in its last item
        if len(cmd) == 3 and str(cmd[1]) in ("-c", "-lc"):
            return str(cmd[2])
        cmd = " ".join(shlex.quote(str(c)) for c in cmd)
    return str(cmd)


class Word(str):
    """A shell word that remembers whether the shell would expand it."""
    wide = False  # holds an unquoted glob or a command substitution


class Command:
    def __init__(self, piped=None):
        self.words, self.outs, self.ins = [], [], []
        self.heredoc = ""
        self.piped = piped  # the command feeding this one


def closing(text, i):
    """Index just past the ) that closes the ( at i, or the end of the text."""
    depth, quote = 0, ""
    while i < len(text):
        c = text[i]
        if c == "\\":
            i += 1
        elif quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def read_word(text, i):
    """Read one word at i. Returns (Word, next index)."""
    out, wide, quote = [], False, ""
    while i < len(text):
        c = text[i]
        if quote != "'" and (c == "`" or text.startswith("$(", i)):
            end = closing(text, i + 1) if c == "$" else (text.find("`", i + 1) + 1 or len(text))
            out.append(text[i:end])
            wide, i = True, end
            continue
        if quote:
            if c == quote:
                quote = ""
            elif c == "\\" and quote == '"' and text[i + 1:i + 2] in ('"', "\\", "$", "`"):
                i += 1
                out.append(text[i])
            else:
                out.append(c)
        elif c in "'\"":
            quote = c
        elif c == "\\":
            i += 1
            if text[i:i + 1] != "\n":
                out.append(text[i:i + 1])
        elif c in " \t\r\n;|&<>()":
            break
        else:
            wide = wide or c in "*?"
            out.append(c)
        i += 1
    word = Word("".join(out))
    word.wide = wide
    return word, i


def parse(text):
    """Split shell text into simple commands. Good enough to inspect, not to run."""
    commands, cmd, i, waiting = [], Command(), 0, []

    def finish(piped=False):
        nonlocal cmd
        if cmd.words or cmd.outs:
            commands.append(cmd)
        cmd = Command(cmd if piped else None)

    while i < len(text):
        c = text[i]
        if c in " \t\r" or text.startswith("\\\n", i):
            i += 2 if c == "\\" else 1
        elif c == "#":
            i = text.find("\n", i) if "\n" in text[i:] else len(text)
        elif c == "\n":
            i += 1
            for owner, end in waiting:  # heredoc bodies start on the next line
                match = re.compile(r"^\t*" + re.escape(end) + r"[ \t]*$", re.M).search(text, i)
                owner.heredoc = text[i:match.start() if match else len(text)]
                i = match.end() if match else len(text)
            waiting = []
            finish()
        elif text.startswith("<<", i) and not text.startswith("<<<", i):
            i += 3 if text.startswith("<<-", i) else 2
            while text[i:i + 1] in (" ", "\t"):
                i += 1
            end, i = read_word(text, i)
            waiting.append((cmd, str(end)))
        elif c in "<>" or (c == "&" and text[i + 1:i + 2] == ">"):
            op = re.compile(r"&?>>|&?>\||&?>|<<<|<").match(text, i).group()
            i += len(op)
            if text[i:i + 1] == "&":  # 2>&1
                i = read_word(text, i + 1)[1]
                continue
            while text[i:i + 1] in (" ", "\t"):
                i += 1
            target, i = read_word(text, i)
            if op == "<":
                cmd.ins.append(target)
            elif op != "<<<" and ">>" not in op:
                cmd.outs.append(target)
        elif c in ";|&()":
            single_pipe = c == "|" and text[i + 1:i + 2] != "|"
            i += 2 if text[i:i + 2] in ("&&", "||", "|&", ";;") else 1
            finish(piped=single_pipe)
        else:
            word, end = read_word(text, i)
            if word.isdigit() and text[end:end + 1] in ("<", ">"):
                pass  # the 2 in 2>file
            else:
                cmd.words.append(word)
            i = max(end, i + 1)
    finish()
    return commands


def name(word):
    return word.rsplit("/", 1)[-1]


def strip_leaders(words):
    while words and (words[0] in LEADERS or re.match(r"^[A-Za-z_]\w*=", words[0])):
        words = words[1:]
    return words


def inplace_files(words):
    """File arguments of an in-place edit that keeps no backup, or None if it isn't one."""
    tool, args = name(words[0]), words[1:]
    inplace = backup = has_script = False
    files, i = [], 0
    while i < len(args):
        a = args[i]
        flag = None
        if tool in ("sed", "gsed"):
            flag = re.match(r"^-[nErsuz]*i(.*)$", a) or re.match(r"^--in-place(?:=(.*))?$", a)
        elif tool in ("perl", "ruby"):
            flag = re.match(r"^-[0-9pnlaswW]*i(.*)$", a)
        if flag:
            inplace, backup = True, bool(flag.group(1))
            if i + 1 < len(args) and re.match(r"^(?:\.\w+)?$", args[i + 1]):  # BSD sed: -i '' or -i .bak
                backup = backup or bool(args[i + 1])
                i += 1
        elif tool in ("awk", "gawk") and a == "-i" and args[i + 1:i + 2] == ["inplace"]:
            inplace = True
            i += 1
        elif a in ("-e", "-f", "-v", "-F") or re.match(r"^-[0-9pnlaswWErsuz]+e$", a):
            has_script = has_script or a not in ("-v", "-F")
            i += 1
        elif a.startswith(("--expression", "--file")):
            has_script = True
        elif not a.startswith("-"):
            files.append(a)
        i += 1
    if not inplace or backup:
        return None
    return files if has_script else files[1:]


def is_temp(path):
    return path.startswith(("/tmp/", "$TMPDIR/", "${TMPDIR}/"))


def bulk_inplace(words, wide_vars):
    tool = name(words[0])
    if tool in ("xargs", "parallel", "find", "fd", "fdfind"):
        if tool == "find" and len(words) > 1 and is_temp(words[1] + "/"):
            return False
        for i, w in enumerate(words[1:], 1):
            if name(w) in INPLACE_TOOLS:
                return inplace_files(words[i:]) is not None
        return False
    files = inplace_files(words) if tool in INPLACE_TOOLS else None
    files = [f for f in files or [] if not is_temp(f)]
    return len(files) > MAX_FILES or any(
        f.wide or any(re.search(r"\$\{?" + v + r"\b", f) for v in wide_vars) for f in files)


def files_read(cmd):
    words = strip_leaders(cmd.words)
    files = list(cmd.ins)
    if words and name(words[0]) in READERS:
        plain = [w for w in words[1:] if not w.startswith("-")]
        if name(words[0]) in PATTERN_FIRST and not {"-e", "-f"} & set(words):
            plain = plain[1:]
        files += plain
    return files


def self_overwrite(cmd):
    """The shell empties the target of > before any command in the pipeline reads it."""
    clean = {re.sub(r"^\./", "", o) for o in cmd.outs if not o.startswith("/dev/")}
    while cmd and clean:
        if any(re.sub(r"^\./", "", f) in clean for f in files_read(cmd)):
            return True
        cmd = cmd.piped
    return False


def inline_code(cmd, words):
    if not INTERPRETERS.match(name(words[0])):
        return ""
    for i, w in enumerate(words[1:-1], 1):
        if w in ("-c", "-e", "--eval"):
            return words[i + 1]
    return cmd.heredoc


def rewrites_many(code):
    if not WALKS.search(code):
        return False
    for write, read in REWRITES:
        for match in write.finditer(code):
            if re.search(read.replace("{}", re.escape(match.group(1))), code):
                return True
    return False


def powershell_sweep(command):
    at = 0
    for step in POWERSHELL_SWEEP:
        match = step.search(command, at)
        if not match:
            return False
        at = match.end()
    return True


def find_rules(command):
    """Yield the id of each rule the command breaks."""
    if powershell_sweep(command):
        yield "bulk-inplace"
    wide_vars = set()
    for cmd in parse(command):
        words = strip_leaders(cmd.words)
        if self_overwrite(cmd):
            yield "self-overwrite"
        if not words:
            continue
        if words[0] == "for" and len(words) > 3 and re.match(r"^\w+$", words[1]):
            if len(words) - 3 > MAX_FILES or any(w.wide for w in words[3:]):
                wide_vars.add(words[1])
        elif words[0] == "read":
            wide_vars.update(w for w in words[1:] if re.match(r"^[A-Za-z_]\w*$", w))
        elif bulk_inplace(words, wide_vars):
            yield "bulk-inplace"
        code = inline_code(cmd, words)
        if OPENS_THEN_READS.search(code):
            yield "self-overwrite"
        if rewrites_many(code):
            yield "script-rewrite"


def check(command, allow=()):
    """Return the id of the first rule the command breaks, or None."""
    if len(command) > MAX_LENGTH:
        return None
    return next((rule for rule in find_rules(command) if rule not in allow), None)


def main():
    try:
        agent, tool, tool_input = read_call(sys.stdin.read())
        if tool.lower() not in SHELL_TOOLS:
            return 0
        allow = {a.strip() for a in os.environ.get("BULK_EDIT_GUARD_ALLOW", "").split(",") if a.strip()}
        rule = check(command_of(tool_input), allow)
    except Exception:  # noqa: BLE001 - a guard must never lock the agent out
        return 0
    if not rule:
        return 0
    message = f"bulk-edit-guard blocked this command ({rule}): {REASONS[rule]}"
    if agent == "copilot":
        print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": message}))
        return 0
    print(message, file=sys.stderr)
    return 2  # Claude Code and Codex: exit 2 blocks the call and shows stderr to the agent


if __name__ == "__main__":
    sys.exit(main())
