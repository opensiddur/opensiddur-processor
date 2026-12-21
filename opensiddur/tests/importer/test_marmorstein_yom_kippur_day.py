"""The daytime witness owns its title, credits and physical scan provenance."""

import unittest

from opensiddur.importer.marmorstein_yom_kippur_day import (
    IDENTIFIER,
    PROJECTS,
    ROOT_URN,
)
from opensiddur.importer.marmorstein_yom_kippur_day.index import opening_document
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


if __name__ == "__main__":
    unittest.main()
