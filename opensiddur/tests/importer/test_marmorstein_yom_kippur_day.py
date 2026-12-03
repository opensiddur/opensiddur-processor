"""The daytime witness owns its title, credits and physical scan provenance."""

import unittest

from opensiddur.importer.marmorstein_yom_kippur_day import (
    IDENTIFIER,
    PROJECTS,
    ROOT_URN,
)
from opensiddur.importer.marmorstein_yom_kippur_day.build import opening_document
from opensiddur.importer.scan.authoring import TEI

N = {"tei": TEI}


class TestDaytimeFrontMatter(unittest.TestCase):
    def test_each_language_retains_the_physical_volume_frontmatter(self):
        pages = [
            {
                "scan_page": 3,
                "kind": "title",
                "language": "en",
                "lines": ["Synthetic title", "Synthetic credit", "Synthetic imprint"],
            }
        ]
        layouts = {"3": {"main": [0], "bylines": [[1]], "imprint": [2]}}
        for lang in ("he", "en"):
            with self.subTest(lang=lang):
                root = opening_document(lang, pages, layouts)
                self.assertEqual(
                    ROOT_URN + "@" + PROJECTS[lang],
                    root.find(
                        "tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno", N
                    ).text,
                )
                marker = root.find("tei:text/tei:front/tei:pb", N)
                self.assertIn(IDENTIFIER + "/page/n2", marker.get("facs"))
                self.assertIsNone(marker.get("n"))
                title = root.find("tei:text/tei:front/tei:titlePage", N)
                self.assertEqual(
                    "en", title.get("{http://www.w3.org/XML/1998/namespace}lang")
                )
                self.assertEqual(
                    ["Synthetic title", "Synthetic credit", "Synthetic imprint"],
                    ["".join(n.itertext()) for n in title],
                )

    def test_layout_cannot_drop_a_printed_line(self):
        pages = [
            {
                "scan_page": 2,
                "kind": "title",
                "language": "he",
                "lines": ["Title", "Credit", "Imprint"],
            }
        ]
        with self.assertRaisesRegex(ValueError, "cover each printed line once"):
            opening_document(
                "he", pages, {"2": {"main": [0], "bylines": [], "imprint": [2]}}
            )


class TestDaytimeMorningWitnesses(unittest.TestCase):
    def _unit(self, segments):
        return {
            "stem": "synthetic_excerpt",
            "urn": "urn:x-opensiddur:text:prayer:synthetic_excerpt",
            "title": {"he": "Synthetic"},
            "languages": {"he": segments},
        }

    def test_partial_chapters_have_distinct_scopes_without_printed_numbers(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            literal_witness,
        )

        segments = [
            {
                "paragraph": 1,
                "source_reference": f"urn:x-opensiddur:text:bible:psalms/1/{verse}",
                "source": f"urn:x-opensiddur:text:bible:psalms/1/{verse}",
                "fragments": [{"scan": "s8", "printed_page": "2", "text": text}],
            }
            for verse, text in [(1, "מלה"), (2, "מלים")]
        ]
        root = literal_witness(self._unit(segments), "he")
        chapters = root.xpath(
            '//tei:milestone[@unit="chapter"][@corresp]', namespaces=N
        )
        self.assertTrue(chapters)
        self.assertEqual(len(chapters), len({n.get("corresp") for n in chapters}))
        self.assertTrue(all(n.get("corresp").startswith(ROOT_URN) for n in chapters))
        self.assertTrue(
            all(
                n.get("source") == "urn:x-opensiddur:text:bible:psalms/1"
                for n in chapters
            )
        )
        self.assertFalse(
            root.xpath(
                '//tei:milestone[@unit="chapter" or @unit="verse"][@n]', namespaces=N
            )
        )

    def test_half_verse_semantics_survive_number_suppression(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            literal_witness,
        )

        verse = "urn:x-opensiddur:text:bible:psalms/55/15"
        unit = self._unit(
            [
                {
                    "paragraph": 1,
                    "source_reference": verse,
                    "source": verse,
                    "source_reference_part": {
                        "unit": "half-verse",
                        "n": "b",
                        "corresp": verse + "/b",
                    },
                    "fragments": [{"scan": "s8", "printed_page": "2", "text": "מלה"}],
                }
            ]
        )
        root = literal_witness(unit, "he")
        markers = root.xpath(
            '//tei:milestone[@unit="half-verse"][@corresp]', namespaces=N
        )
        self.assertEqual(["b"], [n.get("n") for n in markers])

    def test_complete_paragraph_ranges_have_a_caller_boundary(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.morning import (
            service_document,
        )

        keys = ("yigdal", "eizehu_meqoman", "middot")
        units = {
            key: {
                "stem": key,
                "urn": "urn:x-opensiddur:text:prayer:" + key,
                "languages": {"he": []},
            }
            for key in keys
        }
        plan = {
            "documentary_order": [{"key": key} for key in keys],
            "local_instructions": [],
        }
        _, preface = service_document(plan, units, "he", {})
        ns = {**N, "j": "http://jewishliturgy.org/ns/jlptei/2"}
        paragraphs = preface.xpath("//tei:p[j:transclude]", namespaces=ns)
        self.assertEqual(len(paragraphs), 2)
        self.assertEqual(
            [p[0].get("target").split("@")[0].rsplit(":", 1)[-1] for p in paragraphs],
            ["eizehu_meqoman", "middot"],
        )
