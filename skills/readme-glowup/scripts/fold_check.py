#!/usr/bin/env python3
"""Score the first screen of a README and check its quickstart against the repo.

Usage:
    python fold_check.py [README.md] [--fold 30] [--min 80] [--json]

Reads the first `--fold` lines of the README (the part a visitor sees before
scrolling) and scores it out of 100:

    TITLE      20  an H1 title at the top
    HOOK       20  a one-sentence pitch right under the title (25 words or less)
    DEMO       20  a GIF, image or video above the fold (10 for a glowup:demo slot)
    QUICKSTART 20  a code block with 1 to 3 commands above the fold
    REAL       10  every quickstart command points at something the repo has
    CALM       10  at most 4 badges and no paragraph over 60 words above the fold

Exit code 1 if `--min` is given and the score is below it. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import shlex
import sys

BADGE_HOSTS = ("shields.io", "badge", "badgen.net", "/actions/workflows/", "codecov.io", "travis-ci", "circleci")
IMG_MD = re.compile(r"!\[[^\]]*\]\(([^)\s]+)[^)]*\)")
IMG_HTML = re.compile(r"<(?:img|video|source)\b[^>]*\bsrc=[\"']([^\"']+)", re.I)
DEMO_SLOT = re.compile(r"<!--\s*glowup:demo\b", re.I)
FENCE = re.compile(r"^\s*(```|~~~)")
PROMPT = re.compile(r"^\s*(?:\$|>|PS>|#)\s+")
SHELL_LANGS = {"", "sh", "bash", "shell", "console", "zsh", "terminal", "powershell", "ps1", "cmd", "fish"}


def _is_badge(url: str) -> bool:
    return any(h in url for h in BADGE_HOSTS)


def _images(line: str) -> list[str]:
    return IMG_MD.findall(line) + IMG_HTML.findall(line)


def _is_prose(line: str) -> bool:
    s = line.strip()
    if not s or s.startswith(("#", "<", "!", "[!", "|", "-", "*", ">", "```", "~~~", "---", "===")):
        return False
    if re.match(r"^\d+\.\s", s):
        return False
    stripped = IMG_MD.sub("", s)
    stripped = re.sub(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)", "", stripped)
    return bool(stripped.strip())


def _blocks(lines: list[str]) -> list[tuple[int, str, list[str]]]:
    """Return (start line, language, body lines) for each fenced block."""
    out, i = [], 0
    while i < len(lines):
        m = FENCE.match(lines[i])
        if m:
            lang = lines[i].strip()[3:].strip().split(" ")[0].lower()
            start, body, i = i + 1, [], i + 1
            while i < len(lines) and not lines[i].strip().startswith(m.group(1)):
                body.append(lines[i])
                i += 1
            out.append((start, lang, body))
        i += 1
    return out


def _commands(body: list[str]) -> list[str]:
    cmds = []
    for raw in body:
        s = raw.rstrip()
        if not s.strip() or s.strip().startswith("#") and not PROMPT.match(s):
            continue
        cmds.append(PROMPT.sub("", s).strip())
    return cmds


def _manifests(root: pathlib.Path) -> dict:
    info: dict = {"npm_scripts": set(), "npm_name": None, "py_name": None, "cargo_name": None, "make": set(), "just": set()}
    pkg = root / "package.json"
    if pkg.is_file():
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
            info["npm_scripts"] = set((data.get("scripts") or {}).keys())
            info["npm_name"] = data.get("name")
        except (ValueError, OSError):
            pass
    for name, key in (("pyproject.toml", "py_name"), ("Cargo.toml", "cargo_name")):
        f = root / name
        if f.is_file():
            m = re.search(r'^\s*name\s*=\s*["\']([^"\']+)', f.read_text(encoding="utf-8", errors="ignore"), re.M)
            if m:
                info[key] = m.group(1)
    for name, key in (("Makefile", "make"), ("justfile", "just"), ("Justfile", "just")):
        f = root / name
        if f.is_file():
            info[key] |= set(re.findall(r"^([A-Za-z0-9_.-]+)\s*:(?!=)", f.read_text(encoding="utf-8", errors="ignore"), re.M))
    return info


def _norm(name: str | None) -> str:
    return re.sub(r"[-_.]+", "-", (name or "").lower())


def check_command(cmd: str, root: pathlib.Path, info: dict) -> str | None:
    """Return a problem string if the command names something the repo lacks."""
    try:
        argv = shlex.split(cmd, comments=True)
    except ValueError:
        return None
    if not argv:
        return None
    tool, rest = argv[0], argv[1:]
    if tool in ("npm", "pnpm", "yarn", "bun") and rest:
        script = rest[1] if rest[0] == "run" and len(rest) > 1 else rest[0]
        builtin = {"install", "i", "ci", "add", "init", "create", "dlx", "exec", "x", "run", "-g", "global"}
        if script not in builtin and info["npm_scripts"] is not None and (root / "package.json").is_file():
            if script not in info["npm_scripts"]:
                return f"`{tool} {script}`: no `{script}` script in package.json"
    if tool in ("make", "just") and rest and not rest[0].startswith("-"):
        targets = info["make" if tool == "make" else "just"]
        if rest[0] not in targets:
            return f"`{tool} {rest[0]}`: no such target"
    if tool in ("pip", "pip3", "pipx", "uv") and "install" in rest:
        pkgs = [a for a in rest[rest.index("install") + 1:] if not a.startswith("-")]
        if pkgs and info["py_name"] and pkgs[0] not in (".", "-e") and "/" not in pkgs[0]:
            if _norm(re.split(r"[\[=<>~!]", pkgs[0])[0]) != _norm(info["py_name"]):
                return f"`{cmd}`: installs `{pkgs[0]}` but pyproject.toml names `{info['py_name']}`"
    if tool == "cargo" and rest[:1] == ["install"] and len(rest) > 1 and info["cargo_name"]:
        if not rest[1].startswith("-") and _norm(rest[1]) != _norm(info["cargo_name"]):
            return f"`{cmd}`: installs `{rest[1]}` but Cargo.toml names `{info['cargo_name']}`"
    target = None
    if tool.startswith("./"):
        target = tool
    elif tool in ("python", "python3", "node", "bash", "sh", "deno", "ruby") and rest and not rest[0].startswith("-"):
        target = rest[0]
    if target and not re.match(r"^[a-z]+://", target) and not (root / target).exists():
        return f"`{cmd}`: `{target}` does not exist in the repo"
    return None


def audit(text: str, root: pathlib.Path, fold: int = 30) -> dict:
    lines = text.splitlines()
    top = lines[:fold]
    checks: dict[str, dict] = {}

    title_idx = next((i for i, l in enumerate(top) if l.strip()), None)
    first = top[title_idx].strip() if title_idx is not None else ""
    has_title = first.startswith("# ") or bool(re.match(r"<h1\b", first, re.I))
    if not has_title:
        title_idx = next((i for i, l in enumerate(top) if l.startswith("# ") or re.match(r"\s*<h1\b", l, re.I)), None)
    checks["TITLE"] = {"points": 20 if has_title else 0, "max": 20,
                       "note": "H1 title on the first line" if has_title else "start with a `# Name` title"}

    hook_line, hook_words = None, 0
    in_fence = False
    for i, l in enumerate(top):
        if FENCE.match(l):
            in_fence = not in_fence
            continue
        if in_fence or (title_idx is not None and i <= title_idx):
            continue
        if l.startswith("## "):
            break
        if _is_prose(l):
            hook_line, hook_words = i + 1, len(re.sub(r"[*_`]", "", l).split())
            break
    if hook_line and hook_words <= 25:
        checks["HOOK"] = {"points": 20, "max": 20, "note": f"line {hook_line}: {hook_words} words"}
    elif hook_line:
        checks["HOOK"] = {"points": 10, "max": 20, "note": f"line {hook_line}: {hook_words} words, cut to 25 or less"}
    else:
        checks["HOOK"] = {"points": 0, "max": 20, "note": "no one-sentence pitch under the title"}

    visual = next((i + 1 for i, l in enumerate(top) for u in _images(l) if not _is_badge(u)), None)
    slot = next((i + 1 for i, l in enumerate(top) if DEMO_SLOT.search(l)), None)
    if visual:
        checks["DEMO"] = {"points": 20, "max": 20, "note": f"visual on line {visual}"}
    elif slot:
        checks["DEMO"] = {"points": 10, "max": 20, "note": f"demo slot on line {slot}: record it to get full marks"}
    else:
        checks["DEMO"] = {"points": 0, "max": 20, "note": "no GIF, screenshot or video above the fold"}

    quick = None
    for start, lang, body in _blocks(top):
        cmds = _commands(body)
        if lang in SHELL_LANGS and 1 <= len(cmds) <= 3:
            quick = (start, cmds)
            break
    if quick:
        checks["QUICKSTART"] = {"points": 20, "max": 20, "note": f"line {quick[0]}: {len(quick[1])} of 3 lines"}
    else:
        any_block = next(((s, _commands(b)) for s, lang, b in _blocks(top) if lang in SHELL_LANGS), None)
        note = (f"line {any_block[0]}: {len(any_block[1])} commands, trim to 3" if any_block and any_block[1]
                else "no shell code block above the fold")
        checks["QUICKSTART"] = {"points": 0, "max": 20, "note": note}

    problems: list[str] = []
    if quick:
        info = _manifests(root)
        problems = [p for c in quick[1] if (p := check_command(c, root, info))]
    checks["REAL"] = {"points": 10 if quick and not problems else 0, "max": 10,
                      "note": "; ".join(problems) if problems else ("commands match the repo" if quick else "nothing to check")}

    badges = sum(1 for l in top for u in _images(l) if _is_badge(u))
    paras, cur = [], 0
    in_fence = False
    for l in top:
        if FENCE.match(l):
            in_fence = not in_fence
            paras.append(cur)
            cur = 0
            continue
        if not in_fence and _is_prose(l):
            cur += len(l.split())
        else:
            paras.append(cur)
            cur = 0
    paras.append(cur)
    wall = max(paras) if paras else 0
    calm_notes = []
    if badges > 4:
        calm_notes.append(f"{badges} badges, keep 4 or fewer")
    if wall > 60:
        calm_notes.append(f"a {wall}-word paragraph, split it or move it down")
    checks["CALM"] = {"points": 10 if not calm_notes else (5 if len(calm_notes) == 1 else 0), "max": 10,
                      "note": "; ".join(calm_notes) or f"{badges} badge(s), longest paragraph {wall} words"}

    score = sum(c["points"] for c in checks.values())
    return {"score": score, "fold": fold, "checks": checks}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("readme", nargs="?", default="README.md")
    ap.add_argument("--fold", type=int, default=30, help="lines a visitor sees before scrolling (default 30)")
    ap.add_argument("--min", type=int, default=None, help="exit 1 if the score is below this")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    path = pathlib.Path(args.readme)
    if not path.is_file():
        print(f"fold_check: {path} not found", file=sys.stderr)
        return 2
    result = audit(path.read_text(encoding="utf-8", errors="replace"), path.resolve().parent, args.fold)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{path}: {result['score']}/100 above the fold (first {args.fold} lines)")
        for name, c in result["checks"].items():
            mark = "ok " if c["points"] == c["max"] else "-- "
            print(f"  {mark}{name:<10} {c['points']:>2}/{c['max']:<2}  {c['note']}")
    return 1 if args.min is not None and result["score"] < args.min else 0


if __name__ == "__main__":
    sys.exit(main())
