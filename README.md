# noodle-bowl 🍜

[![CI](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml/badge.svg)](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-blue) ![Agent Skills](https://img.shields.io/badge/format-Agent%20Skills-orange)

**A bowl of agent ingredients.** Three kinds, each as important as the others: **skills** that teach Claude new tricks, **instructions** that keep agents on your house rules, and **workflows**: GitHub Actions that test, merge and release your work on autopilot.

Every piece is a single folder you can copy into your own setup. Browse them all on the [docs site](https://satnoodle.github.io/noodle-bowl/).

## Install

**Claude Code plugin** (recommended, gets updates):

```text
/plugin marketplace add satnoodle/noodle-bowl
/plugin install noodle-bowl@satnoodle
```

**Any agent that reads Agent Skills** (Claude Code, Codex, Cursor and others):

```bash
npx skills add satnoodle/noodle-bowl
```

**By hand:** copy any folder under `skills/` into `~/.claude/skills/` (or your project's `.claude/skills/`).

```bash
git clone https://github.com/satnoodle/noodle-bowl
cp -r noodle-bowl/skills/* ~/.claude/skills/
```

## Skills

<!-- skills:start -->
| Skill | What it does |
|---|---|
| [`skills/pr-autopsy`](skills/pr-autopsy/SKILL.md) | 🩻 Diagnose a failed GitHub Actions run on a pull request, name the root cause in one sentence, and push or propose the smallest fix. |
| [`skills/rule-triage`](skills/rule-triage/SKILL.md) | ✂️ Shrink a bloated CLAUDE.md or AGENTS.md by sorting every rule into enforce (move it to a hook, linter or CI check), keep (with a one-line reason) or cut (duplicate, dead path, vague). |
<!-- skills:end -->

## Instructions

| Path | What it is |
|---|---|
| [`instructions/AGENTS.md`](instructions/AGENTS.md) | A drop-in `AGENTS.md` starter: PR size, CI and safety rules for coding agents. |

## Workflows

| Path | What it is |
|---|---|
| [`workflows/`](workflows/) | Copy-paste GitHub Actions: CI with link checks, safe auto-merge on green, weekly link checks and tagged releases. |

## Repo layout

```text
skills/<name>/SKILL.md      one folder per skill (plus optional scripts/, references/, assets/)
tests/<name>/               tests for a skill's helpers, kept out of what you install
template/SKILL.md           start here for a new skill
instructions/               drop-in agent rules files
workflows/                  copy-paste GitHub Actions
.claude-plugin/             plugin catalog for /plugin install
scripts/validate.py         the checks CI runs on every PR
site/                       the docs site, generated from the repo on every build
```

## Guardrails

- Every skill is checked on each PR against the [Agent Skills format](https://agentskills.io/specification) plus house rules: a clear "Use when" trigger, `When to use` / `When not to use` sections, under 500 lines, no dead links.
- [NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) Tier 1 also scores each skill for quality and security. A skill below the [minimum score](CONTRIBUTING.md#quality-gate), or with any critical or high finding, blocks the merge.
- Auto-merge only fires for PRs **opened by the repo owner from a branch in the same repo**, after every check passes. Forks never auto-merge.
- Label a PR `hold` to stop auto-merge.

## Contributing

Ideas and fixes are welcome. Open a [skill idea](https://github.com/satnoodle/noodle-bowl/issues/new?template=skill-idea.yml) or read [CONTRIBUTING.md](CONTRIBUTING.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

MIT
