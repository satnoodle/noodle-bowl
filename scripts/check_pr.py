"""Check a pull request's branch name and description against CONTRIBUTING.md#pull-requests.

    python scripts/check_pr.py branch feat/ci-autopsy --title "feat(skills): add ci-autopsy"
    python scripts/check_pr.py body pr-body.md
    python scripts/check_pr.py strip pr-body.md clean.md   # prints "changed" if it removed a sign-off

The title itself is checked by `scripts/release.py check-title`, because the
release workflow reads it. Standard library only. Exit code 1 means a problem,
printed as a GitHub Actions `::error::` line.
"""
import re
import sys

from release import TITLE, TYPES

MAX_SLUG = 40
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Branches a bot names itself. Agents don't get this pass: they branch as <type>/<slug> too.
BOT_PREFIXES = ("dependabot/",)
AGENT_PREFIXES = ("claude/", "codex/", "copilot/", "cursor/")
SECTIONS = ("What this adds or fixes", "How to try it", "Checklist")
SIGN_OFF = [
    (re.compile(r"generated (?:with|by)\s*\[?\s*(?:claude|codex|copilot|chatgpt|cursor)", re.I),
     "agent sign-off line ('Generated with/by ...')"),
    (re.compile(r"\U0001F916"), "robot emoji sign-off"),
    (re.compile(r"claude\.ai/code/session_|chatgpt\.com/codex/tasks/|copilot/sessions/", re.I),
     "agent session link"),
]
COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADING = re.compile(r"^##\s+(.+?)\s*$", re.M)


def branch_problems(name, title=None):
    """Return (errors, warnings) for a head branch name."""
    if name.startswith(BOT_PREFIXES):
        return [], []
    if name.startswith(AGENT_PREFIXES):
        return [f"branch '{name}' is an agent-assigned name. Agents branch as '<type>/<slug>' too: "
                "create one from main, e.g. feat/ci-autopsy, and open the PR from it"], []
    errors, warnings = [], []
    kind, sep, slug = name.partition("/")
    if not sep or "/" in slug:
        return [f"branch '{name}' must be '<type>/<slug>' with exactly one '/', e.g. feat/ci-autopsy"], []
    if kind not in TYPES:
        errors.append(f"branch type '{kind}' must be one of: {', '.join(TYPES)}")
    if not SLUG.match(slug):
        errors.append("branch slug must be lowercase a-z, 0-9 and single hyphens")
    elif len(slug) > MAX_SLUG:
        errors.append(f"branch slug is {len(slug)} characters, keep it to {MAX_SLUG}")
    m = TITLE.match((title or "").strip())
    if m and kind in TYPES and m["type"] != kind:
        # A branch can't be renamed once its PR is open, so a drifted type is only a warning.
        warnings.append(f"branch type '{kind}' differs from the PR title type '{m['type']}'; "
                        "the title decides the release, so make sure it is the right one")
    return errors, warnings


def sections(body):
    """Map each `## ` heading to its text, with HTML comments removed."""
    text = COMMENT.sub("", body.replace("\r\n", "\n"))
    parts = HEADING.split(text)
    return {parts[i].strip(): parts[i + 1].strip() for i in range(1, len(parts) - 1, 2)}


def strip_sign_offs(body):
    """Drop lines that are agent sign-offs, and a `---` rule left dangling at the end.

    Some agent tools append a footer to every PR they open, so CI removes it
    rather than failing each of their PRs. Returns (clean_body, changed).
    """
    lines = body.replace("\r\n", "\n").split("\n")
    kept = [line for line in lines if not any(p.search(line) for p, _ in SIGN_OFF)]
    if len(kept) == len(lines):
        return body, False
    while kept and kept[-1].strip() in ("", "---", "***", "___"):
        kept.pop()
    return "\n".join(kept) + "\n", True


def body_problems(body):
    problems = []
    found = sections(body)
    for name in SECTIONS:
        if name not in found:
            problems.append(f"description is missing the '## {name}' section from the PR template")
        elif not found[name]:
            problems.append(f"'## {name}' is empty")
    for pattern, what in SIGN_OFF:
        if pattern.search(body):
            problems.append(f"remove the {what} from the description")
    return problems


def main(argv):
    if len(argv) >= 2 and argv[0] == "branch":
        title = argv[3] if len(argv) == 4 and argv[2] == "--title" else None
        errors, warnings = branch_problems(argv[1], title)
        for w in warnings:
            print(f"::warning::{w}")
        for e in errors:
            print(f"::error::{e}")
        if not errors:
            print("branch name ok")
        return 1 if errors else 0
    if len(argv) == 2 and argv[0] == "body":
        with open(argv[1], encoding="utf-8") as f:
            problems = body_problems(f.read())
        for p in problems:
            print(f"::error::{p}")
        if not problems:
            print("PR description ok")
        return 1 if problems else 0
    if len(argv) == 3 and argv[0] == "strip":
        with open(argv[1], encoding="utf-8") as f:
            clean, changed = strip_sign_offs(f.read())
        with open(argv[2], "w", encoding="utf-8") as f:
            f.write(clean)
        print("changed" if changed else "unchanged")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
