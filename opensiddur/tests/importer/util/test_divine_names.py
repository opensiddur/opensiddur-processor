"""The shared divine-name marker and its check (issue #391). Synthetic documents only."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from lxml import etree

from opensiddur.importer.util.divine_names import (
    DIVINE_NAME,
    Pattern,
    check,
    english_spans,
    hebrew_spans,
    main,
    mark_divine_names,
    normalize_marks,
    unwrap_pronouns,
)

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"


def document(body: str, lang: str = "he") -> etree._Element:
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}" xml:lang="{lang}">'
        "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>אֱלֹהִים</tei:title>"
        "</tei:titleStmt></tei:fileDesc></tei:teiHeader>"
        f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )


def body_xml(root) -> str:
    body = root.find(f".//{{{TEI}}}body")
    xml = etree.tostring(body, encoding="unicode")
    return xml[xml.index(">") + 1 : xml.rindex("<")]


def names(text: str, **kwargs) -> list[tuple[str, str | None]]:
    return [(text[s.start : s.end], s.type) for s in hebrew_spans(text, **kwargs)]


def english(text: str) -> list[tuple[str, str | None]]:
    return [(text[s.start : s.end], s.type) for s in english_spans(text)]


class TestHebrewNames(unittest.TestCase):
    def test_tetragrammaton_spellings_are_untyped(self):
        self.assertEqual(names("יְהוָה"), [("יְהוָה", None)])
        self.assertEqual(names("יְיָ"), [("יְיָ", None)])
        self.assertEqual(names("ייי"), [("ייי", None)])

    def test_prefix_stays_outside(self):
        self.assertEqual(names("לַייָ"), [("ייָ", None)])
        self.assertEqual(names("וּמֵיְיָ"), [("יְיָ", None)])
        self.assertEqual(names("שֶׁיְיָ"), [("יְיָ", None)])
        self.assertEqual(names("וֵאלֹהֵי"), [("אלֹהֵי", None)])
        self.assertEqual(names("לַאדֹנָי"), [("אדֹנָי", None)])
        self.assertEqual(names("ליי"), [("יי", None)])
        self.assertEqual(names("ביי"), [("יי", None)])
        self.assertEqual(names("בַּייָ"), [("ייָ", None)])

    def test_elohim_forms(self):
        for word in ("אֱלֹהִים", "אֱלֹהֵינוּ", "אֱלֹהָיו", "אֱלֹהַי", "אֱלָהָא", "הָאֱלֹהִים"):
            with self.subTest(word=word):
                self.assertEqual(len(names(word)), 1)
        self.assertEqual(names("הָאֱלֹהִים"), [("אֱלֹהִים", None)])

    def test_not_elohim(self):
        # "these", "to her", "to them", divinity
        for word in ("אֵלֶּה", "הָאֵלֶּה", "אֵלֶיהָ", "אֲלֵיהֶם", "אֱלֹהוּת"):
            with self.subTest(word=word):
                self.assertEqual(names(word), [])

    def test_el_needs_tsere(self):
        self.assertEqual(names("הָאֵל הַגָּדוֹל"), [("אֵל", None)])
        self.assertEqual(names("אֵלִי"), [("אֵלִי", None)])
        self.assertEqual(names("אֶל"), [])
        self.assertEqual(names("אֵלַי"), [])
        self.assertEqual(names("אל"), [])

    def test_adonai_needs_qamats(self):
        self.assertEqual(names("אֲדֹנָי"), [("אֲדֹנָי", None)])
        self.assertEqual(names("אֲדֹנִי"), [])
        self.assertEqual(names("אֲדֹנַי"), [])

    def test_shaddai_needs_shin_and_dagesh(self):
        self.assertEqual(names("שַׁדַּי"), [("שַׁדַּי", None)])
        self.assertEqual(names("שָׂדַי"), [])

    def test_eloah(self):
        self.assertEqual(names("אֱלוֹהַּ"), [("אֱלוֹהַּ", None)])
        self.assertEqual(names("אֱלָהּ"), [("אֱלָהּ", None)])

    def test_yah(self):
        self.assertEqual(names("הַלְלוּיָהּ"), [("יָהּ", None)])
        self.assertEqual(names("הללויה"), [("יה", None)])
        self.assertEqual(names("בְּיָהּ"), [("יָהּ", None)])
        self.assertEqual(names("לֵיהּ"), [])

    def test_tzevaot_only_after_a_name(self):
        self.assertEqual(names("יְיָ צְבָאוֹת"), [("יְיָ", None), ("צְבָאוֹת", None)])
        self.assertEqual(names("אֱלֹהֵי־צְבָאוֹת"), [("אֱלֹהֵי", None), ("צְבָאוֹת", None)])
        self.assertEqual(names("שַׂר צְבָאוֹת"), [])
        self.assertEqual(names("צְבָאוֹת"), [])
        self.assertEqual(names("צְבָאוֹת", previous_is_name=True), [("צְבָאוֹת", None)])

    def test_circumlocutions(self):
        c = "circumlocution"
        self.assertEqual(names("אֱלֹקֵינוּ"), [("אֱלֹקֵינוּ", c)])
        self.assertEqual(names("אֱ-לֹהֵינוּ"), [("אֱ-לֹהֵינוּ", c)])
        self.assertEqual(names("וֵא-לֹהֵי"), [("א-לֹהֵי", c)])
        self.assertEqual(names("יקוק"), [("יקוק", c)])
        self.assertEqual(names("בָּרוּךְ אַתָּה ה׳"), [("ה׳", c)])
        self.assertEqual(names("הוֹדוּ לַה׳"), [("ה׳", c)])
        self.assertEqual(names("ד׳"), [("ד׳", c)])

    def test_abbreviation_that_is_a_number(self):
        self.assertEqual(names("יוֹם ה׳"), [])
        self.assertEqual(names("ד׳ כּוֹסוֹת"), [])
        self.assertEqual(names("כדי להשלים ד' פרשיות בכל יום"), [])

    def test_ranges_and_masorah_counts_are_numbers(self):
        self.assertEqual(names("נבואת יונה כולה (א'-ד'), ומיכה (א'-ה')"), [])
        self.assertEqual(names("וראו לעיל פסוקים ה', ט\"ו"), [])
        self.assertEqual(names("מ\"ק-א=<ה' מל> מ\"ק-ש1 <ד' דג'> [ה' רב']"), [])
        self.assertEqual(
            names("ה' ה' אֵל רַחוּם"), [("ה'", "circumlocution")] * 2 + [("אֵל", None)]
        )

    def test_a_letter_named_in_a_note_on_pointing(self):
        self.assertEqual(names("געיה בה' החלומה"), [])
        self.assertEqual(names("ונמסר על ה'>"), [])
        self.assertEqual(names("אשר יבחר ה' (בלי"), [("ה'", "circumlocution")])

    def test_other_gods_and_judges(self):
        self.assertEqual(names("וּמִתְפַּלְּלִים אֶל אֵל לֹא יוֹשִׁיעַ"), [])
        self.assertEqual(
            names("אֱלֹהִים נִצָּב בַּעֲדַת אֵל בְּקֶרֶב אֱלֹהִים יִשְׁפֹּט"),
            [("אֱלֹהִים", None), ("אֵל", None)],
        )
        self.assertEqual(names("אֲנִי אָמַרְתִּי אֱלֹהִים אַתֶּם"), [])

    def test_a_letter_named_in_a_note_is_not_a_name(self):
        self.assertEqual(names("ה׳ רבתי, והוא מלה לעצמה"), [])
        self.assertEqual(names("ד׳ רבתי"), [])
        self.assertEqual(
            names("ה׳ אלהינו"), [("ה׳", "circumlocution"), ("אלהינו", None)]
        )

    def test_hyphen_between_words_is_a_separator(self):
        self.assertEqual(names("הַלְלוּ-יָהּ"), [("יָהּ", None)])
        self.assertEqual(names("ק-מ"), [])

    def test_other_gods_are_excepted(self):
        self.assertEqual(names("אֱלֹהִים אֲחֵרִים"), [])
        self.assertEqual(names("לֵאלֹהִים אֲחֵרִים"), [])
        self.assertEqual(names("כִּי כָּל אֱלֹהֵי הָעַמִּים"), [])
        self.assertEqual(names("עַל כָּל אֱלֹהִים"), [])
        self.assertEqual(names("אֵל זָר"), [])

    def test_extra_exceptions(self):
        text = "וְהִגִּישׁוֹ אֲדֹנָיו אֶל הָאֱלֹהִים"
        self.assertEqual(len(names(text)), 1)
        self.assertEqual(names(text, exceptions=["אל *האלהים*"]), [])

    def test_epithets(self):
        self.assertEqual(names("הַקָּדוֹשׁ בָּרוּךְ הוּא"), [("הַקָּדוֹשׁ בָּרוּךְ הוּא", None)])
        self.assertEqual(names("וְהַקָּדוֹשׁ בָּרוּךְ הוּא"), [("הַקָּדוֹשׁ בָּרוּךְ הוּא", None)])
        self.assertEqual(names("בָּרוּךְ הַמָּקוֹם"), [("הַמָּקוֹם", None)])
        self.assertEqual(names("הַמָּקוֹם הַזֶּה"), [])


class TestAcronyms(unittest.TestCase):
    def test_hyphen_after_an_acronym_is_not_a_name(self):
        # מ"ק-ל: the Masorah of manuscript ל, not the substitute ק-ל.
        self.assertEqual(names('וכן הוא במ"ק-ל (!)'), [])
        self.assertEqual(
            names("אֱ-לֹהֵינוּ ק-ל"),
            [("אֱ-לֹהֵינוּ", "circumlocution"), ("ק-ל", "circumlocution")],
        )

    def test_a_letter_of_an_acronym_is_not_a_name(self):
        self.assertEqual(names("בָּא״י אֱלֹהֵינוּ"), [("אֱלֹהֵינוּ", None)])
        self.assertEqual(names("בָּ״אַ״יְ"), [])
        self.assertEqual(names('בא"י'), [])
        self.assertEqual(names("ב״ה יי"), [("יי", None)])

    def test_an_acronym_that_is_a_whole_epithet(self):
        self.assertEqual(names("הקב״ה"), [("הקב״ה", None)])
        self.assertEqual(names('הקב"ה'), [('הקב"ה', None)])
        self.assertEqual(names("רבש״ע"), [("רבש״ע", None)])
        self.assertEqual(names("שֶׁהקב״ה"), [("הקב״ה", None)])
        self.assertEqual(names("וְרבש״ע יי"), [("רבש״ע", None), ("יי", None)])

    def test_a_quotation_mark_is_not_an_acronym(self):
        self.assertEqual(names('אמר "יְיָ"'), [("יְיָ", None)])
        self.assertEqual(names('אָמַר"יְיָ" הוּא'), [("יְיָ", None)])
        self.assertEqual(names('שֶׁנֶּאֱמַר"אֵל" הוּא'), [("אֵל", None)])
        self.assertEqual(names('אמר "יְיָ"הוּא'), [("יְיָ", None)])

    def test_a_geresh_closing_an_acronym_is_part_of_it(self):
        self.assertEqual(names("ב״ה׳ אמר"), [])


class TestLookalikes(unittest.TestCase):
    """Words whose letters fit a prefix and a short name, but whose pointing does not."""

    def test_prefix_letters_must_be_pointed_as_prefixes(self):
        for word in (
            "שֹׁקֵל",  # weigher
            "מַקֵּל",  # staff
            "מֵקֵל",
            "יִדּוֹד",  # will flee
            "וְכִידוֹד",  # sparks
            "דַּיָּהּ",  # enough for her
            "שִׁבְיָהּ",
            "שְׂמֹאלָהּ",  # her left
            "שֹׁאֵל",  # asks
            "שְׁאֵל",
            "וּשְׁבֻאֵל",
            "לְשַׁדִּי",  # my sap
            "שֶׁדַּי",  # that suffices
        ):
            with self.subTest(word=word):
                self.assertEqual(names(word), [])

    def test_prefixes_still_work(self):
        self.assertEqual(names("מִשֶּׁיְיָ"), [("יְיָ", None)])
        self.assertEqual(names("דַּיְיָ"), [("יְיָ", None)])
        self.assertEqual(names("כְּשֶׁיְיָ"), [("יְיָ", None)])
        self.assertEqual(names("קֵל"), [("קֵל", "circumlocution")])
        self.assertEqual(names("האֵל"), [("אֵל", None)])
        self.assertEqual(names("דְּיקוק"), [("יקוק", "circumlocution")])

    def test_their_god_who(self):
        self.assertEqual(
            names("אֲנִי יְהוָה אֱלֹהֵיהֶם אֲשֶׁר הוֹצֵאתִי"),
            [("יְהוָה", None), ("אֱלֹהֵיהֶם", None)],
        )

    def test_their_gods(self):
        self.assertEqual(names("וּבֵאלֹהֵיהֶם עָשָׂה"), [])
        self.assertEqual(names("כִּי הַשֶּׁמֶשׁ אֱלֹהֵיהֶם"), [])
        self.assertEqual(names("מד׳ חרוזים"), [])

    def test_god_of_gods(self):
        self.assertEqual(names("הוֹדוּ לֵאלֹהֵי הָאֱלֹהִים"), [("אלֹהֵי", None)])

    def test_year_is_not_an_abbreviation(self):
        self.assertEqual(names("באלול ה׳תשס״ט"), [])
        self.assertEqual(names("ה׳ חומשי תורה"), [])

    def test_place_names(self):
        self.assertEqual(names("בֵּית־אֵל"), [])
        self.assertEqual(names("וּבֵית־אֵל"), [])

    def test_tzevaot_after_paseq(self):
        self.assertEqual(
            names("יְהוָֽה־אֱלֹהִים ׀ צְבָאוֹת"),
            [("יְהוָֽה", None), ("אֱלֹהִים", None), ("צְבָאוֹת", None)],
        )


class TestEnglishNames(unittest.TestCase):
    def test_names(self):
        self.assertEqual(english("the Lord our God"), [("Lord", None), ("God", None)])
        self.assertEqual(english("God's"), [("God", None)])
        self.assertEqual(english("other gods, my lord"), [])
        self.assertEqual(english("O Eternal! eternal life"), [("Eternal", None)])
        self.assertEqual(english("the Almighty"), [("Almighty", None)])

    def test_ashkenazi_transliterations(self):
        self.assertEqual(
            english("Blessed are You, Adonoy, Shadai"),
            [("Adonoy", None), ("Shadai", None)],
        )

    def test_circumlocutions(self):
        c = "circumlocution"
        self.assertEqual(english("G-d and Hashem"), [("G-d", c), ("Hashem", c)])

    def test_epithets(self):
        self.assertEqual(
            english("the Holy One, blessed be He"),
            [("Holy One, blessed be He", None)],
        )
        self.assertEqual(english("the Holy One"), [("Holy One", None)])
        self.assertEqual(english("the blessed Holy One"), [("blessed Holy One", None)])
        self.assertEqual(english("Yah, You crushed"), [("Yah", None)])
        root = document("<tei:p>Sing Yah Ribbon: Yah is His Name</tei:p>", "en")
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            "<tei:p>Sing Yah Ribbon: <j:divineName>Yah</j:divineName> is His Name</tei:p>",
        )

    def test_adjective_almighty_and_compounds(self):
        self.assertEqual(english("Thy Almighty care"), [])
        self.assertEqual(english("the Almighty"), [("Almighty", None)])
        self.assertEqual(english("God-fearing and God-like"), [])
        self.assertEqual(
            english("Hallelu-Yah, Adonai-nissi, Lord-God"),
            [("Yah", None), ("Adonai", None), ("Lord", None), ("God", None)],
        )
        self.assertEqual(english("G-d"), [("G-d", "circumlocution")])

    def test_men_called_lord_and_an_idol(self):
        for text in (
            "our Lord the Emperor",
            "our Lord the King",
            "Alfred, Lord Tennyson",
            "the Lord Protector",
            "pray to a God who cannot save",
        ):
            root = document(f"<tei:p>{text}</tei:p>", "en")
            self.assertEqual(mark_divine_names(root), 0, text)

    def test_a_marked_compound_is_part_of_a_word(self):
        root = document("<tei:p><j:divineName>God</j:divineName>-fearing</tei:p>", "en")
        normalize_marks(root)
        self.assertEqual(body_xml(root), "<tei:p>God-fearing</tei:p>")

    def test_ashkenazi_and_exceptions_in_english(self):
        root = document(
            "<tei:p>the sons of Hashem the Gizonite; Hashem is One</tei:p>", "en"
        )
        mark_divine_names(root, verse_exceptions={})
        self.assertEqual(
            body_xml(root),
            "<tei:p>the sons of Hashem the Gizonite; "
            '<j:divineName type="circumlocution">Hashem</j:divineName> is One</tei:p>',
        )

    def test_pronouns_are_not_names(self):
        self.assertEqual(english("He and His name, Thou"), [])


class TestMarkDivineNames(unittest.TestCase):
    def test_marks_text_and_tails(self):
        root = document("<tei:p>בָּרוּךְ אַתָּה יְיָ <tei:lb/>אֱלֹהֵינוּ</tei:p>")
        self.assertEqual(mark_divine_names(root), 2)
        self.assertEqual(
            body_xml(root),
            "<tei:p>בָּרוּךְ אַתָּה <j:divineName>יְיָ</j:divineName> <tei:lb/>"
            "<j:divineName>אֱלֹהֵינוּ</j:divineName></tei:p>",
        )

    def test_type_and_prefix(self):
        root = document("<tei:p>וֵאלֹקֵינוּ</tei:p>")
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p>וֵ<j:divineName type="circumlocution">אלֹקֵינוּ</j:divineName></tei:p>',
        )

    def test_existing_marks_are_kept_and_count_for_tzevaot(self):
        root = document("<tei:p>לַ<j:divineName>יְיָ</j:divineName> צְבָאוֹת</tei:p>")
        self.assertEqual(mark_divine_names(root), 1)
        self.assertEqual(
            body_xml(root),
            "<tei:p>לַ<j:divineName>יְיָ</j:divineName> "
            "<j:divineName>צְבָאוֹת</j:divineName></tei:p>",
        )

    def test_tzevaot_across_elements(self):
        for body in (
            "<tei:p>יְיָ <tei:lb/>צְבָאוֹת</tei:p>",
            "<tei:p>יְיָ<tei:milestone unit='verse'/> צְבָאוֹת</tei:p>",
            "<tei:p><tei:hi><j:divineName>יְיָ</j:divineName></tei:hi> צְבָאוֹת</tei:p>",
        ):
            with self.subTest(body=body):
                root = document(body)
                mark_divine_names(root)
                self.assertIn("<j:divineName>צְבָאוֹת</j:divineName>", body_xml(root))
        root = document("<tei:p>יְיָ <tei:seg>א</tei:seg> צְבָאוֹת</tei:p>")
        mark_divine_names(root)
        self.assertNotIn("<j:divineName>צְבָאוֹת", body_xml(root))

    def test_word_split_by_an_element_is_not_marked(self):
        for body in (
            "<tei:p>הָאֵ֔לֶ<tei:anchor xml:id='a'/>ה</tei:p>",
            "<tei:p>אַ<!--c-->יְיָ</tei:p>",
            "<tei:p>יְיָ<tei:pb n='2'/>ה</tei:p>",
        ):
            with self.subTest(body=body):
                root = document(body)
                self.assertEqual(mark_divine_names(root), 0)
        root = document("<tei:p>יְיָ<tei:lb/>אֱלֹהִים</tei:p>")
        self.assertEqual(mark_divine_names(root), 2)

    def test_standoff_notes_are_marked_but_not_conditions(self):
        root = etree.fromstring(
            f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}" xml:lang="en">'
            "<tei:text><tei:body><tei:p>x</tei:p></tei:body></tei:text>"
            "<tei:standOff type='notes'><tei:note><j:condition><tei:fs type='God'>"
            "<tei:f name='God'><tei:string>God</tei:string></tei:f></tei:fs></j:condition>"
            "<tei:p>Praise God</tei:p></tei:note></tei:standOff></tei:TEI>"
        )
        self.assertEqual(mark_divine_names(root), 1)
        self.assertEqual(len(root.findall(f".//{{{J}}}divineName")), 1)

    def test_exceptions_see_a_name_already_marked(self):
        root = document("<tei:p>הוֹדוּ לֵאלֹהֵי הָאֱלֹהִים כִּי לְעוֹלָם חַסְדּוֹ</tei:p>")
        self.assertEqual(mark_divine_names(root), 1)
        self.assertEqual(mark_divine_names(root), 0)
        self.assertEqual(check(root), [])

    def test_exceptions_do_not_cross_blocks(self):
        root = document("<tei:p>אֱלֹהִים</tei:p><tei:p>אֲחֵרִים</tei:p>")
        self.assertEqual(mark_divine_names(root), 1)

    def test_abbreviation_of_a_number(self):
        root = document(
            "<tei:p>לומר <tei:choice><tei:abbr>ד׳</tei:abbr><tei:expan>ארבעה</tei:expan>"
            "</tei:choice> פסוקים</tei:p>"
        )
        self.assertEqual(mark_divine_names(root), 0)
        root = document(
            "<tei:p>בָּרוּךְ <tei:choice><tei:abbr>ה׳</tei:abbr><tei:expan>יְיָ</tei:expan>"
            "</tei:choice></tei:p>"
        )
        self.assertEqual(mark_divine_names(root), 2)

    def test_abbreviation_marks_its_expansion_only(self):
        root = document(
            "<tei:p><tei:choice><tei:abbr>בָּא״י</tei:abbr>"
            "<tei:expan>בָּרוּךְ אַתָּה יְיָ</tei:expan></tei:choice></tei:p>"
        )
        self.assertEqual(mark_divine_names(root), 1)
        self.assertIn("<tei:abbr>בָּא״י</tei:abbr>", body_xml(root))

    def test_abbreviation_that_is_a_whole_epithet(self):
        root = document(
            "<tei:p><tei:choice><tei:abbr>הקב״ה</tei:abbr>"
            "<tei:expan>הַקָּדוֹשׁ בָּרוּךְ הוּא</tei:expan></tei:choice></tei:p>"
        )
        self.assertEqual(mark_divine_names(root), 2)
        self.assertIn(
            "<tei:abbr><j:divineName>הקב״ה</j:divineName></tei:abbr>", body_xml(root)
        )

    def test_whole_words_in_an_abbreviated_passage_are_marked(self):
        root = document(
            "<tei:p><tei:choice><tei:abbr>(O Lord, &amp;c.)</tei:abbr>"
            "<tei:expan>O Lord, be thou our helper!</tei:expan></tei:choice></tei:p>",
            lang="en",
        )
        self.assertEqual(mark_divine_names(root), 2)

    def test_acronym_letter_in_the_next_element_is_not_marked(self):
        root = document("<tei:p>בָּא״<tei:hi>יי</tei:hi></tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_elements_that_cannot_hold_a_mark(self):
        for body in (
            "<tei:p><tei:g ref='#x'>יְיָ</tei:g></tei:p>",
            "<tei:p><tei:num value='5'>ה׳</tei:num></tei:p>",
            "<tei:p><tei:pc>יְיָ</tei:pc></tei:p>",
        ):
            with self.subTest(body=body):
                self.assertEqual(mark_divine_names(document(body)), 0)

    def test_idempotent(self):
        root = document("<tei:p>יְיָ אֱלֹהֵי צְבָאוֹת</tei:p>")
        self.assertEqual(mark_divine_names(root), 3)
        self.assertEqual(mark_divine_names(root), 0)

    def test_titles_and_header_are_skipped(self):
        root = document(
            "<tei:div><tei:head><tei:title>אֱלֹהִים</tei:title></tei:head></tei:div>"
        )
        self.assertEqual(mark_divine_names(root), 0)

    def test_english_only_in_english(self):
        root = document(
            "<tei:p>God <tei:foreign xml:lang='en'>God</tei:foreign></tei:p>"
        )
        self.assertEqual(mark_divine_names(root), 1)
        en = document("<tei:p>Blessed be God, יְיָ</tei:p>", lang="en")
        self.assertEqual(mark_divine_names(en), 2)

    def test_yiddish_spelling_is_not_a_hebrew_name(self):
        root = document("<tei:p xml:lang='yi'>ייִדן בּיי דיר, ליי מיר</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_hebrew_quoted_in_yiddish_is_marked(self):
        root = document(
            "<tei:p xml:lang='yi'>רִבּוֹנוֹ שֶׁל עוֹלָם, איך בּעט דיך, יי יי אֵל רַחוּם, "
            "דען צַדִיק ה׳ בְּכׇל דְרָכָיו</tei:p>"
        )
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi"><j:divineName>רִבּוֹנוֹ שֶׁל עוֹלָם</j:divineName>, איך בּעט'
            " דיך, <j:divineName>יי</j:divineName> <j:divineName>יי</j:divineName> "
            "<j:divineName>אֵל</j:divineName> רַחוּם, דען צַדִיק "
            '<j:divineName type="circumlocution">ה׳</j:divineName> בְּכׇל דְרָכָיו</tei:p>',
        )

    def test_yiddish_names(self):
        root = document(
            "<tei:p xml:lang='yi'>ליבער גאָט, דער אױבערשטער, שטארקער בּאשעפער; "
            "אין גאָטשׂ װעג; גאטטס נאמען; הײל אונז, גאָטעניו; ה׳ אונזער ג-ט</tei:p>"
        )
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi">ליבער <j:divineName>גאָט</j:divineName>, דער '
            "<j:divineName>אױבערשטער</j:divineName>, שטארקער "
            "<j:divineName>בּאשעפער</j:divineName>; אין <j:divineName>גאָטשׂ</j:divineName> "
            "װעג; <j:divineName>גאטטס</j:divineName> נאמען; הײל אונז, "
            "<j:divineName>גאָטעניו</j:divineName>; "
            '<j:divineName type="circumlocution">ה׳</j:divineName> אונזער '
            '<j:divineName type="circumlocution">ג-ט</j:divineName></tei:p>',
        )

    def test_yiddish_a_god_and_no_god(self):
        root = document(
            "<tei:p xml:lang='yi'>עס איז קײן גאָט װי אונדזער גאָט; מיר האָבען אַ גאָט; "
            "די געטער; אָ, גאָט</tei:p>"
        )
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi">עס איז קײן גאָט װי אונדזער '
            "<j:divineName>גאָט</j:divineName>; מיר האָבען אַ גאָט; די געטער; אָ, "
            "<j:divineName>גאָט</j:divineName></tei:p>",
        )

    def test_yiddish_o_god_and_without_god(self):
        root = document("<tei:p xml:lang='yi'>אָ גאָט; אָן גאָט קען מען ניט; א גאט</tei:p>")
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi">אָ <j:divineName>גאָט</j:divineName>; אָן '
            "<j:divineName>גאָט</j:divineName> קען מען ניט; א גאט</tei:p>",
        )

    def test_yiddish_compound_is_part_of_a_word(self):
        root = document("<tei:p xml:lang='yi'>גאָט־פֿאָרכטיק, גאָט-פֿאָרכטיק</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_yiddish_spelling_after_a_ligature(self):
        root = document("<tei:p xml:lang='yi'>װיי איז מיר</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_yiddish_number(self):
        root = document("<tei:p xml:lang='yi'>ה׳ טעג און ד׳ מאָל</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_yiddish_exceptions(self):
        root = document(
            "<tei:p xml:lang='yi'>דער גאָט פון די פעלקער, דער האַר פון דער װעלט</tei:p>"
        )
        mark_divine_names(root, exceptions=["*גאט* פון די", "*האר* פון דער"])
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi">דער גאָט פון די פעלקער, דער האַר פון דער װעלט</tei:p>',
        )

    def test_yiddish_article_in_the_element_before(self):
        root = document("<tei:p xml:lang='yi'>אַ <tei:hi>גאָט</tei:hi></tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_yiddish_lord_only_of_the_worlds(self):
        root = document(
            "<tei:p xml:lang='yi'>האר פון אלע װעלטן, און האר איבער אלע הארן; "
            "דער האַר פון הױז; הער צו</tei:p>"
        )
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi"><j:divineName>האר</j:divineName> פון אלע װעלטן, און '
            "<j:divineName>האר</j:divineName> איבער אלע הארן; דער האַר פון הױז; הער צו</tei:p>",
        )

    def test_yiddish_names_the_letter_of_the_name(self):
        root = document("<tei:p xml:lang='yi'>דעם ה׳ פון (שם הוי״ה)</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)

    def test_romanized_yiddish(self):
        root = document(
            "<tei:p xml:lang='yi-Latn'>Got vert gedankt, o Gott, Gotenyu; "
            "Gott-fürchtig; ich bet' bei dir; s'iz keyn Got, a Got</tei:p>"
        )
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="yi-Latn"><j:divineName>Got</j:divineName> vert gedankt, o '
            "<j:divineName>Gott</j:divineName>, <j:divineName>Gotenyu</j:divineName>; "
            "Gott-fürchtig; ich bet' bei dir; s'iz keyn Got, a Got</tei:p>",
        )

    def test_ladino_and_other_hebrew_script_languages_are_not_matched(self):
        for lang in ("lad", "gug", "qya"):
            root = document(f"<tei:p xml:lang='{lang}'>טו סאנטה ליי, ה׳, גאָט</tei:p>")
            self.assertEqual(mark_divine_names(root), 0, lang)

    def test_hashem_as_a_name(self):
        self.assertEqual(
            names("מאת השם יתברך, אם יִרְצֶה הַשֵּׁם, שהשי״ת ברא, קידוש השם"),
            [
                ("השם", "circumlocution"),
                ("הַשֵּׁם", "circumlocution"),
                ("השי״ת", "circumlocution"),
            ],
        )

    def test_several_names_in_one_string(self):
        root = document("<tei:p>א יְיָ ב אֱלֹהִים ג</tei:p>")
        mark_divine_names(root)
        self.assertEqual(
            body_xml(root),
            "<tei:p>א <j:divineName>יְיָ</j:divineName> ב "
            "<j:divineName>אֱלֹהִים</j:divineName> ג</tei:p>",
        )


class TestNormalizeMarks(unittest.TestCase):
    def test_prefix_moves_out_and_circumlocution_is_typed(self):
        root = document(
            "<tei:p>א <j:divineName>וֵאלֹהֵי</j:divineName> "
            "<j:divineName>לַה׳</j:divineName> <j:divineName>ייָ</j:divineName></tei:p>"
        )
        self.assertEqual(normalize_marks(root), 2)
        self.assertEqual(
            body_xml(root),
            "<tei:p>א וֵ<j:divineName>אלֹהֵי</j:divineName> "
            'לַ<j:divineName type="circumlocution">ה׳</j:divineName> '
            "<j:divineName>ייָ</j:divineName></tei:p>",
        )

    def test_first_child_prefix_goes_to_parent_text(self):
        root = document("<tei:p><j:divineName>לַייָ</j:divineName></tei:p>")
        normalize_marks(root)
        self.assertEqual(
            body_xml(root), "<tei:p>לַ<j:divineName>ייָ</j:divineName></tei:p>"
        )

    def test_english_circumlocution_is_typed(self):
        root = document("<tei:p><j:divineName>G-d</j:divineName></tei:p>", lang="en")
        normalize_marks(root)
        self.assertIn('type="circumlocution"', body_xml(root))

    def test_mark_on_part_of_a_word_is_unwrapped(self):
        for body, expected in (
            (
                "<tei:p>וְ<j:divineName>יַי</j:divineName>ִן לְקִדּוּשׁ</tei:p>",
                "<tei:p>וְיַיִן לְקִדּוּשׁ</tei:p>",
            ),
            (
                "<tei:p><tei:abbr>בָּא״<j:divineName>י</j:divineName></tei:abbr></tei:p>",
                "<tei:p><tei:abbr>בָּא״י</tei:abbr></tei:p>",
            ),
        ):
            with self.subTest(body=body):
                root = document(body)
                self.assertEqual(normalize_marks(root), 1)
                self.assertEqual(body_xml(root), expected)
                self.assertEqual(mark_divine_names(root), 0)

    def test_marks_against_an_element_are_whole(self):
        for body in (
            "<tei:p><j:divineName>יְיָ</j:divineName><j:divineName>צְבָאוֹת</j:divineName></tei:p>",
            '<tei:p><j:divineName>יְיָ</j:divineName><tei:pb n="2"/>אֱלֹהֵינוּ</tei:p>',
            '<tei:p>אמר"<j:divineName>יְיָ</j:divineName>" הוּא</tei:p>',
        ):
            with self.subTest(body=body):
                self.assertEqual(normalize_marks(document(body)), 0)

    def test_marks_followed_by_punctuation_are_whole(self):
        root = document(
            "<tei:p>לַ<j:divineName>יְיָ</j:divineName>׃ "
            "<j:divineName>אֵל</j:divineName>־נְקָמוֹת "
            "<j:divineName>יְיָ</j:divineName></tei:p>"
        )
        self.assertEqual(normalize_marks(root), 0)

    def test_marks_the_marker_does_not_parse_are_kept(self):
        body = "<tei:p><j:divineName>אֲדוֹן עוֹלָם</j:divineName> <j:divineName>He</j:divineName></tei:p>"
        root = document(body)
        self.assertEqual(normalize_marks(root), 0)

    def test_check_reports_them(self):
        root = document("<tei:p><j:divineName>וֵאלֹקֵי</j:divineName></tei:p>")
        self.assertEqual(
            [(f.kind, f.text) for f in check(root)],
            [("prefix-inside", "וֵאלֹקֵי"), ("untyped", "וֵאלֹקֵי")],
        )


class TestCheck(unittest.TestCase):
    def test_lists_unmarked_and_pronoun_marks(self):
        root = document(
            "<tei:p>יְיָ <j:divineName>אֱלֹהֵינוּ</j:divineName></tei:p>"
            "<tei:p xml:lang='en'><j:divineName>His</j:divineName> name</tei:p>"
        )
        findings = check(root)
        self.assertEqual(
            [(f.kind, f.text) for f in findings],
            [("unmarked", "יְיָ"), ("pronoun", "His")],
        )

    def test_marker_and_check_agree_on_acronyms(self):
        root = document("<tei:p>ב״ה׳ אמר</tei:p>")
        self.assertEqual(mark_divine_names(root), 0)
        self.assertEqual(check(root), [])

    def test_reports_marks_on_part_of_a_word(self):
        root = document("<tei:p>וְ<j:divineName>יַי</j:divineName>ִן</tei:p>")
        self.assertEqual(
            [(f.kind, f.text) for f in check(root)], [("part-of-word", "יַי")]
        )

    def test_an_exception_reaches_across_the_lines_of_a_stanza(self):
        root = document(
            "<tei:lg><tei:l>אֱלֹהִים נִצָּב</tei:l>"
            "<tei:l>בְּקֶרֶב אֱלֹהִים</tei:l><tei:milestone unit='verse'/>"
            "<tei:l>יִשְׁפֹּט</tei:l>"
            "<tei:l>אֲנִי אָמַרְתִּי</tei:l><tei:l>אֱלֹהִים אַתֶּם</tei:l></tei:lg>"
        )
        self.assertEqual(mark_divine_names(root), 1)
        self.assertEqual(check(root), [])

    def test_a_seg_in_a_line_is_running_text(self):
        for body in (
            "<tei:l>בְּקֶרֶב <tei:seg>שָׁלוֹם</tei:seg></tei:l><tei:l>אֱלֹהִים יִשְׁפֹּט</tei:l>",
            "<tei:l>בְּקֶרֶב</tei:l><tei:l><tei:foreign>שָׁלוֹם</tei:foreign> אֱלֹהִים יִשְׁפֹּט</tei:l>",
        ):
            root = document(f"<tei:lg>{body}</tei:lg>")
            self.assertEqual(mark_divine_names(root), 1, body)

    def test_check_agrees_with_the_marker(self):
        for body in (
            "<tei:lg><tei:l>בְּקֶרֶב</tei:l><tei:note>n</tei:note><tei:l>אֱלֹהִים יִשְׁפֹּט</tei:l></tei:lg>",
            "<tei:lg><tei:head>בְּקֶרֶב</tei:head><tei:l>אֱלֹהִים יִשְׁפֹּט</tei:l></tei:lg>",
            "<tei:p><tei:note>בְּקֶרֶב</tei:note> אֱלֹהִים יִשְׁפֹּט</tei:p>",
            "<tei:p>בְּקֶרֶב<tei:lb/>אֱלֹהִים<tei:lb/>יִשְׁפֹּט</tei:p>",
            "<tei:lg><tei:l>בְּקֶרֶב <tei:seg>אֱלֹהִים</tei:seg></tei:l><tei:l>יִשְׁפֹּט</tei:l></tei:lg>",
        ):
            root = document(body)
            mark_divine_names(root)
            self.assertEqual(check(root), [], body)

    def test_a_citation_ending_the_line_before_is_no_context(self):
        root = document(
            "<tei:lg><tei:l>נְתִיבָה, <tei:bibl>(ישעיה מג:טז)</tei:bibl></tei:l>"
            "<tei:l>ה׳ צְבָאוֹת</tei:l></tei:lg>"
        )
        mark_divine_names(root)
        self.assertEqual([m.text for m in root.iter(DIVINE_NAME)], ["ה׳", "צְבָאוֹת"])

    def test_a_line_that_does_not_end_does_not_reach_the_next(self):
        root = document(
            "<tei:lg><tei:l>בְּקֶרֶב אֱלֹהִים שָׁלוֹם</tei:l><tei:l>יִשְׁפֹּט</tei:l></tei:lg>"
        )
        self.assertEqual(mark_divine_names(root), 1)

    def test_reports_marks_an_exception_excludes_across_lines(self):
        root = document(
            "<tei:lg><tei:l><j:divineName>אֱלֹהִים</j:divineName> נִצָּב</tei:l>"
            "<tei:l>בְּקֶרֶב <j:divineName>אֱלֹהִים</j:divineName></tei:l>"
            "<tei:l>יִשְׁפֹּט</tei:l></tei:lg>"
        )
        findings = [(f.kind, f.line) for f in check(root) if f.kind == "excepted"]
        self.assertEqual(len(findings), 1)

    def test_reports_english_marks_an_exception_excludes(self):
        root = document(
            "<tei:p xml:lang='en'>to <j:divineName>a God</j:divineName> who cannot save"
            " and <j:divineName>Lord</j:divineName> Tennyson</tei:p>"
        )
        self.assertEqual(
            [f.text for f in check(root) if f.kind == "excepted"], ["Lord"]
        )

    def test_reports_ligatures_in_hebrew_and_aramaic_only(self):
        root = document(
            "<tei:p>לַײָ</tei:p><tei:p xml:lang='arc'>ײ</tei:p>"
            "<tei:p xml:lang='yi'>צװײ</tei:p>"
        )
        self.assertEqual(
            [(f.kind, f.text) for f in check(root)],
            [("ligature", "ײ"), ("ligature", "ײ")],
        )

    def test_unwrap_pronouns(self):
        root = document(
            "<tei:p xml:lang='en'><j:divineName>He</j:divineName> and "
            "<j:divineName>God</j:divineName></tei:p>"
        )
        self.assertEqual(unwrap_pronouns(root), 1)
        self.assertEqual(
            body_xml(root),
            '<tei:p xml:lang="en">He and <j:divineName>God</j:divineName></tei:p>',
        )

    def test_cli_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            marked = Path(tmp) / "a.xml"
            source = (
                f'<?xml version="1.0" encoding="UTF-8"?>\n<tei:TEI xmlns:tei="{TEI}" '
                f'xmlns:j="{J}" xml:lang="he">\n  <tei:text>\n    <tei:body>\n'
                "      <tei:p>בָּרוּךְ יְיָ</tei:p>\n    </tei:body>\n  </tei:text>\n"
                "</tei:TEI>\n"
            )
            marked.write_text(source, encoding="utf-8")
            untouched = Path(tmp) / "b.xml"
            plain = source.replace("בָּרוּךְ יְיָ", "שָׁלוֹם")
            untouched.write_text(plain, encoding="utf-8")
            with redirect_stderr(io.StringIO()):
                self.assertEqual(main(["--write", tmp]), 0)
            self.assertEqual(
                marked.read_text(encoding="utf-8"),
                source.replace("בָּרוּךְ יְיָ", "בָּרוּךְ <j:divineName>יְיָ</j:divineName>"),
            )
            self.assertEqual(untouched.read_text(encoding="utf-8"), plain)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.xml"
            path.write_bytes(etree.tostring(document("<tei:p>יְיָ</tei:p>")))
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(main([tmp]), 1)
            self.assertIn("unmarked: יְיָ", out.getvalue())
            (Path(tmp) / "a.xml").write_bytes(
                etree.tostring(document("<tei:p>שָׁלוֹם</tei:p>"))
            )
            with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                self.assertEqual(main([tmp]), 0)

    def test_cli_github_annotations(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project" / "p"
            project.mkdir(parents=True)
            (project / "a.xml").write_bytes(
                etree.tostring(document("<tei:p>יְיָ</tei:p>"))
            )
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(
                    main(
                        [str(project), "--summary", "--github-annotations"]
                        + ["--repo-root", tmp]
                    ),
                    1,
                )
            self.assertIn("::error file=project/p/a.xml,line=", out.getvalue())
            self.assertIn("::unmarked: יְיָ", out.getvalue())

    def test_cli_scripture_projects(self):
        # The verse decisions apply in the projects the glob names, and nowhere else.
        verses = {VERSE + "2": [Pattern.parse("*אלהים*")]}
        source = etree.tostring(
            document(
                f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}2"/>אֱלֹהִים</tei:p>'
            )
        )
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("tanakh-x", "siddur-x"):
                (Path(tmp) / name).mkdir()
                (Path(tmp) / name / "a.xml").write_bytes(source)
            out = io.StringIO()
            with (
                mock.patch(
                    "opensiddur.importer.util.divine_names.verse_exceptions",
                    return_value=verses,
                ),
                redirect_stdout(out),
                redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(
                    main([tmp, "--summary", "--scripture-projects", "tanakh-*"]), 1
                )
            self.assertIn("siddur-x", out.getvalue())
            self.assertNotIn("tanakh-x", out.getvalue())

        # A directory above the ones named, such as a checkout's own folder, does not count.
        with tempfile.TemporaryDirectory(prefix="tanakh-") as tmp:
            (Path(tmp) / "siddur-x").mkdir()
            (Path(tmp) / "siddur-x" / "a.xml").write_bytes(source)
            with (
                mock.patch(
                    "opensiddur.importer.util.divine_names.verse_exceptions",
                    return_value=verses,
                ),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()),
            ):
                self.assertEqual(
                    main(
                        [
                            str(Path(tmp) / "siddur-x"),
                            "--scripture-projects",
                            "tanakh-*",
                        ]
                    ),
                    1,
                )


VERSE = "urn:x-opensiddur:text:bible:book/1/"


class TestVerseExceptions(unittest.TestCase):
    """Exceptions that hold only in one verse, by its milestone."""

    def verses(self):
        return {
            VERSE + "2": [Pattern.parse("*אלהים*")],
            VERSE + "3": [Pattern.parse("קלת *אלהים*", "interpretation")],
        }

    def test_exceptions_hold_only_in_their_verse(self):
        root = document(
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}1"/>אֱלֹהִים '
            f'<tei:milestone unit="verse" corresp="{VERSE}2"/>אֱלֹהִים '
            "<tei:hi>אֱלֹהִים</tei:hi> אֱלֹהִים "
            f'<tei:milestone unit="verse" corresp="{VERSE}3"/>קֹלֹת אֱלֹהִים וֵאלֹהִים</tei:p>'
        )
        self.assertEqual(mark_divine_names(root, verse_exceptions=self.verses()), 3)
        self.assertEqual(
            body_xml(root),
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}1"/>'
            "<j:divineName>אֱלֹהִים</j:divineName> "
            f'<tei:milestone unit="verse" corresp="{VERSE}2"/>אֱלֹהִים '
            "<tei:hi>אֱלֹהִים</tei:hi> אֱלֹהִים "
            f'<tei:milestone unit="verse" corresp="{VERSE}3"/>קֹלֹת '
            '<j:divineName type="interpretation">אֱלֹהִים</j:divineName> '
            "וֵ<j:divineName>אלֹהִים</j:divineName></tei:p>",
        )

    def test_liturgy_gets_no_verse_exceptions_by_default(self):
        # A translated edition decides by its translation, not by the Tanakh's list.
        root = document(
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}2"/>אֱלֹהִים</tei:p>'
        )
        self.assertEqual(mark_divine_names(root), 1)

    def test_check_knows_the_verse_exceptions(self):
        root = document(
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}2"/>אֱלֹהִים</tei:p>'
        )
        self.assertEqual(check(root, verse_exceptions=self.verses()), [])
        self.assertEqual(len(check(root, verse_exceptions={})), 1)

    def test_the_reviewed_list_parses(self):
        from opensiddur.importer.util.divine_names import verse_exceptions

        for verse, patterns in verse_exceptions().items():
            self.assertTrue(verse.startswith("urn:x-opensiddur:text:bible:"), verse)
            for p in patterns:
                self.assertIn(p.type, (None, "interpretation"))

    def test_a_note_takes_the_verse_of_its_anchor(self):
        root = document(
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}2"/>'
            '<tei:anchor xml:id="a2"/>אֱלֹהִים '
            f'<tei:milestone unit="verse" corresp="{VERSE}4"/><tei:anchor xml:id="a4"/>'
            "שָׁלוֹם</tei:p></tei:body></tei:text>"
            '<tei:standOff type="notes"><tei:note target="#a2">אֱלֹהִים</tei:note>'
            '<tei:note target="#a4">אֱלֹהִים</tei:note></tei:standOff><tei:text><tei:body>'
        )
        mark_divine_names(root, verse_exceptions=self.verses())
        notes = root.findall(f".//{{{TEI}}}note")
        self.assertEqual([len(n.findall(f"{{{J}}}divineName")) for n in notes], [0, 1])

    def test_text_after_a_comment_keeps_its_verse(self):
        root = document(
            f'<tei:p><tei:milestone unit="verse" corresp="{VERSE}2"/>'
            "<!-- note -->אֱלֹהִים</tei:p>"
        )
        self.assertEqual(mark_divine_names(root, verse_exceptions=self.verses()), 0)


class TestCharactersInsideWords(unittest.TestCase):
    def test_joiners_and_varika(self):
        self.assertEqual(names("אֱ\u200dֽלֹהִים"), [("אֱ\u200dֽלֹהִים", None)])
        self.assertEqual(names("יְהוֽ\u034fָה"), [("יְהוֽ\u034fָה", None)])
        self.assertEqual(names("אֵלְ\ufb1eכָה נָּא"), [])

    def test_hataf_segol_relative_prefix(self):
        self.assertEqual(names("שֱׁיְהֹוָה"), [("יְהֹוָה", None)])

    def test_mighty_mountains_and_the_gods_of_the_peoples(self):
        self.assertEqual(names("צִדְקָתְךָ כְּהַרְרֵי־אֵל"), [])
        self.assertEqual(names("רַבּוּ מֵהַרְרֵי אֵל"), [])
        self.assertEqual(
            names("יֵלְכוּ אִישׁ בְּשֵׁם אֱלֹהָיו וַאֲנַחְנוּ נֵלֵךְ בְּשֵׁם יְיָ אֱלֹהֵינוּ"),
            [("יְיָ", None), ("אֱלֹהֵינוּ", None)],
        )

    def test_dates_are_numbers(self):
        self.assertEqual(names("ד׳ אייר"), [])
        self.assertEqual(names("ה׳ סיון"), [])

    def test_hebrew_script_of_other_languages(self):
        root = document('<tei:p xml:lang="gug-Hebr">װֵייִ</tei:p>')
        self.assertEqual(mark_divine_names(root), 0)

    def test_haggadah_epithets(self):
        self.assertEqual(names("טוֹבוֹת לַמָּקוֹם עָלֵינוּ"), [("מָּקוֹם", None)])
        self.assertEqual(names("וְעַכְשָׁיו קֵרְבָנוּ הַמָּקוֹם"), [("הַמָּקוֹם", None)])
        self.assertEqual(names("הַמָּקוֹם הַזֶּה"), [])
        self.assertEqual(names("קְדוֹשׁ יַעֲקֹב"), [("קְדוֹשׁ יַעֲקֹב", None)])
        self.assertEqual(names("הוֹדוּ לַאֲדֹנֵי הָאֲדֹנִים"), [("אֲדֹנֵי", None)])
        self.assertEqual(names("מִלִּפְנֵי אָדוֹן חוּלִי אָרֶץ"), [("אָדוֹן", None)])
        self.assertEqual(names("לֹא הַמֵּתִים יְהַלְלוּיָהּ"), [("יָהּ", None)])

    def test_zurishaddai_is_a_man(self):
        self.assertEqual(names("בֶּן צוּרִי־שַׁדָּי"), [])
        self.assertEqual(names("אֵל שַׁדַּי"), [("אֵל", None), ("שַׁדַּי", None)])


if __name__ == "__main__":
    unittest.main()


class TestReviewedLiturgicalContexts(unittest.TestCase):
    def marked(self, text, lang, **kwargs):
        root = document(f"<tei:p>{text}</tei:p>", lang)
        before = "".join(root.itertext())
        mark_divine_names(root, **kwargs)
        self.assertEqual("".join(root.itertext()), before)
        return ["".join(n.itertext()) for n in root.iter(f"{{{J}}}divineName")]

    def test_god_of_gods_and_none_among_gods(self):
        self.assertEqual(
            self.marked(
                "אֱלֹהֵי אֱלֹהִים וְאֵין כָּמוֹךָ בָּאֱלֹהִים יְיָ",
                "he",
                project="prayerbook_for_the_day_of_atonement-heidenheim-1965-he",
            ),
            ["אֱלֹהֵי", "יְיָ"],
        )
        self.assertEqual(self.marked("יְיָ הוּא הָאֱלֹהִים", "he"), ["יְיָ", "אֱלֹהִים"])

    def test_complete_epithets_and_wrapped_source_lines(self):
        self.assertEqual(
            self.marked(
                "O Holy\nOne, our\nRock, my Maker and the Creator of all. He is our God.",
                "en",
            ),
            ["Holy\nOne", "Rock", "Maker", "Creator", "God"],
        )
        self.assertEqual(
            self.marked("רִבּוֹן הָעוֹלָם אֲדוֹן כָּל־הַנְּשָׁמוֹת רִבּוֹן כָּל־הַמַּעֲשִׂים", "he"),
            ["רִבּוֹן הָעוֹלָם", "אֲדוֹן כָּל־הַנְּשָׁמוֹת", "רִבּוֹן כָּל־הַמַּעֲשִׂים"],
        )

    def test_ordinary_nouns_and_pronouns_are_not_titles(self):
        self.assertEqual(
            self.marked(
                "Rock formations and a rock. A creator and a maker. He, His, Thou, Thy.",
                "en",
            ),
            [],
        )
        self.assertEqual(
            self.marked("The people of Rock City called their ordinary maker.", "en"),
            [],
        )

    def test_epithet_context_can_precede_an_inline_element(self):
        self.assertEqual(
            self.marked(
                "our <tei:hi>Rock</tei:hi> and my <tei:hi>Maker</tei:hi>", "en"
            ),
            ["Rock", "Maker"],
        )


class TestBoundedRockEpithets(unittest.TestCase):
    def test_other_gods_comparison_and_physical_rock_are_not_names(self):
        root = document(
            "<tei:p>The Rock is a boulder. Their Rock is not like our Rock.</tei:p>",
            lang="en",
        )
        mark_divine_names(root)
        self.assertEqual(len(root.findall(f".//{{{J}}}divineName")), 1)
        self.assertIn(
            "Their Rock is not like our <j:divineName>Rock</j:divineName>",
            body_xml(root),
        )

    def test_descriptive_titles_are_not_names(self):
        for words, expected in (
            ("You are our King.", []),
            ("You are the First and Last.", []),
            ("We have no King but You.", []),
            ("The Lord is King.", ["Lord"]),
            (
                "and Thy rule over every generation. The Lord is King, the Lord has reigned, the Lord will reign for ever.",
                ["Lord", "Lord", "Lord"],
            ),
            ("we are Thy people and Thou art our King.", []),
        ):
            with self.subTest(words=words):
                root = document(f"<tei:p>{words}</tei:p>", lang="en")
                mark_divine_names(root)
                self.assertEqual(
                    ["".join(n.itertext()) for n in root.iter(DIVINE_NAME)], expected
                )
                self.assertEqual("".join(root.find(f".//{{{TEI}}}p").itertext()), words)
                self.assertEqual(mark_divine_names(root), 0)

    def test_reviewed_liturgical_predicates_mark_only_name(self):
        root = document(
            "<tei:p>The Rock whose work is perfect knows all. Hear the will of the Rock.</tei:p>",
            lang="en",
        )
        mark_divine_names(root)
        self.assertEqual(
            [n.text for n in root.findall(f".//{{{J}}}divineName")], ["Rock", "Rock"]
        )


def test_marmorstein_sailors_and_demonstrative_do_not_hide_nearby_god_names():
    import unicodedata

    root = document(
        "<tei:p>וַיִּזְעֲקוּ אִישׁ אֶל־אֱלֹהָיו וַיָּטִלוּ אֶת־הַכֵּלִים</tei:p>"
        "<tei:p>וַיִּתְפַּלֵּל יוֹנָה אֶל־יְהֹוָה אֱלֹהָיו</tei:p>"
        "<tei:p>וְנִינְוֵה הָיְתָה עִיר־גְּדוֹלָה לֵאלֹהִים</tei:p>"
        "<tei:p>כָּל־הַתּוֹעֵבֹת הָאֵל עָשׂוּ אַנְשֵׁי־הָאָרֶץ</tei:p>"
        "<tei:p>אַתָּה אֵל־חַנּוּן וְרַחוּם</tei:p>"
    )
    original = "".join(root.itertext())
    mark_divine_names(
        root, project="prayerbook_for_the_day_of_atonement-heidenheim-1965-he"
    )
    paragraphs = root.findall(f".//{{{TEI}}}p")
    assert not paragraphs[0].findall(f".//{DIVINE_NAME}")
    assert len(paragraphs[1].findall(f".//{DIVINE_NAME}")) == 2
    assert paragraphs[2].findall(f".//{DIVINE_NAME}")
    assert not paragraphs[3].findall(f".//{DIVINE_NAME}")
    assert paragraphs[4].findall(f".//{DIVINE_NAME}")
    assert unicodedata.normalize("NFD", "".join(root.itertext())) == (
        unicodedata.normalize("NFD", original)
    )


def test_marmorstein_exclusion_is_not_a_rule_for_other_editions():
    root = document("<tei:p>כָּל־הַתּוֹעֵבֹת הָאֵל עָשׂוּ</tei:p>")
    mark_divine_names(root, project="another-edition-he")
    assert root.findall(f".//{DIVINE_NAME}")
