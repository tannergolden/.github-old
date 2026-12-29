"""CI Failure: the step that opens, updates or closes the issue tracking a failing long-lived
branch, run as the workflow runs it with a fake gh."""

import json
import re
import unittest

from fake_api import needs_yq
from fake_gh import route, run, step
from test_forms import misfiled

ENV = {
    "REPOSITORY": "owner/repo",
    "RUN_ID": "100",
    "RUN_NUMBER": "41",
    "RUN_ATTEMPT": "1",
    "CHECK_RUN_ID": "7",
    "WORKFLOW": "Push",
    "BRANCH": "Development",
    "SHA": "a" * 64,
    "SERVER": "https://github.com",
    "LABEL": "ci: failure",
    "LONG_LIVED": "Experimental, Development, Preview, Release",
}
TITLE = "🐛 Push is failing on `Development`"
RUN = "https://github.com/owner/repo/actions/runs/100"
NEWER = "https://github.com/owner/repo/actions/runs/101"


def job(check_run, name, conclusion, status="completed"):
    """A job of the run, as the jobs API lists it."""
    return {
        "id": check_run,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "check_run_url": f"https://api.github.com/repos/owner/repo/check-runs/{check_run}",
    }


# This job's own entry: it is still running when it reads the run's jobs.
ITSELF = job(7, "ci-failure / CI failure", None, "in_progress")
PASSED = job(9, "content-checks / License check", "success")
# The account the run's token acts as, which opens the tracking issue.
BOT = {"login": "github-actions[bot]", "type": "Bot"}
MISSING = route(r"/labels/", status=1, stderr="gh: Not Found (HTTP 404)")


def issue(number, body=""):
    """An open tracking issue."""
    return {"type": {"name": "Bug"}, "number": number, "title": TITLE, "body": body, "user": BOT}


def fields(result, method, path):
    """The -f fields of each call the step made with this method to exactly this path."""
    found = []
    for args in result.calls:
        args = args[1:] if args[:1] == ["api"] else args
        verb = args[args.index("-X") + 1] if "-X" in args else "GET"
        if verb == method and path in args:
            found.append([args[i + 1] for i, arg in enumerate(args) if arg == "-f"])
    return found


@needs_yq
class CIFailure(unittest.TestCase):
    def setUp(self):
        self.script, _ = step("ci-failure.yml", "track", "Open, update or close the tracking issue")

    def track(self, jobs, issues=(), routes=(), **env):
        """Runs the step after a run with these other jobs, with these issues open. The run is the
        newest of its workflow on the branch, and no issue has comments, unless routes say not."""
        return run(
            self.script,
            {**ENV, **env},
            [
                *routes,
                route(r"/attempts/1/jobs", [{"jobs": [ITSELF, *jobs]}]),
                route(r"^repos/owner/repo$", {"has_issues": True}),
                route(r"/actions/runs/100$", {"id": 100, "workflow_id": 5}),
                route(r"/runs\?.*&status=success", {"workflow_runs": []}),
                route(r"/actions/jobs/\d+/logs", status=1, stderr="gh: Not Found (HTTP 404)"),
                route(
                    r"/actions/workflows/5/runs\?",
                    {"workflow_runs": [{"id": 100, "html_url": RUN}]},
                ),
                route(r"/issues\?state=open", [list(issues)]),
                route(r"/issues/\d+/comments\?", [[]]),
                route(r"/labels/", {"name": "ci: failure"}),
                route(r"/issue-types$", [{"name": "Bug"}, {"name": "Task"}]),
                route(r"graphql", {"data": {"repository": {"issueFields": None}}}, method="POST"),
                route(r"/issues$", {"number": 9}, method="POST"),
                route(r"/issues/\d+/comments", {}, method="POST"),
                route(r"/issues/\d+/issue-field-values", [], method="POST"),
                route(r"/issues/\d+$", {}, method="PATCH"),
            ],
        )

    def test_another_job_still_unfinished_leaves_the_issue_as_it_is(self):
        cases = {
            # Its check run ID starts with this job's, which must not pass for it.
            "still running": job(70, "content-checks / Prose lint", None, "in_progress"),
            "still queued": job(8, "baseline-checks / Gitleaks", None, "queued"),
        }
        for case, other in cases.items():
            with self.subTest(case):
                result = self.track([other, PASSED], issues=[issue(3)])
                self.assertEqual(result.code, 0, result.log)
                self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
                self.assertFalse(result.called("PATCH", "repos/owner/repo/issues"))
                note = (
                    f"Left the tracking issue as it is: {other['name']} "
                    f"({other['status']}) did not finish, so this run "
                    "cannot tell whether Development passes."
                )
                self.assertIn(note, result.log)
                self.assertIn(
                    f"Left the tracking issue as it is: `{other['name']}` did not finish, so this "
                    "run cannot tell whether `Development` passes.",
                    result.summary,
                )
        with self.subTest("only this job still running"):
            failed = job(8, "baseline-checks / Gitleaks", "failure")
            result = self.track([failed, PASSED], issues=[issue(3)])
            self.assertEqual(result.code, 0, result.log)
            self.assertTrue(result.called("POST", "repos/owner/repo/issues/3/comments"))
            self.assertIn("#3: added this failed run.", result.log)

    def test_a_job_past_its_time_limit_is_tracked_as_a_failure(self):
        """GitHub ends a job that runs past timeout-minutes as cancelled, and a cancelled run skips
        this job, so a cancelled job beside no failed one is a failure to track."""
        cancelled = job(8, "test / Unit tests", "cancelled")
        with self.subTest("no issue open"):
            result = self.track([cancelled, PASSED])
            self.assertEqual(result.code, 0, result.log)
            opened = fields(result, "POST", "repos/owner/repo/issues")
            self.assertEqual(len(opened), 1, result.log)
            self.assertIn(
                f"| [`test / Unit tests`]({RUN}/job/8) | Cancelled | Not known |\n", opened[0][1]
            )
            self.assertIn("#9: opened for this failure.", result.log)
        with self.subTest("an issue open"):
            result = self.track([cancelled, PASSED], issues=[issue(3)])
            self.assertEqual(result.code, 0, result.log)
            self.assertTrue(result.called("POST", "repos/owner/repo/issues/3/comments"))
            self.assertFalse(result.called("PATCH", "repos/owner/repo/issues"))
            self.assertIn("#3: added this failed run.", result.log)

    def test_a_failed_job_is_tracked_even_when_another_was_cancelled(self):
        """A fail-fast matrix cancels the jobs beside one that fails, and the run still fails."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        cancelled = job(10, "content-checks / Prose lint", "cancelled")
        with self.subTest("no issue open"):
            result = self.track([failed, cancelled, PASSED])
            self.assertEqual(result.code, 0, result.log)
            self.assertTrue(result.called("POST", "repos/owner/repo/issues"))
            self.assertIn("#9: opened for this failure.", result.log)
        with self.subTest("an issue open"):
            result = self.track([failed, cancelled, PASSED], issues=[issue(3)])
            self.assertEqual(result.code, 0, result.log)
            self.assertTrue(result.called("POST", "repos/owner/repo/issues/3/comments"))
            self.assertIn("#3: added this failed run.", result.log)

    def test_a_job_that_cannot_find_its_own_entry_fails_and_says_why(self):
        """Without its own entry, the job would read itself as unfinished and never close the issue,
        so it fails instead, in an error that cannot start another command."""
        cases = {
            "": "job.check_run_id is empty",
            "5": "no job has check run 5, the ID job.check_run_id gives",
            "5%\n::error::forged": (
                "no job has check run 5%25%0A::error::forged, the ID job.check_run_id gives"
            ),
        }
        for check_run, why in cases.items():
            with self.subTest(check_run=check_run):
                result = self.track([PASSED], issues=[issue(3)], CHECK_RUN_ID=check_run)
                self.assertEqual(result.code, 1, result.log)
                self.assertIn(
                    "::error title=CI failure::This job cannot find its own entry among the run's "
                    f"jobs, so it cannot tell whether the others have finished: {why}.\n",
                    result.log,
                )
                self.assertIsNone(re.search(r"^::error::", result.log, re.M), result.log)
                self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
                self.assertFalse(result.called("PATCH", "repos/owner/repo/issues"))

    def test_a_run_a_newer_run_follows_leaves_the_issue_to_it(self):
        newer = route(
            r"/actions/workflows/5/runs\?", {"workflow_runs": [{"id": 101, "html_url": NEWER}]}
        )
        cases = {
            # Overlapping failed runs would each open an issue.
            "failed": ([job(8, "baseline-checks / Gitleaks", "failure")], []),
            # A newer run in the job's concurrency group cancelled it, so that run decides.
            "cancelled by a newer run": ([job(8, "test / Unit tests", "cancelled")], []),
            # An older run that passes and finishes late would close it while the tip fails.
            "passed": ([PASSED], [issue(3)]),
        }
        for case, (jobs, issues) in cases.items():
            with self.subTest(case):
                result = self.track(jobs, issues=issues, routes=[newer])
                self.assertEqual(result.code, 0, result.log)
                self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
                self.assertFalse(result.called("PATCH", "repos/owner/repo/issues"))
                self.assertTrue(
                    result.called("GET", "actions/workflows/5/runs?branch=Development&event=push")
                )
                note = (
                    f"Left the tracking issue as it is: {NEWER} is a newer run on Development, "
                    "so it decides whether the branch passes."
                )
                self.assertIn(note, result.log)
                self.assertIn(
                    f"Left the tracking issue as it is: [a newer run]({NEWER}) on `Development` "
                    "decides whether the branch passes.",
                    result.summary,
                )

    def test_a_rerun_adds_no_second_comment_for_its_run(self):
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        cases = {
            "a comment the job wrote links it": (
                issue(3),
                [{"body": f"It failed again, in [this run]({RUN}).", "user": BOT}],
            ),
            "the issue links it": (issue(3, body=f"Push failed, in [this run]({RUN})."), []),
        }
        for case, (tracked, comments) in cases.items():
            with self.subTest(case):
                listed = route(r"/issues/3/comments\?", [comments])
                result = self.track([failed], issues=[tracked], routes=[listed])
                self.assertEqual(result.code, 0, result.log)
                self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
                note = "#3: already names this run, so it gets no second comment."
                self.assertIn(note, result.log)
                self.assertIn(
                    "[#3](https://github.com/owner/repo/issues/3) already names this run, so it "
                    "gets no second comment.",
                    result.summary,
                )
        with self.subTest("another run's link only starts with this one's"):
            longer = {"body": f"In [this run]({RUN}0).", "user": BOT}
            listed = route(r"/issues/3/comments\?", [[longer]])
            result = self.track([failed], issues=[issue(3)], routes=[listed])
            self.assertTrue(result.called("POST", "repos/owner/repo/issues/3/comments"))

    def test_someone_else_s_comment_that_links_the_run_is_not_the_job_s_report(self):
        """Anyone can link a run that is still going. Were that taken for the job's report, no
        failure would be recorded, and a pass on a re-run would close the issue."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        note = {
            "body": f"Looking at [it]({RUN}).",
            "user": {"login": "mallory", "type": "User"},
        }
        listed = route(r"/issues/3/comments\?", [[note]])
        result = self.track([failed], issues=[issue(3)], routes=[listed])
        self.assertEqual(result.code, 0, result.log)
        self.assertEqual(len(fields(result, "POST", "repos/owner/repo/issues/3/comments")), 1)
        self.assertIn("#3: added this failed run.", result.log)

    def test_a_commit_that_passes_only_on_a_rerun_leaves_the_issue_open(self):
        """A re-run diagnoses a failed check, never fixes it. When the issue, or a comment the job
        wrote on it, names the commit as failed, a pass on a re-run leaves the issue open, with a
        comment that a check may be flaky. A first attempt, or a re-run at a commit no failure the
        job wrote names, still closes it."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")

        def sent(result, path):
            # The body the job sent, so each issue below holds the job's own words.
            return next(f for f in fields(result, "POST", path)[0] if f.startswith("body="))[5:]

        opened = sent(self.track([failed]), "repos/owner/repo/issues")
        other = sent(self.track([failed], SHA="b" * 64), "repos/owner/repo/issues")
        again = sent(self.track([failed], issues=[issue(3)]), "repos/owner/repo/issues/3/comments")
        own = {"body": again, "user": BOT}
        someone = {"body": again, "user": {"login": "mallory", "type": "User"}}
        cases = {
            "the issue names the commit": ("2", opened, [], True),
            "a comment the job wrote names it": ("2", other, [own], True),
            "the first attempt": ("1", opened, [], False),
            "a re-run at another commit": ("2", other, [], False),
            "someone else's comment names it": ("2", other, [someone], False),
        }
        flaky = (
            f"body=Push passes on `Development` at {ENV['SHA']} only on a re-run, attempt 2 of "
            f"[run 41]({RUN}). The same commit failed before, so a check may be flaky. A re-run "
            "never fixes a failed check, so this issue stays open."
        )
        for case, (attempt, body, comments, kept) in cases.items():
            with self.subTest(case):
                listed = [
                    route(rf"/attempts/{attempt}/jobs", [{"jobs": [ITSELF, PASSED]}]),
                    route(r"/issues/3/comments\?", [comments]),
                ]
                result = self.track(
                    [PASSED], issues=[issue(3, body)], routes=listed, RUN_ATTEMPT=attempt
                )
                self.assertEqual(result.code, 0, result.log)
                self.assertEqual(result.called("PATCH", "issues/3"), not kept)
                (comment,) = fields(result, "POST", "repos/owner/repo/issues/3/comments")
                if kept:
                    self.assertEqual(comment, [flaky])
                    self.assertIn(
                        "#3: left open, since this commit passes only on a re-run.", result.log
                    )
                else:
                    self.assertTrue(comment[0].startswith("body=Push passes again on "), comment)
                    self.assertIn("#3: closed, since the branch passes again.", result.log)

    def test_a_failed_call_fails_the_job_and_names_its_method_and_path(self):
        error = "gh: Server Error (HTTP 502)"
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        cases = {
            "GET repos/owner/repo/actions/runs/100/attempts/1/jobs?per_page=100": (
                route(r"/attempts/1/jobs", status=1, stderr=error)
            ),
            "POST repos/owner/repo/issues/3/comments": (
                route(r"/issues/3/comments$", method="POST", status=1, stderr=error)
            ),
        }
        for call, broken in cases.items():
            with self.subTest(call):
                result = self.track([failed], issues=[issue(3)], routes=[broken])
                self.assertEqual(result.code, 1, result.log)
                self.assertIn(f"gh api {call} failed: {error}", result.log)
        with self.subTest("a call that writes no error"):
            silent = route(r"/attempts/1/jobs", status=4)
            result = self.track([failed], issues=[issue(3)], routes=[silent])
            self.assertEqual(result.code, 1, result.log)
            self.assertIn(
                "gh api GET repos/owner/repo/actions/runs/100/attempts/1/jobs?per_page=100 "
                "failed: exit code 4\n",
                result.log,
            )

    def test_job_and_branch_names_with_a_backtick_stay_whole_code_spans(self):
        """The issue body and comments name jobs and the branch as code spans fenced by more
        backticks than they hold, so a backtick in a name cannot end the span early."""
        failed = job(8, "lint `x` / y", "failure")
        env = {"BRANCH": "dev`x", "LONG_LIVED": "dev`x"}
        tracked = {"number": 3, "title": "🐛 Push is failing on ``dev`x``", "body": "", "user": BOT}

        def body(result, path):
            sent = next(c for c in result.calls if any(a.endswith(path) for a in c))
            return next(a for a in sent if a.startswith("body="))

        with self.subTest("opened"):
            result = self.track([failed], **env)
            self.assertEqual(result.code, 0, result.log)
            sent = body(result, "repos/owner/repo/issues")
            self.assertIn("\nPush failed on ``dev`x`` at ", sent)
            self.assertIn(f"\n| [``lint `x` / y``]({RUN}/job/8) | Failed | Not known |\n", sent)
        with self.subTest("commented"):
            result = self.track([failed], issues=[tracked], **env)
            self.assertIn("\n- ``lint `x` / y``\n", body(result, "issues/3/comments"))
        with self.subTest("closed"):
            result = self.track([PASSED], issues=[tracked], **env)
            sent = body(result, "issues/3/comments")
            self.assertTrue(sent.startswith("body=Push passes again on ``dev`x`` at "), sent)

    def test_only_a_404_reads_the_label_as_missing(self):
        """Any other failed lookup fails the job, rather than opening the issue with no label."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        with self.subTest("missing"):
            result = self.track([failed], routes=[MISSING])
            self.assertEqual(result.code, 0, result.log)
            self.assertTrue(result.called("POST", "repos/owner/repo/issues"))
            self.assertIn("The label 'ci: failure' does not exist here", result.log)
        with self.subTest("lookup failed"):
            error = "gh: Forbidden (HTTP 403)"
            broken = route(r"/labels/", status=1, stderr=error)
            result = self.track([failed], routes=[broken])
            self.assertEqual(result.code, 1, result.log)
            self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
            self.assertNotIn("does not exist here", result.log)
            self.assertIn(
                f"gh api GET repos/owner/repo/labels/ci%3A%20failure failed: {error}", result.log
            )

    def test_an_issue_someone_else_opened_with_its_title_is_left_alone(self):
        """Anyone can open an issue with the tracking issue's title, so only one the run's token
        opened is the tracking issue, whether or not the label exists."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        planted = {**issue(4), "user": {"login": "mallory", "type": "User"}}
        for case, routes in {"labeled": [], "label missing": [MISSING]}.items():
            with self.subTest(case, outcome="failed"):
                result = self.track([failed], issues=[planted], routes=routes)
                self.assertEqual(result.code, 0, result.log)
                self.assertFalse(result.called("POST", "issues/4/comments"))
                self.assertEqual(len(fields(result, "POST", "repos/owner/repo/issues")), 1)
                self.assertIn("#9: opened for this failure.", result.log)
            with self.subTest(case, outcome="passed"):
                result = self.track([PASSED], issues=[planted], routes=routes)
                self.assertEqual(result.code, 0, result.log)
                self.assertFalse(result.called("POST", "issues/4/comments"))
                self.assertFalse(result.called("PATCH", "issues/4"))
                self.assertIn("nothing to close", result.summary)

    def test_the_bot_s_issue_for_another_branch_or_workflow_is_left_alone(self):
        """The bot opens one issue for each workflow and branch, so only its title says which one
        tracks this run's failure."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        others = [
            {**issue(4), "title": "Push is failing on Preview"},
            {**issue(5), "title": "Integration is failing on Development"},
        ]
        for case, jobs, opened in (("failed", [failed], 1), ("passed", [PASSED], 0)):
            with self.subTest(case):
                result = self.track(jobs, issues=others)
                self.assertEqual(result.code, 0, result.log)
                for number in (4, 5):
                    path = f"repos/owner/repo/issues/{number}"
                    self.assertEqual(fields(result, "POST", f"{path}/comments"), [])
                    self.assertEqual(fields(result, "PATCH", path), [])
                self.assertEqual(len(fields(result, "POST", "repos/owner/repo/issues")), opened)

    def test_the_search_asks_for_the_label_only_when_it_exists(self):
        """The issue carries the label when it exists, so the search lists only labeled issues.
        Without the label, the issue it opens has none, so every open issue is listed."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        cases = {
            "labeled": ([], "/issues?state=open&labels=ci%3A%20failure&per_page=100"),
            "label missing": ([MISSING], "/issues?state=open&per_page=100"),
        }
        for case, (routes, listed) in cases.items():
            with self.subTest(case):
                result = self.track([failed], issues=[issue(3)], routes=routes)
                self.assertEqual(result.code, 0, result.log)
                self.assertTrue(result.called("GET", listed), result.calls)
                self.assertIn("#3: added this failed run.", result.log)

    def test_the_label_comes_from_the_failure_label_input(self):
        _, env = step("ci-failure.yml", "track", "Open, update or close the tracking issue")
        self.assertEqual(env["LABEL"], "${{ inputs.failure-label }}")

    def test_the_issue_opens_with_its_title_body_and_label(self):
        """The create call sends the title the next run looks for, the body, and each label that
        exists: the one the next run's search asks for, and the Bug Report form's own."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        start = (
            "body=### 🐛 What Happened?\n\n"
            f"Push failed on `Development` at {ENV['SHA']}, in [run 41]({RUN}).\n\n"
            "| Job | Result | Step that failed |\n| :-- | :-- | :-- |\n"
            f"| [`baseline-checks / Gitleaks`]({RUN}/job/8) | Failed | Not known |\n\n### "
        )
        gone = {"status": 1, "stderr": "gh: Not Found (HTTP 404)"}
        ours, forms = "labels[]=ci: failure", "labels[]=type: bug"
        triaged = ["labels[]=priority: high", "labels[]=status: ready"]
        cases = {
            "every label": ([], [forms, *triaged, ours]),
            "neither label": ([MISSING], []),
            "no form's label": ([route(r"/labels/type", **gone)], [*triaged, ours]),
            "no label of its own": ([route(r"/labels/ci", **gone)], [forms, *triaged]),
        }
        for case, (routes, labels) in cases.items():
            with self.subTest(case):
                result = self.track([failed], routes=routes)
                self.assertEqual(result.code, 0, result.log)
                [[title, body, *sent]] = fields(result, "POST", "repos/owner/repo/issues")
                self.assertEqual((title, sent), (f"title={TITLE}", labels))
                self.assertTrue(body.startswith(start), body)
                self.assertEqual(misfiled("Bug-Report.yml", body.removeprefix("body=")), [])

    def test_the_title_takes_the_form_s_emoji_in_place_of_the_workflow_s_own(self):
        for workflow, plain in (
            ("📤 Push", "Push"),
            ("⚙️ Settings run", "Settings run"),
            ("Push", "Push"),
            (".NET build", ".NET build"),
            ("Écran test", "Écran test"),
            ("📤", "📤"),
        ):
            with self.subTest(workflow):
                result = self.track([job(8, "x / y", "failure")], WORKFLOW=workflow)
                self.assertEqual(result.code, 0, result.log)
                [[title, *_]] = fields(result, "POST", "repos/owner/repo/issues")
                self.assertEqual(title, f"title=🐛 {plain} is failing on `Development`")

    def opened(self, jobs, routes=(), **env):
        """The answer under each heading of the issue the step opens, and the issue's whole text."""
        result = self.track(jobs, routes=routes, **env)
        self.assertEqual(result.code, 0, result.log)
        body = fields(result, "POST", "repos/owner/repo/issues")[0][1].removeprefix("body=")
        self.assertEqual(misfiled("Bug-Report.yml", body), [])
        parts = re.split(r"^### (.+)$", body, flags=re.M)[1:]
        return dict(zip(parts[::2], (a.strip() for a in parts[1::2]), strict=True)), body

    def test_the_issue_says_what_failed_where_and_since_when(self):
        good = "b" * 64
        head = {"message": "fix(x): `y` | z (#12)\n\nWhy.", "author": {"name": "Ada"}}
        failed = {
            **job(8, "baseline-checks / Gitleaks", "failure"),
            "labels": ["ubuntu-24.04"],
            "steps": [
                {"name": "Set up job", "conclusion": "success"},
                {"name": "Scan | the commits", "conclusion": "failure"},
            ],
        }
        said, _ = self.opened(
            [failed, PASSED],
            [
                route(r"/actions/runs/100$", {"id": 100, "workflow_id": 5, "head_commit": head}),
                route(
                    r"/runs\?branch=Development&event=push&status=success",
                    {"workflow_runs": [{"id": 90, "run_number": 38, "head_sha": good}]},
                ),
            ],
        )
        what = said["🐛 What Happened?"]
        self.assertIn("The commit is ``fix(x): `y` | z (#12)``, by `Ada`, from #12.", what)
        self.assertIn("| Failed | `Scan \\| the commits` |", what)
        self.assertIn("The run's other jobs", what)
        self.assertIn("- `content-checks / License check`: `success`", what)
        repo = "https://github.com/owner/repo"
        version = said["🔖 Which Version?"]
        self.assertIn(f"[`{ENV['SHA'][:12]}`]({repo}/commit/{ENV['SHA']})", version)
        self.assertIn(f"in [run 38]({repo}/actions/runs/90)", version)
        self.assertIn(f"({repo}/compare/{good}...{ENV['SHA']})", version)
        self.assertEqual(said["⏪ Did It Work Before?"], "Yes, in an earlier version")
        self.assertEqual(
            said["🧰 What Are You Running It On?"], "GitHub Actions, on `ubuntu-24.04`."
        )

    def test_the_issue_holds_the_end_of_each_failed_step_s_log(self):
        """From the failed step's output alone, with no times or colors, in a fence no line of it
        can close, and past the error a later step's own lines stay out."""
        at = "2026-12-24T17:06:55.8631458Z "
        log = "".join(
            f"{at}{line}\n"
            for line in (
                "an earlier step",
                "##[group]Run check",
                "\x1b[36;1mcheck\x1b[0m",
                "##[endgroup]",
                "\x1b[31mline 3 is wrong\x1b[0m",
                "```",
                "##[error]Process completed with exit code 1.",
                "Post job cleanup.",
            )
        )
        failed = job(8, "x / y", "failure")
        said, _ = self.opened([failed], [route(r"/actions/jobs/8/logs", "\ufeff" + log)])
        self.assertEqual(
            said["📜 Any Error Or Log Output?"],
            "`x / y`:\n\n````text\nline 3 is wrong\n```\n"
            "Error: Process completed with exit code 1.\n````",
        )
        with self.subTest("a long log"):
            lines = [f"{at}line {n} {'x' * 400}\n" for n in range(90)]
            long = "".join(lines) + f"{at}##[error]It broke.\n"
            said, _ = self.opened([failed], [route(r"/actions/jobs/8/logs", long)])
            shown = said["📜 Any Error Or Log Output?"]
            self.assertIn("Error: It broke.", shown)
            self.assertLess(len(shown), 6100)

    def sorted_as(self, *routes):
        """What the step gives the issue it opened, to sort it by, and its log."""
        result = self.track([job(8, "x / y", "failure")], routes=routes)
        self.assertEqual(result.code, 0, result.log)
        self.assertIn("#9: opened for this failure.", result.log)
        sent = [call[-1] for call in result.calls if call[-2:-1] == ["-"]]
        return [json.loads(body) for body in sent], result.log

    def test_the_issue_takes_the_form_s_type_and_the_fields_its_owner_has(self):
        nodes = [
            {"fullDatabaseId": "1", "name": "Priority", "options": [{"name": "High"}]},
            {"fullDatabaseId": "2", "name": "Impact", "options": [{"name": "Minor"}]},
            {"fullDatabaseId": "3", "name": "Frequency", "options": [{"name": "Once"}]},
            {"fullDatabaseId": "4", "name": "Found"},
            {},
        ]
        fields = route(
            r"graphql", {"data": {"repository": {"issueFields": {"nodes": nodes}}}}, method="POST"
        )
        values = [
            {"field_id": 1, "value": "High"},
            {"field_id": 3, "value": "Once"},
            {"field_id": 4, "value": f"Development at {ENV['SHA'][:12]}"},
        ]
        none = route(r"/issue-types$", [])
        self.assertEqual(
            self.sorted_as(fields)[0], [{"type": "Bug"}, {"issue_field_values": values}]
        )
        self.assertEqual(self.sorted_as(fields, none)[0], [{"issue_field_values": values}])
        self.assertEqual(self.sorted_as()[0], [{"type": "Bug"}])
        self.assertEqual(self.sorted_as(none)[0], [])

    def test_what_a_later_run_learns_changes_how_often_and_nothing_a_person_chose(self):
        names = ("Once", "Sometimes", "Every time")
        nodes = [
            {"fullDatabaseId": "1", "name": "Priority", "options": [{"name": "High"}]},
            {"fullDatabaseId": "3", "name": "Frequency", "options": [{"name": n} for n in names]},
        ]
        fields = route(
            r"graphql", {"data": {"repository": {"issueFields": {"nodes": nodes}}}}, method="POST"
        )
        broke = [job(8, "x / y", "failure")]
        said = {"body": f"Push failed on `Development` at {ENV['SHA']}, in [run 1]({RUN}9)."}
        for case, jobs, held, attempt, often in (
            ("it fails again", broke, "Once", "1", "Every time"),
            ("it fails again, and a person chose", broke, "Sometimes", "1", None),
            ("it passes on a re-run alone", [PASSED], "Every time", "2", "Sometimes"),
        ):
            with self.subTest(case):
                there = {**issue(3), **said, "type": {"name": "Task"}}
                there["issue_field_values"] = [
                    {"issue_field_name": "Priority", "single_select_option": {"name": "Low"}},
                    {"issue_field_name": "Frequency", "single_select_option": {"name": held}},
                ]
                listed = route(r"/attempts/2/jobs", [{"jobs": [*jobs, ITSELF]}])
                result = self.track(
                    jobs, issues=[there], routes=[fields, listed], RUN_ATTEMPT=attempt
                )
                self.assertEqual(result.code, 0, result.log)
                sent = [json.loads(call[-1]) for call in result.calls if call[-2:-1] == ["-"]]
                value = [{"issue_field_values": [{"field_id": 3, "value": often}]}]
                self.assertEqual(sent, value if often else [])

    def test_the_issue_is_assigned_to_the_owner_unless_that_is_an_organization(self):
        for kind, given in (("User", ["assignees[]=ada"]), ("Organization", [])):
            with self.subTest(kind):
                about = {"has_issues": True, "owner": {"login": "ada", "type": kind}}
                result = self.track(
                    [job(8, "x / y", "failure")], routes=[route(r"^repos/owner/repo$", about)]
                )
                self.assertEqual(result.code, 0, result.log)
                [sent] = fields(result, "POST", "repos/owner/repo/issues")
                self.assertEqual([s for s in sent if s.startswith("assignees")], given)

    def test_a_type_github_refuses_warns_and_an_optional_field_it_refuses_does_not(self):
        refused = {"status": 1, "stderr": "gh: Forbidden (HTTP 403)"}
        for at, method in ((r"/issue-types$", "GET"), (r"/9$", "PATCH")):
            with self.subTest(at):
                _, log = self.sorted_as(route(at, method=method, **refused))
                self.assertIn(
                    "::warning title=CI failure::#9 has no type, since GitHub did not take it: "
                    "gh: Forbidden (HTTP 403)\n",
                    log,
                )
        with self.subTest("the fields"):
            sent, log = self.sorted_as(route(r"graphql", method="POST", **refused))
            self.assertEqual(sent, [{"type": "Bug"}])
            self.assertIn("#9: its optional fields stay as they are (gh: Forbidden", log)
            self.assertNotIn("::warning", log)

    def test_a_detail_that_cannot_be_read_leaves_the_issue_to_open_without_it(self):
        broken = {"status": 1, "stderr": "gh: Bad Gateway (HTTP 502)"}
        said, _ = self.opened(
            [job(8, "x / y", "failure")],
            [route(r"status=success", **broken), route(r"/logs", **broken)],
        )
        self.assertIn("put `Closes: #` with this issue's number", said["💬 Anything Else?"])
        self.assertEqual(said["⏪ Did It Work Before?"], "I don't know")
        self.assertIn("GitHub gave no log", said["📜 Any Error Or Log Output?"])

    def test_a_run_with_many_failed_jobs_opens_an_issue_github_takes(self):
        jobs = [
            {**job(1000 + n, f"job {n} {'x' * 300}", "failure"), "steps": []} for n in range(120)
        ]
        jobs += [job(2000 + n, f"fine {n} {'x' * 300}", "success") for n in range(120)]
        log = "2026-12-24T17:06:55.1Z " + "y" * 9000 + "\n2026-12-24T17:06:55.1Z ##[error]Broken.\n"
        said, body = self.opened(jobs, [route(r"/logs", log)])
        self.assertIn("…and 70 more", said["🐛 What Happened?"])
        self.assertLess(len(body), 65_536)

    def test_a_form_s_label_that_cannot_be_looked_up_fails_the_job(self):
        broken = route(r"/labels/type", status=1, stderr="gh: Bad Gateway (HTTP 502)")
        result = self.track([job(8, "x / y", "failure")], routes=[broken])
        self.assertEqual(result.code, 1, result.log)
        self.assertFalse(result.called("POST", "repos/owner/repo/issues"))
        self.assertIn("labels/type%3A%20bug failed: gh: Bad Gateway", result.log)

    def test_two_tracking_issues_get_one_comment_on_a_failure_and_both_close_on_a_pass(self):
        """A failure adds itself to the first issue listed alone. A pass comments on each issue,
        then closes it as completed, not as not planned, which would say it was never worth
        fixing."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        with self.subTest("failed"):
            result = self.track([failed], issues=[issue(3), issue(4)])
            self.assertEqual(result.code, 0, result.log)
            again = (
                f"body=It failed again at {ENV['SHA']}, in [run 41]({RUN}):\n\n"
                "- `baseline-checks / Gitleaks`\n"
            )
            self.assertEqual(
                fields(result, "POST", "repos/owner/repo/issues/3/comments"), [[again]]
            )
            self.assertEqual(fields(result, "POST", "repos/owner/repo/issues/4/comments"), [])
            self.assertEqual(fields(result, "POST", "repos/owner/repo/issues"), [])
        with self.subTest("passed"):
            result = self.track([PASSED], issues=[issue(3), issue(4)])
            self.assertEqual(result.code, 0, result.log)
            passes = f"body=Push passes again on `Development` at {ENV['SHA']}, in [run 41]({RUN})."
            for number in (3, 4):
                path = f"repos/owner/repo/issues/{number}"
                self.assertEqual(fields(result, "POST", f"{path}/comments"), [[passes]])
                self.assertEqual(
                    fields(result, "PATCH", path), [["state=closed", "state_reason=completed"]]
                )
            self.assertIn("#3: closed, since the branch passes again.", result.log)
            self.assertIn("#4: closed, since the branch passes again.", result.log)

    def test_an_issue_that_closes_is_no_longer_ready_to_pick_up(self):
        there = {**issue(3), "labels": [{"name": "type: bug"}, {"name": "status: ready"}]}
        path = "repos/owner/repo/issues/3/labels/status%3A%20ready"
        result = self.track([PASSED], issues=[there, issue(4)])
        self.assertEqual(result.code, 0, result.log)
        gone = [call for call in result.calls if "DELETE" in call]
        self.assertEqual([call[-1] for call in gone], [path])

    def test_a_pull_request_with_the_tracking_issue_s_title_is_left_alone(self):
        """The issues API lists pull requests too, so one the bot opened with the tracking issue's
        title is neither commented on nor closed."""
        failed = job(8, "baseline-checks / Gitleaks", "failure")
        pull = {
            **issue(4),
            "pull_request": {"url": "https://api.github.com/repos/owner/repo/pulls/4"},
        }
        with self.subTest("failed"):
            result = self.track([failed], issues=[pull])
            self.assertEqual(result.code, 0, result.log)
            self.assertEqual(fields(result, "POST", "repos/owner/repo/issues/4/comments"), [])
            self.assertEqual(len(fields(result, "POST", "repos/owner/repo/issues")), 1)
        with self.subTest("passed"):
            result = self.track([PASSED], issues=[pull])
            self.assertEqual(result.code, 0, result.log)
            self.assertEqual(fields(result, "POST", "repos/owner/repo/issues/4/comments"), [])
            self.assertEqual(fields(result, "PATCH", "repos/owner/repo/issues/4"), [])


if __name__ == "__main__":
    unittest.main()
