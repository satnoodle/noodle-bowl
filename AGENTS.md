# AGENTS.md: noodle-bowl

Rules for coding agents working **on this repo**. For a rules file to drop into *your* repo, see [`instructions/AGENTS.md`](instructions/AGENTS.md).

## What this repo is

Public, copy-paste agent ingredients: Claude **skills** (`skills/`), drop-in **instructions** (`instructions/`) and GitHub **workflows** (`workflows/`). Everything here must be useful to a stranger and safe to publish.

## Layout

| Path | What it is |
|---|---|
| `skills/<name>/SKILL.md` | One skill per folder. Helpers live in `skills/<name>/scripts/`. |
| `tests/<name>/` | Tests for a skill's helpers, kept outside the skill so installs stay lean. |
| `template/SKILL.md` | Start new skills from this. |
| `instructions/` | Drop-in rules files for other repos. |
| `workflows/` | Copy-paste GitHub Actions templates. `.github/workflows/` runs this repo's own CI. |
| `scripts/validate.py` | Checks skill spec, plugin catalog, changelog and README index. |
| `scripts/build_index.py` | Regenerates the README skills table. |
| `.claude-plugin/marketplace.json` | Plugin catalog, so people can install with `/plugin`. |
| `site/` | The docs site (Astro Starlight), published to GitHub Pages. |
| `scripts/build_docs.py` | Generates the site's skill, instruction, workflow, changelog and contributing pages from the repo. |
| `scripts/check_docs.py` | Checks the built site: every page exists, search is indexed, nothing private leaked. |
| `scripts/check_tokens.py` | Fails CI if the synced design token file was edited by hand. |
| `DESIGN.md` | How the docs site uses the shared satnoodle design system. |

## Adding or changing a skill

Follow [CONTRIBUTING.md](CONTRIBUTING.md). In short: copy the template, make `name` match the folder, write a `description` that says what it does and when to use it, add tests under `tests/<name>/`, then run:

```bash
python scripts/validate.py
python scripts/build_index.py
```

Add a line under `## [Unreleased]` in `CHANGELOG.md`.

## Docs site

The site at https://satnoodle.github.io/noodle-bowl/ is built from this repo, so never hand-write a page that a source file already covers.

- Skill, instruction, workflow, changelog and contributing pages are generated into `site/src/content/docs/` by `scripts/build_docs.py`. Those paths are gitignored. Change the source (`SKILL.md`, `instructions/*.md`, `workflows/*.yml` plus its row in `workflows/README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`), not the output.
- Hand-written pages are the `.mdx` files in `site/src/content/docs/`. Components live in `site/src/components/`, the theme in `site/src/styles/noodle.css`.
- The look comes from shared design tokens in `site/src/styles/noodle-tokens.css`, a synced copy that must never be edited here. Read [DESIGN.md](DESIGN.md) before touching the theme, and use `var(--nd-*)` tokens instead of raw values. A refactor must not change how the site looks.
- Links between site pages start with `/noodle-bowl/`. The build fails on a broken internal link or anchor.
- Preview locally: `cd site && npm ci && npm run dev`. Check like CI: `npm run build`.
- `ci.yml` builds and validates the site on every PR (job `docs`, which auto-merge waits for). `pages.yml` publishes it on each merge to `main` (auto-merge starts it, because a GITHUB_TOKEN merge doesn't fire push workflows). It skips while the repo is private.
- The site follows the same public-safe rules as everything else here.

## CI and merging

- CI validates skills, checks the synced design tokens, runs the helper tests, lints shell scripts with shellcheck, checks links, and builds the docs site.
- The owner's PRs squash-merge automatically once every check passes. Add the `hold` label to keep one open.
- Never skip, disable or delete a check or test to get green.

## Public-safe only

- No internal notes, roadmaps, scores, backlog files, private links or personal workflow details.
- Skills marked `metadata.internal` are rejected by CI. Don't remove that check.
- Workflows must run on the built-in `GITHUB_TOKEN` alone. No secrets, no paid services.
- Never commit secrets or `.env` files.
