# Changelog

noodle-bowl follows [Semantic Versioning](https://semver.org). Every release is a git tag
`vX.Y.Z`, a GitHub release and a matching heading here, all made by the release workflow
once a week, on Mondays. Nobody bumps versions by hand. See
[Versioning](CONTRIBUTING.md#versioning) for what counts as a major, minor or patch change.

Write your notes under `Unreleased`. The release workflow moves them under the new version.

## [Unreleased]

### Added
- First stable release. Versioning starts over here: every earlier release and tag was removed and folded into this one.
- Skills: `pr-autopsy` (find why CI is red), `rule-triage` (sort the rules in CLAUDE.md or AGENTS.md into enforce, keep or cut), `context-handoff` (a handoff note checked against the repo when work resumes) and `readme-glowup` (rebuild a README's first screen, scored before and after).
- Instructions: a drop-in `AGENTS.md` starter.
- Workflows: CI with link checks, safe auto-merge on green, a weekly link check, tagged releases and `skill-gate`.
- One plugin catalog for Claude Code, Codex and Copilot, a docs site, and releases once a week.

## [0.5.0] - 2026-12-09

### Added
- `readme-glowup` skill: rebuilds the first screen of a README with a one-line hook, a demo GIF slot and a quickstart of three commands or fewer. Its helper scores that screen from 0 to 100 before and after, and checks every quickstart command against the repo's manifests and files so none is made up.

## [0.4.0] - 2026-12-09

### Added
- `context-handoff` skill: before context runs out, write a short handoff (goal, state, decisions, session rules, open threads, next step) with git facts attached, lint it for gaps and secrets, and on resume check it against the repo so the new session sees new commits, branch switches and changed files before acting. Works the same in Claude Code, Codex and Copilot.

### Changed
- GitHub release notes now say how to update, how to pin that version, and link the full diff from the previous release. The README shows how to stay on one release.
- CI fails a pull request that changes `skills/` under a type that doesn't release (`docs`, `chore` and the like), because installed copies would never receive it.

## [0.3.0] - 2026-12-09

### Added
- `workflows/skill-gate.yml`: a pull request check for agent skills. It lists every file in each touched skill folder, fails on binaries, bytecode, archives, Office files, very large files, invisible characters and symlinks that leave the skill, and flags risky lines for review.
- Docs theme built on the shared satnoodle design tokens, with `DESIGN.md` and a CI check that keeps the synced token file untouched. No visual change.

## [0.2.1] - 2026-12-08

### Fixed
- rule-triage reads `AGENTS.md` before `CLAUDE.md`, so a one-line `@AGENTS.md` import no longer hides the real rules, and it also finds `.github/copilot-instructions.md`. Its hook advice covers Codex and Copilot too.

## [0.2.0] - 2026-12-08

### Added
- Install steps for OpenAI Codex and GitHub Copilot: the same plugin catalog installs with `codex plugin add` and `copilot plugin install`, plus `gh skill install` and per-agent folder paths.
- A "Works with" docs page with a compatibility matrix for Claude Code, Codex and Copilot, and its limits.
- CI job `agents` installs the plugin with the Claude Code, Codex and Copilot CLIs and `npx skills` on every PR, and fails unless every skill arrives.
- `.github/copilot-instructions.md`, generated from `AGENTS.md` by `scripts/sync_agent_files.py`, so Copilot Chat in every IDE follows the same repo rules as Claude Code and Codex. CI fails if it drifts.

### Changed
- The skill template is now `template/SKILL.template.md`, so `npx skills add` no longer installs it as a fake `my-skill-name` skill.
- Docs, README and the plugin description speak to any agent, not only Claude.
- The NVIDIA SkillEvaluator Tier 1 check now blocks merges: every skill must score at least 80 and have no critical or high findings. See [Quality gate](CONTRIBUTING.md#quality-gate).

## [0.1.0] - 2026-12-08

### Added
- pr-autopsy and rule-triage skills, the `AGENTS.md` starter, and workflow templates.
- One-command install as a Claude Code plugin (`.claude-plugin/marketplace.json`), plus `npx skills add` support.
- `template/SKILL.md` to start a new skill, and `CONTRIBUTING.md`.
- Issue forms for skill ideas and bugs, and a pull request checklist.
- Stricter validation: Agent Skills naming rules, a "Use when" trigger in every description, `license`, `When to use` / `When not to use` sections, a 500-line cap, links that resolve, and no test files inside shipped skills.
- README skills table generated from each `SKILL.md` (`scripts/build_index.py`).
- `AGENTS.md` with repo rules for coding agents, and a thin `CLAUDE.md` that imports it.
- Docs site built with Astro Starlight: a page for every skill, instruction and workflow generated from the repo, plus install, changelog and contributing pages, search, and light and dark themes. CI builds and link-checks it on every PR, and each merge to `main` publishes it to GitHub Pages.
- Advisory CI job that runs NVIDIA SkillEvaluator Tier 1 (static, security and quality checks, no API key) on every skill and posts scores in the job summary.
- Enforced Semantic Versioning: pull request titles must follow Conventional Commits, and each merge to `main` works out the next version, updates the plugin catalog and this changelog, tags the release and publishes it on GitHub.

### Changed
- rule-triage tests live in `tests/rule-triage/` so installed skills stay lean, and the skill refers to its helper relative to its own folder, so it works after install.
- The GitHub Actions templates are called workflows everywhere, and their docs pages live under `/workflows/`.
- Earlier untagged `0.1.0` and `0.2.0` notes are folded into this first tagged release.

