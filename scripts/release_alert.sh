#!/usr/bin/env bash
# Open an issue when the weekly release fails, or comment on the one already open,
# so a stuck release doesn't sit unnoticed until someone reads the Actions tab.
#
#   scripts/release_alert.sh v1.2.0
#
# Needs GH_TOKEN with issues: write, plus GITHUB_REPOSITORY, GITHUB_SERVER_URL and
# GITHUB_RUN_ID, which GitHub Actions sets.
set -euo pipefail

tag="${1:-}"
title="Weekly release failed"
run="$GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/runs/$GITHUB_RUN_ID"

body="The release ${tag:+of $tag }did not finish: [failed run]($run). Merged changes don't reach plugin users until it does.

- **\"GitHub Actions is not permitted to create or approve pull requests\"** in the log: turn on Settings > Actions > General > Workflow permissions > *Allow GitHub Actions to create and approve pull requests*.
- **A failed check:** fix it on \`main\` through a pull request.

Then run [Release]($GITHUB_SERVER_URL/$GITHUB_REPOSITORY/actions/workflows/release.yml) by hand and close this issue once the release is out."

number=$(gh issue list --repo "$GITHUB_REPOSITORY" --state open --limit 200 --json number,title \
  --jq "[.[] | select(.title == \"$title\")][0].number // empty")

if [ -n "$number" ]; then
  gh issue comment "$number" --repo "$GITHUB_REPOSITORY" --body "$body"
else
  gh issue create --repo "$GITHUB_REPOSITORY" --title "$title" --body "$body"
fi
