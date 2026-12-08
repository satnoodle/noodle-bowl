import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "rule-triage" / "scripts"))
import triage  # noqa: E402

FIXTURES = HERE / "fixtures"
FIXTURE = FIXTURES / "bloated-rules.md"


class TriageTest(unittest.TestCase):
    def setUp(self):
        self.rules = triage.triage(FIXTURE.read_text(encoding="utf-8"), FIXTURES)
        self.flags = {r["line"]: {c for c, _ in r["flags"]} for r in self.rules}

    def test_ignores_code_fences(self):
        self.assertFalse(any("code fence" in r["text"] for r in self.rules))
        self.assertEqual(len(self.rules), 8)

    def test_formatter_rule_is_enforceable(self):
        self.assertIn("ENFORCE", self.flags[4])

    def test_vague_rule(self):
        self.assertIn("VAGUE", self.flags[5])

    def test_duplicate(self):
        self.assertIn("DUP", self.flags[6])
        self.assertNotIn("DUP", self.flags[4])

    def test_pre_commit_rule(self):
        self.assertIn("ENFORCE", self.flags[9])

    def test_reason_given_means_no_why(self):
        self.assertIn("ENFORCE", self.flags[10])
        self.assertNotIn("WHY", self.flags[10])
        self.assertIn("DEAD", self.flags[10])

    def test_hard_rule_without_reason(self):
        self.assertIn("WHY", self.flags[11])
        self.assertIn("ENFORCE", self.flags[11])

    def test_dead_and_live_paths(self):
        rule = next(r for r in self.rules if r["line"] == 12)
        dead = [why for c, why in rule["flags"] if c == "DEAD"]
        self.assertEqual(dead, ["`src/handlers/` not found"])

    def test_clean_rule(self):
        self.assertEqual(self.flags[13], set())

    def test_strict_exit_code(self):
        args = [str(FIXTURE), "--root", str(FIXTURES), "--json"]
        self.assertEqual(triage.main(args), 0)
        self.assertEqual(triage.main(args + ["--strict"]), 1)



class FindDefaultTest(unittest.TestCase):
    def make(self, *names):
        import tempfile
        root = pathlib.Path(tempfile.mkdtemp())
        for name in names:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text("- a rule\n", encoding="utf-8")
        return root

    def test_prefers_agents_md_over_a_claude_import(self):
        root = self.make("CLAUDE.md", "AGENTS.md")
        self.assertEqual(triage.find_default(root).name, "AGENTS.md")

    def test_falls_back_to_claude_md(self):
        root = self.make("CLAUDE.md")
        self.assertEqual(triage.find_default(root).name, "CLAUDE.md")

    def test_finds_copilot_instructions(self):
        root = self.make(".github/copilot-instructions.md")
        self.assertEqual(triage.find_default(root).as_posix().split("/")[-2:], [".github", "copilot-instructions.md"])

    def test_nothing_found(self):
        self.assertIsNone(triage.find_default(self.make()))

if __name__ == "__main__":
    unittest.main()
