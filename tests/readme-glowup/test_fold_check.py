# Fixtures are .txt so the repo link checker skips their fake links.
import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "skills" / "readme-glowup" / "scripts"))
import fold_check  # noqa: E402

FIX = HERE / "fixtures"


def run(name, **kw):
    root = FIX / name
    return fold_check.audit((root / "README.txt").read_text(encoding="utf-8"), root, **kw)


class BeforeTest(unittest.TestCase):
    def setUp(self):
        self.r = run("before")
        self.c = self.r["checks"]

    def test_title_not_first(self):
        self.assertEqual(self.c["TITLE"]["points"], 0)

    def test_long_hook_gets_half(self):
        self.assertEqual(self.c["HOOK"]["points"], 10)

    def test_no_demo(self):
        self.assertEqual(self.c["DEMO"]["points"], 0)

    def test_four_commands_is_not_a_quickstart(self):
        self.assertEqual(self.c["QUICKSTART"]["points"], 0)
        self.assertIn("4 commands", self.c["QUICKSTART"]["note"])

    def test_badges_and_wall(self):
        self.assertEqual(self.c["CALM"]["points"], 0)

    def test_low_score(self):
        self.assertLess(self.r["score"], 30)


class AfterTest(unittest.TestCase):
    def test_full_marks(self):
        r = run("after")
        self.assertEqual(r["score"], 100, r["checks"])

    def test_demo_slot_scores_half(self):
        root = FIX / "after"
        text = (root / "README.txt").read_text(encoding="utf-8").replace(
            "![demo](docs/demo.gif)", "<!-- glowup:demo: record it -->")
        self.assertEqual(fold_check.audit(text, root)["checks"]["DEMO"]["points"], 10)

    def test_fold_cuts_off_quickstart(self):
        self.assertEqual(run("after", fold=4)["checks"]["QUICKSTART"]["points"], 0)


class CommandTest(unittest.TestCase):
    def setUp(self):
        self.root = FIX / "after"
        self.info = fold_check._manifests(self.root)

    def check(self, cmd):
        return fold_check.check_command(cmd, self.root, self.info)

    def test_known_script(self):
        self.assertIsNone(self.check("npm run build"))
        self.assertIsNone(self.check("npm start"))

    def test_unknown_script(self):
        self.assertIn("no `serve` script", self.check("npm run serve"))

    def test_missing_file(self):
        self.assertIn("does not exist", self.check("python tools/missing.py"))

    def test_existing_file(self):
        self.assertIsNone(self.check("node dist/cli.js ./docs"))

    def test_install_is_builtin(self):
        self.assertIsNone(self.check("npm install"))
        self.assertIsNone(self.check("npx some-tool init"))


class CliTest(unittest.TestCase):
    def test_min_sets_exit_code(self):
        readme = str(FIX / "before" / "README.txt")
        self.assertEqual(fold_check.main([readme, "--min", "80"]), 1)
        self.assertEqual(fold_check.main([str(FIX / "after" / "README.txt"), "--min", "80"]), 0)

    def test_missing_file(self):
        self.assertEqual(fold_check.main([str(FIX / "nope.md")]), 2)


if __name__ == "__main__":
    unittest.main()
