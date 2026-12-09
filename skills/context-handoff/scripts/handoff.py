#!/usr/bin/env python3
"""Write, lint and check a session handoff file for coding agents.

  new    Write a handoff skeleton with the repo facts filled in (branch,
         HEAD, upstream, uncommitted files). The agent fills in the rest.
  lint   Fail if the handoff is too long, has empty or placeholder
         sections, or looks like it holds a secret.
  check  On resume, compare the handoff's facts with the repo as it is now
         and report drift (new commits, other branch, changed files,
         missing paths), so a fresh session doesn't act on stale state.

Standard library only. Exit codes: 0 ok, 1 problems found, 2 usage error.

  python handoff.py new   [--file F] [--goal "..."] [--force]
  python handoff.py lint  [--file F] [--max-lines N]
  python handoff.py check [--file F] [--json]
"""
import argparse
import datetime as dt
import json
import pathlib
import re
import subprocess
import sys

DEFAULT_FILE = ".handoff/HANDOFF.md"
SECTIONS = ["Goal", "State", "Decisions", "Session rules", "Open threads", "Next step"]
PLACEHOLDER = "TODO:"
SHA_RE = re.compile(r"^[0-9a-f]{7,64}$")
FACTS_RE = re.compile(r"<!-- handoff-facts\s*(\{.*?\})\s*-->", re.S)
PATH_RE = re.compile(r"`([\w./-]+\.[A-Za-z0-9]{1,8}|[\w.-]+/[\w./-]+)`")
SECRET_RES = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "private key"),
    (re.compile(r"\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"), "GitHub token"),
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "API key"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS access key"),
    (re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"), "Slack token"),
    (re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*\S{8,}"), "credential assignment"),
]


def git(*args, cwd=".", strip=True):
    try:
        out = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() if strip else out.stdout


def repo_facts(cwd="."):
    """What git can prove about the working tree right now."""
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    facts = {"version": 1, "created": now}
    if git("rev-parse", "--is-inside-work-tree", cwd=cwd) != "true":
        facts["git"] = False
        return facts
    facts["git"] = True
    facts["branch"] = git("branch", "--show-current", cwd=cwd) or "(detached)"
    facts["head"] = git("rev-parse", "HEAD", cwd=cwd)
    upstream = git("rev-parse", "--abbrev-ref", "@{upstream}", cwd=cwd)
    if upstream:
        counts = git("rev-list", "--left-right", "--count", f"{upstream}...HEAD", cwd=cwd) or "0 0"
        behind, ahead = (int(n) for n in counts.split())
        facts.update(upstream=upstream, ahead=ahead, behind=behind)
    status = git("status", "--porcelain", cwd=cwd, strip=False) or ""
    facts["dirty"] = sorted({line[3:].split(" -> ")[-1] for line in status.splitlines() if line})
    return facts


def read_facts(text):
    m = FACTS_RE.search(text)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError:
        return None


def sections(text):
    """Map each '## Heading' to its body, ignoring the facts block."""
    out, current = {}, None
    for line in FACTS_RE.sub("", text).splitlines():
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            current = m.group(1)
            out[current] = []
        elif current:
            out[current].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


def skeleton(facts, goal):
    lines = [f"# Handoff: {goal or PLACEHOLDER + ' one line on what this work is for'}", ""]
    hints = {
        "Goal": "what done looks like, in one or two lines",
        "State": "what works, what is half-done, what is broken; name files and commands",
        "Decisions": "each choice made and why, so the next session doesn't reopen it",
        "Session rules": "constraints the user gave in chat that no rules file holds",
        "Open threads": "unanswered questions, waiting-on items, known risks",
        "Next step": "the one action to take first, concrete enough to start without asking",
    }
    for name in SECTIONS:
        lines += [f"## {name}", "", f"- {PLACEHOLDER} {hints[name]}", ""]
    lines += ["## Facts", "", "Written by `handoff.py new`. `handoff.py check` compares them with the repo.", ""]
    if facts.get("git"):
        lines.append(f"- Branch `{facts['branch']}` at `{(facts['head'] or '')[:12]}`")
        if "upstream" in facts:
            lines.append(f"- {facts['ahead']} ahead, {facts['behind']} behind `{facts['upstream']}`")
        dirty = ", ".join(f"`{p}`" for p in facts["dirty"]) or "none"
        lines.append(f"- Uncommitted: {dirty}")
    else:
        lines.append("- Not a git repository")
    lines += ["", f"<!-- handoff-facts {json.dumps(facts)} -->", ""]
    return "\n".join(lines)


def cmd_new(args):
    path = pathlib.Path(args.file)
    if path.exists() and not args.force:
        print(f"{path} already exists. Resume from it, or pass --force to archive it and start over.")
        return 1
    if path.exists():
        old = read_facts(path.read_text(encoding="utf-8")) or {}
        stamp = re.sub(r"[^0-9T]", "", old.get("created", "old"))[:15] or "old"
        archive = path.parent / "archive" / f"{stamp}.md"
        archive.parent.mkdir(parents=True, exist_ok=True)
        path.replace(archive)
        print(f"archived the previous handoff to {archive}")
    path.parent.mkdir(parents=True, exist_ok=True)
    facts = repo_facts()
    path.write_text(skeleton(facts, args.goal), encoding="utf-8")
    ignore_locally(path)
    print(f"wrote {path}. Replace every {PLACEHOLDER} line, then run: handoff.py lint")
    return 0


def ignore_locally(path):
    """Keep the handoff out of commits without touching .gitignore."""
    git_dir = git("rev-parse", "--git-dir")
    top = git("rev-parse", "--show-toplevel")
    if not git_dir or not top:
        return
    try:
        rel = path.resolve().parent.relative_to(pathlib.Path(top).resolve()).as_posix()
    except ValueError:
        return
    if rel == ".":
        return
    exclude = pathlib.Path(git_dir) / "info" / "exclude"
    entry = f"/{rel}/"
    current = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
    if entry not in current.split():
        exclude.parent.mkdir(parents=True, exist_ok=True)
        exclude.write_text(current + ("" if current.endswith("\n") or not current else "\n") + entry + "\n", encoding="utf-8")


def lint(text, max_lines):
    problems = []
    found = sections(text)
    for name in SECTIONS:
        body = found.get(name)
        if body is None:
            problems.append(f"missing section '## {name}'")
        elif not body:
            problems.append(f"section '## {name}' is empty (write 'none' if there is nothing)")
    for n, line in enumerate(text.splitlines(), 1):
        if PLACEHOLDER in line:
            problems.append(f"line {n}: placeholder left in: {line.strip()}")
        for rx, kind in SECRET_RES:
            if rx.search(line):
                problems.append(f"line {n}: looks like a {kind}; remove it and say where to find it instead")
    steps = [l for l in found.get("Next step", "").splitlines() if re.match(r"^\s*(?:[-*+]|\d+[.)])\s", l)]
    if len(steps) > 3:
        problems.append(f"'## Next step' has {len(steps)} items; lead with one first action, move the rest to Open threads")
    body_lines = [l for l in FACTS_RE.sub("", text).splitlines() if l.strip()]
    if len(body_lines) > max_lines:
        problems.append(f"{len(body_lines)} non-blank lines, budget is {max_lines}; link to files instead of pasting them")
    if read_facts(text) is None:
        problems.append("no handoff-facts block; run 'handoff.py new' to create one")
    return problems


def cmd_lint(args):
    path = pathlib.Path(args.file)
    if not path.exists():
        print(f"{path} not found")
        return 2
    problems = lint(path.read_text(encoding="utf-8"), args.max_lines)
    for p in problems:
        print(f"FIX   {p}")
    print("OK    handoff is ready" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


def drift(text, now, root="."):
    """Compare the handoff's facts with the repo now. Returns (level, message) pairs."""
    then = read_facts(text)
    if then is None:
        return [("DRIFT", "no handoff-facts block, so nothing can be checked")]
    out = []
    try:
        age = dt.datetime.fromisoformat(now["created"]) - dt.datetime.fromisoformat(then["created"])
        out.append(("INFO", f"written {round(age.total_seconds() / 3600, 1)} hours ago"))
    except (KeyError, ValueError):
        pass
    if then.get("git") and now.get("git"):
        if then["branch"] != now["branch"]:
            out.append(("DRIFT", f"branch was `{then['branch']}`, now `{now['branch']}`"))
        if not SHA_RE.match(str(then.get("head", ""))):
            out.append(("DRIFT", "the recorded HEAD is not a commit hash; the facts block was edited by hand"))
        elif then["head"] != now["head"]:
            if git("merge-base", "--is-ancestor", then["head"], now["head"], cwd=root) is not None:
                n = git("rev-list", "--count", f"{then['head']}..{now['head']}", cwd=root)
                out.append(("DRIFT", f"{n} new commit(s) since the handoff; read them: git log {then['head'][:12]}..HEAD"))
            else:
                out.append(("DRIFT", f"HEAD `{then['head'][:12]}` is no longer in this branch's history (rebase, reset or other branch)"))
        added = sorted(set(now["dirty"]) - set(then["dirty"]))
        gone = sorted(set(then["dirty"]) - set(now["dirty"]))
        if added:
            out.append(("DRIFT", "newly uncommitted: " + ", ".join(added)))
        if gone:
            out.append(("DRIFT", "no longer uncommitted (committed or reverted): " + ", ".join(gone)))
        if now.get("behind", 0) > then.get("behind", 0):
            out.append(("DRIFT", f"upstream moved: now {now['behind']} behind `{now.get('upstream')}`"))
    body = FACTS_RE.sub("", text)
    missing = sorted({p for p in PATH_RE.findall(body) if not (pathlib.Path(root) / p).exists() and "/" in p})
    if missing:
        out.append(("DRIFT", "named in the handoff but missing: " + ", ".join(missing)))
    if not any(level == "DRIFT" for level, _ in out):
        out.append(("OK", "repo matches the handoff"))
    return out


def cmd_check(args):
    path = pathlib.Path(args.file)
    if not path.exists():
        print(f"{path} not found")
        return 2
    results = drift(path.read_text(encoding="utf-8"), repo_facts())
    if args.json:
        print(json.dumps([{"level": l, "message": m} for l, m in results], indent=2))
    else:
        for level, message in results:
            print(f"{level:<6}{message}")
    return 1 if any(level == "DRIFT" for level, _ in results) else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("new", "lint", "check"):
        p = sub.add_parser(name)
        p.add_argument("--file", default=DEFAULT_FILE, help=f"handoff path (default {DEFAULT_FILE})")
        if name == "new":
            p.add_argument("--goal", default="", help="one line on what the work is for")
            p.add_argument("--force", action="store_true", help="archive an existing handoff and start over")
        if name == "lint":
            p.add_argument("--max-lines", type=int, default=80, help="non-blank line budget (default 80)")
        if name == "check":
            p.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    return {"new": cmd_new, "lint": cmd_lint, "check": cmd_check}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
