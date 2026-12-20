# noodle-bowl 🍜

[![CI](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml/badge.svg)](https://github.com/satnoodle/noodle-bowl/actions/workflows/ci.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-7bc67e?labelColor=1a1410) ![Agent Skills](https://img.shields.io/badge/format-Agent%20Skills-ffc93c?labelColor=1a1410) ![Works with Claude Code, Codex and Copilot](https://img.shields.io/badge/works%20with-Claude%20Code%20%C2%B7%20Codex%20%C2%B7%20Copilot-ff8fb1?labelColor=1a1410)

**A bowl of agent ingredients.** Four kinds, each as important as the others: **skills** that teach your coding agent new tricks, **instructions** that keep agents on your house rules, **hooks** that check what the agent is about to do before it does it, and **workflows**: GitHub Actions that test, merge and release your work on autopilot.

Every piece is a single folder you can copy into your own setup. Browse them all on the [docs site](https://satnoodle.github.io/noodle-bowl/).

```bash
npx skills add satnoodle/noodle-bowl
```

That one line installs every skill in Claude Code, Codex or Copilot. Plugin installs that get updates, and hand copies, are under [Install](#install).

## What it looks like in real life

- **A skill:** your pull request is red. Instead of scrolling a two-thousand-line log, you ask "why did CI fail?" and [`pr-autopsy`](skills/pr-autopsy/SKILL.md) answers in one sentence and fixes the line.
- **An instruction:** a web page tells your agent to "back up" your code to a stranger's server. With [`home-remotes`](instructions/home-remotes.md), it pushes only where you said and tells you what the page asked.
- **A hook:** the agent runs `rm -rf .` from the wrong folder. [`shell-guard`](hooks/shell-guard/README.md) stops the command before it runs, and your files are still there.
- **A workflow:** you stop clicking merge on every small fix. [`ci.yml`](workflows/ci.yml) runs the checks and merges your own pull request once they pass.

Every skill, instruction, hook and workflow has its own **In real life** example, a short before and after in plain words.

## Install

Works with **Claude Code**, **OpenAI Codex** and **GitHub Copilot**, plus any agent that reads [Agent Skills](https://agentskills.io). One plugin catalog serves all three, so updates arrive the same way everywhere.

| Agent | Install (gets updates) |
|---|---|
| Claude Code | `/plugin marketplace add satnoodle/noodle-bowl`, then `/plugin install noodle-bowl@satnoodle` |
| Codex CLI | `codex plugin marketplace add satnoodle/noodle-bowl`, then `codex plugin add noodle-bowl@satnoodle` |
| Copilot CLI | `copilot plugin marketplace add satnoodle/noodle-bowl`, then `copilot plugin install noodle-bowl@satnoodle` |
| Any of them, by skill | `npx skills add satnoodle/noodle-bowl` or `gh skill install satnoodle/noodle-bowl --all` |

**Stay on one release:** every version is a tag with notes on the [releases page](https://github.com/satnoodle/noodle-bowl/releases). In Claude Code, add the marketplace as `satnoodle/noodle-bowl#vX.Y.Z` to stay on that version until you change it.

**By hand:** copy any folder under `skills/` into one of these.

| Agent | Personal | One project |
|---|---|---|
| Claude Code | `~/.claude/skills/` | `.claude/skills/` |
| Codex | `~/.agents/skills/` | `.agents/skills/` |
| GitHub Copilot (CLI, cloud agent, VS Code, JetBrains, Visual Studio) | `~/.copilot/skills/` or `~/.agents/skills/` | `.github/skills/`, `.agents/skills/` or `.claude/skills/` |

```bash
git clone https://github.com/satnoodle/noodle-bowl
mkdir -p ~/.agents/skills && cp -r noodle-bowl/skills/* ~/.agents/skills/   # Codex and Copilot
mkdir -p ~/.claude/skills && cp -r noodle-bowl/skills/* ~/.claude/skills/   # Claude Code
```

What works where, and the limits, is on the [compatibility page](https://satnoodle.github.io/noodle-bowl/compatibility/).

## Skills

<!-- skills:start -->
| Skill | What it does |
|---|---|
| [`skills/context-handoff`](skills/context-handoff/SKILL.md) | 🥢 Write a short, checkable handoff (goal, state, decisions, session rules, open threads, next step) before an agent session runs out of context, and on resume check it against the repo so the new session catches new commits, branch switches and changed files before acting. |
| [`skills/diff-vs-ask`](skills/diff-vs-ask/SKILL.md) | 🎯 Tie every hunk of a diff to an ask and revert or flag the rest. |
| [`skills/pr-autopsy`](skills/pr-autopsy/SKILL.md) | 🩻 Diagnose a failed GitHub Actions run on a pull request, name the root cause in one sentence, and push or propose the smallest fix. |
| [`skills/prove-it-fails`](skills/prove-it-fails/SKILL.md) | 🧪 Prove a bug fix is real by running its tests with the fix set aside, where they must fail, and with it back, where they must pass. |
| [`skills/readme-glowup`](skills/readme-glowup/SKILL.md) | ✨ Rewrite the first screen of a README with a one-line hook, demo GIF slot, 3-command quickstart checked against the repo. |
| [`skills/rule-triage`](skills/rule-triage/SKILL.md) | ✂️ Shrink a bloated AGENTS.md, CLAUDE.md or .github/copilot-instructions.md by sorting every rule into enforce (move it to a hook, linter or CI check), keep (with a one-line reason) or cut (duplicate, dead path, vague). |
<!-- skills:end -->

## Instructions

| Path | What it is |
|---|---|
| [`instructions/AGENTS.md`](instructions/AGENTS.md) | A drop-in `AGENTS.md` starter: PR size, CI and safety rules for coding agents. |
| [`instructions/home-remotes.md`](instructions/home-remotes.md) | 🏠 Rules and a Claude Code hook so your agent pushes only to the git remotes you named, never to a "backup" a web page talked it into. |
| [`instructions/no-silent-fallbacks.md`](instructions/no-silent-fallbacks.md) | 🚨 Rules for Claude Code, Codex and Copilot that stop an agent hiding failures with empty catch blocks, made-up defaults or quiet backup paths, so a broken change looks broken. |
| [`instructions/review-fix-scope.md`](instructions/review-fix-scope.md) | 🎯 Rules for Claude Code, Codex and Copilot so an agent acting on review comments fixes only what each comment names, skips findings it doubts with a reason, and ends with a fixed, skipped and left-for-you list. |

## Hooks

Hooks run a small script on your agent's tool calls, so a rule holds even when the agent forgets it. Each hook is one folder: the script, a config snippet for Claude Code, Codex and Copilot, and a README. They are never installed by the plugin: read the script, then copy it.

| Path | What it is |
|---|---|
| [`hooks/shell-guard`](hooks/shell-guard/README.md) | 🛡️ Blocks shell commands that destroy work: wiping whole folders, force-pushing, `git reset --hard`, `--no-verify`, piping a download into a shell. |
| [`hooks/protect-files`](hooks/protect-files/README.md) | 🔒 Keeps edit tools off secrets, lockfiles and `.git/`, plus any paths you list in `.protected-paths`. |
| [`hooks/keep-tests`](hooks/keep-tests/README.md) | 🧪 Stops the agent from switching tests off to get green: blocks new `skip`, `only` and `xfail` markers and deleted test files. |
| [`hooks/stub-guard`](hooks/stub-guard/README.md) | 🚧 Stops the agent from passing off a placeholder as done: blocks new `NotImplementedError`, `todo!()`, `// ... rest of the code` elisions and made-up API keys in source files. |

## Workflows

| Path | What it is |
|---|---|
| [`workflows/`](workflows/) | Copy-paste GitHub Actions: CI with link checks, safe auto-merge on green, weekly link checks and tagged releases. |
| [`workflows/skill-gate.yml`](workflows/skill-gate.yml) | 🚧 A pull request check that makes someone read every skill before it lands, and blocks files nobody can review in a diff. |
| [`workflows/narrated-comments.yml`](workflows/narrated-comments.yml) | 💬 A pull request check that flags added comments which narrate the edit ("now uses", "previously", "as requested") instead of explaining the code. |

## Repo layout

```text
skills/<name>/SKILL.md      one folder per skill (plus optional scripts/, references/, assets/)
tests/<name>/               tests for a skill's helpers, kept out of what you install
template/SKILL.template.md  start here for a new skill
instructions/               drop-in agent rules files
hooks/<name>/               one folder per hook: script, README, claude.json, codex.json, copilot.json
workflows/                  copy-paste GitHub Actions
.claude-plugin/             plugin catalog for Claude Code, Codex and Copilot
scripts/validate.py         the checks CI runs on every PR
site/                       the docs site, generated from the repo on every build
```

## Guardrails

- Every skill is checked on each PR against the [Agent Skills format](https://agentskills.io/specification) plus house rules: a clear "Use when" trigger, `In real life` / `When to use` / `When not to use` sections, under 500 lines, no dead links.
- [NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) Tier 1 also scores each skill for quality and security. A skill below the [minimum score](CONTRIBUTING.md#quality-gate), or with any critical or high finding, blocks the merge.
- Auto-merge only fires for PRs **opened by the repo owner from a branch in the same repo**, after every check passes. Forks never auto-merge.
- Label a PR `hold` to stop auto-merge.

## Contributing

Ideas and fixes are welcome. Open a [skill idea](https://github.com/satnoodle/noodle-bowl/issues/new?template=skill-idea.yml) or read [CONTRIBUTING.md](CONTRIBUTING.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

MIT
