import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from opensiddur.importer.opensiddur_org.convert import (
    convert_post,
    convert_posts,
    load_context,
    main,
    plan_post,
    project_ids,
    register_urns,
    select_posts,
)
from opensiddur.importer.opensiddur_org.licences import load_decisions
from opensiddur.importer.opensiddur_org.parse_post import parse_post
from opensiddur.importer.opensiddur_org.post_decisions import PostDecisions
from opensiddur.importer.opensiddur_org.urns import PostUrns, save_post_urns
from opensiddur.tests.importer.opensiddur_org.support import (
    EDITOR,
    FIXTURES,
    NEW_PERSON,
    POET,
    TRANSLATOR,
    make_post,
    write_data_dir,
)

URN = "urn:x-opensiddur:text:prayer:a_song"


def imported_index(post_id: int) -> str:
    """An index.xml as a converted post's, as far as finding its projects goes."""
    return (
        f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader>'
        f'<bibl xml:id="project_source_bibl"><idno type="opensiddur.org">{post_id}</idno></bibl>'
        f"</teiHeader></TEI>"
    )


class ConvertTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.registry = root / "registry"
        self.registry.mkdir()
        shutil.copy(FIXTURES / "contributor.jsonl", self.registry / "contributor.jsonl")
        (self.registry / "prayer.jsonl").write_text("", encoding="utf-8")
        self.projects = root / "project"
        self.projects.mkdir()
        self.post_urns = root / "post_urns.jsonl"
        self.posts = [
            make_post(101),
            make_post(102, slug="needs-urn"),
            make_post(103, slug="new-person", coauthors=[TRANSLATOR, NEW_PERSON]),
            make_post(104, slug="unlicensed", licence=""),
            make_post(502, slug="rejected"),
        ]
        self.data_dir = write_data_dir(root / "sources", self.posts)
        save_post_urns(
            {pid: PostUrns(pid, "new", f"{URN}_{pid}") for pid in (101, 103, 104, 502)},
            self.post_urns,
        )
        self.context = load_context(
            self.data_dir,
            post_urns_path=self.post_urns,
            registry_directory=self.registry,
            decisions=load_decisions(FIXTURES / "licence_decisions.yaml"),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def plan(self, index: int):
        return plan_post(parse_post(self.posts[index]), self.context)

    def convert(self, index: int) -> list[str]:
        ids = project_ids([self.plan(i) for i in range(len(self.posts))], self.projects)
        return convert_post(
            self.plan(index),
            self.context,
            self.projects,
            ids=ids,
            registry_directory=self.registry,
        )


class TestPlans(ConvertTestCase):
    def test_standard(self) -> None:
        plan = self.plan(0)
        self.assertTrue(plan.standard, plan.reasons)
        self.assertEqual([column.lang for column, _ in plan.columns], ["he", "en"])

    def test_no_urn_decision(self) -> None:
        self.assertIn("no URN decision", self.plan(1).reasons)

    def test_unregistered_contributor(self) -> None:
        plan = self.plan(2)
        self.assertIn(
            "unregistered contributor(s): new-person-transcription", plan.reasons
        )
        self.assertEqual(len(plan.candidates), 1)

    def test_undecided_licence_imports_nothing(self) -> None:
        plan = self.plan(3)
        self.assertEqual(plan.columns, [])
        self.assertTrue(plan.reasons[0].startswith("no column may be imported"))

    def test_rejected_post(self) -> None:
        self.assertEqual(
            set(self.plan(4).skipped_columns.values()),
            {"reject: Rejected after review."},
        )

    def test_select_posts(self) -> None:
        self.assertEqual(
            select_posts(self.data_dir, posts=[101, 999], categories=None), [101]
        )
        self.assertEqual(
            select_posts(self.data_dir, posts=None, categories=[201]), [103, 104]
        )
        self.assertEqual(
            len(select_posts(self.data_dir, posts=None, categories=None)), 5
        )


class TestConversion(ConvertTestCase):
    def test_writes_valid_projects(self) -> None:
        written = self.convert(0)
        # The source is the poet's, of its year; the translation is the translator's.
        self.assertEqual(written, ["a_song-poet-2020-he", "a_song-translator-en"])
        self.assertEqual(
            sorted(p.name for p in (self.projects / "a_song-translator-en").iterdir()),
            ["a_song_101.xml", "index.xml"],
        )

    def test_removes_projects_the_post_no_longer_makes(self) -> None:
        # A language it lost, or a name its retitling changed: found by the post ID, not the name.
        for name, post_id in (
            ("old_title-poet-2020-de", 101),
            ("a_song-poet-2020-yi", 1010),
        ):
            (self.projects / name).mkdir()
            (self.projects / name / "index.xml").write_text(
                imported_index(post_id), encoding="utf-8"
            )
        (self.projects / "tanakh-wlc-he").mkdir()  # a project no post made
        self.convert(0)
        self.assertFalse((self.projects / "old_title-poet-2020-de").exists())
        self.assertTrue((self.projects / "a_song-poet-2020-yi").exists())
        self.assertTrue((self.projects / "tanakh-wlc-he").exists())

    def test_a_failed_post_leaves_its_projects_as_they_were(self) -> None:
        self.convert(0)
        before = {
            p.relative_to(self.projects): p.read_bytes()
            for p in self.projects.rglob("*")
            if p.is_file()
        }
        self.posts[0] = make_post(101, title="A Retitled Song")
        failing = mock.patch(
            "opensiddur.importer.opensiddur_org.convert.validate_project_urn_references",
            return_value=["unresolvable"],
        )
        with failing, self.assertRaises(RuntimeError):
            self.convert(0)
        after = {
            p.relative_to(self.projects): p.read_bytes()
            for p in self.projects.rglob("*")
            if p.is_file()
        }
        self.assertEqual(after, before)

    def test_an_invalid_file_writes_none_of_the_posts_projects(self) -> None:
        # _write_post itself, not convert_post, whose restore would hide a partial write.
        from opensiddur.importer.opensiddur_org.convert import _write_post

        plan = self.plan(0)
        ids = project_ids([self.plan(i) for i in range(len(self.posts))], self.projects)
        failing = ids[(101, plan.columns[-1][0].key)]

        total = 4  # two projects, an index and a text each
        calls = []

        def fail_last_project(text, *args, **kwargs):
            calls.append(text)
            # The last document validated belongs to the last project.
            return (False, ["synthetic failure"]) if len(calls) == total else (True, [])

        with (
            mock.patch(
                "opensiddur.importer.util.tei_project.schematron_validate",
                side_effect=fail_last_project,
            ),
            self.assertRaisesRegex(RuntimeError, f"{failing}/"),
        ):
            _write_post(
                plan,
                self.context,
                self.projects,
                ids=ids,
                existing={},
                registry_directory=self.registry,
            )
        self.assertEqual(len(calls), total)
        # The first project was valid, but it was not written either.
        self.assertEqual(list(self.projects.iterdir()), [])

    def test_a_name_another_project_has_adds_the_post_id(self) -> None:
        (self.projects / "a_song-poet-2020-he").mkdir()  # a project no post made
        (self.projects / "a_song-poet-2020-he" / "index.xml").write_text(
            "<x/>", encoding="utf-8"
        )
        self.assertEqual(
            self.convert(0), ["a_song-poet-2020-101-he", "a_song-translator-en"]
        )

    def test_an_empty_directory_does_not_take_a_name(self) -> None:
        (self.projects / "a_song-poet-2020-he").mkdir()  # left by a failed conversion
        self.assertEqual(
            self.convert(0), ["a_song-poet-2020-he", "a_song-translator-en"]
        )

    def test_a_post_keeps_its_name_from_an_older_post(self) -> None:
        # Post 900 already has the name; post 101, the same song, becomes convertible later.
        newer = parse_post(make_post(900))
        self.context.post_urns[900] = PostUrns(900, "new", f"{URN}_900")
        (self.projects / "a_song-poet-2020-he").mkdir()
        (self.projects / "a_song-poet-2020-he" / "index.xml").write_text(
            imported_index(900), encoding="utf-8"
        )
        plans = [self.plan(0), plan_post(newer, self.context)]
        ids = project_ids(plans, self.projects)
        self.assertEqual(ids[(900, "he")], "a_song-poet-2020-he")
        self.assertEqual(ids[(101, "he")], "a_song-poet-2020-101-he")
        for plan in plans:
            convert_post(
                plan,
                self.context,
                self.projects,
                ids=ids,
                registry_directory=self.registry,
            )
        # Neither held the English name, so the older post has it.
        self.assertEqual(ids[(101, "en")], "a_song-translator-en")
        self.assertEqual(
            sorted(p.name for p in self.projects.iterdir()),
            [
                "a_song-poet-2020-101-he",
                "a_song-poet-2020-he",
                "a_song-translator-900-en",
                "a_song-translator-en",
            ],
        )

    def test_a_name_another_post_is_given_is_not_removed_as_stale(self) -> None:
        # Post 900 held the name, but no longer wants it; post 101 is given it and writes there.
        (self.projects / "a_song-poet-2020-he").mkdir()
        (self.projects / "a_song-poet-2020-he" / "index.xml").write_text(
            imported_index(900), encoding="utf-8"
        )
        newer = parse_post(make_post(900, title="Another Song"))
        self.context.post_urns[900] = PostUrns(900, "new", f"{URN}_900")
        plans = [self.plan(0), plan_post(newer, self.context)]
        ids = project_ids(plans, self.projects)
        self.assertEqual(ids[(101, "he")], "a_song-poet-2020-he")
        for plan in plans:
            convert_post(
                plan,
                self.context,
                self.projects,
                ids=ids,
                registry_directory=self.registry,
            )
        self.assertIn(
            "101",
            (self.projects / "a_song-poet-2020-he" / "index.xml").read_text(
                encoding="utf-8"
            ),
        )

    def test_rerun_is_identical(self) -> None:
        self.convert(0)
        before = {p: p.read_bytes() for p in self.projects.rglob("*.xml")}
        self.convert(0)
        self.assertEqual(
            before, {p: p.read_bytes() for p in self.projects.rglob("*.xml")}
        )

    def test_register_new_urns_once(self) -> None:
        self.assertEqual(register_urns([self.plan(0)], self.context, self.registry), 3)
        self.assertEqual(register_urns([self.plan(0)], self.context, self.registry), 0)
        lines = [
            json.loads(l)
            for l in (self.registry / "prayer.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        self.assertEqual(
            [l["urn"] for l in lines], [f"{URN}_101", f"{URN}_101/1", f"{URN}_101/2"]
        )
        self.assertEqual(
            (lines[0]["label_en"], lines[0]["label_he"]), ("A Song", "שִׁירָה")
        )


class TestRejection(ConvertTestCase):
    def test_a_wholly_rejected_post(self) -> None:
        from opensiddur.importer.opensiddur_org.convert import is_rejected

        self.assertTrue(is_rejected(self.plan(4)))
        self.assertFalse(is_rejected(self.plan(3)))  # undecided is not rejected
        self.assertFalse(is_rejected(self.plan(0)))

    def test_only_rows_with_text_are_registered(self) -> None:
        from opensiddur.tests.importer.opensiddur_org.support import cell, table

        rows = [
            [cell("heb-Hebr", "liturgy", "שָׁלוֹם"), cell("eng-Latn", "english", "Peace")],
            [cell("heb-Hebr", "liturgy", ""), cell("eng-Latn", "english", "")],
            [cell("heb-Hebr", "liturgy", "עוֹד"), cell("eng-Latn", "english", "More")],
        ]
        post = make_post(
            101, content=table(["Source (Hebrew)", "Translation (English)"], rows)
        )
        plan = plan_post(parse_post(post), self.context)
        register_urns([plan], self.context, self.registry)
        urns = [
            json.loads(l)["urn"]
            for l in (self.registry / "prayer.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        self.assertEqual(urns, [f"{URN}_101", f"{URN}_101/1", f"{URN}_101/3"])


class TestRegisteringParts(ConvertTestCase):
    def registered(self, post) -> list[dict]:
        register_urns([plan_post(post, self.context)], self.context, self.registry)
        return [
            json.loads(l)
            for l in (self.registry / "prayer.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]

    def test_each_table_is_a_part_of_the_post(self) -> None:
        from opensiddur.tests.importer.opensiddur_org.support import cell, table

        one = table(["Source (Hebrew)"], [[cell("heb-Hebr", "liturgy", "א")]])
        lines = self.registered(parse_post(make_post(101, content=one + one)))
        self.assertEqual(
            [(l["urn"], l.get("parent")) for l in lines],
            [
                (f"{URN}_101", None),
                (f"{URN}_101/1", f"{URN}_101"),
                (f"{URN}_101/1/1", f"{URN}_101/1"),
                (f"{URN}_101/2", f"{URN}_101"),
                (f"{URN}_101/2/1", f"{URN}_101/2"),
            ],
        )

    def test_an_essay_and_its_quoted_passages(self) -> None:
        from opensiddur.importer.opensiddur_org.post_decisions import PostDecisions

        content = (
            '<p>An essay.</p><blockquote><div lang="heb-Hebr">א</div><div lang="eng-Latn">A</div></blockquote>'
            "<p>More.</p>"
        )
        post = parse_post(
            make_post(101, content=content), PostDecisions(essays={101: "an essay"})
        )
        lines = self.registered(post)
        self.assertEqual(
            [(l["urn"], l.get("parent")) for l in lines],
            [
                (f"{URN}_101", None),
                (f"{URN}_101/quoted", f"{URN}_101"),
                (f"{URN}_101/quoted/1", f"{URN}_101/quoted"),
            ],
        )


class TestConvertPosts(ConvertTestCase):
    def earlier(self, name: str, post_id: int) -> Path:
        (self.projects / name).mkdir()
        (self.projects / name / "index.xml").write_text(
            imported_index(post_id), encoding="utf-8"
        )
        return self.projects / name

    def test_a_rejected_post_loses_its_earlier_projects(self) -> None:
        earlier = self.earlier("rejected-poet-2020-he", 502)
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[502],
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertEqual(run.removed, {502: ["rejected-poet-2020-he"]})
        self.assertFalse(earlier.exists())

    def test_an_irregular_post_keeps_its_earlier_projects(self) -> None:
        earlier = self.earlier("needs_urn-poet-2020-he", 102)
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[102],
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertEqual(run.left, {102: ["needs_urn-poet-2020-he"]})
        self.assertIn("no URN decision", run.skipped[102])
        self.assertTrue(earlier.exists())

    def test_converted_posts_are_listed(self) -> None:
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[101],
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertEqual((run.converted, run.failed), ([101], {}))

    def test_the_registry_is_read_once_per_run(self) -> None:
        from opensiddur.common.urn_registry import load_registry

        module = "opensiddur.importer.opensiddur_org.convert"
        with (
            mock.patch(f"{module}.load_registry", side_effect=load_registry) as once,
            mock.patch(
                "opensiddur.exporter.validate_urn_references.load_registry",
                side_effect=load_registry,
            ) as per_project,
        ):
            run = convert_posts(
                self.data_dir,
                self.projects,
                posts=[101, 103],
                context=self.context,
                registry_directory=self.registry,
            )
        self.assertEqual(run.failed, {})
        self.assertIn(101, run.converted)
        once.assert_called_once_with(self.registry)
        per_project.assert_not_called()


class TestRegisteringContributors(ConvertTestCase):
    def registry_lines(self) -> list[dict]:
        text = (self.registry / "contributor.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def test_registering_converts_a_post_crediting_someone_new(self) -> None:
        before = len(self.registry_lines())
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[103],
            register=True,
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertEqual((run.converted, run.failed), ([103], {}))
        added = self.registry_lines()[before:]
        self.assertEqual(
            [(r["urn"], r["label_en"]) for r in added],
            [
                (
                    "urn:x-opensiddur:contributor:opensiddur.org/new-person-transcription",
                    "New Person",
                )
            ],
        )
        self.assertEqual(len(run.registered_contributors), 1)

    def test_registering_twice_adds_nothing(self) -> None:
        for _ in range(2):
            convert_posts(
                self.data_dir,
                self.projects,
                posts=[103],
                register=True,
                context=load_context(
                    self.data_dir,
                    post_urns_path=self.post_urns,
                    registry_directory=self.registry,
                    decisions=load_decisions(FIXTURES / "licence_decisions.yaml"),
                ),
                registry_directory=self.registry,
            )
        urns = [r["urn"] for r in self.registry_lines()]
        self.assertEqual(len(urns), len(set(urns)))

    def test_a_dry_run_plans_as_registering_would_and_writes_nothing(self) -> None:
        before = self.registry_lines()
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[103],
            register=True,
            dry_run=True,
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertEqual((run.converted, run.skipped), ([103], {}))
        self.assertEqual(self.registry_lines(), before)
        self.assertNotIn(
            "urn:x-opensiddur:contributor:opensiddur.org/new-person-transcription",
            self.context.registered,
        )

    def test_register_and_emit_candidates_are_exclusive(self) -> None:
        with mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            main(["--register", "--emit-contributor-candidates"])

    def test_without_registering_the_post_is_skipped(self) -> None:
        run = convert_posts(
            self.data_dir,
            self.projects,
            posts=[103],
            context=self.context,
            registry_directory=self.registry,
        )
        self.assertIn("unregistered contributor", run.skipped[103])

    def test_a_credit_kind_decision_places_an_editor(self) -> None:
        registry = self.registry / "contributor.jsonl"
        registry.write_text(
            registry.read_text()
            + json.dumps(
                {
                    "urn": "urn:x-opensiddur:contributor:opensiddur.org/an-editor",
                    "status": "canonical",
                    "label_en": "An Editor",
                }
            )
            + "\n"
        )
        self.posts[0] = make_post(101, coauthors=[TRANSLATOR, EDITOR, POET])
        data_dir = write_data_dir(Path(self.tmp.name) / "sources2", self.posts)
        for kind, in_header in (("digitization", True), ("source", False)):
            self.context = load_context(
                data_dir,
                post_urns_path=self.post_urns,
                registry_directory=self.registry,
                decisions=load_decisions(FIXTURES / "licence_decisions.yaml"),
                post_decisions=PostDecisions(credit_kinds={101: {"an-editor": kind}}),
            )
            self.convert(0)
            index = (self.projects / "a_song-poet-2020-he" / "index.xml").read_text()
            header, _, source = index.partition("<tei:sourceDesc>")
            self.assertEqual('key="edt"' in header, in_header, kind)
            self.assertEqual('key="edt"' in source, not in_header, kind)


class TestMain(ConvertTestCase):
    def test_a_failed_post_does_not_stop_the_others(self) -> None:
        save_post_urns(
            {pid: PostUrns(pid, "new", f"{URN}_{pid}") for pid in (101, 105)},
            self.post_urns,
        )
        data_dir = write_data_dir(
            Path(self.tmp.name) / "sources2",
            [make_post(101), make_post(105, slug="another")],
        )
        context = load_context(
            data_dir,
            post_urns_path=self.post_urns,
            registry_directory=self.registry,
            decisions=load_decisions(FIXTURES / "licence_decisions.yaml"),
        )
        module = "opensiddur.importer.opensiddur_org.convert"
        converted: list[int] = []

        def convert(plan, *args, **kwargs):
            if plan.post.post_id == 101:
                raise RuntimeError("broken")
            converted.append(plan.post.post_id)
            return []

        with (
            mock.patch(
                f"{module}.opensiddur_org_data_directory", return_value=data_dir
            ),
            mock.patch(f"{module}.load_context", return_value=context),
            mock.patch(f"{module}.convert_post", side_effect=convert),
            mock.patch(f"{module}.register_urns") as register,
            mock.patch("sys.stdout"),
        ):
            status = main(["--project-directory", str(self.projects), "--register"])
        self.assertEqual(status, 1)
        self.assertEqual(converted, [105])
        self.assertEqual(
            [call.args[0][0].post.post_id for call in register.call_args_list], [105]
        )


if __name__ == "__main__":
    unittest.main()
