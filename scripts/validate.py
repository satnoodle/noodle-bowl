"""Fail CI if any skill is missing required frontmatter."""
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parent.parent
errors = []

skills = sorted((root / "skills").glob("*/SKILL.md"))
if not skills:
    errors.append("no skills found under skills/")
for path in skills:
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        errors.append(f"{path}: missing frontmatter")
        continue
    fm = dict(
        line.split(":", 1) for line in m.group(1).splitlines() if ":" in line
    )
    name = fm.get("name", "").strip()
    desc = fm.get("description", "").strip()
    if name != path.parent.name:
        errors.append(f"{path}: name '{name}' must match folder '{path.parent.name}'")
    if not desc or len(desc) > 1024:
        errors.append(f"{path}: description missing or over 1024 chars")


for e in errors:
    print(f"::error::{e}")
print(f"checked {len(skills)} skills")
sys.exit(1 if errors else 0)
