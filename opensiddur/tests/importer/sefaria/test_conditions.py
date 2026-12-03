import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.sefaria.conditions import (
    ConditionsError,
    condition_xml,
    load_conditions,
)
from opensiddur.importer.util.incipit import words

NS = {"tei": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}


def parse(xml: str) -> etree._Element:
    return etree.fromstring(f'<x xmlns:tei="{NS["tei"]}" xmlns:j="{NS["j"]}">{xml}</x>')


TABLE = """
rubrics:
  - match: "^During the Ten Days of Penitence(,)? add:"
    when: {holiday-aggregate: {aseret-ymei-tshuva: true}}
  - match: "^On Sunday:"
    when: {day-of-week: {hebrew-day: 1}}
  - match: "^\\\\(When the Chazzan repeats"
    when: {recitation: {repetition: true}}
    section: true
labels:
  - label: 'לר"ח:'
    when: {holiday: {rosh-hodesh: true}}
inline:
  - label: 'בעשי"ת'
    when: {holiday-aggregate: {aseret-ymei-tshuva: true}}
replacements:
  - alternative: 'הַשָּׁלוֹם'
    replaces: 'שָׁלוֹם'
directives:
  - "^When the Holy Ark is opened"
leaves:
  - work: w
    leaf: "Morning / Reading of the Torah"
    when: {day-of-week: {hebrew-day: 2}}
    note: "On Mondays:"
texts:
  - work: w
    urn: urn:x-opensiddur:text:prayer:attah_chonantanu
    when: {day-of-week: {hebrew-day: 1}}
"""


def table(text: str = TABLE):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "conditions.yaml"
        path.write_text(text, encoding="utf-8")
        return load_conditions(path)


class TestConditionXml(unittest.TestCase):
    def test_kinds_of_value(self):
        xml = parse(
            condition_xml(
                {
                    "hebrew-date": {"leap-year": True, "month": [7, 13], "day": 3},
                    "meal-context": {"meein-shalosh-food": "wine"},
                }
            )
        )
        (both,) = xml.xpath("j:all", namespaces=NS)
        self.assertEqual(
            both.xpath("tei:fs/@type", namespaces=NS),
            ["opensiddur:hebrew-date", "opensiddur:meal-context"],
        )
        self.assertEqual(
            xml.xpath("//tei:f[@name='leap-year']/tei:binary/@value", namespaces=NS),
            ["true"],
        )
        self.assertEqual(
            xml.xpath("//tei:f[@name='month']/tei:numeric/@max", namespaces=NS), ["13"]
        )
        self.assertEqual(
            xml.xpath("//tei:f[@name='day']/tei:numeric/@value", namespaces=NS), ["3"]
        )
        self.assertEqual(xml.xpath("//tei:symbol/@value", namespaces=NS), ["wine"])

    def test_any_all_none(self):
        xml = parse(
            condition_xml(
                {
                    "none": [
                        {"holiday": {"rosh-hodesh": True}},
                        {"holiday": {"pesah": [3, 8]}},
                    ]
                }
            )
        )
        self.assertEqual(len(xml.xpath("j:none/tei:fs", namespaces=NS)), 2)

    def test_a_malformed_condition_is_an_error(self):
        for bad in (None, {}, {"any": []}, {"holiday": {"x": 1.5}}, {"holiday": []}):
            with self.assertRaises(ConditionsError):
                condition_xml(bad)


class TestTable(unittest.TestCase):
    def test_rubrics_are_found_by_their_english(self):
        conditions = table()
        found = conditions.for_rubric(
            "During the Ten Days  of Penitence,\nadd:".replace("  ", " ")
        )
        self.assertEqual(
            found.when, {"holiday-aggregate": {"aseret-ymei-tshuva": True}}
        )
        self.assertFalse(found.section)
        self.assertTrue(
            conditions.for_rubric(
                "(When the Chazzan repeats the Shemoneh Esrei)"
            ).section
        )
        self.assertIsNone(
            conditions.for_rubric(
                "During the Ten Days of Penitence, continue at the asterisk"
            )
        )

    def test_a_rubric_is_found_whichever_apostrophe_it_prints(self):
        conditions = table(
            'rubrics:\n  - match: "^When eating at your parents\' table"\n'
            "    when: {meal-context: {guest: true}}\n"
            'directives:\n  - "^On Tishah B\'Av"\n'
        )
        self.assertIsNotNone(
            conditions.for_rubric("When eating at your parents’ table, say:")
        )
        self.assertIsNotNone(
            conditions.for_rubric("When eating at your parents' table, say:")
        )
        self.assertTrue(conditions.is_directive("On Tishah B’Av this is omitted"))

    def test_labels_and_inline_alternatives_are_found_by_their_words(self):
        conditions = table()
        self.assertIsNotNone(conditions.for_label('לְר"ח:'))
        self.assertIsNotNone(conditions.for_inline('בעשי"ת הַשָּׁלוֹם'))
        self.assertIsNone(conditions.for_inline("פלוני"))
        self.assertEqual(conditions.replaced("הַשָּׁלוֹם").replaces, ("שלם",))

    def test_labels_whose_skeletons_agree_are_told_apart_by_their_letters(self):
        conditions = table("""
labels:
  - label: 'כ ניסן'
    when: {holiday: {omer: 5}}
  - label: 'כ"ו ניסן'
    when: {holiday: {omer: 11}}
""")
        self.assertEqual(conditions.for_label("כ ניסן").when, {"holiday": {"omer": 5}})
        self.assertEqual(
            conditions.for_label("כ״ו נִיסָן:").when, {"holiday": {"omer": 11}}
        )
        # spelled like neither: not guessed
        self.assertIsNone(conditions.for_label("כי ניסן"))
        # one label of its skeleton is found whatever its spelling
        self.assertIsNotNone(
            table(
                "labels:\n  - label: 'כ\"ו ניסן'\n    when: {holiday: {omer: 11}}\n"
            ).for_label("כו ניסן")
        )

    def test_a_bad_entry_is_an_error(self):
        with self.assertRaises(ConditionsError):
            table("rubrics:\n  - match: '('\n    when: {holiday: {purim: true}}\n")
        with self.assertRaises(ConditionsError):
            table("labels:\n  - label: ''\n    when: {holiday: {purim: true}}\n")


class TestHowFarARubricGoverns(unittest.TestCase):
    def test_until_through_and_instead_of_previous(self):
        conditions = table("""
definitions:
  said: &said {override: {omit-tahanun: false}}
rubrics:
  - match: "^Tachanun is also omitted"
    when: *said
    until: "^The Chazzan recites the following Kaddish"
  - match: "^\\\\(When the Chazzan repeats"
    when: {recitation: {repetition: true}}
    through: "בָּרוּךְ אֵל הַהוֹדָאוֹת"
  - match: "^A woman says:"
    when: {person: {gender: female}}
    instead_of_previous: true
""")
        tachanun = conditions.for_rubric(
            "Tachanun is also omitted in the presence of a bridegroom"
        )
        self.assertEqual(
            tachanun.when, {"override": {"omit-tahanun": False}}
        )  # the anchor is resolved
        self.assertTrue(tachanun.section)  # until implies a section
        self.assertTrue(
            tachanun.until.search("The Chazzan recites the following Kaddish")
        )
        self.assertEqual(
            conditions.for_rubric("(When the Chazzan repeats it)").through,
            tuple(words("ברוך אל ההודאות")),
        )
        self.assertTrue(conditions.for_rubric("A woman says:").instead_of_previous)
        self.assertFalse(tachanun.instead_of_previous)

    def test_a_rubric_for_some_leaves_is_matched_only_in_them_before_the_rest(self):
        conditions = table("""
rubrics:
  - match: "^On Shabbos and Yom Tov say:"
    leaves: ["Haftarah"]
    when: {holiday-aggregate: {shabbat: true}}
  - match: "^On Shabbos and Yom Tov say:"
    when: {holiday-aggregate: {yom-tov: true}}
""")
        rubric = "On Shabbos and Yom Tov say:"
        self.assertEqual(
            conditions.for_rubric(rubric).when, {"holiday-aggregate": {"yom-tov": True}}
        )
        self.assertEqual(
            conditions.in_leaf("Grace").for_rubric(rubric).when,
            {"holiday-aggregate": {"yom-tov": True}},
        )
        self.assertEqual(
            conditions.in_leaf("Haftarah").for_rubric(rubric).when,
            {"holiday-aggregate": {"shabbat": True}},
        )
        # ... wherever the table lists it
        reordered = table("""
rubrics:
  - match: "^On Shabbos and Yom Tov say:"
    when: {holiday-aggregate: {yom-tov: true}}
  - match: "^On Shabbos and Yom Tov say:"
    leaves: ["Haftarah"]
    when: {holiday-aggregate: {shabbat: true}}
""")
        self.assertEqual(
            reordered.in_leaf("Haftarah").for_rubric(rubric).when,
            {"holiday-aggregate": {"shabbat": True}},
        )
        self.assertEqual(
            reordered.for_rubric(rubric).when, {"holiday-aggregate": {"yom-tov": True}}
        )

    def test_a_translation_is_found_by_its_hebrew(self):
        conditions = table(
            "translations:\n  - hebrew: 'בָּרוּךְ אַתָּה יְהֹוָה הַמֶּלֶךְ הַקָּדוֹשׁ'\n"
            "    english: 'Blessed are You, the Holy King.'\n    note: 'Ours.'\n"
        )
        found = conditions.translation("ברוך אתה יהוה המלך הקדוש:")
        self.assertEqual(
            (found.english, found.note), ("Blessed are You, the Holy King.", "Ours.")
        )
        self.assertIsNone(conditions.translation("ברוך אתה יהוה"))
        with self.assertRaises(ConditionsError):
            table("translations:\n  - hebrew: 'אָמֵן'\n    english: 'Amen'\n")


class TestDirectivesAndLeaves(unittest.TestCase):
    def test_reviewed_directives_are_known(self):
        conditions = table()
        self.assertTrue(
            conditions.is_directive(
                "When the Holy Ark is opened, the following is said:"
            )
        )
        self.assertFalse(conditions.is_directive("On Sunday:"))

    def test_a_leaf_gate_is_found_by_its_work_and_leaf(self):
        gate = table().leaf_gate("w", "Morning / Reading of the Torah")
        self.assertEqual(
            (gate.when, gate.note), ({"day-of-week": {"hebrew-day": 2}}, "On Mondays:")
        )
        self.assertIsNone(table().leaf_gate("other", "Morning / Reading of the Torah"))

    def test_a_text_gate_is_found_by_its_work_and_urn(self):
        gates = table().text_gates("w")
        self.assertEqual(
            gates["urn:x-opensiddur:text:prayer:attah_chonantanu"].when,
            {"day-of-week": {"hebrew-day": 1}},
        )
        self.assertEqual(table().text_gates("other"), {})

    def test_a_text_gate_may_hold_only_in_some_places(self):
        conditions = table(
            TABLE
            + """  - work: w
    urn: urn:x-opensiddur:text:prayer:hamevarekh
    places: [urn:x-opensiddur:text:siddur:arvit/shalom]
    when: {holiday-aggregate: {aseret-ymei-tshuva: false}}
"""
        )
        self.assertNotIn(
            "urn:x-opensiddur:text:prayer:hamevarekh", conditions.text_gates("w")
        )
        here = conditions.text_gates("w", "urn:x-opensiddur:text:siddur:arvit/shalom")
        self.assertEqual(
            here["urn:x-opensiddur:text:prayer:hamevarekh"].when,
            {"holiday-aggregate": {"aseret-ymei-tshuva": False}},
        )
        self.assertIn("urn:x-opensiddur:text:prayer:attah_chonantanu", here)

    def test_a_replacement_with_a_condition_may_replace_nothing(self):
        (found,) = table(
            "replacements:\n  - alternative: 'עֹשֶׂה הַשָּׁלוֹם'\n"
            "    when: {holiday-aggregate: {aseret-ymei-tshuva: true}}\n"
        ).replacements
        self.assertEqual(
            (found.replaces, found.when),
            ((), {"holiday-aggregate": {"aseret-ymei-tshuva": True}}),
        )

    def test_a_label_may_stay_an_instruction(self):
        found = table(
            "labels:\n  - label: 'מדלגין'\n    when: {hallel: {full: true}}\n    instruction: true\n"
        ).for_label("מדלגין")
        self.assertTrue(found.instruction)

    def test_a_rubric_may_say_how_many_texts_it_governs(self):
        found = table(
            "rubrics:\n  - match: '^The following five'\n    when: {holiday: {purim: true}}\n"
            "    count: 5\n"
        ).for_rubric("The following five prayers")
        self.assertEqual((found.count, found.section), (5, False))

    def test_an_insertion_is_found_in_its_leaf_and_text(self):
        conditions = table("""insertions:
  - leaf: L
    urn: urn:x-opensiddur:text:prayer:x
    after: "לְאוֹת וְלִבְרִית:"
    after_en: "for a sign and a covenant."
    hebrew: "וְרָאשֵׁי חֳדָשִׁים"
    english: "and New Moons"
    when: {holiday: {rosh-hodesh: true}}
    note: "Added by the editors."
""")
        (found,) = conditions.in_leaf("L").insertions_for(
            "urn:x-opensiddur:text:prayer:x"
        )
        self.assertEqual(
            (found.hebrew, found.english), ("וְרָאשֵׁי חֳדָשִׁים", "and New Moons")
        )
        self.assertEqual(
            conditions.in_leaf("M").insertions_for("urn:x-opensiddur:text:prayer:x"), ()
        )
        self.assertEqual(
            conditions.in_leaf("L").insertions_for("urn:x-opensiddur:text:prayer:y"), ()
        )

    def test_malformed_entries_are_errors(self):
        for bad in (
            "directives: ['(']\n",
            "leaves:\n  - leaf: x\n    when: {holiday: {purim: true}}\n",
            "leaves:\n  - work: w\n    leaf: x\n",
            "texts:\n  - work: w\n    when: {holiday: {purim: true}}\n",
            "texts:\n  - work: w\n    urn: x\n",
            "rubrics:\n  - match: x\n    when: {holiday: {purim: true}}\n    until: '('\n",
            "insertions:\n  - leaf: L\n    urn: u\n    after: a\n    hebrew: h\n    english: e\n"
            "    note: n\n    when: {holiday: {purim: true}}\n",
        ):
            with self.assertRaises(ConditionsError, msg=bad):
                table(bad)


if __name__ == "__main__":
    unittest.main()


class TestNewTables(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "conditions.yaml"
            path.write_text(text, encoding="utf-8")
            return load_conditions(path)

    def test_a_navigation_rubric_takes_no_note(self):
        table = self.load(
            "rubrics:\n  - match: '^continue at the asterisk'\n    when: {holiday: {rosh-hodesh: true}}\n"
            "    navigation: true\n  - match: '^On Sunday:'\n    when: {day-of-week: {hebrew-day: 1}}\n"
        )
        self.assertTrue(
            table.for_rubric("continue at the asterisk (*) below").navigation
        )
        self.assertFalse(table.for_rubric("On Sunday:").navigation)

    def test_entries_are_labels(self):
        table = self.load(
            "rubrics:\n  - match: '^(On Rosh Chodesh add|Add on the new moon):'\n"
            "    when: {holiday: {rosh-hodesh: true}}\n"
            "  - match: '^On the new month say:'\n    when: {holiday: {rosh-hodesh: true}}\n"
        )
        first = table.for_rubric("On Rosh Chodesh add:")
        self.assertTrue(first.same_entry(table.for_rubric("Add on the new moon:")))
        self.assertFalse(first.same_entry(table.for_rubric("On the new month say:")))
        self.assertEqual(first.when, table.for_rubric("On the new month say:").when)

    def test_paratext_rubrics_are_reviewed_and_need_a_condition(self):
        table = self.load(
            "paratext:\n  when: {paratext: {include: true}}\n  rubrics: ['^Even though the kohanim']\n"
        )
        self.assertTrue(table.is_paratext("Even though the kohanim are commanded"))
        self.assertTrue(table.is_directive("Even though the kohanim are commanded"))
        self.assertFalse(table.is_paratext("On Sunday:"))
        self.assertEqual(table.paratext_when, {"paratext": {"include": True}})
        with self.assertRaisesRegex(ConditionsError, "paratext: a condition"):
            self.load("paratext:\n  rubrics: ['^Even though']\n")

    INSIDE = (
        "inside:\n  - work: w\n    leaf: 'A / Kohanim'\n    into: 'A / Musaf'\n"
        "    when: {practice: {birkat-kohanim: true}}\n    parts:\n"
        "      - place: a/kohanim/avodah\n        rubric: '^The Kohanim advance'\n"
        "        instead_of: urn:x-opensiddur:text:prayer:b\n        otherwise_note: 'Otherwise:'\n"
        "      - opens: '^The following prayer'\n        after: urn:x-opensiddur:text:prayer:c\n"
        "        note: 'When the Kohanim bless:'\n"
    )

    def test_a_leaf_said_inside_another_is_found_from_either_leaf(self):
        table = self.load(self.INSIDE)
        entry = table.inside_leaf("w", "A / Kohanim")
        self.assertEqual(
            (entry.into, entry.when),
            ("A / Musaf", {"practice": {"birkat-kohanim": True}}),
        )
        self.assertEqual(table.inside_into("w", "A / Musaf"), [entry])
        self.assertEqual(table.inside_into("w", "A / Kohanim"), [])
        self.assertIsNone(table.inside_leaf("other", "A / Kohanim"))
        first, second = entry.parts
        self.assertEqual(
            (first.place, first.instead_of, first.otherwise_note),
            ("a/kohanim/avodah", "urn:x-opensiddur:text:prayer:b", "Otherwise:"),
        )
        self.assertIsNone(first.opens)
        self.assertTrue(first.rubric.search("The Kohanim advance to the Ark"))
        self.assertEqual(
            (second.place, second.after, second.note),
            (None, "urn:x-opensiddur:text:prayer:c", "When the Kohanim bless:"),
        )
        self.assertTrue(second.opens.search("The following prayer is said"))
        self.assertEqual(table.named_leaves(), {"A / Kohanim", "A / Musaf"})

    def test_malformed_inside_entries_are_errors(self):
        with self.assertRaisesRegex(ConditionsError, "either a rubric or a text"):
            self.load(
                self.INSIDE.replace("        rubric: '^The Kohanim advance'\n", "")
            )
        with self.assertRaisesRegex(ConditionsError, "the rubric that opens it"):
            self.load(
                self.INSIDE.replace(
                    "      - opens: '^The following prayer'\n", "      - note: x\n"
                )
            )
        with self.assertRaisesRegex(
            ConditionsError, "exactly one part takes the leaf's own place"
        ):
            self.load(
                self.INSIDE.replace(
                    "      - opens:", "      - place: a/other\n        opens:"
                )
            )

    def test_kept_asterisks(self):
        table = self.load("kept_asterisks: ['footnote-marker']\n")
        self.assertTrue(
            table.keeps_asterisk('<tei:note n="*" class="footnote-marker">')
        )
        self.assertFalse(table.keeps_asterisk("*Blessed are You"))
        self.assertFalse(self.load("").keeps_asterisk("anything *"))


class TestTextsSaidAtARubric(unittest.TestCase):
    TABLE = """
rubrics:
  - match: "^\\\\(On Fast Days, the Chazzan says"
    when: {recitation: {repetition: true}}
    says: [urn:x-opensiddur:text:prayer:amidah/aneinu/opening, urn:x-opensiddur:text:prayer:amidah/aneinu/seal]
  - match: "^Continue: .for You hear the prayers"
    when: {recitation: {repetition: true}}
    moved: true
"""

    def test_a_rubric_names_the_texts_said_where_it_stands(self):
        conditions = table(self.TABLE)
        says = conditions.for_rubric("(On Fast Days, the Chazzan says “Answer us”)")
        self.assertEqual(
            says.says,
            (
                "urn:x-opensiddur:text:prayer:amidah/aneinu/opening",
                "urn:x-opensiddur:text:prayer:amidah/aneinu/seal",
            ),
        )
        self.assertEqual(conditions.said_texts(), set(says.says))

    def test_a_moved_rubric_is_a_navigation_rubric(self):
        moved = table(self.TABLE).for_rubric(
            "Continue: “for You hear the prayers.” The Chazzan, however, concludes:"
        )
        self.assertTrue(moved.moved)
        self.assertTrue(moved.navigation)

    def test_a_rubric_that_says_texts_governs_nothing_else(self):
        with self.assertRaises(ConditionsError):
            table(self.TABLE.replace("    says:", "    section: true\n    says:", 1))
        with self.assertRaises(ConditionsError):
            table(
                self.TABLE.replace(
                    "[urn:x-opensiddur:text:prayer:amidah/aneinu/opening, ", "[aneinu, "
                )
            )
