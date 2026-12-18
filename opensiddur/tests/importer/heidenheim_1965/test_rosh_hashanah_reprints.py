"""Synthetic checks for folding the Rosh Hashanah volumes' reprints into one home."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965 import rosh_hashanah_reprints as rr
from opensiddur.importer.marmorstein_rosh_hashanah_1 import PROJECTS as FIRST_DAY

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}
TEXT = "urn:x-opensiddur:text:"
CONDITION = "urn:x-opensiddur:condition:"
HE, EN = FIRST_DAY["he"], FIRST_DAY["en"]
HOME = "prayer:amidah/adonai_sefatai"
REPRINT = "prayer:amidah/musaf_rosh_hashanah/adonai_sefatai"
TABLE = (
    f"{HOME}\t=\tarvit\tchol/minchah|rosh_hashanah/arvit\t\n"
    f"{HOME}\t{REPRINT}\tmusaf\trosh_hashanah/musaf\t\n"
)


def table(text=TABLE):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "table.tsv"
        path.write_text(text, encoding="utf-8")
        return rr.load_table(path)


def document(body):
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}"><tei:text><tei:body>'
        f"{body}</tei:body></tei:text></tei:TEI>"
    )


def passage(text, page, words):
    return document(
        f'<tei:div corresp="{TEXT}{text}">'
        f'<tei:pb ed="1965" facs="n{page}.jpg" n="{page}"/>'
        f"<tei:p>{words}</tei:p></tei:div>"
    )


class TestTable(unittest.TestCase):
    def test_a_table_names_homes_wordings_and_places(self):
        loaded = table()
        self.assertEqual(loaded.groups, {HOME: [REPRINT]})
        self.assertEqual(loaded.home_of(), {REPRINT: HOME})
        self.assertEqual(
            loaded.conditions(HOME),
            [f"{CONDITION}{HOME}/arvit", f"{CONDITION}{HOME}/musaf"],
        )

    def test_the_translation_may_print_a_text_first_elsewhere(self):
        loaded = table()
        self.assertEqual(rr._place(loaded, HOME, 1, HE), "chol/minchah")
        self.assertEqual(rr._place(loaded, HOME, 1, EN), "rosh_hashanah/arvit")
        self.assertEqual(rr._place(loaded, REPRINT, 1, EN), "rosh_hashanah/musaf")

    def test_a_reprint_needs_its_homes_line_first(self):
        with self.assertRaisesRegex(ValueError, "no line before it"):
            table(f"{HOME}\t{REPRINT}\tmusaf\trosh_hashanah/musaf\t\n")

    def test_a_named_reprint_needs_a_named_home(self):
        with self.assertRaisesRegex(ValueError, "it has none"):
            table(
                f"{HOME}\t=\t\tchol/minchah\t\n"
                f"{HOME}\t{REPRINT}\tmusaf\trosh_hashanah/musaf\t\n"
            )

    def test_two_printings_in_one_place_are_an_error(self):
        # a break names its printing by its place: the two could not be told apart
        with self.assertRaisesRegex(ValueError, "share a place"):
            table(
                f"{HOME}\t=\tarvit\trosh_hashanah/musaf\t\n"
                f"{HOME}\t{REPRINT}\tmusaf\trosh_hashanah/musaf\t\n"
            )

    def test_a_part_of_a_reprint_is_a_part_of_its_home(self):
        loaded = table()
        self.assertEqual(rr.home_urn(TEXT + REPRINT + "/text", loaded), TEXT + HOME)
        self.assertEqual(
            rr.home_urn(TEXT + "prayer:other", loaded), TEXT + "prayer:other"
        )


class TestFold(unittest.TestCase):
    def fold(self):
        self.index = document(
            '<tei:div corresp="urn:x-opensiddur:text:siddur:rosh_hashanah/musaf">'
            f'<j:transclude type="external" target="{TEXT}{REPRINT}@{HE}"/>'
            "</tei:div>"
        )
        documents = [
            (f"/p/{HE}/home.xml", passage(HOME, 3, "אֲדֹנָי שְׂפָתַי תִּפְתָּח:")),
            (f"/p/{HE}/musaf.xml", passage(REPRINT, 90, "אֲדֹנָי שְׂפָתַי תִּפְתָּח׃")),
            (f"/p/{HE}/index.xml", self.index),
        ]
        obsolete = []
        kept = rr.fold(documents, obsolete, table())
        return {Path(path).name: root for path, root, *_ in kept}, obsolete

    def test_the_reprint_is_removed_and_its_call_sets_the_home(self):
        kept, obsolete = self.fold()
        self.assertEqual(obsolete, [Path(f"/p/{HE}/musaf.xml")])
        self.assertEqual(sorted(kept), ["home.xml", "index.xml"])
        call = self.index.find(".//j:transclude", NS)
        self.assertEqual(call.get("target"), f"{TEXT}{HOME}@{HE}")
        declared = {
            f.get("name"): f.find("tei:binary", NS).get("value")
            for f in self.index.iterfind(".//j:declare/tei:fs/tei:f", NS)
        }
        self.assertEqual(
            declared,
            {f"{CONDITION}{HOME}/arvit": "false", f"{CONDITION}{HOME}/musaf": "true"},
        )

    def test_each_printing_keeps_its_wording_and_its_page_in_one_home(self):
        kept, _ = self.fold()
        home = kept["home.xml"]
        choices = home.findall(".//tei:choice", NS)
        self.assertEqual(len(choices), 2)
        pages, words = choices
        self.assertEqual(
            [
                (o.get("corresp").rsplit("/", 1)[-1], [b.get("ed") for b in o])
                for o in pages
            ],
            [("arvit", ["1965 chol/minchah"]), ("musaf", ["1965 rosh_hashanah/musaf"])],
        )
        # the breaks stand before the words, inside the paragraph
        self.assertEqual(pages.getparent().tag, f"{{{TEI}}}p")
        # only the closing punctuation differs
        self.assertEqual([o.text for o in words.iterfind("j:option", NS)], [":", "׃"])

    def test_a_word_punctuated_otherwise_is_a_wording_of_that_word_alone(self):
        # a period for a colon after a word that markup (a divine name) follows: the
        # run is the word and its punctuation, not the next word
        documents = [
            (
                f"/p/{HE}/home.xml",
                passage(HOME, 3, "שְׂפָתַי. <j:divineName>יְיָ</j:divineName> פִּי"),
            ),
            (
                f"/p/{HE}/musaf.xml",
                passage(REPRINT, 90, "שְׂפָתַי: <j:divineName>יְיָ</j:divineName> פִּי"),
            ),
            (
                f"/p/{HE}/index.xml",
                document(
                    '<tei:div corresp="urn:x-opensiddur:text:siddur:rosh_hashanah/musaf">'
                    f'<j:transclude type="external" target="{TEXT}{REPRINT}@{HE}"/>'
                    "</tei:div>"
                ),
            ),
        ]
        kept = {
            Path(path).name: root for path, root, *_ in rr.fold(documents, [], table())
        }
        _, words = kept["home.xml"].findall(".//tei:choice", NS)
        self.assertEqual(
            [o.text for o in words.iterfind("j:option", NS)], ["שְׂפָתַי.", "שְׂפָתַי:"]
        )

    def test_a_reprint_without_its_home_is_an_error(self):
        documents = [(f"/p/{HE}/musaf.xml", passage(REPRINT, 90, "אֲדֹנָי:"))]
        with self.assertRaisesRegex(ValueError, "printed without"):
            rr.fold(documents, [], table())


if __name__ == "__main__":
    unittest.main()
