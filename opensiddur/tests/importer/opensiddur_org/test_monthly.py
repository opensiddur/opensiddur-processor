"""Monthly orchestration against temporary Git repositories and mocked GitHub APIs."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from opensiddur.importer.opensiddur_org import monthly
from opensiddur.tests.importer.opensiddur_org.test_download import git

MODULE = "opensiddur.importer.opensiddur_org.monthly"


class TestLiveLogging(unittest.TestCase):
    def test_output_is_visible_before_child_exits_and_retained_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            acknowledgement = root / "output-seen"
            log = root / "opensiddur_org_update.log"

            class Console(io.StringIO):
                def write(self, text):
                    if "child stdout" in text:
                        acknowledgement.touch()
                    return super().write(text)

            # The child cannot finish successfully until the parent has actually
            # displayed its first line. Capturing output only after exit fails this
            # handshake. No explicit flush tests the unbuffered child environment.
            script = (
                "import pathlib, sys, time\n"
                "print('child stdout')\n"
                "deadline = time.monotonic() + 5\n"
                "while not pathlib.Path(sys.argv[1]).exists():\n"
                "    if time.monotonic() > deadline: sys.exit(99)\n"
                "    time.sleep(0.01)\n"
                "print('child stderr', file=sys.stderr)\n"
                "sys.exit(7)\n"
            )
            console = Console()
            with (
                mock.patch("sys.stdout", console),
                mock.patch.dict("os.environ", {"PYTHONUNBUFFERED": "0"}),
            ):
                code = monthly.logged(
                    [sys.executable, "-c", script, str(acknowledgement)], log, root
                )
            self.assertEqual(code, 7)
            self.assertEqual(log.read_text(), "child stdout\nchild stderr\n")
            self.assertIn("Starting update", console.getvalue())
            self.assertIn("Finished update in ", console.getvalue())
            self.assertIn("(exit 7)", console.getvalue())
            self.assertLess(
                console.getvalue().index("child stdout"),
                console.getvalue().index("child stderr"),
            )


class MonthlyTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        self.root = self.directory / "processor"
        self.state_path = self.directory / "output/state.json"
        self.export = self.directory / "export"
        self.export.mkdir()
        git(self.export, "init", "-q", "-b", "master")
        (self.export / "marker").write_text("baseline")
        self.baseline = self.commit(self.export)
        self.upstream = self.directory / "upstream"
        subprocess.run(
            [
                "git",
                "clone",
                "-q",
                "--no-checkout",
                str(self.export),
                str(self.upstream),
            ],
            check=True,
        )
        for repo in monthly.repositories(self.root):
            directory = Path(repo["directory"])
            directory.mkdir(parents=True, exist_ok=True)
            git(directory, "init", "-q", "-b", repo["base"])
            (directory / "marker").write_text("baseline")
            if repo["key"] == "processor":
                (directory / ".gitignore").write_text(
                    "sourcetexts/\nopensiddur-projects/\n"
                )
            self.commit(directory)
            remote = self.directory / f"{repo['key']}.git"
            git(directory, "clone", "-q", "--bare", str(directory), str(remote))
            git(directory, "remote", "add", "origin", str(remote))
        self.manifest = self.root / "sourcetexts/sources/opensiddur_org/manifest.json"
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text(json.dumps({"upstream_commit": self.baseline}))
        self.commit(self.root / "sourcetexts")
        (self.root / "opensiddur-projects/project").mkdir()

    @staticmethod
    def commit(directory):
        git(directory, "add", "-A")
        git(directory, "commit", "-q", "-m", "test")
        return git(directory, "rev-parse", "HEAD")

    def change_export(self, path="posts/example_(101).json"):
        target = self.export / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("changed")
        return self.commit(self.export)

    def preflight(self):
        return monthly.preflight(self.root, self.upstream, self.state_path, "2026-12")


class TestPreflight(MonthlyTestCase):
    def test_same_commit_is_silent_noop(self):
        with mock.patch(f"{MODULE}.existing_branches") as existing:
            self.assertEqual(self.preflight()["phase"], "unchanged")
            existing.assert_not_called()

    def test_font_only_commit_is_noop(self):
        self.change_export("fonts/a.woff")
        self.assertEqual(self.preflight()["phase"], "unchanged")

    def test_each_relevant_path_and_pinned_sha(self):
        for path in monthly.RELEVANT_PATHS:
            with self.subTest(path=path):
                commit = self.change_export(
                    path + "new.json" if path.endswith("/") else path
                )
                state = self.preflight()
                self.assertEqual(state["phase"], "eligible")
                self.assertEqual(state["upstream_commit"], commit)
                self.assertEqual(state["branch"], "feat/opensiddur-org-update-2026-12")

    def test_reverted_relevant_commit_still_counts(self):
        self.change_export()
        git(self.export, "revert", "--no-edit", "HEAD")
        self.assertEqual(self.preflight()["phase"], "eligible")

    def test_missing_or_unknown_baseline_is_fatal(self):
        for baseline in (None, "f" * 40):
            with self.subTest(baseline=baseline):
                self.manifest.write_text(json.dumps({"upstream_commit": baseline}))
                self.commit(self.manifest.parents[2])
                with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                    self.preflight()

    def test_baseline_must_be_an_ancestor(self):
        git(self.export, "checkout", "--orphan", "rewritten")
        (self.export / "marker").write_text("new history")
        self.commit(self.export)
        git(self.export, "branch", "-f", "master", "HEAD")
        with self.assertRaises(subprocess.CalledProcessError):
            self.preflight()

    def test_existing_branch_is_preserved(self):
        self.change_export()
        sources = self.root / "sourcetexts"
        branch = "feat/opensiddur-org-update-2026-12"
        git(sources, "push", "origin", f"HEAD:refs/heads/{branch}")
        original = monthly.command
        with mock.patch(f"{MODULE}.command", wraps=original) as command:

            def api(args, **kwargs):
                if args[0] == "gh":
                    return subprocess.CompletedProcess(
                        args, 0, '[{"url":"https://example.org/pr/1"}]', ""
                    )
                return original(args, **kwargs)

            command.side_effect = api
            state = self.preflight()
        self.assertEqual(state["phase"], "existing-branches")
        self.assertEqual(
            state["existing"][0]["prs"][0]["url"], "https://example.org/pr/1"
        )
        self.assertEqual(
            git(sources, "rev-parse", "HEAD"),
            git(sources, "ls-remote", "origin", branch).split()[0],
        )

    def test_dirty_checkout_is_rejected(self):
        (self.root / "unrelated").write_text("user edit")
        with self.assertRaisesRegex(RuntimeError, "not clean"):
            self.preflight()

    def test_remote_error_is_not_treated_as_absent(self):
        repos = monthly.repositories(self.root)
        with mock.patch(
            f"{MODULE}.git",
            return_value=subprocess.CompletedProcess([], 128, "", "failure"),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                monthly.existing_branches(repos, "feat/update")


class TestPrepare(MonthlyTestCase):
    def fake_update(self, args, path, root):
        path.write_text("test log")
        if "opensiddur.importer.opensiddur_org.update" in args:
            self.update_args = args
            status = {
                "schema_version": 1,
                "upstream_commit": self.state["upstream_commit"],
                "review_reasons": [],
                "needs_review": False,
            }
            Path(args[args.index("--report") + 1]).write_text("# Update report\n")
            Path(args[args.index("--status-json") + 1]).write_text(json.dumps(status))
            self.manifest.write_text(
                json.dumps({"upstream_commit": self.state["upstream_commit"]})
            )
        return 0

    def prepare(self, effect=None):
        self.change_export()
        self.state = self.preflight()
        with (
            mock.patch(
                "opensiddur.importer.opensiddur_org.naming.imported_projects",
                return_value={},
            ),
            mock.patch(f"{MODULE}.logged", side_effect=effect or self.fake_update),
        ):
            return monthly.prepare(self.root, self.state_path)

    def test_pins_update_validates_and_commits_only_changed_repo(self):
        state = self.prepare()
        self.assertEqual(
            self.update_args[self.update_args.index("--ref") + 1],
            self.state["upstream_commit"],
        )
        self.assertIn("--no-fetch", self.update_args)
        self.assertIn("--prune", self.update_args)
        self.assertEqual(state["phase"], "prepared")
        self.assertFalse(state["draft"])
        self.assertEqual(
            set(state["checks"]), {"update", "refdb", "registry", "names", "references"}
        )
        changed = [r for r in state["repositories"] if r.get("commit")]
        self.assertEqual([r["key"] for r in changed], ["sources"])
        self.assertTrue((self.state_path.parent / changed[0]["bundle"]).is_file())
        git(
            Path(changed[0]["directory"]),
            "bundle",
            "verify",
            str(self.state_path.parent / changed[0]["bundle"]),
        )

    def test_failed_validation_still_prepares_drafts(self):
        def fail(args, path, root):
            code = self.fake_update(args, path, root)
            return 2 if "opensiddur.common.validate_names" in args else code

        state = self.prepare(fail)
        self.assertTrue(state["draft"])
        self.assertEqual(state["checks"]["names"], 2)
        self.assertEqual(state["checks"]["references"], 0)

    def test_review_items_make_drafts(self):
        def review(args, path, root):
            code = self.fake_update(args, path, root)
            if "--status-json" in args:
                status_path = Path(args[args.index("--status-json") + 1])
                status = json.loads(status_path.read_text())
                status["review_reasons"] = [
                    {"code": "urn-proposal", "post_id": 101, "message": "review"}
                ]
                status_path.write_text(json.dumps(status))
            return code

        self.assertTrue(self.prepare(review)["draft"])

    def test_fatal_update_cannot_be_published(self):
        with self.assertRaises(FileNotFoundError):
            self.prepare(lambda *args: 1)
        self.assertEqual(json.loads(self.state_path.read_text())["phase"], "updating")
        with self.assertRaisesRegex(RuntimeError, "fully prepared"):
            monthly.publish(self.state_path, "maintainer", "https://example.org/run")

    def test_unexpected_changes_are_not_committed(self):
        def unrelated(args, path, root):
            code = self.fake_update(args, path, root)
            (self.root / "marker").write_text("unexpected")
            return code

        with self.assertRaisesRegex(RuntimeError, "Unexpected changes"):
            self.prepare(unrelated)
        for repo in self.state["repositories"]:
            self.assertEqual(
                git(Path(repo["directory"]), "rev-parse", "HEAD"), repo["base_sha"]
            )


class TestPublish(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.path = root / "state.json"
        report = root / "report.md"
        report.write_text("# Original update report\n")
        self.state = {
            "phase": "prepared",
            "branch": "feat/update",
            "month": "2026-12",
            "draft": False,
            "checks": {"update": 0, "references": 0},
            "review_reasons": [],
            "report_path": str(report),
            "repositories": monthly.repositories(root),
        }
        self.calls = []

    def api(self, args, **kwargs):
        self.calls.append(args)
        output = ""
        if args[:3] == ["gh", "pr", "create"]:
            output = (
                "https://example.org/" + args[args.index("--repo") + 1] + "/pull/1\n"
            )
        return subprocess.CompletedProcess(args, 0, output, "")

    def publish(self):
        monthly.save(self.path, self.state)
        with (
            mock.patch(f"{MODULE}.existing_branches", return_value=[]),
            mock.patch(f"{MODULE}.command", side_effect=self.api),
        ):
            return monthly.publish(
                self.path, "maintainer", "https://example.org/run/123"
            )

    def test_clean_set_is_linked_assigned_then_made_ready(self):
        for repo in self.state["repositories"]:
            repo["commit"] = "abc"
        state = self.publish()
        self.assertEqual(state["phase"], "published")
        creates = [c for c in self.calls if c[:3] == ["gh", "pr", "create"]]
        self.assertEqual(len(creates), 3)
        self.assertTrue(all("--draft" in c for c in creates))
        ready = [i for i, c in enumerate(self.calls) if c[:3] == ["gh", "pr", "ready"]]
        assign = next(i for i, c in enumerate(self.calls) if "--add-assignee" in c)
        self.assertGreater(min(ready), assign)
        body = (self.path.parent / "opensiddur_org_pr_body.md").read_text()
        self.assertIn("# Original update report", body)
        self.assertIn("https://example.org/run/123#artifacts", body)
        self.assertIn("https://example.org/opensiddur/sourcetexts/pull/1", body)
        self.assertIn("delete its companion branch", body)
        pushes = [c for c in self.calls if c[:2] == ["git", "push"]]
        self.assertTrue(
            all("--force-with-lease=refs/heads/feat/update:" in c for c in pushes)
        )

    def test_drafts_remain_drafts_and_unchanged_repos_are_skipped(self):
        self.state["repositories"][2]["commit"] = "abc"
        self.state["draft"] = True
        self.publish()
        self.assertEqual(
            len([c for c in self.calls if c[:3] == ["gh", "pr", "create"]]), 1
        )
        self.assertFalse(any(c[:3] == ["gh", "pr", "ready"] for c in self.calls))
        assigned = next(c for c in self.calls if "--add-assignee" in c)
        self.assertIn("opensiddur/opensiddur-projects", assigned)

    def test_source_only_assignment_and_no_change_set(self):
        self.state["repositories"][1]["commit"] = "abc"
        self.publish()
        assigned = next(c for c in self.calls if "--add-assignee" in c)
        self.assertIn("opensiddur/sourcetexts", assigned)
        self.calls.clear()
        del self.state["repositories"][1]["commit"]
        self.publish()
        self.assertEqual(self.calls, [])

    def test_projects_assignment_precedes_sources_without_processor(self):
        for repo in self.state["repositories"][1:]:
            repo["commit"] = "abc"
        self.publish()
        assigned = next(c for c in self.calls if "--add-assignee" in c)
        self.assertIn("opensiddur/opensiddur-projects", assigned)

    def test_existing_branch_prevents_all_remote_writes(self):
        monthly.save(self.path, self.state)
        with (
            mock.patch(f"{MODULE}.existing_branches", return_value=[{}]),
            mock.patch(f"{MODULE}.command") as api,
        ):
            with self.assertRaisesRegex(RuntimeError, "preserving"):
                monthly.publish(self.path, "maintainer", "https://example.org/run")
            api.assert_not_called()

    def test_partial_publication_retains_links_and_never_promotes(self):
        for repo in self.state["repositories"]:
            repo["commit"] = "abc"
        original = self.api

        def fail_second(args, **kwargs):
            if args[:3] == ["gh", "pr", "create"] and "opensiddur/sourcetexts" in args:
                raise subprocess.CalledProcessError(1, args)
            return original(args, **kwargs)

        with mock.patch.object(self, "api", side_effect=fail_second):
            with self.assertRaises(subprocess.CalledProcessError):
                self.publish()
        state = json.loads(self.path.read_text())
        self.assertIn("pr", state["repositories"][0])
        self.assertTrue(all(r["pushed"] for r in state["repositories"]))
        self.assertFalse(any(c[:3] == ["gh", "pr", "ready"] for c in self.calls))

    def test_a_huge_report_still_fits_a_pull_request(self):
        # A month in which upstream re-saved every post lists thousands of them.
        listing = ", ".join(f"{n} (A Prayer Titled {n})" for n in range(20_000))
        Path(self.state["report_path"]).write_text(
            "# Original update report\n\nPosts: 17 new, 3215 changed.\n\n"
            f"## Converted\n\n- changed: {listing}\n\n"
            "## Needs review\n\n- 1548: changed since a decision about it\n"
        )
        for repo in self.state["repositories"]:
            repo["commit"] = "abc"
        self.publish()
        body = (self.path.parent / "opensiddur_org_pr_body.md").read_text()
        self.assertLess(len(body), 65_536)
        self.assertIn("Posts: 17 new, 3215 changed.", body)
        self.assertIn("1548: changed since a decision about it", body)
        self.assertIn("`report.md` in the run's artifacts", body)
        self.assertIn("https://example.org/opensiddur/sourcetexts/pull/1", body)
        self.assertNotIn("A Prayer Titled 19999", body)

    def test_what_gh_said_is_reported_and_tokens_are_masked(self):
        monthly.save(self.path, self.state | {"repositories": []})
        error = subprocess.CalledProcessError(
            1, ["gh", "pr", "create"], stderr="body is too long (secret-token)\n"
        )
        stderr = io.StringIO()
        with (
            mock.patch(f"{MODULE}.publish", side_effect=error),
            mock.patch.dict("os.environ", {"GH_TOKEN": "secret-token"}),
            mock.patch("sys.stderr", stderr),
        ):
            code = monthly.main(["publish", "--state", str(self.path)])
        self.assertEqual(code, 1)
        self.assertIn("gh said: body is too long (***)", stderr.getvalue())
        self.assertNotIn("secret-token", stderr.getvalue())
        self.assertIn("body is too long", json.loads(self.path.read_text())["error"])

    def test_what_git_said_is_not_reported(self):
        monthly.save(self.path, self.state | {"repositories": []})
        error = subprocess.CalledProcessError(
            1, ["git", "push"], stderr="https://user:secret@github.com rejected"
        )
        stderr = io.StringIO()
        with (
            mock.patch(f"{MODULE}.publish", side_effect=error),
            mock.patch("sys.stderr", stderr),
        ):
            monthly.main(["publish", "--state", str(self.path)])
        self.assertNotIn("secret", stderr.getvalue())


class TestFitReport(unittest.TestCase):
    REPORT = (
        "# Report\n\nPosts: 2 changed.\n\n## Converted\n\n- changed: 1 (A), 2 (B)\n\n"
        "## Needs review\n\n- 1: decide\n"
    )

    def test_a_short_report_is_unchanged(self):
        self.assertEqual(monthly.fit_report(self.REPORT, 1000, "r.md"), self.REPORT)

    def test_the_listing_goes_first(self):
        listing = ", ".join(f"{n} (Title {n})" for n in range(3, 200))
        report = self.REPORT.replace("2 (B)", f"2 (B), {listing}")
        fitted = monthly.fit_report(report, len(report) - 1, "r.md")
        self.assertNotIn("1 (A)", fitted)
        self.assertIn("## Converted", fitted)
        self.assertIn("Posts: 2 changed.", fitted)
        self.assertIn("- 1: decide", fitted)
        self.assertIn("`r.md`", fitted)

    def test_then_the_tail_is_cut_at_a_line(self):
        long = self.REPORT + "".join(f"- {n}: decide\n" for n in range(2, 5000))
        fitted = monthly.fit_report(long, 2000, "r.md")
        self.assertLessEqual(len(fitted), 2000)
        self.assertIn("Shortened to fit", fitted)
        body = fitted.split("\n*Shortened")[0]
        self.assertTrue(body.endswith("decide\n"))

    def test_new_post_urns_go_before_needs_review(self):
        urns = "".join(f"- {n} (Title {n}): new urn:x:{n}\n" for n in range(300))
        report = self.REPORT.replace(
            "## Needs review", f"## URNs of new posts\n\n{urns}\n## Needs review"
        )
        fitted = monthly.fit_report(report, len(self.REPORT) + 200, "r.md")
        self.assertNotIn("urn:x:1", fitted)
        self.assertIn("- 1: decide", fitted)

    def test_hebrew_is_measured_in_bytes(self):
        report = "# Report\n\n## Needs review\n\n" + "- שָׁלוֹם\n" * 5000
        fitted = monthly.fit_report(report, 3000, "r.md")
        self.assertLessEqual(len(fitted.encode("utf-8")), 3000)
        self.assertIn("Shortened to fit", fitted)

    def test_a_report_with_no_listing_and_no_line_breaks(self):
        fitted = monthly.fit_report("x" * 10_000, 500, "r.md")
        self.assertLessEqual(len(fitted.encode("utf-8")), 500)
        self.assertTrue(fitted.startswith("\n*Shortened"))

    def test_a_tiny_limit_never_returns_the_report(self):
        fitted = monthly.fit_report("x\n" * 10_000, -5, "r.md")
        self.assertNotIn("x", fitted.replace("pull request", "").replace("text", ""))


if __name__ == "__main__":
    unittest.main()
