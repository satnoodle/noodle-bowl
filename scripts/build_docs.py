"""Generate the docs site's content from the repo itself.

    python scripts/build_docs.py

Reads skills/*/SKILL.md, instructions/*.md, hooks/*/, workflows/*.yml,
CHANGELOG.md and CONTRIBUTING.md and writes Markdown pages plus a catalog.json into site/.
Everything it writes is gitignored, so the site can never drift from the repo:
`npm run build` in site/ runs this first, every time.
"""
import html
import json
import os
import re
import shutil
import sys

from skills_lib import ROOT, first_sentence, load, skill_files

REPO = "https://github.com/satnoodle/noodle-bowl"
BLOB = f"{REPO}/blob/main"
SITE = ROOT / "site"
DOCS = SITE / "src" / "content" / "docs"
DATA = SITE / "src" / "generated"
# Must match `base` in site/astro.config.mjs. Markdown links aren't rebased by Astro.
BASE = "/" + os.environ.get("DOCS_BASE", "/noodle-bowl").strip("/")
GENERATED_DIRS = ("skills", "instructions", "hooks", "workflows")
GENERATED_FILES = ("changelog.md", "contributing.md")

LINK = re.compile(r"(\]\()([^)\s]+)(\))")
H1 = re.compile(r"^# (.+)\n+", re.M)

# Repo files that have their own page on the site.
SITE_PAGES = {
    "CONTRIBUTING.md": "/contributing/",
    "CHANGELOG.md": "/changelog/",
    "README.md": "/",
    "workflows/": "/workflows/",
    "workflows/README.md": "/workflows/",
}


def yaml_str(value):
    """A frontmatter-safe scalar."""
    return json.dumps(value, ensure_ascii=False)


def frontmatter(**fields):
    lines = ["---"]
    for key, value in fields.items():
        if value is None:
            continue
        if isinstance(value, dict):
            lines.append(f"{key}:")
            lines += [f"  {k}: {yaml_str(v)}" for k, v in value.items() if v is not None]
        else:
            lines.append(f"{key}: {yaml_str(value)}")
    lines.append("---\n")
    return "\n".join(lines)


def rewrite_links(body, source_dir):
    """Relative links in repo Markdown point at files; on the site they must be
    absolute. Pages we render become site links, everything else goes to GitHub."""

    def fix(m):
        target = m.group(2)
        if re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith(("#", "/")):
            return m.group(0)
        path, _, anchor = target.partition("#")
        resolved = (source_dir / path).resolve()
        try:
            rel = resolved.relative_to(ROOT).as_posix()
        except ValueError:
            return m.group(0)
        if resolved.is_dir():
            rel += "/"
        page = SITE_PAGES.get(rel) or site_page_for(rel)
        if page:
            return f"{m.group(1)}{BASE.rstrip('/')}{page}{'#' + anchor if anchor else ''}{m.group(3)}"
        kind = "tree" if rel.endswith("/") else "blob"
        url = f"{REPO}/{kind}/main/{rel.rstrip('/')}"
        return f"{m.group(1)}{url}{'#' + anchor if anchor else ''}{m.group(3)}"

    return LINK.sub(fix, body)


def site_page_for(rel):
    m = re.match(r"^skills/([^/]+)/(SKILL\.md)?$", rel)
    if m:
        return f"/skills/{m.group(1)}/"
    m = re.match(r"^instructions/([^/]+)\.md$", rel)
    if m:
        return f"/instructions/{slug(m.group(1))}/"
    m = re.match(r"^hooks/([^/]+)/(README\.md)?$", rel)
    if m:
        return f"/hooks/{m.group(1)}/"
    m = re.match(r"^workflows/([^/]+)\.ya?ml$", rel)
    if m:
        return f"/workflows/{slug(m.group(1))}/"
    return None


def slug(stem):
    return re.sub(r"[^a-z0-9]+", "-", stem.lower()).strip("-")


def split_h1(body):
    """Return (heading text, body without the first H1)."""
    m = H1.search(body)
    if not m or body[: m.start()].strip():
        return None, body
    return m.group(1).strip(), body[: m.start()] + body[m.end():]


def first_paragraph(body):
    for block in re.split(r"\n\s*\n", body.strip()):
        block = block.strip()
        if block and not block.startswith(("#", "|", "```", "-", "<!--")):
            return re.sub(r"[*_`]", "", " ".join(block.split()))
    return ""


def clean_dir(path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True)


# ---------------------------------------------------------------- skills

def skill_pages():
    out = []
    for path in skill_files():
        fields, body, error = load(path)
        if error:
            raise SystemExit(f"{path}: {error} (run python scripts/validate.py)")
        meta = fields.get("metadata") if isinstance(fields.get("metadata"), dict) else {}
        if str(meta.get("internal", "")).lower() == "true":
            raise SystemExit(f"{path}: internal skills never go on the public site")
        name = fields["name"]
        heading, body = split_h1(body)
        emoji = heading.replace(name, "", 1).strip() if heading and heading.startswith(name) else ""
        folder = path.parent
        files = sorted(
            p.relative_to(folder).as_posix()
            for p in folder.rglob("*")
            if p.is_file() and p.name != "SKILL.md" and "__pycache__" not in p.parts
        )
        out.append({
            "name": name,
            "emoji": emoji or "🍜",
            "what": first_sentence(fields.get("description", "")),
            "description": fields.get("description", ""),
            "license": fields.get("license"),
            "compatibility": fields.get("compatibility"),
            "allowed_tools": fields.get("allowed-tools"),
            "files": files,
            "href": f"/skills/{name}/",
            "source": f"{REPO}/tree/main/skills/{name}",
            "edit": f"{REPO}/edit/main/skills/{name}/SKILL.md",
            "body": rewrite_links(body, folder),
        })
    return out


def render_skill(s):
    chips = [f'<span class="nb-chip">{html.escape(s["license"])}</span>'] if s["license"] else []
    if s["compatibility"]:
        chips.append(f'<span class="nb-chip">{html.escape(s["compatibility"])}</span>')
    if s["allowed_tools"]:
        chips.append(f'<span class="nb-chip">tools: {html.escape(s["allowed_tools"])}</span>')
    chips.append(f'<span class="nb-chip">{len(s["files"]) + 1} file{"s" if s["files"] else ""}</span>')
    files = "".join(f"<li><code>{html.escape(f)}</code></li>" for f in s["files"])
    tree = f'<ul class="nb-files"><li><code>SKILL.md</code></li>{files}</ul>'
    header = f"""<div class="nb-skill-head" data-pagefind-ignore>
<div class="nb-chips">{''.join(chips)}</div>
<p class="nb-when"><strong>When your agent loads it:</strong> {html.escape(s["description"])}</p>
<details class="nb-get"><summary>Get just this skill</summary>

```bash
npx skills add satnoodle/noodle-bowl --skill {s["name"]}
```

Or copy the folder by hand into `~/.agents/skills/` (Codex and Copilot) or `~/.claude/skills/` (Claude Code).

```bash
git clone --depth 1 {REPO}
mkdir -p ~/.agents/skills && cp -r noodle-bowl/skills/{s["name"]} ~/.agents/skills/
```

{tree}
<p><a href="{s["source"]}">Browse the source on GitHub →</a></p>
</details>
</div>

"""
    fm = frontmatter(
        title=s["name"],
        description=s["what"],
        editUrl=s["edit"],
        sidebar={"label": f'{s["emoji"]} {s["name"]}'},
    )
    return fm + "\n" + header + s["body"].lstrip()


# ---------------------------------------------------------- instructions

def instruction_pages():
    out = []
    for path in sorted((ROOT / "instructions").glob("*.md")):
        text = path.read_text(encoding="utf-8")
        heading, body = split_h1(text)
        page = slug(path.stem)
        out.append({
            "name": path.name,
            "title": heading or path.stem,
            "what": first_paragraph(body),
            "href": f"/instructions/{page}/",
            "raw": f"https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/instructions/{path.name}",
            "edit": f"{REPO}/edit/main/instructions/{path.name}",
            "slug": page,
            "target": drop_in_target(body),
            "body": rewrite_links(body, path.parent),
        })
    return out


def drop_in_target(body):
    """Where an instruction file says it goes: `<!-- drop-in: path -->`. None means AGENTS.md as is."""
    m = re.search(r"<!--\s*drop-in:\s*(\S+)\s*-->", body)
    return m.group(1) if m else None


def render_instruction(i):
    if i["target"]:
        how = f"Drop-in for `{i['target']}`. Copy the parts you need from this page."
    else:
        how = f"```bash\ncurl -fsSL {i['raw']} -o AGENTS.md\n```"
    header = f"""<div class="nb-skill-head" data-pagefind-ignore>
<div class="nb-chips"><span class="nb-chip">drop-in</span><span class="nb-chip">{html.escape(i["name"])}</span></div>

{how}

</div>

"""
    fm = frontmatter(title=i["title"], description=i["what"], editUrl=i["edit"],
                     sidebar={"label": f'📜 {i["name"]}'})
    return fm + "\n" + header + i["body"].lstrip()


# ----------------------------------------------------------------- hooks

AGENT_FILES = (("claude.json", "Claude Code", ".claude/settings.json"),
               ("codex.json", "Codex", ".codex/hooks.json"),
               ("copilot.json", "Copilot", ".github/hooks/{name}.json"))


def hook_pages():
    out = []
    for folder in sorted(p for p in (ROOT / "hooks").glob("*") if p.is_dir()):
        name = folder.name
        heading, body = split_h1((folder / "README.md").read_text(encoding="utf-8"))
        emoji = heading.replace(name, "", 1).strip() if heading and heading.startswith(name) else ""
        script = next(p for p in (folder / f"{name}.py", folder / f"{name}.sh") if p.exists())
        claude = json.loads((folder / "claude.json").read_text(encoding="utf-8"))
        events = [f'{event} on {(group.get("matcher") or "every tool").replace("|", ", ")}'
                  for event, groups in claude["hooks"].items() for group in groups]
        configs = [{"file": f, "agent": agent, "target": target.format(name=name),
                    "text": (folder / f).read_text(encoding="utf-8")} for f, agent, target in AGENT_FILES]
        out.append({
            "name": name,
            "emoji": emoji or "🪝",
            "what": re.split(r"(?<=[.!?])\s+", first_paragraph(body), maxsplit=1)[0],
            "events": events,
            "script": script.name,
            "href": f"/hooks/{name}/",
            "source": f"{REPO}/tree/main/hooks/{name}",
            "edit": f"{REPO}/edit/main/hooks/{name}/README.md",
            "code": script.read_text(encoding="utf-8"),
            "configs": configs,
            "body": rewrite_links(body, folder),
        })
    return out


def render_hook(h):
    chips = "".join(f'<span class="nb-chip">{html.escape(e)}</span>' for e in h["events"])
    chips += '<span class="nb-chip">Claude Code · Codex · Copilot</span>'
    lang = "python" if h["script"].endswith(".py") else "bash"
    files = [f'```{lang} title=".agents/hooks/{h["script"]}"\n{h["code"].rstrip()}\n```']
    files += [f'```json title="{c["target"]}"\n{c["text"].rstrip()}\n```' for c in h["configs"]]
    header = f"""<div class="nb-skill-head" data-pagefind-ignore>
<div class="nb-chips">{chips}</div>
<p class="nb-when"><strong>Runs code on every matching tool call.</strong> Read the script below before you install it.</p>
<p><a href="{h["source"]}">Browse the source on GitHub →</a></p>
</div>

"""
    source = "\n\n## The files\n\n" + "\n\n".join(files) + "\n"
    fm = frontmatter(title=h["name"], description=h["what"], editUrl=h["edit"],
                     sidebar={"label": f'{h["emoji"]} {h["name"]}'})
    return fm + "\n" + header + h["body"].strip() + source


# ------------------------------------------------------------- workflows

def workflow_rows():
    """`| `file.yml` | what it does |` rows from workflows/README.md."""
    readme = ROOT / "workflows" / "README.md"
    rows = {}
    if readme.exists():
        for m in re.finditer(r"^\|\s*`([^`]+\.ya?ml)`\s*\|\s*(.+?)\s*\|\s*$", readme.read_text(encoding="utf-8"), re.M):
            rows[m.group(1)] = m.group(2)
    return rows


def workflow_scenarios():
    """`- `file.yml`: **Without it:** ... **With it:** ...` bullets under `## In real life` in workflows/README.md."""
    readme = ROOT / "workflows" / "README.md"
    if not readme.exists():
        return {}
    section = re.search(r"^## In real life\s*$(.*?)(?=^## |\Z)", readme.read_text(encoding="utf-8"), re.M | re.S)
    if not section:
        return {}
    return {m.group(1): m.group(2).strip()
            for m in re.finditer(r"^- `([^`]+\.ya?ml)`:\s*(.+)$", section.group(1), re.M)}


def workflow_pages():
    rows = workflow_rows()
    scenarios = workflow_scenarios()
    out = []
    for path in sorted((ROOT / "workflows").glob("*.y*ml")):
        text = path.read_text(encoding="utf-8")
        name = re.search(r"^name:\s*(.+)$", text, re.M)
        triggers = re.search(r"^on:\s*\n((?:\s+.+\n)+)", text, re.M)
        events = re.findall(r"^  ([a-z_]+):", triggers.group(1), re.M) if triggers else []
        out.append({
            "file": path.name,
            "title": name.group(1).strip().strip("\"'") if name else path.stem,
            "what": rows.get(path.name, "").replace("`", ""),
            "scenario": scenarios.get(path.name, ""),
            "events": events,
            "href": f"/workflows/{slug(path.stem)}/",
            "slug": slug(path.stem),
            "raw": f"https://raw.githubusercontent.com/satnoodle/noodle-bowl/main/workflows/{path.name}",
            "edit": f"{REPO}/edit/main/workflows/{path.name}",
            "yaml": text,
        })
    return out


def render_workflow(f):
    chips = "".join(f'<span class="nb-chip">on: {html.escape(e)}</span>' for e in f["events"])
    fence = "````" if "```" in f["yaml"] else "```"
    # "**Without it:** ... **With it:** ..." on one line becomes two paragraphs.
    scenario = ("\n## In real life\n\n" + re.sub(r"\s+(\*\*With it:\*\*)", r"\n\n\1", f["scenario"]) + "\n"
                if f["scenario"] else "")
    body = f"""<div class="nb-skill-head" data-pagefind-ignore>
<div class="nb-chips"><span class="nb-chip">GITHUB_TOKEN only</span>{chips}</div>
</div>

{f["what"]}
{scenario}
## Install

```bash
mkdir -p .github/workflows
curl -fsSL {f["raw"]} -o .github/workflows/{f["file"]}
```

## The workflow

{fence}yaml title=".github/workflows/{f["file"]}"
{f["yaml"].rstrip()}
{fence}
"""
    fm = frontmatter(title=f["title"], description=f["what"] or f["title"], editUrl=f["edit"],
                     sidebar={"label": f'⚙️ {f["file"]}'})
    return fm + "\n" + body


# ------------------------------------------------------- repo documents

def repo_doc(filename, title, description):
    path = ROOT / filename
    _, body = split_h1(path.read_text(encoding="utf-8"))
    fm = frontmatter(title=title, description=description, editUrl=f"{REPO}/edit/main/{filename}")
    return fm + "\n" + rewrite_links(body, ROOT).lstrip()


def releases():
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    found = re.findall(r"^## \[(\d+\.\d+\.\d+)\](?:\s*-\s*(\S+))?", text, re.M)
    return [{"version": v, "date": d} for v, d in found]


def version():
    cat = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    return cat["plugins"][0]["version"]


def main():
    skills, instructions, workflows = skill_pages(), instruction_pages(), workflow_pages()
    hooks = hook_pages()

    for d in GENERATED_DIRS:
        clean_dir(DOCS / d)
    clean_dir(DATA)

    for s in skills:
        (DOCS / "skills" / f'{s["name"]}.md').write_text(render_skill(s), encoding="utf-8")
    for i in instructions:
        (DOCS / "instructions" / f'{i["slug"]}.md').write_text(render_instruction(i), encoding="utf-8")
    for h in hooks:
        (DOCS / "hooks" / f'{h["name"]}.md').write_text(render_hook(h), encoding="utf-8")
    for f in workflows:
        (DOCS / "workflows" / f'{f["slug"]}.md').write_text(render_workflow(f), encoding="utf-8")

    (DOCS / "changelog.md").write_text(
        repo_doc("CHANGELOG.md", "Changelog", "Every release of noodle-bowl, newest first."), encoding="utf-8")
    (DOCS / "contributing.md").write_text(
        repo_doc("CONTRIBUTING.md", "Contributing", "Add a skill, instruction, hook or workflow to the bowl."), encoding="utf-8")

    strip = lambda items, *keys: [{k: v for k, v in it.items() if k not in keys} for it in items]
    catalog = {
        "version": version(),
        "releases": releases(),
        "repo": REPO,
        "skills": strip(skills, "body"),
        "instructions": strip(instructions, "body"),
        "hooks": strip(hooks, "body", "code", "configs"),
        "workflows": strip(workflows, "yaml"),
    }
    (DATA / "catalog.json").write_text(json.dumps(catalog, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"docs: {len(skills)} skills, {len(instructions)} instructions, {len(hooks)} hooks, "
          f"{len(workflows)} workflows, v{catalog['version']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
