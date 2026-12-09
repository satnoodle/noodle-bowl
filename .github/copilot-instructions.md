<!-- Generated from AGENTS.md by scripts/sync_agent_files.py. Don't edit this file: edit AGENTS.md, then run the script. -->

# AGENTS.md: noodle-bowl

Rules for coding agents working **on this repo**. For a rules file to drop into *your* repo, see [`instructions/AGENTS.md`](../instructions/AGENTS.md).

This file is the single source of truth for Claude Code, Codex and GitHub Copilot. `CLAUDE.md` imports it, and `.github/copilot-instructions.md` is generated from it. Edit only this file, then run `python scripts/sync_agent_files.py`. CI fails if they drift.

## What this repo is

Public, copy-paste agent ingredients for Claude Code, Codex, GitHub Copilot and other agents: **skills** (`skills/`), drop-in **instructions** (`instructions/`) and GitHub **workflows** (`workflows/`). Everything here must be useful to a stranger and safe to publish.

## Layout

| Path | What it is |
|---|---|
| `skills/<name>/SKILL.md` | One skill per folder. Helpers live in `skills/<name>/scripts/`. |
| `tests/<name>/` | Tests for a skill's helpers, kept outside the skill so installs stay lean. `tests/release/`, `tests/check-pr/` and `tests/sync-agent-files/` test the scripts of the same name. |
| `template/SKILL.template.md` | Start new skills from this. It isn't named `SKILL.md`, so skill installers don't pick it up as a skill. |
| `instructions/` | Drop-in rules files for other repos. |
| `workflows/` | Copy-paste GitHub Actions templates. `.github/workflows/` runs this repo's own CI. |
| `scripts/validate.py` | Checks skill spec, plugin catalog, changelog and README index. |
| `scripts/build_index.py` | Regenerates the README skills table. |
| `scripts/sync_agent_files.py` | Regenerates `.github/copilot-instructions.md` from this file and checks that `CLAUDE.md` imports it. |
| `scripts/release.py` | Conventional Commit title check, next-version calculation and changelog cut, used by CI and `release.yml`. |
| `scripts/check_pr.py` | Checks a PR's branch name and description in CI. |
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

## Versioning and releases

Semantic Versioning, enforced in CI and driven by Conventional Commit PR titles. Git tags are the source of truth; `scripts/release.py` keeps `.claude-plugin/marketplace.json` and `CHANGELOG.md` in step with them.

- Title every PR `type(scope): summary`. `feat` is a minor release, `fix`/`perf`/`revert` a patch, `docs`/`refactor`/`test`/`build`/`ci`/`chore`/`style` no release. CI job `conventions` rejects other titles.
- Add `!` after the type for a breaking change: renaming or removing a skill, helper script or flag; changing a skill `description` so it stops triggering for requests it used to handle; removing an instruction file or reversing a rule; removing a workflow template, renaming its jobs or needing new permissions or secrets; renaming the plugin or changing the install layout. Below `1.0.0` breaking bumps minor. Full rules: [CONTRIBUTING.md](../CONTRIBUTING.md#versioning).
- Never bump `version` or add a release heading by hand; CI refuses it. Releases are weekly: `release.yml` runs every Monday at 14:00 UTC, bumps from the PR titles merged since the last tag, tags `vX.Y.Z` and publishes the GitHub release. A week with nothing releasable makes no release. To ship sooner, run it by hand from the Actions tab.
- The release workflow pushes its `chore(release)` commit straight to `main`. If branch protection is turned on later, let `github-actions[bot]` push or the release step fails.

## Branches and pull requests

Every change reaches `main` through a PR. Never push to `main` yourself (only the weekly release workflow does). CI job `conventions` checks all of this.

- **Branch:** `<type>/<slug>`, created fresh from the latest `main`. `type` is the Conventional Commit type the PR title will use. `slug` is lowercase `a-z`, `0-9` and single hyphens, 2 to 5 words, at most 40 characters, leading with the skill, workflow or script it touches: `feat/ci-autopsy`, `fix/rule-triage-code-fences`, `ci/skill-eval-min-score`. No `!` in branch names. This applies to agents too: if your harness assigned a branch such as `claude/...`, `codex/...` or `copilot/...`, don't push there. Create a `<type>/<slug>` branch from `main` and push to it instead; the owner has given standing permission for this, and CI rejects agent-named branches. Only bot branches like `dependabot/...` are exempt. Never reuse a branch whose PR already merged.
- **Title:** `type(scope): summary`, at most 72 characters, imperative, lowercase, no full stop. `scope` is the one skill, workflow or area it touches. See [Versioning and releases](#versioning-and-releases) for types and `!`.
- **Description:** the headings in `.github/PULL_REQUEST_TEMPLATE.md`, each filled in: **What this adds or fixes** (two or three plain sentences, user-visible effect first, then one bullet per file group if more than one), **How to try it** (the exact commands, in a code block) and **Checklist**. Add `BREAKING CHANGE: ...` on its own line for a breaking change. Keep it under about 250 words and link issues with `Closes #N`.
- **Checklist honesty:** tick a box only for a check you actually ran and saw pass. Otherwise leave it unticked and say why.
- **No agent sign-offs:** no "Generated with/by Claude" (or Codex, Copilot) footer, robot emoji sign-off or agent session link. Strip any your tool adds. If a tool appends one anyway, CI removes it from the PR and checks the rest; on a fork PR, where CI can't edit, it fails instead.
- **Public-safe:** no private links, internal notes, roadmap or personal workflow details in branch names, titles or descriptions.
- If the scope changes after a push, update the title and description to match. Don't rename a branch with an open PR; fix the title instead.
- Label the PR `skill`, `instructions` or `workflow`. Leave out `hold` unless the owner asked to review first.

## Docs site

The site at https://satnoodle.github.io/noodle-bowl/ is built from this repo, so never hand-write a page that a source file already covers.

- Skill, instruction, workflow, changelog and contributing pages are generated into `site/src/content/docs/` by `scripts/build_docs.py`. Those paths are gitignored. Change the source (`SKILL.md`, `instructions/*.md`, `workflows/*.yml` plus its row in `workflows/README.md`, `CHANGELOG.md`, `CONTRIBUTING.md`), not the output.
- Hand-written pages are the `.mdx` files in `site/src/content/docs/`. Components live in `site/src/components/`, the theme in `site/src/styles/noodle.css`.
- The shared satnoodle design system is a required dependency. The look comes from its tokens in `site/src/styles/noodle-tokens.css`, a synced copy that must never be edited here. Read [DESIGN.md](../DESIGN.md) before touching the theme.
- Never hardcode a colour or font in the site's CSS, components, pages or SVG: use `var(--nd-*)` tokens and palette colours. Brand art (`site/public/favicon.svg`, `site/src/assets/bowl.svg`) and any image made for the site or the README, such as a social card, banner or demo screenshot, uses the design system's assets and palette only.
- Before you push a theme change, run `python scripts/check_design.py site/src site/public site/astro.config.mjs`. A refactor must not change how the site looks.
- Links between site pages start with `/noodle-bowl/`. The build fails on a broken internal link or anchor.
- Preview locally: `cd site && npm ci && npm run dev`. Check like CI: `npm run build`.
- `ci.yml` builds and validates the site on every PR (job `docs`, which auto-merge waits for). `pages.yml` publishes it on each merge to `main` (auto-merge starts it, because a GITHUB_TOKEN merge doesn't fire push workflows). It skips while the repo is private.
- The site follows the same public-safe rules as everything else here.

## CI and merging

- CI checks the PR title, branch name, description and versions, validates skills, checks the synced design tokens, lints the docs site against the design system, runs the helper tests, installs the plugin with the Claude Code, Codex and Copilot CLIs and `npx skills` (job `agents`), lints shell scripts with shellcheck, checks links, builds the docs site, and runs the NVIDIA SkillEvaluator Tier 1 quality gate (minimum score and rules in [CONTRIBUTING.md](../CONTRIBUTING.md#quality-gate)).
- The owner's PRs squash-merge automatically once every check passes. Add the `hold` label to keep one open.
- Never skip, disable or delete a check or test to get green.

## Public-safe only

- No internal notes, roadmaps, scores, backlog files, private links or personal workflow details.
- Skills marked `metadata.internal` are rejected by CI. Don't remove that check.
- Workflows must run on the built-in `GITHUB_TOKEN` alone. No secrets, no paid services.
- Never commit secrets or `.env` files.
