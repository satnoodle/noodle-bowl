#!/usr/bin/env bash
# Print the evidence for the latest failed GitHub Actions run of a PR (or a given run id).
# Usage: autopsy.sh <owner/repo> <pr-number | run-id>
set -euo pipefail

repo="${1:?usage: autopsy.sh <owner/repo> <pr-number|run-id>}"
ref="${2:?usage: autopsy.sh <owner/repo> <pr-number|run-id>}"
tail_lines="${AUTOPSY_TAIL:-60}"

if [ "${#ref}" -le 7 ]; then
  head_sha=$(gh api "repos/$repo/pulls/$ref" --jq .head.sha)
  run_id=$(gh api "repos/$repo/actions/runs?head_sha=$head_sha&per_page=50" \
    --jq '[.workflow_runs[] | select(.conclusion=="failure")][0].id // empty')
  if [ -z "$run_id" ]; then
    echo "No failed runs for PR #$ref at $head_sha."
    exit 0
  fi
else
  run_id="$ref"
fi

echo "== run $run_id: https://github.com/$repo/actions/runs/$run_id"
gh api "repos/$repo/actions/runs/$run_id/jobs?per_page=100" \
  --jq '.jobs[] | select(.conclusion=="failure") | "\(.id)\t\(.name)\t\([.steps[] | select(.conclusion=="failure") | .name] | join(", "))"' |
while IFS=$'\t' read -r job_id job_name steps; do
  echo
  echo "== job: $job_name  (failed step: ${steps:-unknown})"
  log=$(gh api "repos/$repo/actions/jobs/$job_id/logs" 2>/dev/null || true)
  echo "-- error lines"
  printf '%s\n' "$log" | sed -E 's/^[0-9T:.-]+Z //' |
    grep -nE '(##\[error\]|Error|ERROR|error:|FAIL|Failed|failed|Traceback|exit code [1-9])' | head -20 || true
  echo "-- last $tail_lines lines"
  printf '%s\n' "$log" | sed -E 's/^[0-9T:.-]+Z //' | tail -n "$tail_lines"
done
