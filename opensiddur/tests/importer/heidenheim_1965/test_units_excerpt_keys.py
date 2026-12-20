"""The opt-in unit keys of the scans 1–81 excerpts, on invented units."""

import unittest

from lxml import etree

from opensiddur.importer.heidenheim_1965 import units
from opensiddur.importer.heidenheim_1965.volume import Volume
from opensiddur.importer.scan.authoring import TEI, XML, element

NS = {"t": TEI, "j": "http://jewishliturgy.org/ns/jlptei/2"}
BIBLE = "urn:x-opensiddur:text:bible:psalms/7/"


def header(lang, project, title, urn, *, index=False):
    root = etree.Element(f"{{{TEI}}}TEI", nsmap={"tei": TEI})
    root.set(XML + "lang", lang)
    desc = element(element(root, "teiHeader"), "fileDesc")
    element(element(desc, "titleStmt"), "title", title)
    element(element(desc, "publicationStmt"), "idno", urn)
    element(element(desc, "sourceDesc"), "bibl")
    return root, element(element(root, "text"), "body")


VOLUME = Volume("invented_item", {"he": "invented-he"}, header, "invented-expanded")


def fragment(text, scan="s10", page="5", **fields):
    return {"scan": scan, "printed_page": page, "text": text, **fields}


def render(*segments, **fields):
    unit = {
        "stem": "invented",
        "urn": "urn:x-opensiddur:text:prayer:invented",
        "title": {"he": "בדיקה"},
        "languages": {"he": list(segments)},
        # The page opens the division, outside the paragraph.
        "opening_page": {"he": True},
        **fields,
    }
    return units.unit_document(unit, "he", VOLUME)


def paragraph(root):
    return root.find(".//t:body//t:p", NS)


def shape(parent):
    """The children of ``parent`` as (local name, attributes) pairs."""
    return [(etree.QName(child).localname, dict(child.attrib)) for child in parent]


class ExactUnitTests(unittest.TestCase):
    def quoted(self, source, text="אב גד", before="", after=""):
        return render(
            {
                "paragraph": 1,
                "fragments": [
                    fragment(
                        before + text + after,
                        quotations=[
                            {
                                "text": text,
                                "source_reference": source,
                                "exact_unit": True,
                            }
                        ],
                        join_next=True,
                    )
                ],
            }
        )

    def test_a_verse_has_a_context_chapter_and_its_own_milestone(self):
        p = paragraph(self.quoted(BIBLE + "3"))
        self.assertEqual(
            shape(p),
            [
                ("milestone", {"unit": "chapter", "n": "7"}),
                ("milestone", {"unit": "verse", "n": "3", "corresp": BIBLE + "3"}),
                ("seg", {"source": BIBLE + "3"}),
                ("milestone", {"unit": "verse"}),
                ("milestone", {"unit": "chapter"}),
            ],
        )
        self.assertEqual(p[2].text, "אב גד")
        # No empty text before or after the quotation.
        self.assertIsNone(p.text)
        self.assertIsNone(p[-1].tail)

    def test_a_half_verse_or_verse_part_names_only_its_own_unit(self):
        p = paragraph(self.quoted(BIBLE + "3/b"))
        self.assertEqual(
            shape(p)[1],
            ("milestone", {"unit": "half-verse", "n": "b", "corresp": BIBLE + "3/b"}),
        )
        self.assertEqual(shape(p)[2], ("seg", {"source": BIBLE + "3/b"}))
        self.assertEqual(shape(p)[3], ("milestone", {"unit": "half-verse"}))
        p = paragraph(self.quoted(BIBLE + "3/shimah"))
        self.assertEqual(shape(p)[1][1]["unit"], "verse-part")

    def test_the_words_around_it_stay_in_place(self):
        p = paragraph(self.quoted(BIBLE + "3", before="הו ", after=" זט"))
        self.assertEqual(p.text, "הו ")
        self.assertEqual(p[-1].tail, " זט")

    def test_other_quotation_keys_and_non_verse_sources_are_refused(self):
        with self.assertRaisesRegex(ValueError, "only its text and source"):
            render(
                {
                    "paragraph": 1,
                    "fragments": [
                        fragment(
                            "אב",
                            quotations=[
                                {
                                    "text": "אב",
                                    "source_reference": BIBLE + "3",
                                    "exact_unit": True,
                                    "inline_scope": True,
                                }
                            ],
                        )
                    ],
                }
            )
        with self.assertRaisesRegex(ValueError, "verse or verse-part"):
            self.quoted("urn:x-opensiddur:text:prayer:invented/a")


class ContinuousSourceTests(unittest.TestCase):
    def test_the_span_keeps_its_page_break_inside(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "corresp": BIBLE + "3",
                    "source": BIBLE + "3",
                    "continuous_source": True,
                    "fragments": [
                        fragment("אב"),
                        fragment("גד", scan="s11", page="6", join_next=True),
                    ],
                }
            )
        )
        [span] = p.findall("t:seg", NS)
        self.assertEqual(span.get("source"), BIBLE + "3")
        self.assertEqual(span.text, "אב ")
        [page] = span.findall("t:pb", NS)
        self.assertEqual(page.get("n"), "6")
        self.assertEqual(page.tail, "גד")

    def test_without_the_key_each_fragment_has_its_own_span(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "source": BIBLE + "3",
                    "fragments": [fragment("אב"), fragment("גד", scan="s11", page="6")],
                }
            )
        )
        self.assertEqual(len(p.findall("t:seg", NS)), 2)

    def test_it_needs_a_source_and_several_fragments(self):
        for segment in (
            {
                "paragraph": 1,
                "continuous_source": True,
                "fragments": [fragment("א"), fragment("ב")],
            },
            {
                "paragraph": 1,
                "source": BIBLE + "3",
                "continuous_source": True,
                "fragments": [fragment("א")],
            },
        ):
            with self.assertRaisesRegex(ValueError, "continuous source"):
                render(segment)


class MarkedVariantIdTests(unittest.TestCase):
    def test_the_variant_has_its_identity_and_one_feature_structure(self):
        feature = "urn:x-opensiddur:condition:prayer:invented/word"
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "fragments": [
                        fragment(
                            "מלכנו ",
                            optional_spans=[
                                {
                                    "printed": "מלכנו ",
                                    "text": "מלכנו ",
                                    "condition": feature,
                                    "marked_variant_id": "invented_word",
                                }
                            ],
                            join_next=True,
                        )
                    ],
                }
            )
        )
        scope, end = p.findall("j:*", NS)
        self.assertEqual(
            list(scope.attrib.items()),
            [(XML + "id", "invented_word"), ("type", "marked")],
        )
        self.assertEqual([etree.QName(child).localname for child in scope], ["fs"])
        self.assertEqual(scope[0].get("type"), "opensiddur:variant")
        self.assertEqual(scope[0][0].get("name"), feature)
        self.assertEqual(scope.tail, "מלכנו ")
        self.assertEqual(end.get("target"), "#invented_word")


if __name__ == "__main__":
    unittest.main()


class LanguageSpanTests(unittest.TestCase):
    def test_a_fragment_marks_its_words_in_another_language(self):
        root = render(
            {
                "paragraph": 1,
                "fragments": [
                    fragment(
                        "אב גד הו גד",
                        language_spans=[
                            {"text": "גד", "language": "arc-Hebr"},
                            {"text": "גד", "language": "arc-Hebr"},
                        ],
                    )
                ],
            }
        )
        foreign = paragraph(root).findall("t:foreign", NS)
        self.assertEqual(["גד", "גד"], [node.text for node in foreign])
        self.assertEqual({"arc-Hebr"}, {node.get(XML + "lang") for node in foreign})
        self.assertEqual("אב גד הו גד", "".join(paragraph(root).itertext()).strip())


class ContainerUnitTests(unittest.TestCase):
    SERIES = "urn:x-opensiddur:text:prayer:invented/verses"

    def test_a_container_can_be_a_prayer_part_that_ends_with_its_division(self):
        verses = [
            {
                "paragraph": 1,
                "container": self.SERIES,
                "container_unit": "prayer-part",
                "corresp": f"{self.SERIES}/{n}",
                "reference_unit": "verse",
                "fragments": [fragment(text)],
            }
            for n, text in (("a", "אב"), ("b", "גד"))
        ]
        after = {
            "paragraph": 2,
            "division": {"corresp": "urn:x-opensiddur:text:prayer:invented/after"},
            "fragments": [fragment("הו")],
        }
        root = render(*verses, after)
        first = paragraph(root)
        parts = [
            m.get("corresp")
            for m in first.iter(f"{{{TEI}}}milestone")
            if m.get("unit") == "prayer-part"
        ]
        # Opened before the verses and closed in the same paragraph.
        self.assertEqual([self.SERIES, None], parts)
        later = root.findall(".//t:div/t:div/t:p", NS)[-1]
        self.assertIsNone(later.find("t:milestone", NS))


DOCUMENTARY = [
    {
        "type": "opensiddur:variant",
        "features": {"urn:x-opensiddur:condition:prayer:invented/as_printed": True},
    }
]


class ConditionScopeTests(unittest.TestCase):
    def test_following_segments_end_the_scope_inside_the_paragraph(self):
        segments = [
            {
                "paragraph": 1,
                "conditions": DOCUMENTARY,
                "condition_following_segments": 1,
                "corresp": "urn:x-opensiddur:text:prayer:invented/line",
                "fragments": [fragment("אב")],
            },
            {"paragraph": 1, "fragments": [fragment("גד")]},
            {"paragraph": 2, "fragments": [fragment("הו")]},
        ]
        root = render(*segments)
        first, second = root.findall(".//t:p", NS)
        ends = first.findall("j:endConditional", NS)
        self.assertEqual(1, len(ends))
        # After the second segment's words, in the same paragraph.
        self.assertIn("גד", "".join(first.itertext()))
        self.assertIsNone(second.find("j:endConditional", NS))

    def test_following_segments_cannot_leave_the_paragraph(self):
        segments = [
            {
                "paragraph": 1,
                "conditions": DOCUMENTARY,
                "condition_following_segments": 1,
                "fragments": [fragment("אב")],
            },
            {"paragraph": 2, "fragments": [fragment("גד")]},
        ]
        with self.assertRaises(ValueError):
            render(*segments)

    def test_a_conditional_transclusion_is_gated_alone(self):
        segments = [
            {"paragraph": 1, "fragments": [fragment("אב")]},
            {
                "transclude": "urn:x-opensiddur:text:prayer:invented/inset",
                "conditions": DOCUMENTARY,
                "fragments": [],
            },
            {"paragraph": 2, "fragments": [fragment("גד")]},
        ]
        root = render(*segments)
        transclude = root.find(".//j:transclude", NS)
        self.assertEqual(
            "j:conditional",
            transclude.getprevious().tag.replace(
                "{http://jewishliturgy.org/ns/jlptei/2}", "j:"
            ),
        )
        self.assertEqual(
            "#" + transclude.getprevious().get(XML + "id"),
            transclude.getnext().get("target"),
        )


class SpeakerRoleTests(unittest.TestCase):
    def speaker(self, **speaker):
        root = render(
            {"paragraph": 1, "fragments": [fragment("אב")], "speaker": speaker}
        )
        return root.find(".//t:note[@type='description']", NS)

    def test_an_abbreviation_may_name_its_role_outright(self):
        note = self.speaker(
            abbr="קו״ח", expan="קהל וחזן", role="congregation_and_reader"
        )
        self.assertTrue(note.get("corresp").endswith("role/congregation_and_reader"))
        self.assertEqual(note.findtext("t:choice/t:abbr", namespaces=NS), "קו״ח")

    def test_without_a_role_the_expansion_names_it(self):
        note = self.speaker(abbr="קו״ח", expan="קהל וחזן")
        self.assertTrue(note.get("corresp").endswith("role/reader_and_congregation"))

    def test_an_unknown_role_is_refused(self):
        with self.assertRaises(ValueError):
            self.speaker(label="X", role="choir", language="en")


class PageIndicatorTests(unittest.TestCase):
    """A module names its pages with page breaks, never on its division."""

    def unit(self, **opening):
        return render(
            {"paragraph": 1, "fragments": [fragment("אב גד", **opening)]},
            opening_page={},
        )

    def breaks(self, root):
        return root.findall(".//t:body//t:pb", NS)

    def test_the_division_names_no_page(self):
        root = self.unit()
        self.assertFalse(root.xpath("//t:div[@facs]", namespaces=NS))

    def test_a_module_opening_mid_page_begins_with_a_page_indicator(self):
        root = self.unit(page_start=False)
        division = root.find(".//t:body/t:div", NS)
        first = division[0]
        self.assertEqual(etree.QName(first).localname, "pb")
        self.assertEqual(first.get("type"), "context")
        self.assertEqual(first.get("n"), "5")
        self.assertEqual(len(self.breaks(root)), 1)

    def test_a_page_beginning_with_the_module_is_a_real_page_break(self):
        root = render({"paragraph": 1, "fragments": [fragment("אב גד")]})
        (mark,) = self.breaks(root)
        self.assertIsNone(mark.get("type"))

    def test_an_opening_page_that_does_not_begin_is_a_page_indicator(self):
        root = render(
            {"paragraph": 1, "fragments": [fragment("אב גד", page_start=False)]}
        )
        (mark,) = self.breaks(root)
        self.assertEqual(mark.get("type"), "context")

    def test_no_indicator_when_the_page_begins_inside_the_module(self):
        root = render(
            {
                "paragraph": 1,
                "fragments": [
                    fragment("אב", page_start=False),
                    fragment("גד", scan="s11", page="6"),
                ],
            },
            opening_page={},
        )
        marks = self.breaks(root)
        # The opening page's words precede the first break: restate it first.
        self.assertEqual([m.get("n") for m in marks], ["5", "6"])
        self.assertEqual([m.get("type") for m in marks], ["context", None])

    def test_opening_page_context_is_skipped_after_a_leading_break(self):
        division = etree.Element(f"{{{TEI}}}div")
        units.source_page_break(division, {"scan": "s3", "printed_page": "1"}, "x")
        element(division, "p", "אב")
        units.opening_page_context(division, {"scan": "s2", "printed_page": "0"}, "x")
        self.assertEqual(len(division.findall(f"{{{TEI}}}pb")), 1)


class EveningShapeTests(unittest.TestCase):
    """What Yom Kippur eve's evening service needs of a unit (#416)."""

    def test_a_division_may_name_the_text_it_is_a_version_of(self):
        root = render(
            {
                "paragraph": 1,
                "division": {
                    "corresp": "urn:x-opensiddur:text:siddur:invented/kaddish",
                    "source": "urn:x-opensiddur:text:prayer:kaddish/chatzi",
                },
                "fragments": [fragment("אב")],
            }
        )
        (inner,) = root.xpath("//t:div/t:div", namespaces=NS)
        self.assertEqual(
            inner.get("source"), "urn:x-opensiddur:text:prayer:kaddish/chatzi"
        )

    def test_a_run_of_verses_names_its_excerpt_once(self):
        verse = "urn:x-opensiddur:text:bible:deuteronomy/6/"
        context = "urn:x-opensiddur:text:prayer:invented/quotation/deuteronomy/6"
        root = render(
            *(
                {
                    "paragraph": 1,
                    "corresp": verse + n,
                    "source": verse + n,
                    "source_type": "quotation",
                    "chapter_context": context,
                    "fragments": [fragment(text)],
                }
                for n, text in (("5", "אב"), ("6", "גד"))
            )
        )
        chapters = root.xpath("//t:milestone[@unit='chapter'][@n]", namespaces=NS)
        self.assertEqual([c.get("corresp") for c in chapters], [context])

    def test_a_fragment_may_keep_its_printed_face(self):
        root = render({"paragraph": 1, "fragments": [fragment("אב", rend="italic")]})
        self.assertEqual(paragraph(root).find("t:hi", NS).get("rend"), "italic")
