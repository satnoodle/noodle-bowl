# Changelog

noodle-bowl follows [Semantic Versioning](https://semver.org). Every release is a git tag
`vX.Y.Z`, a GitHub release and a matching heading here, all made by the release workflow
once a week, on Mondays. Nobody bumps versions by hand. See
[Versioning](CONTRIBUTING.md#versioning) for what counts as a major, minor or patch change.

Write your notes under `Unreleased`. The release workflow moves them under the new version.

## [Unreleased]

### Added
- Instructions: `no-silent-fallbacks`, rules for Claude Code, Codex and Copilot that stop an agent hiding failures behind empty catch blocks, made-up default values or a quiet backup code path.
- Hooks: `stub-guard`, which stops an agent from passing off a placeholder as finished code. It blocks edits that add a "not implemented" body, a comment standing in for existing code, a "placeholder for now" comment or a made-up API key to a source file, and leaves tests, mocks, examples and docs alone. One script for Claude Code, Codex and Copilot.
- Skills: `diff-vs-ask`, which ties every hunk of a change to a numbered ask before the agent says it's done, then reverts or flags the hunks no ask covers and catches asks with no change at all. Its helper lists hunks with stable ids and hints (whitespace only, new dependency, lockfile, CI, rename) and checks the map.
- Workflows: `narrated-comments`, a pull request check that warns on added comments which describe the edit instead of the code ("added a retry here", "now uses the cache", "as requested"). Works on any language with line or block comments, reads the diff only, and fails the check only if you set `FAIL_ON_FINDINGS`.
- Workflows: `snapshot-review`, a pull request check that lists every snapshot, golden and approved-output file a PR adds, rewrites or deletes (Jest, Vitest, insta, syrupy, Playwright, ApprovalTests, Verify and Go golden files), flags snapshot changes with nothing else in the PR to explain them, and fails on committed leftovers like `.snap.new` and `.received.` files. Set `FAIL_ON` to change when it fails.

## [1.1.0] - 2026-12-14

### Added
- Hooks: `keep-tests`, which stops an agent from switching tests off to make a run go green. It blocks edits that add skip, focus or expected-failure markers to a test file (Jest, Vitest, pytest, Go, Rust, JUnit, xUnit, RSpec, PHPUnit and more) and patches that delete or empty a test file. One script for Claude Code, Codex and Copilot.
- Plain-language examples: every skill, instruction, hook and workflow now has an **In real life** section, a short before and after showing what happens without it and with it. They show on each docs page and in the README, and `validate.py` requires one for every skill, hook and workflow template.
- Hooks, a fourth kind of ingredient: one folder per hook with a single script and a config snippet each for Claude Code, Codex and GitHub Copilot. First two: `shell-guard` (blocks recursive deletes of whole folders, force-pushes, `git reset --hard`, `git clean -f`, `--no-verify`, piping downloads into a shell, `chmod 777` and disk wipes) and `protect-files` (keeps edit tools off secrets, lockfiles, `.git/` and paths listed in `.protected-paths`). Hooks get a docs page each, and `validate.py` checks their layout and refuses a `hooks.json` the plugin would load.
- Skill: `prove-it-fails`, which runs a bug fix's tests with the fix set aside (they must fail) and with it back (they must pass), restores every file byte for byte, and names tests that pass either way or fail for the wrong reason.
- Instructions: `home-remotes`, rules for Claude Code, Codex and Copilot plus a Claude Code hook, so an agent pushes only to the git remotes you named and never adds or rewrites one.

## [1.0.0] - 2026-12-09

### Added
- First stable release. Versioning starts over here: every earlier release and tag was removed and folded into this one.
- Skills: `pr-autopsy` (find why CI is red), `rule-triage` (sort the rules in CLAUDE.md or AGENTS.md into enforce, keep or cut), `context-handoff` (a handoff note checked against the repo when work resumes) and `readme-glowup` (rebuild a README's first screen, scored before and after).
- Instructions: a drop-in `AGENTS.md` starter.
- Workflows: CI with link checks, safe auto-merge on green, a weekly link check, tagged releases and `skill-gate`.
- One plugin catalog for Claude Code, Codex and Copilot, a docs site, and releases once a week.

