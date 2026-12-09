"""Fail CI when a skill, the plugin catalog or the README index is off-spec.

Checks every skills/*/SKILL.md against the Agent Skills format
(https://agentskills.io/specification) plus this repo's house rules, then
checks hooks/*/, .claude-plugin/marketplace.json, CHANGELOG.md and the README index.

    python scripts/validate.py
"""
import json
import re
import subprocess
import sys

import build_index
from skills_lib import ROOT, load, skill_files

# House rules for this repo. A private repo can relax PUBLIC.
PUBLIC = True
MAX_LINES = 500  # keep SKILL.md lean; move detail to references/
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TRIGGER = re.compile(r"\bUse (when|after|before|to|for)\b", re.I)
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
DEV_JUNK = {"tests", "test", "__pycache__", "node_modules", ".DS_Store", ".pytest_cache"}
LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)]*)?\)")

errors = []


def err(path, msg):
    rel = path.relative_to(ROOT).as_posix() if path.is_absolute() else path
    errors.append(f"::error file={rel}::{msg}")


def check_skill(path, seen):
    fields, body, problem = load(path)
    if problem:
        return err(path, problem)
    folder = path.parent.name

    for key in fields.keys() - ALLOWED_KEYS:
        err(path, f"unknown frontmatter key '{key}' (allowed: {', '.join(sorted(ALLOWED_KEYS))})")

    name = fields.get("name", "")
    if not isinstance(name, str) or not name:
        err(path, "name is required")
    elif len(name) > 64 or not NAME.match(name):
        err(path, f"name '{name}' must be 1-64 chars of a-z, 0-9 and single hyphens")
    elif name != folder:
        err(path, f"name '{name}' must match its folder '{folder}'")
    if name in seen:
        err(path, f"duplicate skill name '{name}'")
    seen.add(name)

    desc = fields.get("description", "")
    if not isinstance(desc, str) or not desc.strip():
        err(path, "description is required")
    else:
        if len(desc) > 1024:
            err(path, f"description is {len(desc)} chars, max 1024")
        if not TRIGGER.search(desc):
            err(path, "description should say when to use it, e.g. 'Use when ...'")

    compat = fields.get("compatibility")
    if compat is not None and (not isinstance(compat, str) or not 1 <= len(compat) <= 500):
        err(path, "compatibility must be 1-500 chars")

    meta = fields.get("metadata", {})
    if not isinstance(meta, dict):
        err(path, "metadata must be a key: value map")
        meta = {}

    if PUBLIC:
        if not fields.get("license"):
            err(path, "license is required in a public repo (e.g. 'license: MIT')")
        if str(meta.get("internal", "")).lower() == "true":
            err(path, "internal skills (metadata.internal: true) can't ship in a public repo")
        for section in ("In real life", "When to use", "When not to use"):
            if not re.search(rf"^##\s+{section}\s*$", body, re.M | re.I):
                err(path, f"missing a '## {section}' section")

    lines = path.read_text(encoding="utf-8").count("\n") + 1
    if lines > MAX_LINES:
        err(path, f"SKILL.md is {lines} lines, keep it under {MAX_LINES} and move detail to references/")

    for target in LINK.findall(body):
        if re.match(r"^[a-z]+:", target):
            continue  # URL
        if ".." in pathlib_parts(target):
            err(path, f"link '{target}' leaves the skill folder; skills must be self-contained")
        elif not (path.parent / target).exists():
            err(path, f"link '{target}' points at a file that doesn't exist")

    for item in tracked(path.parent):
        if DEV_JUNK & set(item.relative_to(path.parent).parts) or item.suffix == ".pyc":
            err(item, "dev-only file inside a skill folder; tests go in tests/<skill>/")


def tracked(folder):
    """Files git would ship (ignored files like __pycache__ don't count)."""
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard", "--", str(folder)],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
        return [ROOT / line for line in out.splitlines() if line]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in folder.rglob("*") if p.is_file()]


def pathlib_parts(target):
    return target.replace("\\", "/").split("/")


HOOK_AGENTS = {
    # file: (top-level keys it must have, event-name style)
    "claude.json": ("hooks", "PreToolUse"),
    "codex.json": ("hooks", "PreToolUse"),
    "copilot.json": ("hooks", "preToolUse"),
}
HOOK_SECTIONS = ("In real life", "Works with", "Install", "Safety", "Limits")


def check_hooks():
    """Each hooks/<name>/ is one hook: a script, a README and a config snippet per agent.

    Hooks run code on every matching tool call, so they are never installed by the
    plugin: a hooks/hooks.json (or a root hooks.json) would make Claude Code, Codex
    and Copilot load them for everyone who installs it. People copy them by hand.
    """
    folder = ROOT / "hooks"
    for auto in (folder / "hooks.json", ROOT / "hooks.json"):
        if auto.exists():
            err(auto, "hooks are copied by hand, never installed with the plugin: remove this file")
    if not folder.is_dir():
        return 0
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    hooks = sorted(p for p in folder.iterdir() if p.is_dir())
    for hook in hooks:
        name = hook.name
        if not NAME.match(name):
            err(hook, f"hook folder '{name}' must be lowercase a-z, 0-9 and single hyphens")
        scripts = [p for p in (hook / f"{name}.py", hook / f"{name}.sh") if p.exists()]
        if not scripts:
            err(hook, f"missing the hook script {name}.py or {name}.sh")
        doc = hook / "README.md"
        if not doc.exists():
            err(hook, "missing README.md")
        else:
            body = doc.read_text(encoding="utf-8")
            if not re.match(rf"^# {re.escape(name)}\b", body):
                err(doc, f"README.md must start with '# {name}'")
            for section in HOOK_SECTIONS:
                if not re.search(rf"^##\s+{section}\s*$", body, re.M):
                    err(doc, f"missing a '## {section}' section")
            for target in LINK.findall(body):
                if not re.match(r"^[a-z]+:", target) and not (hook / target).exists():
                    err(doc, f"link '{target}' points at a file that doesn't exist")
        for filename, (key, event) in HOOK_AGENTS.items():
            path = hook / filename
            if not path.exists():
                err(hook, f"missing {filename}; every hook ships a snippet for Claude Code, Codex and Copilot")
                continue
            try:
                config = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                err(path, f"invalid JSON: {e}")
                continue
            events = config.get(key) if isinstance(config, dict) else None
            if not isinstance(events, dict) or not events:
                err(path, f"needs a '{key}' object keyed by event name")
                continue
            for event_name in events:
                if event_name[:1] != event[:1]:
                    err(path, f"event '{event_name}' doesn't use this agent's casing (like '{event}')")
            if scripts and scripts[0].name not in path.read_text(encoding="utf-8"):
                err(path, f"doesn't run {scripts[0].name}")
        for item in tracked(hook):
            if DEV_JUNK & set(item.relative_to(hook).parts) or item.suffix == ".pyc":
                err(item, "dev-only file inside a hook folder; tests go in tests/<hook>/")
        if f"hooks/{name}" not in readme:
            err(ROOT / "README.md", f"the Hooks table doesn't list hooks/{name}")
    return len(hooks)


def check_catalog():
    path = ROOT / ".claude-plugin" / "marketplace.json"
    if not path.exists():
        return err(path, "missing plugin catalog")
    try:
        cat = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        return err(path, f"invalid JSON: {e}")
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", cat.get("name", "")):
        err(path, "name must be letters, digits, '.', '_' or '-'")
    if not (cat.get("owner") or {}).get("name"):
        err(path, "owner.name is required")
    plugins = cat.get("plugins") or []
    if not plugins:
        err(path, "plugins must list at least one plugin")
    versions = set()
    for i, plugin in enumerate(plugins):
        src = plugin.get("source", "")
        if not plugin.get("name"):
            err(path, f"plugins[{i}].name is required")
        if isinstance(src, str):
            if not (src == "." or src.startswith("./")) or ".." in pathlib_parts(src):
                err(path, f"plugins[{i}].source must be './...' inside the repo")
            elif not (ROOT / src).is_dir():
                err(path, f"plugins[{i}].source '{src}' doesn't exist")
        version = plugin.get("version", "")
        if not SEMVER.match(version):
            err(path, f"plugins[{i}].version must be semver like 1.2.3")
        versions.add(version)
    return versions.pop() if len(versions) == 1 else None


def check_changelog(version):
    path = ROOT / "CHANGELOG.md"
    if not path.exists():
        return err(path, "missing CHANGELOG.md")
    text = path.read_text(encoding="utf-8")
    if not re.search(r"^## \[Unreleased\]", text, re.M):
        err(path, "missing '## [Unreleased]' section; scripts/release.py moves its notes into each release")
    # Before the first release there is no heading yet; after it, the newest one is the catalog version.
    m = re.search(r"^## \[(\d+\.\d+\.\d+)\]", text, re.M)
    if m and version and m.group(1) != version:
        err(path, f"latest release {m.group(1)} doesn't match plugin version {version} in marketplace.json")


def check_workflow_scenarios():
    """Every workflow template gets a plain-language example in workflows/README.md."""
    readme = ROOT / "workflows" / "README.md"
    if not readme.exists():
        return
    section = re.search(r"^## In real life\s*$(.*?)(?=^## |\Z)", readme.read_text(encoding="utf-8"), re.M | re.S)
    listed = set(re.findall(r"^- `([^`]+\.ya?ml)`:\s*\*\*Without it:\*\*.+\*\*With it:\*\*", section.group(1), re.M)) if section else set()
    for path in sorted((ROOT / "workflows").glob("*.y*ml")):
        if path.name not in listed:
            err(readme, f"add a '- `{path.name}`: **Without it:** ... **With it:** ...' line under '## In real life'")


def main():
    files = skill_files()
    if not files:
        errors.append("::error::no skills found under skills/")
    seen = set()
    for path in files:
        check_skill(path, seen)
    hooks = check_hooks()
    check_workflow_scenarios()
    version = check_catalog()
    check_changelog(version)
    if build_index.updated(build_index.README.read_text(encoding="utf-8")) != build_index.README.read_text(encoding="utf-8"):
        err(build_index.README, "skills table is stale, run: python scripts/build_index.py")

    for e in errors:
        print(e)
    print(f"checked {len(files)} skills and {hooks} hooks: {'FAIL' if errors else 'ok'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
