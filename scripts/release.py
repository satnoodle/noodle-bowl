"""Semantic Versioning for noodle-bowl, driven by Conventional Commits.

Git tags are the source of truth for released versions. Every Monday (or when
run by hand) the release workflow runs `plan`; if anything releasable landed
since the last tag it runs `apply`, which writes the new version into
.claude-plugin/marketplace.json and CHANGELOG.md, and then the workflow commits,
tags and publishes the GitHub release. Nobody bumps versions by hand.

    python scripts/release.py check-title "feat(skills): add pr-autopsy"
    python scripts/release.py check-pr origin/main
    python scripts/release.py check-scope "docs: fix a typo" origin/main
    python scripts/release.py plan              # prints the next version, or nothing
    python scripts/release.py restart           # drop all release sections (fresh-start.yml only)
    python scripts/release.py apply 0.3.0 notes.md

Bump rules (https://semver.org, https://www.conventionalcommits.org):
  feat                 -> minor
  fix, perf, revert    -> patch
  `!` after the type, or a `BREAKING CHANGE:` footer -> major (minor while < 1.0.0)
  docs, refactor, test, build, ci, chore, style      -> no release
  A `Release-As: x.y.z` footer forces that version (used once, to go 1.0.0).
"""
import datetime
import json
import re
import subprocess
import sys

from skills_lib import ROOT

CATALOG = ROOT / ".claude-plugin" / "marketplace.json"
CHANGELOG = ROOT / "CHANGELOG.md"

TYPES = ("feat", "fix", "perf", "revert", "docs", "refactor", "test", "build", "ci", "chore", "style")
PATCH_TYPES = {"fix", "perf", "revert"}
TITLE = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[a-z0-9][a-z0-9._/-]*)\))?(?P<bang>!)?: (?P<subject>\S.*)$")
BREAKING_FOOTER = re.compile(r"^BREAKING[ -]CHANGE: ", re.M)
RELEASE_AS = re.compile(r"^Release-As: v?(\d+\.\d+\.\d+)\s*$", re.M)
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")
UNRELEASED = re.compile(r"^## \[Unreleased\][ \t]*\n(?P<body>.*?)(?=^## \[|\Z)", re.M | re.S)
MAX_TITLE = 100
REPO = "satnoodle/noodle-bowl"
# Files that ship in the plugin. Installed copies only update when the version
# goes up, so a change here must use a type that releases.
SHIPPED = ("skills/",)
RELEASE_FOOTER = """
**Update:** `/plugin marketplace update satnoodle` in Claude Code. Codex and Copilot read the same catalog, see [Install](https://github.com/{repo}#install).

**Pin this version:** `/plugin marketplace add {repo}#v{version}`.
"""


# ------------------------------------------------------------------ parsing

def check_title(title):
    """Return an error message, or None if the title is a valid Conventional Commit."""
    title = title.strip()
    m = TITLE.match(title)
    if not m:
        return (f"'{title}' is not a Conventional Commit title. "
                f"Use 'type(scope): summary' or 'type!: summary', with type one of: {', '.join(TYPES)}")
    if m["type"] not in TYPES:
        return f"unknown type '{m['type']}'. Use one of: {', '.join(TYPES)}"
    if len(title) > MAX_TITLE:
        return f"title is {len(title)} characters, keep it to {MAX_TITLE}"
    return None


def parse(message):
    """Split a commit message into (type, breaking, release_as). Unknown shapes count as no release."""
    subject, _, body = message.strip().partition("\n")
    m = TITLE.match(subject.strip())
    kind = m["type"] if m and m["type"] in TYPES else None
    breaking = bool(m and m["bang"]) or bool(BREAKING_FOOTER.search(body))
    forced = RELEASE_AS.search(body)
    return kind, breaking, forced[1] if forced else None


def version_tuple(v):
    m = SEMVER.match(v)
    if not m:
        raise ValueError(f"not a semver version: {v}")
    return tuple(int(x) for x in m.groups())


def bump(current, messages):
    """Next version after `current` given commit messages since it, or None if nothing to release."""
    major, minor, patch = version_tuple(current)
    level = 0  # 0 none, 1 patch, 2 minor, 3 major
    forced = None
    for msg in messages:
        kind, breaking, release_as = parse(msg)
        if release_as:
            forced = release_as
        if breaking:
            level = max(level, 3)
        elif kind == "feat":
            level = max(level, 2)
        elif kind in PATCH_TYPES:
            level = max(level, 1)
    if forced:
        if version_tuple(forced) <= (major, minor, patch):
            raise ValueError(f"Release-As {forced} must be higher than {current}")
        return forced
    if level == 3 and major == 0:
        level = 2  # before 1.0.0 a breaking change bumps minor (SemVer item 4)
    if level == 3:
        return f"{major + 1}.0.0"
    if level == 2:
        return f"{major}.{minor + 1}.0"
    if level == 1:
        return f"{major}.{minor}.{patch + 1}"
    return None


# ---------------------------------------------------------------- changelog

def generated_notes(messages):
    """Changelog lines built from commit subjects, for when nobody wrote any by hand."""
    groups = {"Changed": [], "Added": [], "Fixed": []}
    for msg in messages:
        kind, breaking, _ = parse(msg)
        subject = msg.strip().partition("\n")[0]
        m = TITLE.match(subject)
        text = m["subject"] if m else subject
        if breaking:
            groups["Changed"].append(f"- **Breaking:** {text}")
        elif kind == "feat":
            groups["Added"].append(f"- {text}")
        elif kind in PATCH_TYPES:
            groups["Fixed"].append(f"- {text}")
    return "\n\n".join(f"### {name}\n" + "\n".join(lines) for name, lines in groups.items() if lines)


def cut_changelog(text, version, date, fallback=""):
    """Move the Unreleased notes under a new release heading. Returns (new_text, notes)."""
    m = UNRELEASED.search(text)
    if not m:
        raise ValueError("CHANGELOG.md has no '## [Unreleased]' section")
    notes = m["body"].strip() or fallback.strip()
    if not notes:
        raise ValueError("nothing to release: Unreleased is empty and no notes were generated")
    section = f"## [Unreleased]\n\n## [{version}] - {date}\n\n{notes}\n\n"
    return text[:m.start()] + section + text[m.end():].lstrip("\n"), notes


def restart(text):
    """Drop every release section, keeping the intro and the Unreleased notes. Used once, by fresh-start.yml."""
    m = UNRELEASED.search(text)
    if not m:
        raise ValueError("CHANGELOG.md has no '## [Unreleased]' section")
    if not m["body"].strip():
        raise ValueError("write the fresh-start notes under Unreleased first")
    return f"{text[:m.start()]}## [Unreleased]\n\n{m['body'].strip()}\n"


def release_notes(notes, version, previous_tag):
    """GitHub release body: the changelog notes plus how to update, pin and compare."""
    footer = RELEASE_FOOTER.format(repo=REPO, version=version).strip()
    if previous_tag:
        footer += f"\n\n**Full changelog:** https://github.com/{REPO}/compare/{previous_tag}...v{version}"
    return f"{notes.strip()}\n\n---\n\n{footer}\n"


def scope_problem(title, changed):
    """Error when a no-release title would ship files that installed copies never receive."""
    kind, breaking, _ = parse(title)
    if breaking or kind in PATCH_TYPES or kind == "feat":
        return None
    shipped = [p for p in changed if p.startswith(SHIPPED)]
    if not shipped:
        return None
    more = " and more" if len(shipped) > 3 else ""
    return (f"this PR changes {', '.join(shipped[:3])}{more}, which ship in the plugin, but a '{kind}' title "
            f"doesn't release. Installed copies only update when the version goes up. "
            f"Use 'fix' for a wording or behaviour fix, or 'feat' for something new.")


def latest_release(text):
    m = re.search(r"^## \[(\d+\.\d+\.\d+)\]", text, re.M)
    return m[1] if m else None


def catalog_version(text):
    return json.loads(text)["plugins"][0]["version"]


def set_catalog_version(text, version):
    """Rewrite every plugin's version in place, keeping the file's formatting."""
    new, count = re.subn(r'("version":\s*")\d+\.\d+\.\d+(")', rf"\g<1>{version}\g<2>", text)
    if not count:
        raise ValueError("no version field found in marketplace.json")
    return new


# ---------------------------------------------------------------------- git

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout


def last_tag():
    tags = [t for t in git("tag", "--list", "v*", "--merged", "HEAD").split() if SEMVER.match(t[1:])]
    return max(tags, key=lambda t: version_tuple(t[1:])) if tags else None


def messages_since(tag):
    out = git("log", "--format=%B%x00", f"{tag}..HEAD" if tag else "HEAD")
    return [m for m in out.split("\0") if m.strip()]


# --------------------------------------------------------------- commands

def plan():
    """Print the version to release now, or nothing."""
    tag = last_tag()
    if tag is None:
        # First release: ship the version already in the catalog.
        return catalog_version(CATALOG.read_text(encoding="utf-8"))
    return bump(tag[1:], messages_since(tag))


def apply(version, notes_path):
    tag = last_tag()
    fallback = generated_notes(messages_since(tag))
    date = datetime.date.today().isoformat()
    text, notes = cut_changelog(CHANGELOG.read_text(encoding="utf-8"), version, date, fallback)
    CHANGELOG.write_text(text, encoding="utf-8")
    CATALOG.write_text(set_catalog_version(CATALOG.read_text(encoding="utf-8"), version), encoding="utf-8")
    with open(notes_path, "w", encoding="utf-8") as f:
        f.write(release_notes(notes, version, tag))


def check_pr(base):
    """Fail if a PR sets versions by hand. Only the release workflow may, once a tag exists."""
    if last_tag() is None:
        return []
    problems = []
    base_catalog = git("show", f"{base}:.claude-plugin/marketplace.json")
    if catalog_version(base_catalog) != catalog_version(CATALOG.read_text(encoding="utf-8")):
        problems.append("don't change the version in .claude-plugin/marketplace.json; the release workflow sets it")
    if latest_release(git("show", f"{base}:CHANGELOG.md")) != latest_release(CHANGELOG.read_text(encoding="utf-8")):
        problems.append("don't add release headings to CHANGELOG.md; write notes under [Unreleased]")
    return problems


def main(argv):
    cmd, args = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "check-title" and len(args) == 1:
        problem = check_title(args[0])
        if problem:
            print(f"::error::PR title: {problem}")
            return 1
        print("PR title ok")
        return 0
    if cmd == "check-pr" and len(args) == 1:
        problems = check_pr(args[0])
        for p in problems:
            print(f"::error::{p}")
        return 1 if problems else 0
    if cmd == "check-scope" and len(args) == 2:
        changed = git("diff", "--name-only", f"{args[1]}...HEAD").split()
        problem = scope_problem(args[0], changed)
        if problem:
            print(f"::error::{problem}")
            return 1
        return 0
    if cmd == "restart" and not args:
        CHANGELOG.write_text(restart(CHANGELOG.read_text(encoding="utf-8")), encoding="utf-8")
        return 0
    if cmd == "plan" and not args:
        print(plan() or "")
        return 0
    if cmd == "apply" and len(args) == 2:
        apply(args[0], args[1])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
