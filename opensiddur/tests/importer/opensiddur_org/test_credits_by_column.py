"""Which translator a translation column credits, and what its project's sourceDesc cites."""

import dataclasses
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.opensiddur_org.contributors import (
    Contributors,
    column_translators,
    post_credits,
    translation_columns,
    undecided_column_credits,
)
from opensiddur.importer.opensiddur_org.naming import (
    Candidate,
    assign_project_ids,
    author_field,
    imported_projects,
    title_field,
)
from opensiddur.importer.opensiddur_org.parse_post import parse_post
from opensiddur.importer.opensiddur_org.post_decisions import (
    PostDecisions,
    load_post_decisions,
)
from opensiddur.importer.opensiddur_org.tei_builder import (
    POST_BIBL_ID,
    source_desc,
    source_kind,
)
from opensiddur.importer.opensiddur_org.update import (
    CHANGED,
    OVERRIDE_STALE,
    Change,
    format_only_change,
    mark_stale_overrides,
    previous_post,
    substance,
)
from opensiddur.tests.importer.opensiddur_org.support import (
    FIXTURES,
    HEBREW_EN_ROWS,
    POET,
    PRINT_TRANSCRIBER,
    PRINT_TRANSLATOR,
    TRANSLATOR,
    cell,
    make_post,
    table,
)

TEI = "{http://www.tei-c.org/ns/1.0}"
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
COMMIT = "c0ffee" * 6 + "abcd"


def three_columns(english: str, second_english: str) -> str:
    rows = [
        row + [cell("eng-Latn", "english", "Another rendering")]
        for row in HEBREW_EN_ROWS
    ]
    return table(["Source (Hebrew)", english, second_english], rows)


def two_translations(headers: tuple[str, str], post_id: int = 101, decisions=None):
    data = make_post(
        post_id,
        content=three_columns(*headers),
        coauthors=[TRANSLATOR, PRINT_TRANSLATOR, POET],
    )
    return parse_post(data, decisions or PostDecisions())


def sourcedesc(xml: str) -> etree._Element:
    return etree.fromstring(
        f'<tei:sourceDesc xmlns:tei="http://www.tei-c.org/ns/1.0">{xml}</tei:sourceDesc>'
    )


class TestColumnTranslators(unittest.TestCase):
    def test_a_header_that_names_its_translator_credits_only_them(self) -> None:
        post = two_translations(
            (
                "Translation of Rivka Translator (English)",
                "Translation by Old Print Translator (English)",
            )
        )
        first, second = translation_columns(post)
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, first)],
            ["rivka-translator-translation"],
        )
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, second)],
            ["old-print-translator"],
        )
        self.assertEqual(undecided_column_credits(post), [])

    def test_names_in_a_header_match_without_initials_or_honorifics(self) -> None:
        post = two_translations(
            (
                "1914 Translation, Dr. Rivka T. Translator & Someone Else (English)",
                "Tanslation by Rabbi Old Print Translator (English)",
            )
        )
        first, second = translation_columns(post)
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, first)],
            ["rivka-translator-translation"],
        )
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, second)],
            ["old-print-translator"],
        )

    def test_headers_that_name_no_one_are_undecided(self) -> None:
        # "Translation of Russian" names the language translated, not a person.
        post = two_translations(
            ("Translation (English)", "Translation of Russian (English)")
        )
        keys = [c.key for c in translation_columns(post)]
        self.assertEqual(undecided_column_credits(post), keys)
        # Until decided, every translator is credited on each.
        self.assertIsNone(column_translators(post, translation_columns(post)[0]))

    def test_a_decision_says_who_translated_which(self) -> None:
        undecided = two_translations(
            ("Translation (English)", "Translation of Russian (English)")
        )
        first, second = (c.key for c in translation_columns(undecided))
        decisions = PostDecisions(
            column_credits={101: {first: ("old-print-translator",), second: ()}}
        )
        post = two_translations(
            ("Translation (English)", "Translation of Russian (English)"),
            decisions=decisions,
        )
        one, two = translation_columns(post)
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, one)],
            ["old-print-translator"],
        )
        # An empty decision: the post names no one.
        self.assertEqual(column_translators(post, two), [])
        self.assertEqual(undecided_column_credits(post), [])

    def test_one_translation_column_credits_every_translator(self) -> None:
        post = parse_post(make_post(coauthors=[TRANSLATOR, PRINT_TRANSLATOR, POET]))
        self.assertEqual(len(translation_columns(post)), 1)
        self.assertEqual(undecided_column_credits(post), [])
        self.assertIsNone(column_translators(post, translation_columns(post)[0]))

    def test_a_translation_project_is_named_for_its_own_translator(self) -> None:
        post = two_translations(
            (
                "Translation of Old Print Translator (English)",
                "Translation of Rivka Translator (English)",
            )
        )
        first, second = translation_columns(post)
        self.assertEqual(author_field(post, first), "translator")
        self.assertEqual(author_field(post, second), "translator")
        self.assertNotEqual(
            column_translators(post, first), column_translators(post, second)
        )

    def test_a_variant_tells_apart_only_columns_nothing_else_does(self) -> None:
        def english_ids(headers, coauthors):
            post = parse_post(
                make_post(content=three_columns(*headers), coauthors=coauthors)
            )
            ids = assign_project_ids(Candidate(post, c) for c in post.columns)
            return sorted(pid for (_, key), pid in ids.items() if key.startswith("en"))

        levin = {
            "name": "Sara Levin (translation)",
            "profile_link": "https://opensiddur.org/profile/sara-levin-translation",
        }
        cohen = {
            "name": "Dan Cohen (translation)",
            "profile_link": "https://opensiddur.org/profile/dan-cohen-translation",
        }
        # Two translators: their names tell their projects apart.
        self.assertEqual(
            english_ids(
                (
                    "Translation of Sara Levin (English)",
                    "Translation of Dan Cohen (English)",
                ),
                [levin, cohen, POET],
            ),
            ["a_song-cohen-en", "a_song-levin-en"],
        )
        # One translator for both: the header's variant tells them apart.
        ids = english_ids(
            ("Translation (English)", "Rhyming Translation (English)"), [levin, POET]
        )
        self.assertEqual(ids[0], "a_song-levin-en")
        self.assertTrue(ids[1].startswith("a_song-levin-") and ids[1] != ids[0], ids)

    def test_a_decided_title_names_two_posts_of_one_work_alike(self) -> None:
        post = parse_post(
            make_post(title="שִׁירָה | A Song, by someone"),
            PostDecisions(project_titles={101: "shirah"}),
        )
        self.assertEqual(title_field(post), "shirah")
        self.assertEqual(title_field(parse_post(make_post())), "a_song")

    def test_decisions_load_from_yaml(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.yaml"
            path.write_text(
                "column_credits:\n  7:\n    en: [a-person]\n    ru: []\n"
                "column_dates:\n  7:\n    ru: '1899'\n"
                "project_titles:\n  7: a_title\n",
                encoding="utf-8",
            )
            decisions = load_post_decisions(path)
        self.assertEqual(decisions.column_credits, {7: {"en": ("a-person",), "ru": ()}})
        self.assertEqual(decisions.column_dates, {7: {"ru": "1899"}})
        self.assertEqual(decisions.project_titles, {7: "a_title"})

    def test_decisions_are_checked_as_they_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "decisions.yaml"
            path.write_text(
                "column_credits:\n  7:\n    en: a-person\n    ru:\n  8:\n",
                encoding="utf-8",
            )
            decisions = load_post_decisions(path)
            self.assertEqual(
                decisions.column_credits, {7: {"en": ("a-person",), "ru": ()}, 8: {}}
            )
            for bad in (
                "column_dates:\n  7:\n    en: ca. 1790\n",
                "project_titles:\n  7: A Title\n",
            ):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_post_decisions(path)


class TestPromotedTranslators(unittest.TestCase):
    def setUp(self) -> None:
        self.contributors = Contributors.load(FIXTURES / "contributors_by_id.json")

    def test_a_title_crediting_a_translation_makes_a_role_less_coauthor_its_translator(
        self,
    ) -> None:
        # The site lists a translator who has died with no role, as an author.
        post = parse_post(
            make_post(
                title="שִׁירָה | A Song (Romanian translation by Yehudah Poet, 1900)",
                coauthors=[POET],
            )
        )
        credits = post_credits(post, self.contributors)
        self.assertEqual(credits.authors, ())
        self.assertEqual(
            [(c.key, c.slug) for c in credits.source_responsibilities],
            [("trl", "yehudah-poet")],
        )
        column = next(c for c in post.columns if c.role == "translation")
        self.assertEqual(source_kind(post, column, credits), "printed-translation")

    def test_an_adaptation_keeps_its_maker_as_author(self) -> None:
        post = parse_post(
            make_post(
                title="שִׁירָה | A Song, an adaptation by Yehudah Poet", coauthors=[POET]
            )
        )
        credits = post_credits(post, self.contributors)
        self.assertEqual([c.slug for c in credits.authors], ["yehudah-poet"])

    def test_a_header_can_name_a_role_less_coauthor(self) -> None:
        post = parse_post(
            make_post(
                content=three_columns(
                    "Translation (English)", "Translation by Y. Poet (English)"
                ),
                coauthors=[TRANSLATOR, POET],
            )
        )
        first, second = translation_columns(post)
        self.assertEqual(
            [c.profile_slug for c in column_translators(post, second)], ["yehudah-poet"]
        )
        credits = post_credits(post, self.contributors)
        self.assertEqual(
            [
                c.slug
                for c in credits.source_for_column(post, second).source_responsibilities
            ],
            ["yehudah-poet"],
        )

    def test_a_decision_credits_a_translator_on_a_source_column(self) -> None:
        post = parse_post(
            make_post(coauthors=[PRINT_TRANSLATOR, POET]),
            PostDecisions(column_credits={101: {"he": ("old-print-translator",)}}),
        )
        source = next(c for c in post.columns if c.role == "source")
        credits = post_credits(post, self.contributors)
        self.assertEqual(
            [
                (c.key, c.slug)
                for c in credits.source_for_column(post, source).source_responsibilities
            ],
            [("trl", "old-print-translator")],
        )

    def test_one_translator_with_columns_dated_apart_is_undecided(self) -> None:
        post = parse_post(
            make_post(
                content=three_columns(
                    "Translation, 1852 (English)", "Translation, 2022 (English)"
                ),
                coauthors=[TRANSLATOR, POET],
            )
        )
        self.assertEqual(len(undecided_column_credits(post)), 2)

    def test_a_decided_slug_names_only_that_person(self) -> None:
        post = parse_post(
            make_post(coauthors=[TRANSLATOR, POET]),
            PostDecisions(column_credits={101: {"en": ("rivka",)}}),
        )
        column = next(c for c in post.columns if c.role == "translation")
        self.assertEqual(column_translators(post, column), [])


class TestColumnAuthorsAndTitles(unittest.TestCase):
    def setUp(self) -> None:
        self.contributors = Contributors.load(FIXTURES / "contributors_by_id.json")

    def test_a_column_can_be_another_authors_work(self) -> None:
        other = {
            "name": "Saadiah Gaon",
            "profile_link": "https://opensiddur.org/profile/saadiah-gaon",
        }
        post = parse_post(
            make_post(coauthors=[POET, other]),
            PostDecisions(
                column_authors={
                    101: {"he": ("yehudah-poet",), "en": ("saadiah-gaon",)}
                },
                column_credits={101: {"en": ()}},
            ),
        )
        credits = post_credits(post, self.contributors)
        source, translation = post.columns
        self.assertEqual(
            [c.slug for c in credits.source_for_column(post, source).authors],
            ["yehudah-poet"],
        )
        self.assertEqual(
            [c.slug for c in credits.source_for_column(post, translation).authors],
            ["saadiah-gaon"],
        )
        self.assertEqual(author_field(post, translation), "gaon")
        self.assertEqual(author_field(post, source), "poet")

    def test_a_profile_credited_with_nothing_names_no_project(self) -> None:
        from unittest import mock

        post = parse_post(make_post(coauthors=[POET], date_src=("-1000-00-00", "")))
        source = next(c for c in post.columns if c.role == "source")
        self.assertEqual(author_field(post, source), "poet")
        with mock.patch(
            "opensiddur.importer.opensiddur_org.naming._not_credited",
            return_value=frozenset({"yehudah-poet"}),
        ):
            self.assertEqual(author_field(post, source), "")

    def test_an_empty_column_authors_decision_names_no_author(self) -> None:
        post = parse_post(
            make_post(coauthors=[POET]), PostDecisions(column_authors={101: {"he": ()}})
        )
        source = next(c for c in post.columns if c.role == "source")
        self.assertEqual(author_field(post, source), "")
        credits = post_credits(post, self.contributors)
        self.assertEqual(credits.source_for_column(post, source).authors, ())

    def test_a_source_book_is_the_work_and_its_press_its_publisher(self) -> None:
        from opensiddur.importer.opensiddur_org.post_decisions import SourceBook

        press = {
            "name": "A Press",
            "profile_link": "https://opensiddur.org/profile/a-press",
        }
        book = SourceBook(
            title="The Book",
            url="https://archive.org/details/the_book",
            publisher="A Press",
            pub_place="Izmir",
            date="1852/1853",
            publisher_profile="a-press",
        )
        post = parse_post(
            make_post(coauthors=[POET, press], date_src=("-1000-00-00", "")),
            PostDecisions(source_books={101: book}),
        )
        credits = post_credits(post, self.contributors)
        self.assertNotIn("a-press", [c.slug for c in credits.everyone()])
        for column in post.columns:
            self.assertEqual(source_kind(post, column, credits), "digitized")
            work, cited_post = sourcedesc(
                source_desc(
                    post,
                    column,
                    credits,
                    upstream_commit=COMMIT,
                    upstream_commit_date="2026-12-05",
                )
            ).findall(f"{TEI}bibl")
            self.assertEqual(work.findtext(f"{TEI}title"), "The Book")
            self.assertEqual(work.findtext(f"{TEI}publisher"), "A Press")
            self.assertEqual(work.findtext(f"{TEI}pubPlace"), "Izmir")
            self.assertEqual(work.find(f"{TEI}date").get("from"), "1852")
            self.assertEqual(
                work.findtext(f"{TEI}idno[@type='url']"),
                "https://archive.org/details/the_book",
            )
            self.assertEqual(cited_post.get(XML_ID), POST_BIBL_ID)
        self.assertNotIn("press", author_field(post, post.columns[0]))

    def test_a_decision_gives_the_title_parts_languages(self) -> None:
        from opensiddur.importer.opensiddur_org.tei_builder import titles_by_language

        data = make_post(
            title="[Gebet] Vor der Entbindung | [Prayer] Before the Childbirth"
        )
        self.assertEqual(
            [lang for lang, _ in titles_by_language(parse_post(data))], ["en", "en"]
        )
        decided = parse_post(data, PostDecisions(title_languages={101: ("de", "en")}))
        self.assertEqual(
            [lang for lang, _ in titles_by_language(decided)], ["de", "en"]
        )


class TestSourceDesc(unittest.TestCase):
    def setUp(self) -> None:
        self.contributors = Contributors.load(FIXTURES / "contributors_by_id.json")

    def desc(self, post, column):
        credits = post_credits(post, self.contributors)
        return source_kind(post, column, credits), sourcedesc(
            source_desc(
                post,
                column,
                credits,
                upstream_commit=COMMIT,
                upstream_commit_date="2026-12-05",
            )
        )

    @staticmethod
    def column(post, role):
        return next(c for c in post.columns if c.role == role)

    def test_a_transcription_cites_the_work_and_the_post_apart(self) -> None:
        post = parse_post(
            make_post(coauthors=[PRINT_TRANSCRIBER, POET], date_src=("1939-00-00", ""))
        )
        kind, desc = self.desc(post, self.column(post, "source"))
        self.assertEqual(kind, "digitized")
        work, cited_post = desc.findall(f"{TEI}bibl")
        self.assertEqual(work.get(XML_ID), "project_source_bibl")
        self.assertEqual(work.findtext(f"{TEI}author"), "Yehudah Poet")
        self.assertEqual(work.find(f"{TEI}date").get("when"), "1939")
        self.assertIsNone(work.find(f"{TEI}distributor"))
        self.assertIsNone(work.find(f"{TEI}idno"))
        self.assertEqual(cited_post.get(XML_ID), POST_BIBL_ID)
        self.assertIsNone(cited_post.find(f"{TEI}author"))
        self.assertEqual(
            cited_post.findtext(f"{TEI}idno[@type='opensiddur.org']"), "101"
        )
        self.assertEqual(cited_post.find(f"{TEI}date[@when]").get("when"), "2020-01-01")
        self.assertIsNotNone(cited_post.find(f"{TEI}note[@type='encoding']"))

    def test_an_older_work_with_no_transcriber_is_still_digitised(self) -> None:
        post = parse_post(make_post(coauthors=[POET], date_src=("1800-00-00", "")))
        kind, desc = self.desc(post, self.column(post, "source"))
        self.assertEqual(kind, "digitized")
        self.assertEqual(len(desc.findall(f"{TEI}bibl")), 2)

    def test_a_work_first_published_on_the_site_has_one_bibl(self) -> None:
        post = parse_post(make_post(coauthors=[POET], date_src=("2020-01-01", "")))
        kind, desc = self.desc(post, self.column(post, "source"))
        self.assertEqual(kind, "born-digital")
        (bibl,) = desc.findall(f"{TEI}bibl")
        self.assertEqual(bibl.get(XML_ID), "project_source_bibl")
        self.assertEqual(bibl.findtext(f"{TEI}author"), "Yehudah Poet")
        self.assertEqual(bibl.findtext(f"{TEI}idno[@type='opensiddur.org']"), "101")

    def test_a_translation_for_the_site_is_the_post_and_cites_its_original(
        self,
    ) -> None:
        post = parse_post(
            make_post(coauthors=[TRANSLATOR, POET], date_src=("1100-00-00", ""))
        )
        kind, desc = self.desc(post, self.column(post, "translation"))
        self.assertEqual(kind, "translation")
        translation, original = desc.findall(f"{TEI}bibl")
        self.assertEqual(translation.get(XML_ID), "project_source_bibl")
        self.assertEqual(
            translation.findtext(f"{TEI}respStmt/{TEI}name"), "Rivka Translator"
        )
        # Dated as the translation, posted in 2020, not as the original.
        self.assertEqual(
            translation.find(f"{TEI}date[@when]").get("when"), "2020-01-01"
        )
        self.assertEqual(
            translation.findtext(f"{TEI}idno[@type='opensiddur.org']"), "101"
        )
        self.assertIsNone(original.get(XML_ID))
        self.assertEqual(original.findtext(f"{TEI}author"), "Yehudah Poet")
        self.assertIsNone(original.find(f"{TEI}respStmt"))
        self.assertEqual(original.find(f"{TEI}date").get("when"), "1100")

    def test_a_printed_translation_is_dated_only_by_a_decision(self) -> None:
        data = make_post(
            coauthors=[PRINT_TRANSLATOR, POET], date_src=("1100-00-00", "")
        )
        post = parse_post(data)
        kind, desc = self.desc(post, self.column(post, "translation"))
        self.assertEqual(kind, "printed-translation")
        work, cited_post = desc.findall(f"{TEI}bibl")
        self.assertEqual(work.get(XML_ID), "project_source_bibl")
        self.assertEqual(
            work.findtext(f"{TEI}respStmt/{TEI}name"), "Old Print Translator"
        )
        self.assertIsNone(work.find(f"{TEI}date"))
        self.assertEqual(cited_post.get(XML_ID), POST_BIBL_ID)

        decided = parse_post(
            data, PostDecisions(column_dates={101: {"en": "1899/1900"}})
        )
        _, desc = self.desc(decided, self.column(decided, "translation"))
        date = desc.find(f"{TEI}bibl/{TEI}date")
        self.assertEqual((date.get("from"), date.get("to")), ("1899", "1900"))

    def test_a_column_credits_only_its_own_translator_in_its_bibl(self) -> None:
        post = two_translations(
            (
                "Translation of Rivka Translator (English)",
                "Translation of Old Print Translator (English)",
            )
        )
        first, second = translation_columns(post)
        _, desc = self.desc(post, first)
        self.assertEqual(
            [n.text for n in desc.iter(f"{TEI}name")], ["Rivka Translator"]
        )
        _, desc = self.desc(post, second)
        self.assertEqual(
            [n.text for n in desc.iter(f"{TEI}name")], ["Old Print Translator"]
        )


class TestVariantStability(unittest.TestCase):
    def test_a_held_sibling_does_not_rename_a_column(self) -> None:
        levin = {
            "name": "Sara Levin (translation)",
            "profile_link": "https://opensiddur.org/profile/sara-levin-translation",
        }
        post = parse_post(
            make_post(
                content=three_columns(
                    "Translation (English)", "Rhyming Translation (English)"
                ),
                coauthors=[levin, POET],
            )
        )
        rhyming = next(c for c in post.columns if c.variant)
        every = assign_project_ids(Candidate(post, c) for c in post.columns)
        alone = assign_project_ids([Candidate(post, rhyming)])
        self.assertEqual(every[(101, rhyming.key)], alone[(101, rhyming.key)])


class TestFindingProjects(unittest.TestCase):
    def test_the_incipit_index_leaves_out_a_project_by_its_post_bibl(self) -> None:
        from opensiddur.importer.util.incipit import projects_with_source

        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp)
            (projects / "a").mkdir()
            (projects / "a" / "index.xml").write_text(
                '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><sourceDesc>'
                '<bibl xml:id="project_source_bibl"><title>The work</title></bibl>'
                f'<bibl xml:id="{POST_BIBL_ID}"><idno type="opensiddur.org">1</idno></bibl>'
                "</sourceDesc></teiHeader></TEI>",
                encoding="utf-8",
            )
            self.assertEqual(
                projects_with_source(projects, ["opensiddur.org"]), {projects / "a"}
            )

    def test_a_project_is_found_by_the_post_bibl(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            projects = Path(tmp)
            (projects / "a").mkdir()
            (projects / "a" / "index.xml").write_text(
                '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><sourceDesc>'
                '<bibl xml:id="project_source_bibl"><title>The work</title></bibl>'
                f'<bibl xml:id="{POST_BIBL_ID}"><idno type="opensiddur.org">101</idno></bibl>'
                "</sourceDesc></teiHeader></TEI>",
                encoding="utf-8",
            )
            (projects / "b").mkdir()
            # A post another bibl cites is not the post the project was converted from.
            (projects / "b" / "index.xml").write_text(
                '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><sourceDesc>'
                '<bibl><idno type="opensiddur.org">55</idno></bibl>'
                "</sourceDesc></teiHeader></TEI>",
                encoding="utf-8",
            )
            found = imported_projects(projects)
        self.assertEqual(sorted(found), [101])


class TestFormatOnlyChanges(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        (self.data_dir / "posts").mkdir()
        subprocess.run(["git", "init", "-q", str(self.data_dir)], check=True)
        self.post = make_post(coauthors=[TRANSLATOR, POET])
        self.write(self.post)
        for args in (
            ["add", "-A"],
            [
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "x",
            ],
        ):
            subprocess.run(["git", "-C", str(self.data_dir), *args], check=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write(self, data) -> None:
        (self.data_dir / "posts" / "101.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    def test_new_export_fields_are_not_a_change(self) -> None:
        later = json.loads(json.dumps(self.post))
        later.update(last_updated="2026-12-03", author_id=3, category_terms=[{"id": 1}])
        for number, coauthor in enumerate(later["coauthors"]):
            coauthor["id"] = number
        self.write(later)
        self.assertEqual(substance(self.post), substance(later))
        self.assertTrue(format_only_change(self.data_dir, 101))

    def test_a_changed_title_is_a_change(self) -> None:
        self.write({**self.post, "title": "Another", "last_updated": "2026-12-03"})
        self.assertFalse(format_only_change(self.data_dir, 101))

    def test_the_previous_post_is_read_with_the_decisions(self) -> None:
        # Some posts' rows are found only by a layout decision: read without the decisions,
        # the committed copy would seem to have none. Any decision shows they are applied.
        decisions = PostDecisions(project_titles={101: "decided"})
        self.assertEqual(
            previous_post(self.data_dir, 101, decisions).project_title, "decided"
        )

    def test_a_format_only_change_leaves_a_decision_standing(self) -> None:
        decisions = PostDecisions(colours={101: {"red": "added"}})
        changes = [Change(101, CHANGED), Change(102, CHANGED)]
        mark_stale_overrides(
            changes,
            dataclasses.replace(decisions, colours={101: {}, 102: {}}),
            lambda post_id: post_id == 101,
        )
        self.assertEqual([c.kind for c in changes], [CHANGED, OVERRIDE_STALE])


if __name__ == "__main__":
    unittest.main()
