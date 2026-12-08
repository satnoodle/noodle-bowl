"""Shared helpers: find skills and read their SKILL.md frontmatter.

Follows the Agent Skills format (https://agentskills.io/specification).
Only the small YAML subset that SKILL.md frontmatter needs is parsed, so CI
runs on a bare Python with no installs: `key: value` lines, quoted values,
and one level of nested `key:` maps (for `metadata`).
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / "skills"
FRONTMATTER = re.compile(r"^---\n(.*?)\n---\n", re.S)


def skill_files():
    return sorted(SKILLS_DIR.glob("*/SKILL.md"))


def _scalar(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in "\"'":
        return raw[1:-1]
    return raw


def parse_frontmatter(text):
    """Return (fields, body, error). fields maps str -> str | dict[str, str]."""
    m = FRONTMATTER.match(text)
    if not m:
        return None, text, "missing YAML frontmatter (--- block at the top)"
    fields, current = {}, None
    for n, line in enumerate(m.group(1).splitlines(), start=2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")):
            if current is None or not isinstance(fields.get(current), dict):
                return None, text, f"line {n}: unexpected indent"
            key, sep, value = line.strip().partition(":")
            if not sep:
                return None, text, f"line {n}: expected 'key: value'"
            fields[current][key.strip()] = _scalar(value)
            continue
        key, sep, value = line.partition(":")
        if not sep:
            return None, text, f"line {n}: expected 'key: value'"
        key = key.strip()
        if key in fields:
            return None, text, f"line {n}: duplicate key '{key}'"
        if value.strip() in ("", "|", ">"):
            if value.strip():
                return None, text, f"line {n}: block scalars are not supported, keep '{key}' on one line"
            fields[key], current = {}, key
        else:
            fields[key], current = _scalar(value), None
    return fields, text[m.end():], None


def load(path):
    fields, body, error = parse_frontmatter(path.read_text(encoding="utf-8"))
    return fields or {}, body, error


def first_sentence(description):
    """The 'what it does' half of a description, for index tables."""
    what = re.split(r"\s+Use (?:when|after|before|to|for)\b", description, maxsplit=1)[0]
    return what.strip().rstrip(".") + "."
