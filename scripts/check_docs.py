"""Check the built docs site in site/dist after `astro build`.

    python scripts/check_docs.py

Astro and starlight-links-validator already fail the build on bad frontmatter
and broken internal links. This adds the checks only this repo cares about:
every skill, instruction, hook and workflow has a page, search was indexed, and
nothing private slipped into the public output.
"""
import json
import pathlib
import re
import sys

from skills_lib import ROOT

DIST = ROOT / "site" / "dist"
CATALOG = ROOT / "site" / "src" / "generated" / "catalog.json"

# Things that must never reach the public site.
FORBIDDEN = [
    (re.compile(r"notion\.(so|site|com)", re.I), "a Notion link"),
    (re.compile(r"internal:\s*[\"']?true", re.I), "an internal-only skill flag"),
    (re.compile(r"\b(ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"), "a GitHub token"),
]


def main():
    errors = []
    if not DIST.is_dir():
        print("::error::site/dist is missing, run `npm run build` in site/ first")
        return 1
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))

    expected = ["/", "/install/", "/compatibility/", "/skills/", "/instructions/", "/hooks/", "/workflows/", "/changelog/", "/contributing/"]
    expected += [item["href"] for key in ("skills", "instructions", "hooks", "workflows") for item in catalog[key]]
    for href in expected:
        page = DIST / href.strip("/") / "index.html"
        if not page.is_file():
            errors.append(f"::error::no page built for {href}")

    if not (DIST / "pagefind").is_dir():
        errors.append("::error::search index (pagefind) was not built")
    if not any(DIST.glob("sitemap*.xml")):
        errors.append("::error::sitemap was not built")

    pages = list(DIST.rglob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8", errors="replace")
        for pattern, what in FORBIDDEN:
            if pattern.search(text):
                errors.append(f"::error file={page.relative_to(ROOT).as_posix()}::contains {what}")

    for e in errors:
        print(e)
    print(f"checked {len(pages)} built pages: {'FAIL' if errors else 'ok'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
