# Changelog

noodle-bowl follows [Semantic Versioning](https://semver.org). Every release is a git tag
`vX.Y.Z`, a GitHub release and a matching heading here, all made by the release workflow
once a week, on Mondays. Nobody bumps versions by hand. See
[Versioning](CONTRIBUTING.md#versioning) for what counts as a major, minor or patch change.

Write your notes under `Unreleased`. The release workflow moves them under the new version.

## [Unreleased]

### Added
- Instructions: `home-remotes`, rules for Claude Code, Codex and Copilot plus a Claude Code hook, so an agent pushes only to the git remotes you named and never adds or rewrites one.

## [1.0.0] - 2026-12-09

### Added
- First stable release. Versioning starts over here: every earlier release and tag was removed and folded into this one.
- Skills: `pr-autopsy` (find why CI is red), `rule-triage` (sort the rules in CLAUDE.md or AGENTS.md into enforce, keep or cut), `context-handoff` (a handoff note checked against the repo when work resumes) and `readme-glowup` (rebuild a README's first screen, scored before and after).
- Instructions: a drop-in `AGENTS.md` starter.
- Workflows: CI with link checks, safe auto-merge on green, a weekly link check, tagged releases and `skill-gate`.
- One plugin catalog for Claude Code, Codex and Copilot, a docs site, and releases once a week.

