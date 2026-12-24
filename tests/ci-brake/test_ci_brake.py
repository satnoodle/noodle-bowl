"""Runs the script embedded in workflows/ci-brake.yml against a small fake GitHub API."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

WORKFLOW = pathlib.Path(__file__).resolve().parents[2] / "workflows" / "ci-brake.yml"
REPO_ID, FORK_ID = 1, 2


def embedded_script():
    text = WORKFLOW.read_text(encoding="utf-8")
    lines = re.search(r"<<'PY'\n(.*?)\n\s*PY\n", text, re.S).group(1).splitlines()
    indent = min(len(l) - len(l.lstrip()) for l in lines if l.strip())
    return "\n".join(l[indent:] for l in lines) + "\n"


def ago(minutes):
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def job(seconds, runner=7):
    start = datetime.now(timezone.utc) - timedelta(hours=2)
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    return {"runner_id": runner, "started_at": start.strftime(stamp),
            "completed_at": (start + timedelta(seconds=seconds)).strftime(stamp)}


def run(run_id, jobs, name="CI", status="completed", event="pull_request", repo=REPO_ID, prs=(5,)):
    return {"id": run_id, "name": name, "status": status, "event": event, "jobs": jobs,
            "head_repository": {"id": repo}, "pull_requests": [{"number": n} for n in prs]}


class FakeGitHub(BaseHTTPRequestHandler):
    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        start = (int(query["page"]) - 1) * 100
        found = re.search(r"/actions/runs/(\d+)/jobs$", url.path)
        if self.server.broken:
            self.reply(500, {})
        elif found:
            jobs = next(r["jobs"] for r in self.server.runs if r["id"] == int(found.group(1)))
            self.reply(200, {"jobs": jobs[start:start + 100]})
        else:
            self.server.queries.append(query)
            runs = self.server.runs + (self.server.late if len(self.server.queries) > 2 else [])
            self.reply(200, {"workflow_runs": runs[start:start + 100]})

    def do_POST(self):
        run_id = int(re.search(r"/actions/runs/(\d+)/cancel$", self.path).group(1))
        self.server.cancelled.append(run_id)
        self.reply(self.server.cancel_code, {})

    def log_message(self, *args):
        pass


class CiBrakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.script = self.root / "_brake.py"
        self.script.write_text(embedded_script(), encoding="utf-8")
        self.api = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        self.api.runs, self.api.late, self.api.queries, self.api.cancelled = [], [], [], []
        self.api.broken, self.api.cancel_code = False, 202
        threading.Thread(target=self.api.serve_forever, daemon=True).start()

    def tearDown(self):
        self.api.shutdown()
        self.api.server_close()
        self.tmp.cleanup()

    def brake(self, *runs, labels=(), head_repo=REPO_ID, **extra):
        self.api.runs = list(runs)
        event = self.root / "event.json"
        event.write_text(json.dumps({"pull_request": {
            "number": 5, "labels": [{"name": n} for n in labels],
            "head": {"ref": "feat/a&b", "repo": head_repo and {"id": head_repo}}}}), encoding="utf-8")
        env = {"PATH": os.environ["PATH"], "GITHUB_API_URL": f"http://127.0.0.1:{self.api.server_port}",
               "NO_PROXY": "127.0.0.1", "GITHUB_REPOSITORY": "o/r", "GITHUB_EVENT_PATH": str(event),
               "GITHUB_STEP_SUMMARY": str(self.root / "summary.md"), "GH_TOKEN": "t",
               "BUDGET_MINUTES": "10", "WINDOW_HOURS": "24", "OVERRIDE_LABEL": "ci-budget-ok",
               "KEEP": "", "EVENTS": "pull_request", "SETTLE_SECONDS": "0", **extra}
        return subprocess.run([sys.executable, "-I", str(self.script)],
                              env=env, capture_output=True, text=True, timeout=60)

    def test_under_budget_passes_and_cancels_nothing(self):
        r = self.brake(run(1, [job(61), job(5)]), run(2, [job(30)], status="in_progress"))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("4 job minutes", r.stdout)  # 61s is 2 minutes, 5s is 1, 30s is 1
        self.assertIn("| CI | 2 | 4 |", (self.root / "summary.md").read_text())
        self.assertEqual(self.api.cancelled, [])

    def test_exactly_on_budget_still_passes(self):
        self.assertEqual(self.brake(run(1, [job(600)])).returncode, 0)

    def test_over_budget_cancels_running_runs_and_fails(self):
        r = self.brake(run(3, [], status="queued"), run(2, [job(60)], status="in_progress"), run(1, [job(900)]))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual(sorted(self.api.cancelled), [2, 3])
        self.assertIn("::error title=CI budget spent::", r.stdout)
        self.assertIn("Stop pushing", r.stdout)

    def test_catches_a_run_that_starts_late(self):
        self.api.late = [run(9, [], status="queued")]
        self.brake(run(1, [job(900)]))
        self.assertEqual(self.api.cancelled, [9])

    def test_skipped_and_queued_jobs_cost_nothing(self):
        waiting = {"runner_id": 0, "started_at": ago(500), "completed_at": None}
        r = self.brake(run(1, [job(0, runner=None), waiting]))
        self.assertIn("0 job minutes", r.stdout)

    def test_a_job_still_running_counts_up_to_now(self):
        running = {"runner_id": 7, "started_at": ago(30), "completed_at": None}
        self.assertEqual(self.brake(run(1, [running], status="in_progress")).returncode, 1)

    def test_leaves_other_pull_requests_forks_and_events_alone(self):
        big = [job(6000)]
        r = self.brake(run(1, big, status="in_progress", prs=(6,)),
                       run(2, big, status="in_progress", repo=FORK_ID, prs=()),
                       run(3, big, status="in_progress", event="push"))
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.api.cancelled, [])

    def test_fork_pull_request_only_sees_its_own_runs(self):
        r = self.brake(run(1, [job(900)], status="in_progress", repo=FORK_ID, prs=()),
                       run(2, [job(900)], status="in_progress", prs=()), head_repo=FORK_ID)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.api.cancelled, [1])

    def test_push_runs_count_when_asked(self):
        r = self.brake(run(1, [job(900)], status="in_progress", event="push", prs=()), EVENTS="pull_request push")
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.api.cancelled, [1])

    def test_keep_leaves_named_workflows_running(self):
        self.brake(run(2, [job(900)], name="Deploy preview", status="in_progress"),
                   run(1, [], status="queued"), KEEP="Deploy preview\n")
        self.assertEqual(self.api.cancelled, [1])

    def test_override_label_turns_it_off(self):
        r = self.brake(run(1, [job(900)], status="in_progress"), labels=["ci-budget-ok"])
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.api.queries, [])

    def test_reads_every_page_of_jobs(self):
        self.assertIn("150 job minutes", self.brake(run(1, [job(5)] * 150), BUDGET_MINUTES="1000").stdout)

    def test_asks_for_the_branch_and_the_window(self):
        self.brake()
        self.assertEqual(self.api.queries[0]["branch"], "feat/a&b")
        self.assertRegex(self.api.queries[0]["created"], r"^>=\d{4}-\d\d-\d\dT")

    def test_api_trouble_never_blocks_the_pull_request(self):
        self.api.broken = True
        r = self.brake()
        self.assertEqual(r.returncode, 0)
        self.assertIn("::warning title=CI brake didn't run::", r.stdout)

    def test_a_run_that_just_finished_is_not_a_problem(self):
        self.api.cancel_code = 409
        r = self.brake(run(1, [job(900)], status="in_progress"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Cancelled 0 running", r.stdout)
        self.assertNotIn("::warning", r.stdout)

    def test_deleted_fork_is_skipped(self):
        self.assertEqual(self.brake(head_repo=None).returncode, 0)

    def test_workflow_never_checks_out_the_pull_request(self):
        code = "\n".join(l for l in WORKFLOW.read_text(encoding="utf-8").splitlines()
                         if not l.lstrip().startswith("#"))
        self.assertIn("pull_request_target:", code)
        self.assertNotIn("uses:", code)
        self.assertNotIn("github.event.pull_request.head", code)


if __name__ == "__main__":
    unittest.main()
