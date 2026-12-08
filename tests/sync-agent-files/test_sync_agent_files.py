import pathlib
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import sync_agent_files as sync  # noqa: E402


class CopilotText(unittest.TestCase):
    def test_header_marks_it_generated(self):
        self.assertTrue(sync.copilot_text("# Rules\n").startswith("<!-- Generated from AGENTS.md"))

    def test_relative_links_are_rebased_to_dot_github(self):
        out = sync.copilot_text("See [guide](CONTRIBUTING.md#versioning) and [x](docs/x.md).")
        self.assertIn("](../CONTRIBUTING.md#versioning)", out)
        self.assertIn("](../docs/x.md)", out)

    def test_urls_anchors_and_absolute_paths_are_kept(self):
        src = "[a](https://example.com) [b](#top) [c](/abs) [d](mailto:x@example.com)"
        self.assertIn(src, sync.copilot_text(src))

    def test_repo_copy_is_in_sync(self):
        self.assertEqual(sync.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
