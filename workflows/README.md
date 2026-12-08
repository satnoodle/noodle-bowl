# Workflow templates

Copy any of these into `.github/workflows/` in your own repo. None of them needs a secret beyond the built-in `GITHUB_TOKEN`.

| File | What it does |
|---|---|
| `ci.yml` | Validates skills, lints shell scripts with shellcheck, checks Markdown links, then squash-merges the PR when every job passes. |
| `links-weekly.yml` | Re-checks links every Monday and opens an issue if any have broken. |
| `skill-gate.yml` | Makes a reviewer look at every agent skill a PR adds or changes: lists the whole skill folder, blocks binaries, bytecode, archives, huge files and invisible characters, and flags risky lines like piping a download into a shell. |
| `release.yml` | Push a `v*` tag to publish a GitHub release with notes generated from merged PRs. Pair it with `.github/release.yml` to group notes by label. |

## Auto-merge rules

`ci.yml` merges only when **all** of these hold:
- the PR author is the repo owner,
- the branch lives in this repo (never a fork),
- the PR is not a draft and has no `hold` label,
- every CI job passed.

No branch protection or paid plan needed. Add the `hold` label to keep a PR open for review.
