#!/usr/bin/env python3
"""Fail if a site's UI drifts from the noodle design system.

Synced by satnoodle/noodle-design (scripts/sync.py). Do not edit here.

Checks, for every stylesheet, page, component and SVG it is given:
  1. Styles use tokens: no raw colours (hex, rgb(), hsl(), oklch(), white,
     black) and no literal font-family in CSS, <style> blocks or style="".
  2. Every var(--nd-*) used is defined in the synced noodle-tokens.css.
  3. Shadows stay hard: a literal box-shadow may not blur.
  4. Art and markup only use palette colours: a hex colour in an SVG or
     HTML attribute must be a value defined in the tokens.
  5. Synced brand assets (listed in noodle-design.lock.json) are unedited.

Escape hatch, for adapters to third-party themes only: wrap the lines in
  /* nd-allow-start: why */ ... /* nd-allow-end */   (or <!-- ... --> in markup)
and say why. Anything else belongs in noodle-design as a token.

Usage: python scripts/check_design.py [file or folder ...]
With no path, it scans the current folder.
"""
import hashlib
import json
import pathlib
import re
import sys

EXTS = {".css", ".html", ".astro", ".mdx", ".svg", ".js", ".ts", ".mjs", ".jsx", ".tsx", ".vue", ".svelte"}
SKIP = {"node_modules", ".git", "dist", ".astro", "scripts", "tests"}
LOCK = "noodle-design.lock.json"
# Per-element knobs set inline, not tokens.
LOCAL = {"--nd-tone", "--nd-tilt"}

HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")
COLOUR_FN = re.compile(r"\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(", re.I)
NAMED = re.compile(r"(?:^|[\s:,(])(white|black)\b(?=\s*[;,)!}]|\s*$)", re.I)
FONT = re.compile(r"font-family\s*:\s*([^;}\"'`]+(?:['\"][^'\"]*['\"][^;}]*)*)", re.I)
VAR = re.compile(r"var\((--nd-[a-z0-9-]+)")
SHADOW = re.compile(r"box-shadow\s*:\s*([^;}]+)", re.I)
LENGTH = re.compile(r"^-?\d*\.?\d+(px|rem|em)?$")
STYLE_BLOCK = re.compile(r"<style\b[^>]*>(.*?)</style>", re.S | re.I)
STYLE_ATTR = re.compile(r"\bstyle\s*=\s*(\"[^\"]*\"|'[^']*'|\{`[^`]*`\})", re.S)
ALLOW = re.compile(r"nd-allow-start.*?nd-allow-end", re.S)


def find_tokens(start: pathlib.Path) -> pathlib.Path | None:
    for base in [start, *start.parents]:
        hits = [p for p in base.rglob("noodle-tokens.css") if not SKIP & set(p.parts)]
        if hits:
            return hits[0]
    return None


def blank(text: str, pattern: re.Pattern) -> str:
    """Replace matches with spaces, keeping newlines so line numbers hold."""
    return pattern.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def style_regions(path: pathlib.Path, text: str) -> list[tuple[int, str]]:
    """(offset, css) for each part of the file that is CSS."""
    if path.suffix == ".css":
        return [(0, text)]
    regions = [(m.start(1), m.group(1)) for m in STYLE_BLOCK.finditer(text)]
    regions += [(m.start(1), m.group(1)) for m in STYLE_ATTR.finditer(text)]
    return regions


def blurs(value: str) -> bool:
    depth, parts, cur = 0, [], ""
    for ch in value:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    for shadow in parts:
        lengths = [t for t in shadow.split() if LENGTH.match(t)]
        if len(lengths) >= 3 and float(re.sub(r"[a-z]+$", "", lengths[2])) != 0:
            return True
    return False


def check_file(path: pathlib.Path, defined: set[str], palette: set[str]) -> list[str]:
    raw = path.read_text(encoding="utf-8")
    text = blank(raw, ALLOW)
    errors = []

    def err(offset: int, msg: str) -> None:
        errors.append(f"{path}:{line_of(text, offset)}: {msg}")

    css_spans = []
    for offset, css in style_regions(path, text):
        css_spans.append((offset, offset + len(css)))
        css_nc = blank(css, re.compile(r"/\*.*?\*/", re.S))
        for m in HEX.finditer(css_nc):
            err(offset + m.start(), f"raw colour {m.group(0)}: use a var(--nd-*) token")
        for m in COLOUR_FN.finditer(css_nc):
            err(offset + m.start(), f"raw colour {m.group(0)}...): use a var(--nd-*) token")
        for m in NAMED.finditer(css_nc):
            err(offset + m.start(1), f"raw colour '{m.group(1)}': use a var(--nd-*) token")
        for m in FONT.finditer(css_nc):
            value = m.group(1).strip()
            if not re.match(r"(var\(--nd-(font|mono)\)|inherit|unset|initial)(?![\w-])", value):
                err(offset + m.start(), f"literal font-family '{value[:40]}': use var(--nd-font) or var(--nd-mono)")
        for m in SHADOW.finditer(css_nc):
            if blurs(m.group(1)):
                err(offset + m.start(), "blurred box-shadow: shadows stay hard, use var(--nd-shadow-N)")

    for m in VAR.finditer(text):
        name = m.group(1)
        if name not in defined and name not in LOCAL and not name.endswith("-"):
            err(m.start(), f"{name} is not defined in noodle-tokens.css")

    if path.suffix in {".svg", ".html", ".astro", ".mdx", ".jsx", ".tsx", ".vue", ".svelte"}:
        markup = text
        for a, b in css_spans:
            markup = markup[:a] + re.sub(r"[^\n]", " ", markup[a:b]) + markup[b:]
        markup = blank(markup, re.compile(r"<!--.*?-->|<script\b.*?</script>", re.S | re.I))
        for m in HEX.finditer(markup):
            if norm(m.group(0)) not in palette:
                err(m.start(), f"colour {m.group(0)} is not in the noodle palette")
    return errors


def norm(h: str) -> str:
    h = h.lower()
    if len(h) == 4:
        h = "#" + "".join(c * 2 for c in h[1:])
    return {"#fff": "#ffffff"}.get(h, h)


def check_lock(root: pathlib.Path) -> list[str]:
    lock = root / LOCK
    if not lock.exists():
        return []
    data = json.loads(lock.read_text(encoding="utf-8"))
    errors = []
    for rel, digest in data.get("assets", {}).items():
        p = root / rel
        if not p.exists():
            errors.append(f"{rel}: synced brand asset is missing. Re-sync from noodle-design.")
        elif hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            errors.append(f"{rel}: edited by hand. Change noodle-design/assets and re-sync instead.")
        else:
            print(f"ok  {rel} (noodle-design v{data.get('version', '?')})")
    return errors


def main(argv: list[str]) -> int:
    roots = [pathlib.Path(a) for a in argv] or [pathlib.Path(".")]
    tokens_path = find_tokens(pathlib.Path(".").resolve())
    if not tokens_path:
        print("no noodle-tokens.css found: sync it from noodle-design first", file=sys.stderr)
        return 1
    tokens = tokens_path.read_text(encoding="utf-8")
    defined = set(re.findall(r"(--nd-[a-z0-9-]+)\s*:", tokens))
    palette = {norm(h) for h in HEX.findall(blank(tokens, re.compile(r"/\*.*?\*/", re.S)))}

    files = []
    for r in roots:
        if r.is_file():
            files.append(r)
        else:
            files += [p for p in sorted(r.rglob("*")) if p.is_file() and p.suffix in EXTS
                      and not SKIP & set(p.relative_to(r).parts)]
    files = [f for f in files if f.name != "noodle-tokens.css"]

    errors = check_lock(pathlib.Path("."))
    for f in files:
        errors += check_file(f, defined, palette)
    for e in errors:
        print(e, file=sys.stderr)
    if errors:
        print(f"\n{len(errors)} design problem(s). Use noodle-design tokens; see DESIGN.md.", file=sys.stderr)
        return 1
    print(f"ok  {len(files)} file(s) use noodle-design tokens")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
