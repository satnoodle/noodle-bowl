## What this adds or fixes

<!-- One skill, instruction or workflow per PR. Two or three plain sentences, user-visible effect first.
     Branch: `<type>/<slug>`, e.g. `feat/ci-autopsy`, for agents too (`claude/...` and similar fail CI).
     Title: a Conventional Commit, at most 72 characters, e.g. `feat(skills): add ci-autopsy` or `fix(rule-triage): skip code fences`.
     Add `!` after the type if it's breaking (see CONTRIBUTING.md#versioning).
     No "Generated with/by" agent footers or session links. CI checks all of this. -->

## How to try it

<!-- The exact commands a reviewer runs, in a code block. -->

## Checklist

<!-- Tick only what you ran and saw pass. Say why for anything left unticked. -->

- [ ] `python scripts/validate.py` passes
- [ ] README table regenerated (`python scripts/build_index.py`) if a skill changed
- [ ] `CHANGELOG.md` has a line under `Unreleased` (the weekly release sets the version)
- [ ] Labelled `skill`, `instructions` or `workflow`
