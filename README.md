# noodle-bowl 🍜

[![CI](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml/badge.svg)](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-blue)

**A bowl of agent ingredients.** Three kinds, each as important as the others: **skills** that teach Claude new tricks, **instructions** that keep agents on your house rules, and **factories**: GitHub workflows that test, merge and release your work on autopilot.

Every piece is a single folder you can copy into your own setup.

## What's inside

| Path | What it is |
|---|---|
| [`skills/pr-autopsy`](skills/pr-autopsy/SKILL.md) | 🩻 Reads a red CI run, names the root cause in one sentence, and pushes or proposes the smallest fix. |
| [`skills/rule-triage`](skills/rule-triage/SKILL.md) | ✂️ Shrinks a bloated `CLAUDE.md` or `AGENTS.md`: each rule gets enforced by a tool, kept with a reason, or cut. |
| [`instructions/AGENTS.md`](instructions/AGENTS.md) | A drop-in `AGENTS.md` starter: PR size, CI and safety rules for coding agents. |
| [`workflows/`](workflows/) | Copy-paste GitHub Actions: CI with link checks, safe auto-merge on green, weekly link checks and tagged releases. |

## Use a skill

Copy any folder under `skills/` into `~/.claude/skills/` (or your project's `.claude/skills/`) and Claude picks it up automatically.

```bash
git clone https://github.com/satnoodle/noodle-bowl
cp -r noodle-bowl/skills/* ~/.claude/skills/
```

## Guardrails

- Auto-merge only fires for PRs **opened by the repo owner from a branch in the same repo**, after every check passes. Forks never auto-merge.
- Label a PR `hold` to stop auto-merge.

## License

MIT
