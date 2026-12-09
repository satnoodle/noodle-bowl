# AGENTS.md starter

A drop-in rules file for coding agents. Copy it into your repo root as `AGENTS.md` and edit to taste. Codex and GitHub Copilot's agents read `AGENTS.md` as is. For Claude Code, add a `CLAUDE.md` whose only line is `@AGENTS.md`, so both read the same rules.

## In real life

**Without it:** every agent in your repo makes its own calls. One opens a 2,000-line pull request, another pushes straight to `main`, a third commits a `.env` file.

**With it:** every agent reads the same short rules file, so you get small pull requests, green checks before anything merges, and no secrets in git. Delete this section once you've copied the file.

## How we work
- Small PRs (under ~400 lines), one idea per PR. Branch names: `idea/<slug>`, `fix/<slug>`.
- Every PR description says: the problem, what changed, how to try it.
- CI must be green. Never skip, disable or delete a test to get there.
- Never push to the default branch. Never force-push a branch someone else opened.

## Quality bar
- README first: if it can't be explained in 3 lines, it isn't ready.
- Every skill has `name` and `description` frontmatter, and the description says *when* to use it.
- Prefer zero-dependency, copy-paste-able files.

## Safety
- Never commit secrets, tokens or `.env` files.
- Never post publicly (social media, issues or comments on other people's repos) without a human approving the draft.
- Only auto-merge PRs in your own repos, from branches in the same repo.
