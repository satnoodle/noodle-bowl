import json
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import release  # noqa: E402

CHANGELOG = """# Changelog

Intro.

## [Unreleased]

### Added
- A new skill.

## [0.1.0] - 2026-12-08

### Added
- First things.
"""


class TitleTest(unittest.TestCase):
    def test_accepts_conventional_titles(self):
        for title in ["feat: add pr-autopsy", "fix(rule-triage): handle empty files",
                      "feat(skills)!: rename pr-autopsy to ci-autopsy", "chore(release): v0.1.0",
                      "docs: explain versioning"]:
            self.assertIsNone(release.check_title(title), title)

    def test_rejects_other_titles(self):
        for title in ["Add pr-autopsy", "feature: add thing", "feat:missing space", "Feat: caps",
                      "feat(): empty scope", "fix: " + "x" * 120]:
            self.assertIsNotNone(release.check_title(title), title)


class ReleaseNotesTest(unittest.TestCase):
    def test_footer_has_update_pin_and_compare(self):
        body = release.release_notes("### Fixed\n- A bug.", "0.3.1", "v0.3.0")
        self.assertTrue(body.startswith("### Fixed\n- A bug.\n\n---"))
        self.assertIn("/plugin marketplace update satnoodle", body)
        self.assertIn("satnoodle/noodle-bowl#v0.3.1", body)
        self.assertIn("compare/v0.3.0...v0.3.1", body)

    def test_first_release_has_no_compare_link(self):
        self.assertNotIn("compare/", release.release_notes("- First.", "0.1.0", None))


class ScopeTest(unittest.TestCase):
    SKILL = ["skills/rule-triage/SKILL.md", "README.md"]

    def test_no_release_type_cannot_ship_skill_changes(self):
        for title in ["docs(rule-triage): fix a typo", "chore: tidy", "refactor(pr-autopsy): split helper"]:
            self.assertIsNotNone(release.scope_problem(title, self.SKILL), title)

    def test_releasing_types_may_ship_skill_changes(self):
        for title in ["fix(rule-triage): fix a typo", "feat: add a skill", "perf: faster", "docs!: rename skill"]:
            self.assertIsNone(release.scope_problem(title, self.SKILL), title)

    def test_no_release_type_is_fine_outside_skills(self):
        self.assertIsNone(release.scope_problem("docs: explain versioning", ["CONTRIBUTING.md", "site/x.mdx"]))


class BumpTest(unittest.TestCase):
    def test_no_releasable_commits(self):
        self.assertIsNone(release.bump("0.1.0", ["docs: typo", "chore: tidy", "ci: faster"]))

    def test_fix_is_patch(self):
        self.assertEqual(release.bump("0.1.0", ["fix: a bug", "docs: typo"]), "0.1.1")

    def test_feat_is_minor(self):
        self.assertEqual(release.bump("0.1.3", ["fix: a bug", "feat: a skill"]), "0.2.0")

    def test_breaking_is_minor_before_1_0(self):
        self.assertEqual(release.bump("0.4.2", ["feat!: rename a skill"]), "0.5.0")

    def test_breaking_is_major_after_1_0(self):
        self.assertEqual(release.bump("1.4.2", ["feat!: rename a skill"]), "2.0.0")
        self.assertEqual(release.bump("1.4.2", ["fix: x\n\nBREAKING CHANGE: removed rule-triage"]), "2.0.0")

    def test_release_as(self):
        self.assertEqual(release.bump("0.9.0", ["feat: stable\n\nRelease-As: 1.0.0"]), "1.0.0")
        with self.assertRaises(ValueError):
            release.bump("0.9.0", ["feat: x\n\nRelease-As: 0.1.0"])

    def test_release_commits_do_not_bump(self):
        self.assertIsNone(release.bump("0.1.0", ["chore(release): v0.1.0"]))

    def test_squash_body_with_untyped_commits(self):
        msg = "fix(ci): retry push (#9)\n\n* wip\n* more wip"
        self.assertEqual(release.bump("0.1.0", [msg]), "0.1.1")


class ChangelogTest(unittest.TestCase):
    def test_moves_unreleased_notes(self):
        text, notes = release.cut_changelog(CHANGELOG, "0.2.0", "2026-12-09")
        self.assertEqual(notes, "### Added\n- A new skill.")
        self.assertIn("## [Unreleased]\n\n## [0.2.0] - 2026-12-09\n\n### Added\n- A new skill.\n\n## [0.1.0]", text)
        self.assertEqual(release.latest_release(text), "0.2.0")

    def test_generates_notes_when_unreleased_is_empty(self):
        empty = CHANGELOG.replace("### Added\n- A new skill.\n\n", "")
        fallback = release.generated_notes(["feat(skills): add ci-autopsy (#3)", "docs: typo",
                                            "fix: handle tabs (#4)", "feat!: drop rule-triage (#5)"])
        text, notes = release.cut_changelog(empty, "0.2.0", "2026-12-09", fallback)
        self.assertEqual(notes, "### Changed\n- **Breaking:** drop rule-triage (#5)\n\n"
                                "### Added\n- add ci-autopsy (#3)\n\n### Fixed\n- handle tabs (#4)")
        self.assertNotIn("typo", text)

    def test_refuses_empty_release(self):
        empty = CHANGELOG.replace("### Added\n- A new skill.\n\n", "")
        with self.assertRaises(ValueError):
            release.cut_changelog(empty, "0.2.0", "2026-12-09")

    def test_first_release(self):
        first = "# Changelog\n\n## [Unreleased]\n\n### Added\n- Everything.\n"
        text, _ = release.cut_changelog(first, "0.1.0", "2026-12-08")
        self.assertTrue(text.endswith("## [Unreleased]\n\n## [0.1.0] - 2026-12-08\n\n### Added\n- Everything.\n\n"))


class CatalogTest(unittest.TestCase):
    def test_sets_version_and_keeps_format(self):
        src = '{\n  "plugins": [\n    {\n      "name": "x",\n      "version": "0.1.0"\n    }\n  ]\n}\n'
        out = release.set_catalog_version(src, "0.2.0")
        self.assertEqual(out, src.replace("0.1.0", "0.2.0"))
        self.assertEqual(release.catalog_version(out), "0.2.0")

    def test_real_catalog_is_parseable(self):
        text = release.CATALOG.read_text(encoding="utf-8")
        version = release.catalog_version(text)
        self.assertEqual(json.loads(release.set_catalog_version(text, "9.9.9"))["plugins"][0]["version"], "9.9.9")
        self.assertRegex(version, release.SEMVER)


class RestartTest(unittest.TestCase):
    def test_drops_release_sections_and_keeps_notes(self):
        text = "# Changelog\n\nIntro.\n\n## [Unreleased]\n\n- Fresh.\n\n## [0.2.0] - 2026-12-09\n\n- Old.\n"
        self.assertEqual(release.restart(text), "# Changelog\n\nIntro.\n\n## [Unreleased]\n\n- Fresh.\n")
        self.assertIsNone(release.latest_release(release.restart(text)))

    def test_refuses_empty_notes(self):
        with self.assertRaises(ValueError):
            release.restart("# Changelog\n\n## [Unreleased]\n\n## [0.2.0] - 2026-12-09\n\n- Old.\n")


if __name__ == "__main__":
    unittest.main()
