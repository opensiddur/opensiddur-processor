import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from opensiddur.importer.tanakh import monthly

M = "opensiddur.importer.tanakh.monthly"


def git(directory, *args):
    return subprocess.run(
        ["git", "-C", str(directory), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def commit(directory):
    git(directory, "add", "-A")
    git(
        directory,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@invalid.org",
        "commit",
        "-qm",
        "fixture",
    )


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "processor"
        self.root.mkdir()
        self.output = Path(self.temp.name) / "output"
        self.output.mkdir()
        self.state_path = self.output / "tanakh_state.json"
        git(self.root, "init", "-q", "-b", "main")
        (self.root / ".gitignore").write_text("sourcetexts/\nopensiddur-projects/\n")
        commit(self.root)
        for name, branch in (
            ("sourcetexts", "master"),
            ("opensiddur-projects", "main"),
        ):
            repo = self.root / name
            repo.mkdir()
            git(repo, "init", "-q", "-b", branch)
            (repo / "marker").write_text("base")
        sources = self.root / "sourcetexts/sources"
        for key in monthly.SOURCES:
            (sources / key).mkdir(parents=True)
            (sources / key / "text.txt").write_text("old")
            (sources / key / "manifest.json").write_text("{}")
        self.projects = self.root / "opensiddur-projects/project"
        for name in [*monthly.SOURCES.values(), *monthly.DERIVED]:
            (self.projects / name).mkdir(parents=True)
            (self.projects / name / "index.xml").write_text("<TEI/>")
        for name in ("sourcetexts", "opensiddur-projects"):
            commit(self.root / name)
        with mock.patch(M + ".existing_branches", return_value=[]):
            self.state = monthly.preflight(self.root, self.state_path, "2026-12")

    def download(self, key, source_root, output):
        (source_root / key / "text.txt").write_text("new")
        return dict(changed=True, provenance="sha", files=["text.txt"])

    def prepare(self, rebuild=None, validate=None):
        with (
            mock.patch(M + ".download_source", side_effect=self.download),
            mock.patch(M + ".rebuild", side_effect=rebuild),
            mock.patch(M + ".validate", side_effect=validate),
        ):
            return monthly.prepare(self.root, self.state_path)


class TestPrepare(Fixture):
    def test_no_change_no_commits(self):
        with (
            mock.patch(M + ".download_source", return_value=dict(changed=False)),
            mock.patch(M + ".rebuild") as build,
        ):
            state = monthly.prepare(self.root, self.state_path)
        build.assert_not_called()
        self.assertFalse(any(r.get("commit") for r in state["repositories"]))

    def test_failed_conversion_sources_only(self):
        def failed(root, stage, *args):
            (stage / monthly.DERIVED[0] / "index.xml").write_text("<broken>")
            raise RuntimeError("conversion failed")

        state = self.prepare(rebuild=failed)
        self.assertTrue(state["draft"])
        self.assertIn("commit", state["repositories"][0])
        self.assertNotIn("commit", state["repositories"][1])
        self.assertEqual(
            (self.projects / monthly.DERIVED[0] / "index.xml").read_text(), "<TEI/>"
        )
        self.assertTrue((self.output / "tanakh_sources.bundle").is_file())

    def test_failed_validation_sources_only(self):
        state = self.prepare(validate=RuntimeError("versification failed"))
        self.assertTrue(state["draft"])
        self.assertNotIn("commit", state["repositories"][1])

    def test_success_updates_only_owned_projects(self):
        def rebuild(root, stage, *args):
            (stage / monthly.DERIVED[0] / "index.xml").write_text("<TEI>new</TEI>")

        state = self.prepare(rebuild=rebuild)
        self.assertFalse(state["draft"])
        self.assertIn("commit", state["repositories"][1])
        self.assertTrue((self.output / "tanakh_projects.bundle").is_file())

    def test_download_failure_does_not_publish_other_projects(self):
        def download(key, *args):
            if key == "jps1917":
                raise RuntimeError("network failure")
            return self.download(key, *args)

        with (
            mock.patch(M + ".download_source", side_effect=download),
            mock.patch(M + ".rebuild"),
            mock.patch(M + ".validate"),
        ):
            state = monthly.prepare(self.root, self.state_path)
        self.assertTrue(state["draft"])
        self.assertNotIn("commit", state["repositories"][1])
        self.assertIn("commit", state["repositories"][0])

    def test_preserves_existing_branches_and_rejects_changed_checkout(self):
        with mock.patch(
            M + ".existing_branches", return_value=[{"repository": "sources"}]
        ):
            state = monthly.preflight(self.root, self.state_path, "2026-12")
        self.assertEqual(state["phase"], "existing-branches")
        with self.assertRaises(RuntimeError):
            monthly.prepare(self.root, self.state_path)
        monthly.save(self.state_path, self.state)
        (self.root / "sourcetexts/marker").write_text("user change")
        with self.assertRaises(RuntimeError):
            monthly.prepare(self.root, self.state_path)

    def test_rebuild_order_and_clean_output(self):
        calls = []

        def logged(args, path, root):
            calls.append(args)
            # Model a successful builder so subsequent steps can inspect its output.
            return 0

        with mock.patch(M + ".logged", side_effect=logged):
            monthly.rebuild(
                self.root,
                self.projects,
                self.root / "sourcetexts/sources",
                list(monthly.SOURCES),
                self.output,
                {"checks": {}},
            )
        self.assertEqual(
            [a[2] for a in calls],
            [
                "opensiddur.importer.miqra_al_pi_hamasorah.convert",
                "opensiddur.importer.jps1917.convert_wikisource",
                "opensiddur.importer.humash.build",
                "opensiddur.importer.siddur_expanded.build",
            ],
        )


class TestDownload(Fixture):
    def test_manifest_only_noop_and_payload_changes(self):
        source = self.root / "sourcetexts/sources"

        def fetch(contact, stage):
            (stage / "jps1917/manifest.json").write_text('{"downloaded_at":"today"}')

        with (
            mock.patch(
                "opensiddur.importer.jps1917.wikisource.download_book",
                side_effect=lambda *a: (fetch(*a), {})[1],
            ),
            mock.patch(
                "opensiddur.importer.util.wikisource.resolve_contact_email",
                return_value="contact@opensiddur.org",
            ),
        ):
            self.assertFalse(
                monthly.download_source("jps1917", source, self.output)["changed"]
            )
        self.assertEqual((source / "jps1917/manifest.json").read_text(), "{}")

    def test_partial_download_does_not_escape_staging(self):
        def fetch(contact, stage):
            (stage / "jps1917/text.txt").write_text("partial")
            raise RuntimeError("interrupted")

        with (
            mock.patch(
                "opensiddur.importer.jps1917.wikisource.download_book",
                side_effect=fetch,
            ),
            mock.patch(
                "opensiddur.importer.util.wikisource.resolve_contact_email",
                return_value="contact@opensiddur.org",
            ),
        ):
            with self.assertRaises(RuntimeError):
                monthly.download_source(
                    "jps1917", self.root / "sourcetexts/sources", self.output
                )
        self.assertEqual(
            (self.root / "sourcetexts/sources/jps1917/text.txt").read_text(), "old"
        )

    def test_resolves_default_branch_and_records_commit(self):
        def download(stage, *, commit, client):
            self.assertEqual(commit, "upstream-default")
            (stage / "miqra_al_pi_hamasorah/text.txt").write_text("new")
            return mock.Mock(commit="a" * 40)

        with (
            mock.patch(
                "opensiddur.importer.miqra_al_pi_hamasorah.download.Client"
            ) as client,
            mock.patch(
                "opensiddur.importer.miqra_al_pi_hamasorah.download.download",
                side_effect=download,
            ),
        ):
            client.return_value.get_json.return_value = {
                "default_branch": "upstream-default"
            }
            result = monthly.download_source(
                "miqra_al_pi_hamasorah", self.root / "sourcetexts/sources", self.output
            )
        self.assertTrue(result["changed"])
        self.assertEqual(result["provenance"], "a" * 40)


class TestReconciliation(Fixture):
    def test_specific_accessed_date_ignored_real_dates_preserved_and_stale_removed(
        self,
    ):
        name = monthly.SOURCES["jps1917"]
        old = self.projects / name / "index.xml"
        xml = '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><sourceDesc><bibl><distributor><ref target="https://en.wikisource.org"/></distributor><date>{date}</date></bibl></sourceDesc></teiHeader><text>{body}</text></TEI>'
        old.write_text(xml.format(date="old", body="text"))
        stage = self.output / "stage"
        (stage / name).mkdir(parents=True)
        generated = stage / name / "index.xml"
        generated.write_text(xml.format(date="new", body="text"))
        stale = old.with_name("stale.xml")
        stale.write_text("<TEI/>")
        monthly.reconcile_projects(stage, self.projects, [name])
        self.assertIn("<date>old</date>", old.read_text())
        self.assertFalse(stale.exists())
        generated.write_text(xml.format(date="new", body="correction"))
        monthly.reconcile_projects(stage, self.projects, [name])
        self.assertIn("<date>new</date>", old.read_text())


class TestPublish(Fixture):
    def test_drafts_linked_before_ready_and_interruption_state_saved(self):
        state = self.prepare()
        order = []

        def command(args, **kwargs):
            order.append(args)
            return mock.Mock(stdout="https://github.com/pr/1\n")

        with (
            mock.patch(M + ".existing_branches", return_value=[]),
            mock.patch(M + ".git"),
            mock.patch(M + ".command", side_effect=command),
        ):
            result = monthly.publish(self.state_path, "maintainer", "https://run")
        self.assertEqual(result["phase"], "published")
        self.assertIn("ready", order[-1])
        self.assertIn("--draft", order[0])
        monthly.save(self.state_path, state)
        with (
            mock.patch(M + ".existing_branches", return_value=[]),
            mock.patch(M + ".git"),
            mock.patch(
                M + ".command", side_effect=RuntimeError("publication interrupted")
            ),
        ):
            with self.assertRaises(RuntimeError):
                monthly.publish(self.state_path, "maintainer", "https://run")
        saved = json.loads(self.state_path.read_text())
        self.assertEqual(saved["phase"], "publishing")
        self.assertTrue(saved["repositories"][0]["pushed"])

    def test_draft_source_failure_never_promoted(self):
        self.prepare(validate=RuntimeError("failed"))
        with (
            mock.patch(M + ".existing_branches", return_value=[]),
            mock.patch(M + ".git"),
            mock.patch(
                M + ".command", return_value=mock.Mock(stdout="https://pr")
            ) as command,
        ):
            monthly.publish(self.state_path, "maintainer", "https://run")
        self.assertFalse(
            any("ready" in call.args[0] for call in command.call_args_list)
        )


class TestRegressions(Fixture):
    def test_xml_validator_receives_path_and_failure_is_reported(self):
        def validation(path):
            self.assertIsInstance(path, Path)
            return False, ["intentional invalid XML"]

        state = {"checks": {}}
        with mock.patch(
            "opensiddur.importer.util.validation.validate", side_effect=validation
        ):
            with self.assertRaisesRegex(RuntimeError, "Schema validation"):
                monthly.validate(
                    self.root,
                    self.projects,
                    self.output,
                    state,
                    list(monthly.SOURCES.values()),
                )
        self.assertEqual(state["checks"]["schema"], 1)
        self.assertIn(
            "intentional invalid XML", (self.output / "tanakh_schema.log").read_text()
        )

    def test_versification_failure_retains_count_and_boundary_diagnostics(self):
        name = monthly.SOURCES["jps1917"]
        urn = "urn:x-opensiddur:text:bible:genesis/1/"
        xml = '<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><p>{}</p></text></TEI>'
        old = f'<milestone unit="verse" corresp="{urn}1"/>abc'
        (self.projects / name / "index.xml").write_text(xml.format(old))
        commit(self.root / "opensiddur-projects")
        self.state["repositories"][1]["base_sha"] = git(
            self.root / "opensiddur-projects", "rev-parse", "HEAD"
        )
        monthly.save(self.state_path, self.state)

        def rebuild(root, stage, *args):
            (stage / name / "index.xml").write_text(
                xml.format(old + f'<milestone unit="verse" corresp="{urn}2"/>def')
            )

        state = self.prepare(
            rebuild=rebuild, validate=RuntimeError("versification failed")
        )
        self.assertEqual(state["chapters"][name][0]["after"], 2)
        self.assertIn(urn + "2", state["verse_changes"][name]["added"])
        self.assertNotIn("commit", state["repositories"][1])

    def test_reconciliation_error_rolls_back_all_projects_and_prepares_source_pr(self):
        def rebuild(root, stage, *args):
            for name in monthly.DERIVED:
                (stage / name / "index.xml").write_text("<TEI>new</TEI>")

        real_copy = monthly.shutil.copy2
        copied = []

        def interrupted(source, destination, *args, **kwargs):
            # Inject once on the second write to real projects, not backup copies.
            if self.projects in Path(destination).parents:
                copied.append(destination)
                if len(copied) == 2:
                    raise OSError("interrupted project reconciliation")
            return real_copy(source, destination, *args, **kwargs)

        with mock.patch(M + ".shutil.copy2", side_effect=interrupted):
            state = self.prepare(rebuild=rebuild)
        self.assertTrue(state["draft"])
        self.assertIn("commit", state["repositories"][0])
        self.assertNotIn("commit", state["repositories"][1])
        for name in monthly.DERIVED:
            self.assertEqual((self.projects / name / "index.xml").read_text(), "<TEI/>")
