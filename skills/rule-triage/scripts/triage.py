#!/usr/bin/env python3
"""Triage the rules in a CLAUDE.md / AGENTS.md file.

Flags each bullet rule as one of:
  DUP      near-duplicate of an earlier rule            -> cut
  DEAD     mentions a path that no longer exists          -> cut or fix
  VAGUE    no concrete, checkable instruction            -> rewrite or cut
  ENFORCE  a tool could enforce this every time          -> move to hook/lint/CI
  WHY      hard rule with no reason attached             -> add a one-line receipt

Standard library only. Usage:
  python triage.py [FILE] [--root DIR] [--budget N] [--json] [--strict]
"""
import argparse
import json
import pathlib
import re
import sys

STOP = set("a an the to of in on for and or is are be it this that with we you our your use always never must please".split())

ENFORCE_PATTERNS = [
    (r"\b(prettier|black|ruff|eslint|gofmt|rustfmt|formatt?(ed|ing)?|indent|tabs|spaces|semicolons?|trailing (comma|whitespace)|line length|import order|quotes)\b",
     "formatter or linter rule"),
    (r"\b(before (you )?(commit|push|merging|opening a pr)|run (the )?(tests|linter|typecheck)|tests must pass)\b",
     "pre-commit hook or CI check"),
    (r"\b(never|don'?t|do not)\b.*\b(edit|touch|modify|change|write to)\b.*`[^`]+`",
     "PreToolUse hook that blocks edits to that path"),
    (r"\b(never|don'?t|do not)\b.*\b(run|use|call)\b.*`[^`]+`",
     "PreToolUse hook that blocks that command"),
    (r"\b(never|don'?t|do not)\b.*\bcommit\b.*\b(secrets?|\.env|keys?|tokens?|credentials)\b",
     "secret scanner in pre-commit or CI"),
]

VAGUE_PATTERNS = r"\b(clean code|best practices?|be careful|properly|good (code|quality)|as needed|when appropriate|make sure it works|high quality|readable)\b"
HARD_WORDS = r"^(never|always|must|do not|don'?t)\b"
WHY_WORDS = r"\b(because|so that|so we|since|otherwise|why:|reason:|to avoid|to keep)\b|<!-- why"
RULE_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*\S)\s*$")
TICKED = re.compile(r"`([^`\n]+)`")


def words(text):
    found = (w.strip("./-") for w in re.findall(r"[a-z0-9_./-]+", text.lower()))
    return {w for w in found if w and w not in STOP}


def looks_like_path(token):
    if any(c in token for c in " *<>{}") or "://" in token or token.startswith(("-", "$")):
        return False
    if token.startswith(".") and "/" not in token:  # a pattern like `.env`, not a path
        return False
    return "/" in token or bool(re.search(r"\.(md|py|ts|tsx|js|jsx|json|ya?ml|toml|go|rs|sh|sql|css|html|lock|env)$", token))


def parse_rules(text):
    rules, in_fence = [], False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = RULE_RE.match(line)
        if m:
            rules.append({"line": n, "text": m.group(1)})
    return rules


def triage(text, root):
    rules = parse_rules(text)
    seen = []
    for r in rules:
        t, flags = r["text"], []
        low = t.lower()
        w = words(t)
        for prev_line, prev_words in seen:
            if w and prev_words and len(w & prev_words) / len(w | prev_words) >= 0.7:
                flags.append(("DUP", f"repeats line {prev_line}"))
                break
        seen.append((r["line"], w))
        for tok in TICKED.findall(t):
            if looks_like_path(tok) and not (root / tok.lstrip("./")).exists():
                flags.append(("DEAD", f"`{tok}` not found"))
        if re.search(VAGUE_PATTERNS, low) and not TICKED.search(t):
            flags.append(("VAGUE", "nothing an agent can check"))
        for pat, how in ENFORCE_PATTERNS:
            if re.search(pat, low):
                flags.append(("ENFORCE", how))
                break
        if re.search(HARD_WORDS, low) and not re.search(WHY_WORDS, low):
            flags.append(("WHY", "add the reason, or it will never be safe to delete"))
        r["flags"] = flags
    return rules


def report(path, text, rules, budget):
    lines = len(text.splitlines())
    counts = {}
    for r in rules:
        for code, _ in r["flags"]:
            counts[code] = counts.get(code, 0) + 1
    summary = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "no findings"
    out = [f"# rule-triage: {path}", "", f"{len(rules)} rules, {lines} lines (budget {budget}): {summary}."]
    if lines > budget:
        out.append(f"\nOver budget by {lines - budget} lines: cut or enforce before adding anything new.")
    flagged = [r for r in rules if r["flags"]]
    if flagged:
        out += ["", "| Line | Rule | Flags |", "|---|---|---|"]
        for r in flagged:
            rule = r["text"] if len(r["text"]) <= 70 else r["text"][:67] + "..."
            fl = "; ".join(f"**{c}** {why}" for c, why in r["flags"])
            out.append(f"| {r['line']} | {rule.replace('|', '/')} | {fl.replace('|', '/')} |")
    return "\n".join(out)


def find_default(root):
    # AGENTS.md first: in a repo shared by several agents it holds the rules,
    # and CLAUDE.md is often a one-line `@AGENTS.md` import.
    for name in ("AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md", ".github/copilot-instructions.md"):
        if (root / name).exists():
            return root / name
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Triage the rules in an AGENTS.md, CLAUDE.md or Copilot instructions file.")
    ap.add_argument("file", nargs="?")
    ap.add_argument("--root", default=".", help="repo root used to check paths (default: .)")
    ap.add_argument("--budget", type=int, default=150, help="line budget for the file (default: 150)")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a Markdown table")
    ap.add_argument("--strict", action="store_true", help="exit 1 on DUP or DEAD findings")
    a = ap.parse_args(argv)
    root = pathlib.Path(a.root)
    path = pathlib.Path(a.file) if a.file else find_default(root)
    if not path or not path.exists():
        print("rule-triage: no AGENTS.md, CLAUDE.md or .github/copilot-instructions.md found; pass a file path", file=sys.stderr)
        return 2
    text = path.read_text(encoding="utf-8")
    rules = triage(text, root)
    if a.json:
        print(json.dumps({"file": str(path), "lines": len(text.splitlines()), "rules": rules}, indent=2))
    else:
        print(report(path, text, rules, a.budget))
    hard = any(c in ("DUP", "DEAD") for r in rules for c, _ in r["flags"])
    return 1 if a.strict and hard else 0


if __name__ == "__main__":
    sys.exit(main())
