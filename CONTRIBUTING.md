# Contributing to noodle-bowl

Thanks for adding to the bowl. Every piece here is small, copyable and checked by CI.

## Add a skill

1. Copy `template/SKILL.template.md` to `skills/<your-skill>/SKILL.md`.
2. Name it in lowercase with hyphens (`pr-autopsy`, not `PR_Autopsy` or `helper`). The `name` field must match the folder.
3. Write the `description` as **what it does + when to use it**, in the words people actually type. Agents read only this line when deciding whether to load the skill, so it's the most important sentence you'll write. Example: `Diagnose a failed GitHub Actions run... Use when a PR's CI is red...`
4. Fill in `In real life`, `When to use`, `When not to use` and `Steps`. `In real life` is a short before and after in plain words: **Without it:** one or two sentences about a real moment that goes wrong today, then **With it:** the same moment with your skill. No jargon; someone new to coding agents should follow it. Keep `SKILL.md` under 500 lines; put long reference material in `references/` and link it one level deep.
5. Put helper code in `scripts/` and refer to it by a path relative to the skill folder, so it still works after someone installs the skill.
6. Put tests in `tests/<your-skill>/`, not inside the skill folder, so installs stay lean.
7. Run the checks and regenerate the README table:
   ```bash
   python scripts/validate.py
   python scripts/build_index.py
   ```
8. Add a line under `## [Unreleased]` in `CHANGELOG.md`.

Your skill gets its own page on the docs site automatically, built from its `SKILL.md`. To preview it, run `npm ci && npm run dev` in `site/`.

## Add a hook

A hook runs code on someone else's machine every time their agent calls a tool, so it gets the strictest review of anything here.

1. Create `hooks/<your-hook>/` (lowercase with hyphens) with:
   - `<your-hook>.py` (or `.sh`): one script that serves Claude Code, Codex and Copilot. Read the tool call from stdin. Claude Code and Codex send `tool_name` and `tool_input`; Copilot's camelCase events send `toolName` and `toolArgs` (a JSON string). To block, print the reason to stderr and exit 2 for Claude Code and Codex, and print `{"permissionDecision": "deny", "permissionDecisionReason": "..."}` and exit 0 for Copilot.
   - `claude.json`, `codex.json` and `copilot.json`: the config snippet for `.claude/settings.json`, `.codex/hooks.json` and `.github/hooks/<your-hook>.json`, each running the script from `.agents/hooks/`.
   - `README.md` that starts `# <your-hook>` and has `In real life` (a plain-language before and after), `Works with`, `Install`, `Safety` and `Limits` sections.
2. Check the agents' current hook docs ([Claude Code](https://code.claude.com/docs/en/hooks), [Codex](https://developers.openai.com/codex/hooks), [Copilot](https://docs.github.com/en/copilot/reference/hooks-reference)) for event names, payload fields and tool names before you write the matcher.
3. Put tests in `tests/<your-hook>/` that feed the script real payloads in both shapes, and cover what it allows as well as what it blocks.
4. Add a row to the Hooks table in `README.md`, run `python scripts/validate.py`, and add a line under `## [Unreleased]` in `CHANGELOG.md`.

Never add `hooks/hooks.json` or a root `hooks.json`: the plugin would then load every hook for everyone who installs it. `validate.py` refuses both.

### Hook safety checklist

Every hook PR must meet all of these, and the reviewer checks each one:

- [ ] Standard library only (Python 3.8+ or POSIX shell). No installs, no downloads.
- [ ] No network calls, no secrets, no telemetry.
- [ ] Reads only stdin and files the README names. Writes nothing unless that is the whole point, and the README says where.
- [ ] Never runs, `eval`s or shells out with the command or path it is checking.
- [ ] Fails open on input it doesn't understand (exit 0, no output), so a broken hook never locks anyone out. Say so in `Safety`.
- [ ] Finishes well under its `timeout` (10 seconds or less for a pre-tool check).
- [ ] Every block message says why and what to do instead.
- [ ] Paths in the config snippets are quoted.
- [ ] Original work: never copy another project's hook.

## Add an instruction or workflow

- Instructions go in `instructions/` as a single drop-in Markdown file, with a one-line comment at the top saying where to put it, and an `## In real life` section: a plain-language before and after.
- Workflows go in `workflows/`, must run with only the built-in `GITHUB_TOKEN`, and get a row in `workflows/README.md` plus a `**Without it:** ... **With it:** ...` line under its `In real life` heading.

## Quality gate

CI runs [NVIDIA SkillEvaluator](https://github.com/NVIDIA/SkillEvaluator) Tier 1 on every skill in every PR. It's free and needs no API key. A PR can't merge if any skill:

- scores below **80** out of 100 on Tier 1 quality,
- has any critical or high security finding, or
- doesn't pass Tier 1 for another reason.

The job summary shows each skill's score and findings, and the full reports are attached to the run. To check a skill before you push:

```bash
pip install "skillevaluator==1.3.1"
skillevaluator tier1 skills/<your-skill> --no-llm --min-score 80
```

The minimum lives in the `skill-eval` job in `.github/workflows/ci.yml`. Change it there and here together.

## Pull requests

- One skill, instruction, hook or workflow per PR.
- Title it as a [Conventional Commit](https://www.conventionalcommits.org): `type(scope): summary`, for example `feat(skills): add ci-autopsy` or `fix(rule-triage): skip code fences`. CI rejects any other title, and the title becomes the squash commit that decides the next version.
- Label it `skill`, `instructions`, `hook` or `workflow` so it's easy to find.
- CI must be green. Nothing that needs a secret or a paid service.

## Versioning

noodle-bowl follows [Semantic Versioning](https://semver.org). People install it as a plugin and drop its pieces into their own setups, so the version tells them whether an update can change how their agent behaves.

| PR title type | Use it for | Release |
|---|---|---|
| `feat` | A new skill, instruction, hook or workflow, or a new option in one | minor |
| `fix`, `perf`, `revert` | A bug fix, or a wording fix that keeps the same behaviour and triggers | patch |
| `feat!`, `fix!` (any type with `!`) | A breaking change, see below | major |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `style` | Anything that doesn't change what users install | none |

### What counts as breaking

Mark the title with `!` (or add a `BREAKING CHANGE:` line to the PR description) when an update could stop something that works for someone today:

- **Skills:** renaming or removing a skill, removing or renaming a helper script or its flags, or changing a `description` so the skill stops loading for requests it used to handle.
- **Instructions:** removing a rules file, or changing a rule so an agent following it does the opposite of before.
- **Hooks:** removing or renaming a hook or its script, removing an environment variable it reads, or blocking something it used to allow without a way to turn the new rule off.
- **Workflows:** removing a template, renaming its jobs (people pin them as required checks), or needing new permissions, inputs or a secret.
- **Install:** changing the plugin or marketplace name, or the folder layout that `npx skills add` and `/plugin install` read.

Adding a skill, tightening a description so it triggers on more of the right requests, and rewording without changing behaviour are not breaking.

While the version is below `1.0.0`, a breaking change bumps the minor number (`0.4.2` to `0.5.0`), as SemVer allows. To go to `1.0.0`, add `Release-As: 1.0.0` on its own line in the PR description of the merge that should ship it.

## Releases

Releases are automatic. Don't change `version` in `.claude-plugin/marketplace.json` or add release headings to `CHANGELOG.md`; CI refuses both. Releases are cut once a week, on Mondays at 14:00 UTC. The release workflow reads the PR titles merged since the last tag, works out the next version, moves the `Unreleased` notes under it (or writes notes from the PR titles if there are none), updates the plugin catalog and opens a `chore(release): vX.Y.Z` pull request. `main` only takes changes through pull requests that pass CI, so the release does too: once CI passes, it is merged, tagged `vX.Y.Z` and published as a GitHub release. A week with only `docs`, `chore` and similar types makes no release. If a release fails, the workflow opens an issue that links the failed run. Maintainers can run the workflow by hand to ship an urgent fix sooner.

Installed plugins only update when the version goes up, so a pull request that changes anything under `skills/` must use `feat`, `fix`, `perf` or `revert` (CI job `conventions` checks it). A typo fix in a `SKILL.md` is a `fix`. Each GitHub release carries the changelog notes plus how to update, how to pin that version and a compare link to the one before.

## License

By contributing you agree your work is released under the MIT license.
