"""Languages by function words: title parts, mislabelled columns, front matter. Synthetic
posts only."""

import json
import unittest

from opensiddur.importer.opensiddur_org.language_guess import candidates, guess_latin
from opensiddur.importer.opensiddur_org.parse_post import clean_text, parse_post
from opensiddur.importer.opensiddur_org.tei_builder import (
    title_for,
    title_language,
    title_markup,
    titles_by_language,
)
from opensiddur.tests.importer.opensiddur_org.support import cell, make_post, table
from opensiddur.tests.importer.opensiddur_org.test_tei_builder import NS, build, tree

GERMAN_HEBREW = candidates(["heb", "deu"])


def with_languages(data: dict, *codes: str) -> dict:
    data["custom_fields"]["languages_meta"] = [
        json.dumps([{"name": code, "code": code} for code in codes])
    ]
    return data


class TestGuessLatin(unittest.TestCase):
    def test_candidates(self):
        self.assertEqual(
            candidates(["heb", "deu", "lad", "he-Latn", "fr"]),
            {"en": "en", "de": "de", "lad": "lad-Latn", "fr": "fr"},
        )

    def test_the_language_whose_words_are_used(self):
        self.assertEqual(
            guess_latin("Am Tage vor dem neuen Jahre", GERMAN_HEBREW), "de"
        )
        self.assertEqual(guess_latin("A Prayer for the New Year", GERMAN_HEBREW), "en")
        self.assertEqual(
            guess_latin("Méditation pour le dimanche", candidates(["fra"])), "fr"
        )

    def test_only_the_posts_languages(self):
        # Spanish words, but the post is in German and Hebrew: no guess.
        self.assertIsNone(guess_latin("Oración de los maestros", GERMAN_HEBREW))

    def test_a_tie_or_too_few_words_is_no_guess(self):
        self.assertIsNone(guess_latin("Gebet", GERMAN_HEBREW))
        self.assertIsNone(guess_latin("in en to", candidates(["deu", "nld", "pol"])))
        self.assertIsNone(
            guess_latin("der Tag", GERMAN_HEBREW, minimum=5),
        )

    def test_decomposed_text(self):
        # The importer stores text decomposed (NFKD): "für" is "fu" + U+0308 + "r".
        self.assertEqual(
            guess_latin(clean_text("Gebet für Kranke"), GERMAN_HEBREW), "de"
        )
        self.assertEqual(
            guess_latin(
                clean_text("Az uralkodóház és a hazáért"),
                candidates(["hun", "ita", "pol"]),
            ),
            "hu",
        )

    def test_a_tag_in_latin_letters(self):
        self.assertEqual(candidates(["de-Hebr", "ro-Cyrl"])["de"], "de")
        self.assertEqual(candidates(["de-Hebr", "ro-Cyrl"])["ro"], "ro")


class TestTitleLanguage(unittest.TestCase):
    def test_parts(self):
        cases = {
            "Gebet beim Abscheiden des Teiges (חלה)": "de",
            "Tkhine for Shabbat Mevorkhim Rosh Ḥodesh Adar א": "en",
            "שִׁיר הַשִּׁירִים (Song)": "he",
            "Gebet im Monate Elul": "de",
            "A Song": "en",
            "يَا حَنُكَّة": "und-Arab",
            "An einem Fasttage (תענית)": "de",
            # The words outside brackets decide; the Ladino in them does not.
            "Psalms 150 in Ladino (Estampado por Ǧ. Griffit)": "en",
            "Prayer for Non-Binary People's Day (Gebet zum Tag der Vielfalt), by Rabbi"
            " Lior": "en",
        }
        for title, lang in cases.items():
            with self.subTest(title=title):
                self.assertEqual(title_language(title, GERMAN_HEBREW), lang)

    def test_transliterations_need_two_words(self):
        languages = candidates(["heb", "deu", "spa", "hun", "fra", "eng"])
        for title in (
            "Ein Keloheinu",
            "El Male Rachamim",
            "Az Yashir",
            "Et Sha'arei Ratzon",
        ):
            with self.subTest(title=title):
                self.assertEqual(title_language(title, languages, minimum=2), "en")
        self.assertEqual(
            title_language("Gebet für den Kaiser", languages, minimum=2), "de"
        )

    def test_hebrew_letters_spelled_the_yiddish_or_ladino_way(self):
        yiddish = frozenset({"yi"})
        cases = {
            ("יאָרצײַט", yiddish): "yi",
            ("זאָג ניט קײן מאָל", yiddish): "yi",
            ("תחנה שערי דמעות", yiddish): "he",
            ("שִׁירָה", yiddish): "he",
            ("זאָג ניט קײן מאָל", frozenset({"he", "en"})): "he",
            ("איל דייו דישﬞו קי בואינו אירה", frozenset({"lad"})): "lad",
            ("הָא לַחְמָא עַנְיָא", frozenset({"lad"})): "he",
        }
        for (title, langs), lang in cases.items():
            with self.subTest(title=title):
                self.assertEqual(
                    title_language(title, GERMAN_HEBREW, hebrew_script=langs), lang
                )
        self.assertEqual(
            title_markup(
                "Yortsayt (יאָרצײַט)", "en", GERMAN_HEBREW, hebrew_script=yiddish
            ),
            'Yortsayt (<tei:seg xml:lang="yi">יאָרצײַט</tei:seg>)',
        )

    def test_markup_runs_keep_marks_numbers_and_geresh(self):
        self.assertEqual(
            title_markup(clean_text("שִׁירָה (Ḳiddush Psalm 92)"), "he", GERMAN_HEBREW),
            clean_text('שִׁירָה (<tei:seg xml:lang="en">Ḳiddush Psalm 92</tei:seg>)'),
        )
        self.assertEqual(
            title_markup("Prayer to ה׳", "en", GERMAN_HEBREW),
            'Prayer to <tei:seg xml:lang="he">ה׳</tei:seg>',
        )

    def test_markup_names_the_other_script(self):
        self.assertEqual(
            title_markup("Gebet beim Abscheiden des Teiges (חלה)", "de", GERMAN_HEBREW),
            'Gebet beim Abscheiden des Teiges (<tei:seg xml:lang="he">חלה</tei:seg>)',
        )
        self.assertEqual(
            title_markup("שִׁירָה (A Song, Again)", "he", GERMAN_HEBREW),
            'שִׁירָה (<tei:seg xml:lang="en">A Song, Again</tei:seg>)',
        )
        self.assertEqual(title_markup("A Song", "en", GERMAN_HEBREW), "A Song")

    def test_a_project_keeps_its_title_by_script(self):
        post = parse_post(
            with_languages(
                make_post(title="Gebet beim Abscheiden des Teiges (חלה)"), "heb", "deu"
            )
        )
        self.assertEqual([lang for lang, _ in titles_by_language(post)], ["de"])
        title = "Gebet beim Abscheiden des Teiges (חלה)"
        self.assertEqual(title_for(post, "de"), title)
        # No part is Hebrew; the Hebrew project keeps the part with Hebrew letters.
        self.assertEqual(title_for(post, "he"), title)
        # By the script rule a part with a Hebrew letter is no French project's title.
        self.assertEqual(title_for(post, "fr"), "")
        self.assertEqual(title_for(post, "he-Latn"), "")

    def test_header_and_head(self):
        post, projects = build(
            with_languages(
                make_post(title="שִׁירָה | Am Tage des Liedes (שיר)"), "heb", "eng", "deu"
            ),
        )
        index = tree(projects["en"].files["index"])
        titles = index.findall(".//tei:titleStmt/tei:title", NS)
        self.assertEqual(
            [
                (t.get("type"), t.get("{http://www.w3.org/XML/1998/namespace}lang"))
                for t in titles
            ],
            # No part is English: the main title is the first, as before.
            [("main", "he"), ("alt", "de")],
        )
        self.assertEqual(
            titles[1]
            .find("tei:seg", NS)
            .get("{http://www.w3.org/XML/1998/namespace}lang"),
            "he",
        )


GERMAN_ROWS = [
    [
        cell("heb-Hebr", "liturgy", "שִׁירָה לְךָ"),
        cell(
            "eng-Latn",
            "english",
            "Ich will dir singen, und ich will dein Lob in der Gemeinde mit dem Volk"
            " auf den Höhen verkünden, denn du bist es, der uns von dem Feind erlöst",
        ),
    ]
]


class TestColumnByWords(unittest.TestCase):
    def post(self, *codes: str) -> dict:
        content = table(["Source (Hebrew)", "Translation (English)"], GERMAN_ROWS)
        return with_languages(make_post(content=content), *codes)

    def test_an_undeclared_label_gives_way_to_a_declared_language(self):
        post = parse_post(self.post("heb", "deu"))
        column = post.columns[1]
        self.assertEqual(column.lang, "de")
        self.assertIn("words are de", column.mismatch)
        self.assertEqual(post.rows[0].cells[1].lang, "de")

    def test_a_declared_label_stays(self):
        self.assertEqual(
            parse_post(self.post("heb", "deu", "eng")).columns[1].lang, "en"
        )

    def test_only_a_language_with_function_words_is_relabelled(self):
        # Romanized Ugaritic is declared but has no word list; Hebrew has none either. English
        # words in either column (a gloss, a rubric) never make it English.
        english = "the and of to is that for with be his this are you not as on our we by from"
        for code, lang_attr in (("uga", "uga-Latn"), ("heb", "heb-Hebr")):
            with self.subTest(code=code):
                content = table(
                    ["Source (Hebrew)", f"Translation ({code})"],
                    [
                        [
                            cell("heb-Hebr", "liturgy", "שִׁירָה"),
                            cell(lang_attr, "x", english),
                        ]
                    ],
                )
                post = parse_post(
                    with_languages(make_post(content=content), code, "eng")
                )
                self.assertEqual(post.columns[1].mismatch, "")

    def test_no_declared_language_to_give_way_to(self):
        self.assertEqual(parse_post(self.post("heb")).columns[1].lang, "en")


class TestFrontMatter(unittest.TestCase):
    def test_english_words_in_a_german_project(self):
        content = (
            "<p>This is a German translation of the song, and it was published in the"
            " year of the war by the community for the use of its members.</p><hr />"
            + table(
                ["Source (Hebrew)", "Translation (German)"],
                [
                    [
                        cell("heb-Hebr", "liturgy", "שִׁירָה"),
                        cell("deu-Latn", "german", "Lied"),
                    ]
                ],
            )
        )
        _, projects = build(
            with_languages(make_post(content=content), "heb", "deu"),
            with_front=True,
        )
        div = tree(projects["de"].files["index"]).find(".//tei:front/tei:div", NS)
        self.assertEqual(div.get("{http://www.w3.org/XML/1998/namespace}lang"), "en")
        hebrew = tree(projects["he"].files["index"]).find(".//tei:front/tei:div", NS)
        self.assertEqual(hebrew.get("{http://www.w3.org/XML/1998/namespace}lang"), "en")

    def test_german_words_in_the_german_project_are_not_relabelled(self):
        content = (
            "<p>Dies ist eine Übersetzung des Liedes, die in dem Jahr des Krieges von der"
            " Gemeinde für den Gebrauch ihrer Mitglieder herausgegeben wurde.</p><hr />"
            + table(
                ["Source (Hebrew)", "Translation (German)"],
                [
                    [
                        cell("heb-Hebr", "liturgy", "שִׁירָה"),
                        cell("deu-Latn", "german", "Lied"),
                    ]
                ],
            )
        )
        _, projects = build(
            with_languages(make_post(content=content), "heb", "deu"), with_front=True
        )
        div = tree(projects["de"].files["index"]).find(".//tei:front/tei:div", NS)
        self.assertIsNone(div.get("{http://www.w3.org/XML/1998/namespace}lang"))


if __name__ == "__main__":
    unittest.main()
