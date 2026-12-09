## What this adds or fixes

<!-- One skill, instruction, hook or workflow per PR.
     Title it as a Conventional Commit, e.g. `feat(skills): add ci-autopsy` or `fix(rule-triage): skip code fences`.
     Add `!` after the type if it's breaking (see CONTRIBUTING.md#versioning). -->

## How to try it

## Checklist

- [ ] `python scripts/validate.py` passes
- [ ] README table regenerated (`python scripts/build_index.py`) if a skill changed
- [ ] `CHANGELOG.md` has a line under `Unreleased` (the weekly release sets the version)
- [ ] Hooks only: every item of the hook safety checklist in CONTRIBUTING.md holds
- [ ] Labelled `skill`, `instructions`, `hook` or `workflow`
