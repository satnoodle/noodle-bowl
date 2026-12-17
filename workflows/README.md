# Workflow templates

Copy any of these into `.github/workflows/` in your own repo. None of them needs a secret beyond the built-in `GITHUB_TOKEN`.

| File | What it does |
|---|---|
| `ci.yml` | Validates skills, lints shell scripts with shellcheck, checks Markdown links, then squash-merges the PR when every job passes. |
| `links-weekly.yml` | Re-checks links every Monday and opens an issue if any have broken. |
| `skill-gate.yml` | Makes a reviewer look at every agent skill a PR adds or changes: lists the whole skill folder, blocks binaries, bytecode, archives, huge files and invisible characters, and flags risky lines like piping a download into a shell. |
| `narrated-comments.yml` | Lists the comments a pull request adds that describe the edit instead of the code, like "added a retry here" or "now uses the cache", as warnings on each line. Any language, reads the diff only, never fails the check unless you ask it to. |
| `dangling-refs.yml` | Lists every line a pull request leaves pointing at a file it deleted or renamed: paths in configs and scripts, relative imports and links, Python module paths. Reads the diff and the files as text, never fails the check unless you ask it to. |
| `release.yml` | Push a `v*` tag to publish a GitHub release with notes generated from merged PRs. Pair it with `.github/release.yml` to group notes by label. |

## In real life

- `ci.yml`: **Without it:** every pull request waits for you to open it, check the tests and click merge, even a one-word typo fix. **With it:** the checks run on their own, and your own pull request merges itself once they all pass. Add the `hold` label when you want a closer look first.
- `links-weekly.yml`: **Without it:** a page your README links to moves, and visitors hit a dead link for months before anyone says so. **With it:** the links get checked every Monday, and a broken one shows up as an issue in your repo.
- `skill-gate.yml`: **Without it:** a pull request adds a skill with a risky script tucked three folders deep, and it merges because the diff looked like a small text change. **With it:** the check lists every file in the skill and flags risky lines, so a person has to read it before it lands.
- `narrated-comments.yml`: **Without it:** your agent fixes a bug and leaves `# Changed to use the new client, previously this called the old API` above the line. It makes sense in the diff, and a month later nobody knows what "new" or "previously" meant. **With it:** the pull request shows a warning on that line, and the comment gets rewritten to say why the code is the way it is, or deleted.
- `dangling-refs.yml`: **Without it:** your agent tidies up by moving `scripts/old_build.sh` to `tools/build.sh`, fixes the one import it was looking at, and the Dockerfile, the Makefile and a setup guide still point at the old path. Nothing fails until someone builds the image a week later. **With it:** the pull request shows a warning on each of those lines, naming the file they point at and where it went.
- `release.yml`: **Without it:** you ship a new version and then spend half an hour writing release notes from memory. **With it:** you push a version tag and a release appears with notes listing every merged pull request.

## Auto-merge rules

`ci.yml` merges only when **all** of these hold:
- the PR author is the repo owner,
- the branch lives in this repo (never a fork),
- the PR is not a draft and has no `hold` label,
- every CI job passed.

No branch protection or paid plan needed. Add the `hold` label to keep a PR open for review.
