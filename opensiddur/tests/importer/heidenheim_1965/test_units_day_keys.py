"""The opt-in unit keys of the Yom Kippur day modules (scans 5–261), on invented units."""

import unittest

from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    NS,
    fragment,
    paragraph,
    render,
)

PRAYER = "urn:x-opensiddur:text:prayer:invented"
VERSE = "urn:x-opensiddur:text:bible:psalms/7/1"


def milestones(parent):
    return [(m.get("unit"), m.get("corresp")) for m in parent.iter("{*}milestone")]


class PhraseTests(unittest.TestCase):
    def test_a_phrase_is_one_span_with_its_identity(self):
        p = paragraph(
            render(
                {
                    "paragraph": 1,
                    "fragments": [
                        fragment("אב ", phrase_corresp="urn:x-opensiddur:metsudah:x/1"),
                        fragment("גד"),
                    ],
                }
            )
        )
        seg = p.find("t:seg", NS)
        self.assertEqual("urn:x-opensiddur:metsudah:x/1", seg.get("corresp"))
        self.assertEqual("אב", "".join(seg.itertext()).strip())


class QuotationTests(unittest.TestCase):
    def quotation(self, **fields):
        return render(
            {
                "paragraph": 1,
                "corresp": PRAYER + "/part_1",
                "fragments": [fragment("אב")],
            },
            {
                "paragraph": 1,
                "source": VERSE,
                "source_type": "quotation",
                "source_reference": VERSE,
                "fragments": [fragment("גד")],
                **fields,
            },
        )

    def test_an_anonymous_quotation_verse_has_no_identity(self):
        p = paragraph(self.quotation(anonymous_reference=True))
        self.assertIn(("verse", None), milestones(p))
        self.assertNotIn(("verse", VERSE), milestones(p))

    def test_a_quotation_names_its_verse_by_default(self):
        self.assertIn(("verse", VERSE), milestones(paragraph(self.quotation())))

    def test_a_shallow_quote_context_is_kept_when_asked(self):
        shallow = {"chapter_corresp": PRAYER + "/chapter"}
        with self.assertRaises(ValueError):
            self.quotation(**shallow)
        root = render(
            {
                "paragraph": 1,
                "corresp": PRAYER + "/part_1",
                "fragments": [fragment("אב")],
            },
            {
                "paragraph": 1,
                "source": VERSE,
                "source_reference": VERSE,
                "fragments": [fragment("גד")],
                **shallow,
            },
            shallow_quote_contexts=True,
        )
        self.assertIn(("chapter", PRAYER + "/chapter"), milestones(paragraph(root)))


class ContinuousSourceTests(unittest.TestCase):
    def test_a_quotation_in_a_poem_line_is_one_span(self):
        root = render(
            {
                "paragraph": 1,
                "source": VERSE,
                "source_type": "quotation",
                "continuous_source": True,
                "fragments": [
                    fragment("א", text_type="acrostic", join_next=True),
                    fragment("בג"),
                ],
            },
            poetry={"he": True},
        )
        quotations = root.findall('.//t:seg[@type="quotation"]', NS)
        self.assertEqual(1, len(quotations))
        self.assertEqual("אבג", "".join(quotations[0].itertext()).strip())
        self.assertIsNotNone(quotations[0].find('t:seg[@type="acrostic"]', NS))


class WithinChapterTests(unittest.TestCase):
    def verses(self, **fields):
        return render(
            {
                "paragraph": 1,
                "corresp": "urn:x-opensiddur:text:bible:psalms/7/1",
                "chapter_context": "urn:x-opensiddur:text:bible:psalms/7",
                "fragments": [fragment("אב ")],
            },
            {
                "paragraph": 1,
                "corresp": PRAYER + "/quote/psalms/7/2",
                "reference_unit": "verse",
                "end_reference": True,
                "fragments": [fragment("גד")],
                **fields,
            },
        )

    def test_a_verse_with_its_own_identity_closes_the_chapter_by_default(self):
        units_ = [u for u, _ in milestones(paragraph(self.verses()))]
        self.assertLess(
            units_.index("chapter", 1),
            [c for _, c in milestones(paragraph(self.verses()))].index(
                PRAYER + "/quote/psalms/7/2"
            ),
        )

    def test_a_verse_within_the_chapter_stays_in_it(self):
        found = milestones(paragraph(self.verses(within_chapter=True)))
        quote = found.index(("verse", PRAYER + "/quote/psalms/7/2"))
        # The chapter's only closing milestone comes after the quotation verse.
        closing = [i for i, m in enumerate(found) if m == ("chapter", None)]
        self.assertEqual(1, len(closing))
        self.assertGreater(closing[0], quote)


class SpeakerRoleTests(unittest.TestCase):
    def test_a_role_may_name_a_manner(self):
        root = render(
            {
                "paragraph": 1,
                "speaker": {"label": "החזן בקול", "role": "reader/aloud"},
                "fragments": [fragment("אב")],
            }
        )
        self.assertIn("החזן בקול", "".join(root.itertext()))

    def test_an_unknown_role_is_still_an_error(self):
        with self.assertRaises(ValueError):
            render(
                {
                    "paragraph": 1,
                    "speaker": {"label": "x", "role": "nobody/aloud"},
                    "fragments": [fragment("אב")],
                }
            )


if __name__ == "__main__":
    unittest.main()
