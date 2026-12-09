# Contributing to noodle-bowl

Thanks for adding to the bowl. Every piece here is small, copyable and checked by CI.

## Add a skill

1. Copy `template/SKILL.template.md` to `skills/<your-skill>/SKILL.md`.
2. Name it in lowercase with hyphens (`pr-autopsy`, not `PR_Autopsy` or `helper`). The `name` field must match the folder.
3. Write the `description` as **what it does + when to use it**, in the words people actually type. Agents read only this line when deciding whether to load the skill, so it's the most important sentence you'll write. Example: `Diagnose a failed GitHub Actions run... Use when a PR's CI is red...`
4. Fill in `When to use`, `When not to use` and `Steps`. Keep `SKILL.md` under 500 lines; put long reference material in `references/` and link it one level deep.
5. Put helper code in `scripts/` and refer to it by a path relative to the skill folder, so it still works after someone installs the skill.
6. Put tests in `tests/<your-skill>/`, not inside the skill folder, so installs stay lean.
7. Run the checks and regenerate the README table:
   ```bash
   python scripts/validate.py
   python scripts/build_index.py
   ```
8. Add a line under `## [Unreleased]` in `CHANGELOG.md`.

Your skill gets its own page on the docs site automatically, built from its `SKILL.md`. To preview it, run `npm ci && npm run dev` in `site/`.

## Add an instruction or workflow

- Instructions go in `instructions/` as a single drop-in Markdown file, with a one-line comment at the top saying where to put it.
- Workflows go in `workflows/`, must run with only the built-in `GITHUB_TOKEN`, and get a row in `workflows/README.md`.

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

- One skill, instruction or workflow per PR.
- Name the branch `<type>/<slug>`, using the same type as the title: `feat/ci-autopsy`, `fix/rule-triage-code-fences`. The slug is lowercase letters, digits and single hyphens, at most 40 characters. This goes for coding agents too: a branch your agent tool names for you (`claude/...`, `codex/...`, `copilot/...`) fails CI, so have it create a `<type>/<slug>` branch instead.
- Title it as a [Conventional Commit](https://www.conventionalcommits.org): `type(scope): summary`, at most 72 characters with no full stop, for example `feat(skills): add ci-autopsy` or `fix(rule-triage): skip code fences`. CI rejects any other title, and the title becomes the squash commit that decides the next version.
- Fill in every section of the PR template. Under **How to try it**, give the exact commands. Tick a checklist box only for a check you ran and saw pass.
- Leave out "Generated with/by" agent footers and agent session links.
- Label it `skill`, `instructions` or `workflow` so it's easy to find.
- CI must be green. Nothing that needs a secret or a paid service.

## Versioning

noodle-bowl follows [Semantic Versioning](https://semver.org). People install it as a plugin and drop its pieces into their own setups, so the version tells them whether an update can change how their agent behaves.

| PR title type | Use it for | Release |
|---|---|---|
| `feat` | A new skill, instruction or workflow, or a new option in one | minor |
| `fix`, `perf`, `revert` | A bug fix, or a wording fix that keeps the same behaviour and triggers | patch |
| `feat!`, `fix!` (any type with `!`) | A breaking change, see below | major |
| `docs`, `refactor`, `test`, `build`, `ci`, `chore`, `style` | Anything that doesn't change what users install | none |

### What counts as breaking

Mark the title with `!` (or add a `BREAKING CHANGE:` line to the PR description) when an update could stop something that works for someone today:

- **Skills:** renaming or removing a skill, removing or renaming a helper script or its flags, or changing a `description` so the skill stops loading for requests it used to handle.
- **Instructions:** removing a rules file, or changing a rule so an agent following it does the opposite of before.
- **Workflows:** removing a template, renaming its jobs (people pin them as required checks), or needing new permissions, inputs or a secret.
- **Install:** changing the plugin or marketplace name, or the folder layout that `npx skills add` and `/plugin install` read.

Adding a skill, tightening a description so it triggers on more of the right requests, and rewording without changing behaviour are not breaking.

While the version is below `1.0.0`, a breaking change bumps the minor number (`0.4.2` to `0.5.0`), as SemVer allows. To go to `1.0.0`, add `Release-As: 1.0.0` on its own line in the PR description of the merge that should ship it.

## Releases

Releases are automatic. Don't change `version` in `.claude-plugin/marketplace.json` or add release headings to `CHANGELOG.md`; CI refuses both. Releases are cut once a week, on Mondays at 14:00 UTC. The release workflow reads the PR titles merged since the last tag, works out the next version, moves the `Unreleased` notes under it (or writes notes from the PR titles if there are none), updates the plugin catalog, then tags `vX.Y.Z` and publishes the GitHub release. A week with only `docs`, `chore` and similar types makes no release. Maintainers can run the workflow by hand to ship an urgent fix sooner.

Installed plugins only update when the version goes up, so a pull request that changes anything under `skills/` must use `feat`, `fix`, `perf` or `revert` (CI job `conventions` checks it). A typo fix in a `SKILL.md` is a `fix`. Each GitHub release carries the changelog notes plus how to update, how to pin that version and a compare link to the one before.

## License

By contributing you agree your work is released under the MIT license.
