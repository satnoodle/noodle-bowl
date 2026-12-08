"""Regenerate the skills table in README.md from each SKILL.md.

    python scripts/build_index.py          # rewrite README.md
    python scripts/build_index.py --check  # exit 1 if README.md is stale

The table sits between the `skills:start` and `skills:end` markers, so the
README never drifts from what is actually in skills/.
"""
import re
import sys

from skills_lib import ROOT, first_sentence, load, skill_files

README = ROOT / "README.md"
START, END = "<!-- skills:start -->", "<!-- skills:end -->"


def heading_emoji(body):
    m = re.search(r"^# \S+\s+(.+)$", body, re.M)
    return f"{m.group(1).strip()} " if m else ""


def render():
    rows = ["| Skill | What it does |", "|---|---|"]
    for path in skill_files():
        fields, body, error = load(path)
        if error:
            continue
        rel = path.relative_to(ROOT).as_posix()
        folder = path.parent.relative_to(ROOT).as_posix()
        what = first_sentence(fields.get("description", ""))
        rows.append(f"| [`{folder}`]({rel}) | {heading_emoji(body)}{what} |")
    return "\n".join(rows)


def updated(text):
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
    if not pattern.search(text):
        raise SystemExit(f"README.md is missing the {START} / {END} markers")
    return pattern.sub(lambda _: f"{START}\n{render()}\n{END}", text)


def main(argv):
    text = README.read_text(encoding="utf-8")
    new = updated(text)
    if "--check" in argv:
        if new != text:
            print("::error file=README.md::skills table is stale, run: python scripts/build_index.py")
            return 1
        print("README skills table is up to date")
        return 0
    README.write_text(new, encoding="utf-8")
    print("README skills table rebuilt")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
