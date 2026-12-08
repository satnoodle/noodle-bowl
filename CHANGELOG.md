# Changelog

Every release is a git tag `vX.Y.Z` and a matching heading here. The version in
`.claude-plugin/marketplace.json` must equal the newest heading, because Claude Code
only offers an update when that version goes up. CI checks both.

Versioning: a new skill, instruction or workflow is a minor bump; a fix or wording
change is a patch; renaming or removing a skill is a major bump.

## [Unreleased]

### Added
- Docs theme built on the shared satnoodle design tokens, with `DESIGN.md` and a CI check that keeps the synced token file untouched. No visual change.
- `AGENTS.md` with repo rules for coding agents, and a thin `CLAUDE.md` that imports it.
- Docs site built with Astro Starlight: a page for every skill, instruction and workflow generated from the repo, plus install, changelog and contributing pages, search, and light and dark themes. CI builds and link-checks it on every PR, and each merge to `main` publishes it to GitHub Pages.
- Advisory CI job that runs NVIDIA SkillEvaluator Tier 1 (static, security and quality checks, no API key) on every skill and posts scores in the job summary.

### Changed
- The GitHub Actions templates are now called workflows everywhere, and their docs pages live under `/workflows/`.

## [0.2.0] - 2026-12-08

### Added
- One-command install as a Claude Code plugin (`.claude-plugin/marketplace.json`), plus `npx skills add` support.
- `template/SKILL.md` to start a new skill, and `CONTRIBUTING.md`.
- Issue forms for skill ideas and bugs, and a pull request checklist.
- Stricter validation: Agent Skills naming rules, a "Use when" trigger in every description, `license`, `When to use` / `When not to use` sections, a 500-line cap, links that resolve, and no test files inside shipped skills.
- README skills table generated from each `SKILL.md` (`scripts/build_index.py`).
- Release workflow refuses a tag that doesn't match the catalog version.

### Changed
- rule-triage tests moved to `tests/rule-triage/` so installed skills stay lean.
- rule-triage now refers to its helper relative to the skill folder, so it works after install.

## [0.1.0] - 2026-12-08

### Added
- pr-autopsy and rule-triage skills, the `AGENTS.md` starter, and workflow templates.
