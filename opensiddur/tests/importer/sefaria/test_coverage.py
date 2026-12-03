"""The coverage check: every word of a leaf's source in a file reachable from its place.

Everything here is synthetic: small projects written to a temporary directory, and leaves made
up for the test. Nothing reads sourcetexts or opensiddur-projects."""

import tempfile
import unittest
from pathlib import Path

from opensiddur.importer.sefaria.coverage import (
    MIN_RUN,
    Coverage,
    Missing,
    Projects,
    Reader,
    Stream,
    check_work,
    leaf_segments,
    missing_runs,
    tokens,
)
from opensiddur.importer.sefaria.source import Leaf
from opensiddur.importer.sefaria.works import Work

T = "urn:x-opensiddur:text:"
HEADER = """<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>t</tei:title></tei:titleStmt>
<tei:publicationStmt><tei:p>p</tei:p></tei:publicationStmt><tei:sourceDesc><tei:p>s</tei:p></tei:sourceDesc>
</tei:fileDesc></tei:teiHeader>"""

WORK = Work(
    key="test_siddur",
    title="Test Siddur",
    versions={"he": "h", "en": "e"},
    projects={"he": "test-he", "en": "test-en"},
    title_en="T",
    title_he="ת",
    rite="r",
    licence="l",
    publisher="p",
    place="p",
    translator="t",
    date="1981",
)


def document(body: str, standoff: str = "", lang: str = "he") -> str:
    return (
        f'<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2" '
        f'xml:lang="{lang}">{HEADER}<tei:text><tei:body>{body}</tei:body></tei:text>{standoff}</tei:TEI>'
    )


def write(
    directory: Path, name: str, body: str, standoff: str = "", lang: str = "he"
) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / name).write_text(document(body, standoff, lang), encoding="utf-8")
    if not (directory / "index.xml").exists():
        (directory / "index.xml").write_text(
            document('<tei:div corresp="urn:x-opensiddur:text:siddur:index"/>'),
            encoding="utf-8",
        )


class TestTokens(unittest.TestCase):
    def test_hebrew_is_skeletons_english_lower_case_letters(self):
        self.assertEqual(tokens("מוֹדֶה אֲנִי לְפָנֶֽיךָ,"), ["מדה", "אנ", "לפנך"])
        self.assertEqual(
            tokens("I give Thanks—to You!"), ["i", "give", "thanks", "to", "you"]
        )

    def test_hebrew_inside_english(self):
        self.assertEqual(tokens("say ברוך aloud"), ["say", "ברך", "aloud"])
        # a dash or a tag between the scripts, with no space
        self.assertEqual(
            tokens("name’—קִדוּשׁ הַשֵׁם—the act"), ["name", "קדש", "יהוה", "the", "act"]
        )


class TestLeafSegments(unittest.TestCase):
    def test_each_segment_is_words_and_a_footnote_is_its_own(self):
        leaf = Leaf(
            ("L",),
            (("L", "ל"),),
            ("<b>מוֹדֶה</b> אֲנִי", "", '<small>לְר"ח:</small> רֹאשׁ'),
            (
                'I give<sup class="footnote-marker">1</sup><i class="footnote">A note here.</i> thanks',
                "<i>Say:</i>",
                "",
            ),
        )
        segments = leaf_segments(leaf)
        self.assertEqual(
            [(s.lang, s.index, s.kind, s.words) for s in segments],
            [
                ("he", 1, "text", ("מדה", "אנ")),
                ("he", 3, "text", ("לרח", "ראש")),
                ("en", 1, "text", ("i", "give", "thanks")),
                ("en", 1, "footnote", ("a", "note", "here")),
                ("en", 2, "text", ("say",)),
            ],
        )


class TestStream(unittest.TestCase):
    def test_words_in_order_are_found(self):
        stream = Stream(tokens("a b c d e f g"))
        self.assertEqual(stream.align(("c", "d", "e")), [True, True, True])

    def test_a_correction_or_a_milestone_between_words_is_allowed(self):
        stream = Stream(tokens("a b SIC CORR c d"))
        self.assertEqual(stream.align(("a", "b", "sic", "c", "d")), [True] * 5)

    def test_words_the_stream_does_not_have_are_missing(self):
        stream = Stream(tokens("a b c x y z"))
        self.assertEqual(
            stream.align(("a", "b", "c", "q", "r")), [True, True, True, False, False]
        )

    def test_a_run_moved_elsewhere_is_found_on_its_own(self):
        # a label's note set well before its words, or a footnote in the standoff notes
        stream = Stream(
            tokens(
                "on purim "
                + " ".join(f"w{i}" for i in range(40))
                + " in the days of mordechai"
            )
        )
        matched = stream.align(("on", "purim", "in", "the", "days", "of", "mordechai"))
        self.assertTrue(all(matched))

    def test_a_moved_run_counts_only_word_for_word_and_near(self):
        from opensiddur.importer.sefaria.coverage import RESCUE_WINDOW

        # the dropped tail's words occur, apart (d ... e) or far away (the opening formula), in
        # the place: still missing
        stream = Stream(
            tokens(
                "ברוך אתה יהוה אלהינו מלך העולם "
                + " ".join(f"w{i}" for i in range(RESCUE_WINDOW + 10))
                + " שמע ישראל יהוה אלהינו יהוה אחד"
            )
        )
        segment = tuple(tokens("שמע ישראל יהוה אלהינו יהוה אחד ברוך אתה"))
        self.assertEqual(stream.align(segment), [True] * 6 + [False, False])
        stream = Stream(
            tokens(
                "a b c "
                + " ".join(f"w{i}" for i in range(30))
                + " d "
                + " ".join(f"x{i}" for i in range(10))
                + " e"
            )
        )
        self.assertEqual(
            stream.align(("a", "b", "c", "d", "e")), [True, True, True, False, False]
        )
        self.assertTrue(stream.contains(("a", "b", "c")))
        self.assertFalse(stream.contains(("a", "b", "c"), (5, 50)))
        self.assertFalse(stream.contains(("c", "d")))
        self.assertFalse(stream.contains(("q", "a")))

    def test_the_rarest_word_anchors_the_segment(self):
        # "the" is everywhere; the segment is found where "mordechai" is
        stream = Stream(tokens("the the the the the the the days of mordechai the"))
        self.assertTrue(all(stream.align(("the", "days", "of", "mordechai"))))


class TestMissingRuns(unittest.TestCase):
    def test_runs_of_two_or_more_or_the_whole_segment(self):
        from opensiddur.importer.sefaria.coverage import Segment

        segment = Segment("he", 1, "text", ("a", "b", "c", "d", "e"))
        self.assertEqual(
            list(missing_runs(segment, [True, False, True, False, False])), [("d", "e")]
        )
        self.assertEqual(
            list(missing_runs(segment, [False] * 5)), [("a", "b", "c", "d", "e")]
        )
        one = Segment("he", 1, "text", ("a",))
        self.assertEqual(list(missing_runs(one, [False])), [("a",)])
        self.assertEqual(MIN_RUN, 2)


class TestReader(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.he = self.root / "test-he"
        write(
            self.he,
            "siddur_place.xml",
            f'<tei:div corresp="{T}siddur:place"><tei:head>ראש</tei:head>'
            f'<tei:note type="instruction">הש"ץ אומר</tei:note>'
            f'<j:transclude type="external" target="{T}prayer:alef"/>'
            f'<j:transclude type="external" target="{T}prayer:bet/part"/>'
            f'<j:transclude type="external" target="{T}mishnah:other/1"/></tei:div>',
        )
        write(
            self.he,
            "alef.xml",
            f'<tei:div corresp="{T}prayer:alef"><tei:p>'
            f'<tei:milestone unit="phrase" corresp="{T}metsudah:alef/1"/>לַ<j:divineName>יהוה</j:divineName> הָאָרֶץ '
            f'<j:conditional xml:id="v1"><tei:fs type="opensiddur:variant"/></j:conditional>וּמְלוֹאָהּ<j:endConditional target="#v1"/> '
            f'<tei:choice><tei:sic>וְכָל</tei:sic><tei:corr>וּבְכָל</tei:corr></tei:choice> נַפְשְׁךָ<tei:anchor xml:id="n1"/>'
            f"</tei:p></tei:div>",
            '<tei:standOff type="notes"><tei:note type="commentary" target="#n1">הערה ארוכה</tei:note></tei:standOff>',
        )
        # bet/part is a milestone inside bet's words, ended by the next milestone of its unit
        write(
            self.he,
            "bet.xml",
            f'<tei:div corresp="{T}prayer:bet"><tei:p>אחד שתים '
            f'<tei:milestone unit="prayer" corresp="{T}prayer:bet/part"/>שלוש ארבע '
            f'<tei:milestone unit="prayer"/>חמש</tei:p></tei:div>',
        )
        # another project holds the Mishnah chapter (a borrowed text)
        write(
            self.root / "other-he",
            "other_1.xml",
            f'<tei:div corresp="{T}mishnah:other/1"><tei:p>במה מדליקין</tei:p></tei:div>',
        )

    def test_transclusions_are_followed_in_order_with_every_branch_and_the_notes(self):
        reader = Reader(Projects(self.root), [self.he])
        stream = reader.stream(T + "siddur:place")
        self.assertEqual(reader.unresolved, [])
        # (a word split across inline elements is one word; the divine name is spelt as the
        # matcher spells it)
        self.assertEqual(
            stream,
            tokens(
                'ראש הש"ץ אומר לַיהוה הָאָרֶץ ומלואה וכל ובכל נפשך הערה ארוכה שלוש ארבע במה מדליקין'
            ),
        )

    def test_the_printing_the_place_declares_decides_the_variant_conditionals(self):
        v = "urn:x-opensiddur:condition:prayer:gimel/"
        write(
            self.he,
            "gimel.xml",
            f'<tei:div corresp="{T}prayer:gimel"><tei:p>פתיחה '
            # the first printing's wording, under the negation of the printings that word it otherwise
            f'<j:conditional xml:id="later_1"><tei:fs type="opensiddur:variant"><tei:f name="{v}p"><tei:binary value="false"/></tei:f>'
            f'<tei:f name="{v}q"><tei:binary value="false"/></tei:f></tei:fs></j:conditional>ראשון שני<j:endConditional target="#later_1"/> '
            f'<j:conditional xml:id="later_2"><j:any><tei:fs type="opensiddur:variant"><tei:f name="{v}p"><tei:binary value="true"/></tei:f></tei:fs>'
            f'<tei:fs type="opensiddur:variant"><tei:f name="{v}q"><tei:binary value="true"/></tei:f></tei:fs></j:any></j:conditional>'
            f'אחר<tei:anchor xml:id="n2"/> לגמרי<j:endConditional target="#later_2"/> '
            # a condition the declarations do not decide keeps its words
            f'<j:conditional xml:id="when_3"><tei:fs type="opensiddur:holiday"><tei:f name="purim"><tei:binary value="true"/></tei:f></tei:fs></j:conditional>'
            f'בפורים<j:endConditional target="#when_3"/> סוף</tei:p></tei:div>',
            f'<tei:standOff type="notes"><tei:note type="commentary" target="#n2"><j:condition><tei:fs type="opensiddur:variant">'
            f'<tei:f name="{v}p"><tei:binary value="true"/></tei:f></tei:fs></j:condition><tei:p>הערה של פ</tei:p></tei:note></tei:standOff>',
        )

        def place(declared: str) -> list[str]:
            fs = "".join(
                f'<tei:f name="{v}{n}"><tei:binary value="{str(n == declared).lower()}"/></tei:f>'
                for n in "pq"
            )
            write(
                self.he,
                "siddur_declared.xml",
                f'<tei:div corresp="{T}siddur:declared"><j:declare xml:id="d"><tei:fs type="opensiddur:variant">{fs}</tei:fs></j:declare>'
                f'<j:transclude type="external" target="{T}prayer:gimel"/><j:endDeclare target="#d"/> אחרי</tei:div>',
            )
            return Reader(Projects(self.root), [self.he]).stream(T + "siddur:declared")

        # the place that prints p: p's wording, its footnote (the file's notes follow its text),
        # not the first printing's words
        self.assertEqual(
            place("p"), tokens("פתיחה אחר לגמרי בפורים סוף הערה של פ אחרי")
        )
        # the place that prints q: q's wording, no footnote of p's
        self.assertEqual(place("q"), tokens("פתיחה אחר לגמרי בפורים סוף אחרי"))
        # the first printing's place declares neither: its own words
        self.assertEqual(place("none"), tokens("פתיחה ראשון שני בפורים סוף אחרי"))
        # a place that declares nothing reads every wording, as before
        write(
            self.he,
            "siddur_undeclared.xml",
            f'<tei:div corresp="{T}siddur:undeclared"><j:transclude type="external" target="{T}prayer:gimel"/></tei:div>',
        )
        self.assertEqual(
            Reader(Projects(self.root), [self.he]).stream(T + "siddur:undeclared"),
            tokens("פתיחה ראשון שני אחר לגמרי בפורים סוף הערה של פ"),
        )

    def test_the_declaration_ends_with_its_scope(self):
        v = "urn:x-opensiddur:condition:prayer:gimel/"
        write(
            self.he,
            "gimel.xml",
            f'<tei:div corresp="{T}prayer:gimel"><tei:p><j:conditional xml:id="later_1"><tei:fs type="opensiddur:variant">'
            f'<tei:f name="{v}p"><tei:binary value="false"/></tei:f></tei:fs></j:conditional>ראשון<j:endConditional target="#later_1"/>'
            f"</tei:p></tei:div>",
        )
        write(
            self.he,
            "siddur_twice.xml",
            f'<tei:div corresp="{T}siddur:twice"><j:declare xml:id="d"><tei:fs type="opensiddur:variant">'
            f'<tei:f name="{v}p"><tei:binary value="true"/></tei:f></tei:fs></j:declare>'
            f'<j:transclude type="external" target="{T}prayer:gimel"/><j:endDeclare target="#d"/>'
            f'<j:transclude type="external" target="{T}prayer:gimel"/></tei:div>',
        )
        self.assertEqual(
            Reader(Projects(self.root), [self.he]).stream(T + "siddur:twice"),
            tokens("ראשון"),
        )

    def test_a_target_in_no_project_is_reported(self):
        write(
            self.he,
            "siddur_lost.xml",
            f'<tei:div corresp="{T}siddur:lost"><j:transclude type="external" target="{T}prayer:nowhere"/></tei:div>',
        )
        reader = Reader(Projects(self.root), [self.he])
        reader.stream(T + "siddur:lost")
        self.assertEqual(reader.unresolved, [T + "prayer:nowhere"])

    def test_a_division_is_preferred_to_a_milestone_with_the_same_urn(self):
        # a variant's own passage marks the text on a milestone in a file sorted first
        write(
            self.he,
            "aaa.xml",
            f'<tei:div corresp="{T}prayer:aaa"><tei:p>x <tei:milestone unit="prayer" corresp="{T}prayer:alef"/>'
            f'y <tei:milestone unit="prayer"/>z</tei:p></tei:div>',
        )
        found = Projects(self.root).find(T + "prayer:alef", [self.he])
        self.assertIsNotNone(found)
        self.assertEqual(found[0].name, "alef.xml")

    def test_each_project_resolves_its_own_urns_first(self):
        write(
            self.root / "test-en",
            "alef.xml",
            f'<tei:div corresp="{T}prayer:alef"><tei:p>english words</tei:p></tei:div>',
            lang="en",
        )
        projects = Projects(self.root)
        self.assertEqual(
            projects.find(T + "prayer:alef", [self.root / "test-en"])[0].parent.name,
            "test-en",
        )
        self.assertEqual(
            projects.find(T + "prayer:alef", [self.he])[0].parent.name, "test-he"
        )


class TestCheckWork(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for lang, words_ in (
            ("he", ("מוֹדֶה אֲנִי לְפָנֶיךָ", "מֶלֶךְ חַי וְקַיָּם")),
            ("en", ("I give thanks before You", "living and everlasting King")),
        ):
            project = self.root / WORK.projects[lang]
            write(
                project,
                "siddur_place.xml",
                f'<tei:div corresp="{T}siddur:place"><j:transclude type="external" target="{T}prayer:modeh"/></tei:div>',
                lang=lang,
            )
            write(
                project,
                "modeh.xml",
                f'<tei:div corresp="{T}prayer:modeh"><tei:p>{words_[0]}</tei:p></tei:div>',
                lang=lang,
            )
            self.second = {
                lang: words_[1]
                for lang, words_ in (
                    ("he", ("", "מֶלֶךְ חַי וְקַיָּם")),
                    ("en", ("", "living and everlasting King")),
                )
            }

    def leaf(
        self,
        he=("<b>מוֹדֶה אֲנִי</b> לְפָנֶיךָ", "מֶלֶךְ חַי וְקַיָּם"),
        en=("I give thanks before You", "living and everlasting King"),
    ) -> Leaf:
        return Leaf(("L",), (("L", "ל"),), tuple(he), tuple(en))

    def test_words_in_no_reachable_file_are_missing_runs(self):
        coverage = check_work(WORK, [self.leaf()], {"L": "place"}, set(), self.root)
        self.assertEqual(
            [(m.lang, m.index, m.words) for m in coverage.missing],
            [
                ("he", 2, ("מלך", "ח", "וקם")),
                ("en", 2, ("living", "and", "everlasting", "king")),
            ],
        )
        self.assertEqual(coverage.checked, {"he": 2, "en": 2})
        self.assertIn("test_siddur / L / he 2: missing", coverage.report())

    def test_everything_written_is_covered(self):
        coverage = check_work(
            WORK,
            [
                self.leaf(
                    he=("<b>מוֹדֶה אֲנִי</b> לְפָנֶיךָ",), en=("I give thanks before You",)
                )
            ],
            {"L": "place"},
            set(),
            self.root,
        )
        self.assertEqual(coverage.missing, [])

    def test_unplaced_and_borrowed_leaves_are_not_checked(self):
        unplaced = check_work(WORK, [self.leaf()], {"L": None}, set(), self.root)
        borrowed = check_work(WORK, [self.leaf()], {"L": "place"}, {"L"}, self.root)
        self.assertEqual((unplaced.missing, borrowed.missing), ([], []))
        self.assertEqual(unplaced.checked, {})

    def test_english_the_files_transform_is_reported_apart_hebrew_never(self):
        rubric = ("living", "and", "everlasting", "king")
        transformed = {
            "L": {
                ("he", 2): [(("מלך", "ח", "וקם"), "wording")],
                ("en", 2): [(rubric, "wording")],
            }
        }
        coverage = check_work(
            WORK,
            [self.leaf()],
            {"L": "place"},
            set(),
            self.root,
            transformed=transformed,
        )
        self.assertEqual([(m.lang, m.index) for m in coverage.missing], [("he", 2)])
        self.assertEqual(
            [(m.lang, m.index, m.reason) for m in coverage.transformed],
            [("en", 2, "wording")],
        )
        self.assertNotIn("living", coverage.report(transformed=False))
        self.assertIn("living", coverage.report())
        self.assertIn("[wording]", coverage.report())

    def test_only_the_transformed_rubrics_own_words_are_exempt(self):
        # the segment holds the rubric and a phrase's words too: the phrase's words are missing
        leaf = self.leaf(
            en=(
                "I give thanks before You",
                "<i>Said standing:</i> living and everlasting King",
            )
        )
        transformed = {"L": {("en", 2): [(("said", "standing"), "navigation")]}}
        coverage = check_work(
            WORK, [leaf], {"L": "place"}, set(), self.root, transformed=transformed
        )
        self.assertEqual(
            [(m.lang, m.index, m.words, m.reason) for m in coverage.transformed],
            [("en", 2, ("said", "standing"), "navigation")],
        )
        self.assertEqual(
            [(m.lang, m.index, m.words) for m in coverage.missing],
            [
                ("he", 2, ("מלך", "ח", "וקם")),
                ("en", 2, ("living", "and", "everlasting", "king")),
            ],
        )

    def test_a_navigation_rubric_that_quotes_the_text_after_it_is_never_found_there(
        self,
    ):
        # "Continue: 'I give thanks'": the words stand in the place, as the next text's, but the
        # rubric is not written; it is transformed, never matched
        leaf = self.leaf(
            he=("<b>מוֹדֶה אֲנִי</b> לְפָנֶיךָ", ""),
            en=("I give thanks before You", "Continue: I give thanks"),
        )
        rubric = ("continue", "i", "give", "thanks")
        transformed = {"L": {("en", 2): [(rubric, "navigation")]}}
        coverage = check_work(
            WORK, [leaf], {"L": "place"}, set(), self.root, transformed=transformed
        )
        self.assertEqual(coverage.missing, [])
        self.assertEqual(
            [(m.index, m.words, m.reason) for m in coverage.transformed],
            [(2, rubric, "navigation")],
        )

    def test_a_footnote_is_looked_for_in_the_standoff_notes(self):
        he = self.root / WORK.projects["en"]
        write(
            he,
            "modeh.xml",
            f'<tei:div corresp="{T}prayer:modeh"><tei:p>I give thanks<tei:anchor xml:id="n1"/> before You</tei:p></tei:div>',
            '<tei:standOff type="notes"><tei:note type="commentary" target="#n1">Said on waking.</tei:note></tei:standOff>',
            lang="en",
        )
        leaf = self.leaf(
            he=("<b>מוֹדֶה אֲנִי</b> לְפָנֶיךָ",),
            en=(
                'I give thanks<sup class="footnote-marker">1</sup><i class="footnote">Said on waking.</i> before You',
            ),
        )
        coverage = check_work(WORK, [leaf], {"L": "place"}, set(), self.root)
        self.assertEqual(coverage.missing, [])

    def test_a_transclusion_no_project_resolves_is_reported(self):
        for lang in ("he", "en"):
            write(
                self.root / WORK.projects[lang],
                "siddur_place.xml",
                f'<tei:div corresp="{T}siddur:place"><j:transclude type="external" target="{T}prayer:gone"/></tei:div>',
                lang=lang,
            )
        coverage = check_work(WORK, [self.leaf()], {"L": "place"}, set(), self.root)
        self.assertEqual(
            coverage.unresolved, {"L": [T + "prayer:gone", T + "prayer:gone"]}
        )
        self.assertIn("found in no project", coverage.report())


class TestMissing(unittest.TestCase):
    def test_describe(self):
        missing = Missing(
            "w", "A / B", "en", 4, "footnote", ("a", "b"), ("a", "b", "c")
        )
        self.assertEqual(
            missing.describe(), "w / A / B / en 4 (footnote): missing 'a b'"
        )
        self.assertEqual(Coverage().report(), "")


if __name__ == "__main__":
    unittest.main()


class TestParts(unittest.TestCase):
    """A leaf written in parts (``conditions.yaml`` inside) is read from each part's place."""

    def test_the_parts_places_are_read_in_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for lang, first, second in (
                ("he", "מוֹדֶה אֲנִי לְפָנֶיךָ", "מֶלֶךְ חַי וְקַיָּם"),
                ("en", "I give thanks before You", "living and everlasting King"),
            ):
                project = root / WORK.projects[lang]
                write(
                    project,
                    "siddur_place_avodah.xml",
                    f'<tei:div corresp="{T}siddur:place/avodah"><tei:p>{first}</tei:p></tei:div>',
                    lang=lang,
                )
                write(
                    project,
                    "siddur_place.xml",
                    f'<tei:div corresp="{T}siddur:place"><tei:p>{second}</tei:p></tei:div>',
                    lang=lang,
                )
            leaf = Leaf(
                ("L",),
                (("L", "ל"),),
                ("<b>מוֹדֶה אֲנִי</b> לְפָנֶיךָ", "מֶלֶךְ חַי וְקַיָּם"),
                ("I give thanks before You", "living and everlasting King"),
            )
            whole = check_work(WORK, [leaf], {"L": "place"}, set(), root)
            self.assertEqual(
                [(m.lang, m.index) for m in whole.missing], [("he", 1), ("en", 1)]
            )
            parts = check_work(
                WORK,
                [leaf],
                {"L": "place"},
                set(),
                root,
                places={"L": [T + "siddur:place/avodah", T + "siddur:place"]},
            )
            self.assertEqual(parts.missing, [])
