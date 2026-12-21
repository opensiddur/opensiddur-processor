"""The opt-in `printing_pages` fragment key: a text printed more than once keeps every
printing's page breaks before the same words (Yom Kippur day Minchah and Ne'ilah)."""

import unittest

from opensiddur.importer.heidenheim_1965.modules import module_document
from opensiddur.importer.marmorstein_yom_kippur_day.modules import stage
from opensiddur.tests.importer.heidenheim_1965.test_units_excerpt_keys import (
    NS,
    fragment,
    render,
)

MINCHAH = "yom_kippur/daytime/minchah/rows/invented"
NEILAH = "yom_kippur/daytime/neilah/rows/invented"


def breaks(root):
    return [
        (pb.get("n"), pb.get("ed"), pb.get("type"))
        for pb in root.find(".//t:body", NS).iter("{*}pb")
    ]


def printing(page, scan, place, **fields):
    return {"scan": scan, "printed_page": page, "printing": place, **fields}


class PrintingPagesTests(unittest.TestCase):
    def test_every_printing_names_its_place(self):
        root = render(
            {
                "paragraph": 1,
                "fragments": [
                    fragment(
                        "אב ",
                        scan="s532",
                        page="274",
                        printing_pages=[
                            printing("274", "s532", MINCHAH),
                            printing("334", "s636", NEILAH),
                        ],
                    ),
                    fragment("גד", scan="s532", page="274"),
                ],
            }
        )
        self.assertEqual(
            [
                ("274", "1965", None),
                ("274", "1965 " + MINCHAH, None),
                ("334", "1965 " + NEILAH, None),
            ],
            breaks(root),
        )

    def test_printing_pages_in_the_middle_of_the_text(self):
        root = render(
            {
                "paragraph": 1,
                "fragments": [
                    fragment(
                        "אב ",
                        scan="s532",
                        page="274",
                        printing_pages=[
                            printing("274", "s532", MINCHAH, context=True),
                        ],
                    ),
                    fragment(
                        "גד",
                        scan="s532",
                        page="274",
                        printing_pages=[printing("335", "s638", NEILAH)],
                    ),
                ],
            }
        )
        self.assertEqual(
            [
                ("274", "1965", None),
                ("274", "1965 " + MINCHAH, "context"),
                ("335", "1965 " + NEILAH, None),
            ],
            breaks(root),
        )
        self.assertEqual(
            "אבגד", "".join(root.find(".//t:p", NS).itertext()).replace(" ", "")
        )

    def test_a_page_marker_cannot_restate_printing_pages(self):
        with self.assertRaises(ValueError):
            render(
                {
                    "paragraph": 1,
                    "page_marker": True,
                    "fragments": [
                        fragment(
                            "אב",
                            printing_pages=[printing("5", "s10", MINCHAH)],
                        )
                    ],
                }
            )


class StageTests(unittest.TestCase):
    def unit(self, **fields):
        return {
            "stem": "invented",
            "urn": "urn:x-opensiddur:text:prayer:invented",
            "title": {"he": "בדיקה"},
            "languages": {
                "he": [
                    {
                        "paragraph": n,
                        "corresp": f"urn:x-opensiddur:text:prayer:invented/part_{n}",
                        "fragments": [
                            fragment("אב", scan="s532", page="274", **fields)
                        ],
                    }
                    for n in (1, 2)
                ]
            },
        }

    def test_a_single_printing_repeats_its_page_after_each_part(self):
        root = module_document(self.unit(), "he", stage())
        self.assertIn(("274", "1965", "context"), breaks(root))

    def test_printings_keep_their_own_page_indicators(self):
        root = module_document(
            self.unit(
                printing_pages=[
                    printing("274", "s532", MINCHAH),
                    printing("334", "s636", NEILAH),
                ]
            ),
            "he",
            stage(),
        )
        # No repeated page: it would name one printing's page for both.
        self.assertNotIn("context", [kind for _, _, kind in breaks(root)])


if __name__ == "__main__":
    unittest.main()
