import json
import os
import pathlib
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "release_alert.sh"

# Stands in for the gh CLI: logs every call, and answers `gh issue list` with $OPEN_ISSUE.
FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
with open(os.environ["GH_LOG"], "a") as log:
    log.write(json.dumps(sys.argv[1:]) + "\\n")
if sys.argv[1:3] == ["issue", "list"]:
    print(os.environ.get("OPEN_ISSUE", ""))
"""


class ReleaseAlertTest(unittest.TestCase):
    def run_script(self, *args, open_issue=""):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = pathlib.Path(tmp)
            gh = tmp / "gh"
            gh.write_text(FAKE_GH)
            gh.chmod(0o755)
            log = tmp / "log"
            env = {**os.environ, "PATH": f"{tmp}{os.pathsep}{os.environ['PATH']}", "GH_LOG": str(log),
                   "OPEN_ISSUE": open_issue, "GITHUB_REPOSITORY": "o/r",
                   "GITHUB_SERVER_URL": "https://github.com", "GITHUB_RUN_ID": "42"}
            subprocess.run(["bash", str(SCRIPT), *args], check=True, env=env, capture_output=True)
            return [json.loads(line) for line in log.read_text().splitlines()]

    def test_opens_an_issue_with_the_version_and_the_run(self):
        last = self.run_script("v1.2.0")[-1]
        self.assertEqual(last[:2], ["issue", "create"])
        body = last[last.index("--body") + 1]
        self.assertIn("The release of v1.2.0 did not finish", body)
        self.assertIn("https://github.com/o/r/actions/runs/42", body)

    def test_comments_on_the_issue_that_is_already_open(self):
        calls = self.run_script("v1.2.0", open_issue="7")
        self.assertEqual(calls[-1][:3], ["issue", "comment", "7"])
        self.assertNotIn("create", [c[1] for c in calls])

    def test_works_when_the_version_is_not_known_yet(self):
        for args in ([], [""]):
            last = self.run_script(*args)[-1]
            self.assertIn("The release did not finish", last[last.index("--body") + 1])


if __name__ == "__main__":
    unittest.main()
