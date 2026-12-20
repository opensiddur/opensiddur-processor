"""First-day modules day two reprints, and the printed pages of its scans."""

import json
import tempfile
import unicodedata
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2 import PROJECTS, reprints
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import folios
from opensiddur.importer.marmorstein_rosh_hashanah_2.reprints import (
    DAY_ONE_PROJECT,
    remapped,
)
from opensiddur.importer.scan.authoring import element

NS = {
    "t": "http://www.tei-c.org/ns/1.0",
    "j": "http://jewishliturgy.org/ns/jlptei/2",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
URN = "urn:x-opensiddur:text:siddur:invented"
FOLIOS = {10: "1", 11: "2", 12: "3"}


def body_div(root):
    return root.find("t:text/t:body/t:div", NS)


def local(node):
    name = etree.QName(node).localname
    return f"{name}:{node.get('unit')}" if node.get("unit") else name


def donor():
    """A first-day module as its importer writes it, on first-day page 153."""
    tei, xml = "{%s}" % NS["t"], "{%s}" % NS["xml"]
    root = etree.Element(tei + "TEI", nsmap={"tei": NS["t"], "j": NS["j"]})
    root.set(xml + "lang", "he")
    description = element(element(root, "teiHeader"), "fileDesc")
    element(
        element(description, "editionStmt"),
        "edition",
        "Recorded in sources/marmorstein_rosh_hashanah_1/.",
    )
    publication = element(description, "publicationStmt")
    element(publication, "idno", f"{URN}@{DAY_ONE_PROJECT}", type="urn")
    bibl = element(element(description, "sourceDesc"), "bibl")
    element(bibl, "ptr", target=f"/{DAY_ONE_PROJECT}/index#project_source_bibl")
    element(bibl, "biblScope", unit="pages", **{"from": "153", "to": "153"})
    div = element(element(element(root, "text"), "body"), "div", corresp=URN)
    paragraph = element(div, "p")
    day_one = "https://archive.org/download/x-day-one-y/page/n322.jpg"
    element(paragraph, "pb", ed="1965", n="153", facs=day_one)
    element(paragraph, "seg", "עֵינֵי כֹל", source=URN + "/a")
    return root


class RemapTests(unittest.TestCase):
    def test_reprint_takes_this_volumes_pages_project_and_readings(self):
        spec = {
            "stem": "reprint",
            "donor": "x",
            "scans": {"323": 11},
            "urn": URN + "_reprint",
            "readings": [{"first_day": "עֵינֵי", "printed": "עֵֽינֵי"}],
        }
        root = remapped(donor(), spec, FOLIOS)
        self.assertIn(
            "marmorstein_rosh_hashanah_2", root.findtext(".//t:edition", namespaces=NS)
        )
        self.assertTrue(
            root.findtext(".//t:idno", namespaces=NS).endswith("@" + PROJECTS["he"])
        )
        self.assertIn("#day_two_source_bibl", root.find(".//t:ptr", NS).get("target"))
        self.assertEqual(root.find(".//t:biblScope", NS).get("from"), "2")
        pb = root.find(".//t:p/t:pb", NS)
        self.assertEqual(pb.get("n"), "2")
        self.assertIn("/n10.jpg", pb.get("facs"))
        self.assertNotIn("day-one", pb.get("facs"))
        self.assertEqual(body_div(root).get("corresp"), URN + "_reprint")
        self.assertEqual(root.find(".//t:seg", NS).get("source"), URN + "_reprint/a")
        seg = root.find(".//t:seg", NS)
        self.assertIn(unicodedata.normalize("NFKD", "עֵֽינֵי"), seg.text)
        self.assertEqual(local(body_div(root)[0]), "pb")

    def test_renaming_touches_only_the_urn_and_its_descendants(self):
        root = donor()
        seg = root.find(".//t:seg", NS)
        seg.set("corresp", URN + "_other")
        seg.set("next", "#" + URN + "/a")
        spec = {
            "stem": "r",
            "donor": "x",
            "scans": {"323": 11},
            "urn": URN + "/reprint",
        }
        built = remapped(root, spec, FOLIOS)
        seg = built.find(".//t:seg", NS)
        self.assertEqual(seg.get("corresp"), URN + "_other")
        self.assertEqual(seg.get("next"), "#" + URN + "/reprint/a")
        self.assertEqual(seg.get("source"), URN + "/reprint/a")
        self.assertTrue(
            built.findtext(".//t:idno", namespaces=NS).startswith(URN + "/reprint@")
        )

    def test_page_breaks_moved_into_the_paragraph_keep_their_order(self):
        root = donor()
        div = body_div(root)
        paragraph = div.find("t:p", NS)
        paragraph.remove(paragraph.find("t:pb", NS))
        paragraph.text = "פתח"
        for leaf in (322, 323):
            pb = etree.Element("{%s}pb" % NS["t"], ed="1965", n="x")
            pb.set("facs", f"https://archive.org/download/x-day-one-y/page/n{leaf}.jpg")
            div.insert(list(div).index(paragraph), pb)
        spec = {
            "stem": "r",
            "donor": "x",
            "scans": {"323": 11, "324": 12},
            "pages_in_paragraph": True,
        }
        built = body_div(remapped(root, spec, FOLIOS)).find("t:p", NS)
        breaks = built.findall("t:pb", NS)
        self.assertEqual([pb.get("n") for pb in breaks], ["2", "3"])
        self.assertIsNone(built.text)
        self.assertTrue(breaks[-1].tail.startswith("פתח"))

    def test_a_pin_to_a_reprinted_urn_points_at_the_reprint(self):
        root = donor()
        paragraph = body_div(root).find("t:p", NS)
        psalm = "urn:x-opensiddur:text:bible:psalms/24"
        for target in (URN + "/b", psalm, psalm + "/5"):
            transclude = etree.SubElement(paragraph, "{%s}transclude" % NS["j"])
            transclude.set("target", f"{target}@{DAY_ONE_PROJECT}")
        spec = {"stem": "r", "donor": "x", "scans": {"323": 11}, "opening_page": False}
        built = remapped(root, spec, FOLIOS, reprinted=frozenset({URN + "/b", psalm}))
        reprint, chapter, verse = built.findall(".//j:transclude", NS)
        self.assertEqual(reprint.get("target"), f"{URN}/b@{PROJECTS['he']}")
        self.assertEqual(chapter.get("target"), f"{psalm}@{PROJECTS['he']}")
        # A verse of a reprinted chapter may have its home elsewhere.
        self.assertTrue(verse.get("target").endswith("@" + DAY_ONE_PROJECT))

    def test_without_an_opening_page_no_break_is_added(self):
        root = donor()
        paragraph = body_div(root).find("t:p", NS)
        paragraph.remove(paragraph.find("t:pb", NS))
        spec = {"stem": "r", "donor": "x", "scans": {"323": 11}, "opening_page": False}
        self.assertIsNone(remapped(root, spec, FOLIOS).find(".//t:pb", NS))
        spec["opening_page"] = True
        self.assertEqual(local(body_div(remapped(donor(), spec, FOLIOS))[0]), "pb")

    def test_a_reading_must_occur_once(self):
        spec = {
            "stem": "reprint",
            "donor": "x",
            "scans": {"323": 11},
            "readings": [{"first_day": "פּוֹתֵחַ", "printed": "x"}],
        }
        with self.assertRaisesRegex(ValueError, "must occur once"):
            remapped(donor(), spec, FOLIOS)


class FolioTests(unittest.TestCase):
    def test_page_records_fill_and_must_agree_with_pages_json(self):
        with tempfile.TemporaryDirectory() as directory:
            book = Path(directory)
            (book / "pages.json").write_text(
                json.dumps(
                    {
                        "pages": [
                            {"scan_page": 1, "printed_page": "a"},
                            {"scan_page": 2, "printed_page": None},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            evidence = book / "batches" / "appendices_s357_s385" / "scan_evidence.json"
            evidence.parent.mkdir(parents=True)
            evidence.write_text(
                json.dumps({"2": {"scan_page": 2, "printed_page": "b"}}),
                encoding="utf-8",
            )
            self.assertEqual(folios(book), {1: "a", 2: "b"})
            evidence.write_text(
                json.dumps({"1": {"scan_page": 1, "printed_page": "z"}}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Scan 1"):
                folios(book)


class PlacedReprintTests(unittest.TestCase):
    """A reprint printed in place is built apart from the files (#451)."""

    def test_in_place_reprints_are_built_only_when_asked(self):
        donor = etree.fromstring(
            '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader/><text><body>'
            '<div corresp="urn:x-opensiddur:text:siddur:invented"><p>א</p></div>'
            "</body></text></TEI>"
        )
        specs = [
            {"stem": "filed", "donor": "d", "scans": {}, "opening_page": False},
            {
                "stem": "placed",
                "donor": "d",
                "scans": {},
                "opening_page": False,
                "in_place": True,
            },
        ]
        with patch.object(reprints, "first_day_modules", return_value={"d": donor}):
            stems = {
                placed: [
                    path.stem
                    for path, _ in reprints.reprinted_documents(
                        Path("s"), Path("p"), specs, {}, placed=placed
                    )
                ]
                for placed in (False, True)
            }
        self.assertEqual(stems, {False: ["filed"], True: ["placed"]})
        self.assertEqual(reprints.reprinted_documents(Path("s"), Path("p"), [], {}), [])
