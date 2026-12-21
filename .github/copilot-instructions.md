<!-- Generated from AGENTS.md by scripts/sync_agent_files.py. Don't edit this file: edit AGENTS.md, then run the script. -->

# AGENTS.md: noodle-bowl

Rules for coding agents working **on this repo**. For a rules file to drop into *your* repo, see [`instructions/AGENTS.md`](../instructions/AGENTS.md).

This file is the single source of truth for Claude Code, Codex and GitHub Copilot. `CLAUDE.md` imports it, and `.github/copilot-instructions.md` is generated from it. Edit only this file, then run `python scripts/sync_agent_files.py`. CI fails if they drift.

## What this repo is

Public, copy-paste agent ingredients for Claude Code, Codex, GitHub Copilot and other agents: **skills** (`skills/`), drop-in **instructions** (`instructions/`), agent **hooks** (`hooks/`) and GitHub **workflows** (`workflows/`). Everything here must be useful to a stranger and safe to publish.

## Layout

| Path | What it is |
|---|---|
| `skills/<name>/SKILL.md` | One skill per folder. Helpers live in `skills/<name>/scripts/`. |
| `tests/<name>/` | Tests for a skill's or hook's helpers, kept outside the skill so installs stay lean. `tests/release/`, `tests/sync-agent-files/` and `tests/skill-eval/` test the scripts of those names; `tests/skill-gate/` tests the script inside `workflows/skill-gate.yml`. |
| `template/SKILL.template.md` | Start new skills from this. It isn't named `SKILL.md`, so skill installers don't pick it up as a skill. |
| `instructions/` | Drop-in rules files for other repos. `instructions/AGENTS.md` is a product file, not rules for this repo. Codex merges every `AGENTS.md` from the repo root down to its working folder, and Claude Code can load one when it reads a file in that folder, so start agents from the repo root. Where the starter and this file differ, this file wins. |
| `hooks/<name>/` | One agent hook per folder: the script, `claude.json`, `codex.json`, `copilot.json` and a README. Copied by hand, never installed by the plugin. |
| `workflows/` | Copy-paste GitHub Actions templates. `.github/workflows/` runs this repo's own CI. |
| `.github/PULL_REQUEST_TEMPLATE.md` | The PR description headings and checklist. |
| `scripts/validate.py` | Checks skill spec, plugin catalog, changelog and README index. |
| `scripts/skills_lib.py` | Shared helper that finds skills and reads their frontmatter, used by the other scripts. |
| `scripts/build_index.py` | Regenerates the README skills table. |
| `scripts/sync_agent_files.py` | Regenerates `.github/copilot-instructions.md` from this file and checks that `CLAUDE.md` imports it. |
| `scripts/release.py` | Conventional Commit title check, next-version calculation and changelog cut, used by CI and `release.yml`. |
| `scripts/skill_eval_summary.py` | Gates CI on the SkillEvaluator Tier 1 reports and writes the job summary. |
| `.claude-plugin/marketplace.json` | Plugin catalog. Claude Code, Codex CLI and Copilot CLI all install from it, and CI checks that they can. |
| `site/` | The docs site (Astro Starlight), published to GitHub Pages. |
| `scripts/build_docs.py` | Generates the site's skill, instruction, workflow, changelog and contributing pages from the repo. |
| `scripts/check_docs.py` | Checks the built site: every page exists, search is indexed, nothing private leaked. |
| `scripts/check_tokens.py` | Fails CI if the synced design token file was edited by hand. |
| `scripts/check_design.py` | Fails CI on raw colours or fonts in the site, undefined tokens, blurred shadows, off-palette art or an edited brand asset. Synced, never edit here. |
| `noodle-design.lock.json` | Design system version and a hash of each synced brand asset (favicon, bowl logo). Synced, never edit here. |
| `DESIGN.md` | How the docs site uses the shared satnoodle design system. |

## Adding or changing a skill

Follow [CONTRIBUTING.md](../CONTRIBUTING.md). In short: copy the template, make `name` match the folder, write a `description` that says what it does and when to use it, add tests under `tests/<name>/`, then run:

```bash
python scripts/validate.py
python scripts/build_index.py
```

Add a line under `## [Unreleased]` in `CHANGELOG.md`.

## Adding or changing a hook

Hooks run code on every matching tool call in someone else's repo. Follow [CONTRIBUTING.md](../CONTRIBUTING.md#add-a-hook) and meet every item of its hook safety checklist: standard library only, no network or secrets, never execute what you inspect, fail open, quick, and tested in both payload shapes (Claude Code and Codex snake_case, Copilot camelCase). Check each agent's current hook docs first. Never add `hooks/hooks.json` or a root `hooks.json`, which would make the plugin install hooks; `validate.py` refuses them.

## Versioning and releases

Semantic Versioning, enforced in CI and driven by Conventional Commit PR titles. Git tags are the source of truth; `scripts/release.py` keeps `.claude-plugin/marketplace.json` and `CHANGELOG.md` in step with them.

- Title every PR `type(scope): summary`. `feat` is a minor release, `fix`/`perf`/`revert` a patch, `docs`/`refactor`/`test`/`build`/`ci`/`chore`/`style` no release. CI job `conventions` rejects other titles.
- Add `!` after the type for a breaking change: renaming or removing a skill, helper script or flag; changing a skill `description` so it stops triggering for requests it used to handle; removing an instruction file or reversing a rule; removing a workflow template, renaming its jobs or needing new permissions or secrets; renaming the plugin or changing the install layout. Below `1.0.0` breaking bumps minor. Full rules: [CONTRIBUTING.md](../CONTRIBUTING.md#versioning).
- Never bump `version` or add a release heading by hand; CI refuses it. Releases are weekly: `release.yml` runs every Monday at 14:00 UTC, bumps from the PR titles merged since the last tag and opens a `chore(release)` PR. CI runs on it, and its `release` job merges it, tags `vX.Y.Z` and publishes the GitHub release. A week with nothing releasable makes no release. To ship sooner, run it by hand from the Actions tab.
- `main` is protected by a ruleset: pull requests only, squash merge, every CI check green, no force push or deletion. Nothing can bypass it, the release included, so never push straight to `main`. The release needs the repo setting "Allow GitHub Actions to create and approve pull requests" so `release.yml` can open its PR.

## Docs site

The site at https://satnoodle.github.io/noodle-bowl/ is built from this repo, so never hand-write a page that a source file already covers.

- Skill, instruction, hook, workflow, changelog and contributing pages are generated into `site/src/content/docs/` by `scripts/build_docs.py`. Those paths are gitignored. Change the source (`SKILL.md`, `instructions/*.md`, `hooks/*/`, `workflows/*.yml` plus its row in `workflows/README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`), not the output.
- Hand-written pages are the `.mdx` files in `site/src/content/docs/`. Components live in `site/src/components/`, the theme in `site/src/styles/noodle.css`.
- The shared satnoodle design system is a required dependency. The look comes from its tokens in `site/src/styles/noodle-tokens.css`, a synced copy that must never be edited here. Read [DESIGN.md](../DESIGN.md) before touching the theme.
- Never hardcode a colour or font in the site's CSS, components, pages or SVG: use `var(--nd-*)` tokens and palette colours. Brand art (`site/public/favicon.svg`, `site/src/assets/bowl.svg`) and any image made for the site or the README, such as a social card, banner or demo screenshot, uses the design system's assets and palette only.
- Before you push a theme change, run `python scripts/check_design.py site/src site/public site/astro.config.mjs`. A refactor must not change how the site looks.
- Links between site pages start with `/noodle-bowl/`. The build fails on a broken internal link or anchor.
- Preview locally: `cd site && npm ci && npm run dev`. Check like CI: `npm run build`.
- `ci.yml` builds and validates the site on every PR (job `docs`, which auto-merge waits for). `pages.yml` publishes it on each merge to `main` (auto-merge starts it, because a GITHUB_TOKEN merge doesn't fire push workflows). It skips while the repo is private.
- The site follows the same public-safe rules as everything else here.

## CI and merging

- CI checks the PR title and versions, validates skills, checks the synced design tokens, lints the docs site against the design system, runs the helper tests, installs the plugin with the Claude Code, Codex and Copilot CLIs and `npx skills` (job `agents`), lints shell scripts with shellcheck, checks links, builds the docs site, and runs the NVIDIA SkillEvaluator Tier 1 quality gate (minimum score and rules in [CONTRIBUTING.md](../CONTRIBUTING.md#quality-gate)).
- The owner's PRs squash-merge automatically once every check passes. Add the `hold` label to keep one open.
- Never skip, disable or delete a check or test to get green.

## Public-safe only

- No internal notes, roadmaps, scores, backlog files, private links or personal workflow details.
- Skills marked `metadata.internal` are rejected by CI. Don't remove that check.
- Workflows must run on the built-in `GITHUB_TOKEN` alone. No secrets, no paid services.
- Never commit secrets or `.env` files.
