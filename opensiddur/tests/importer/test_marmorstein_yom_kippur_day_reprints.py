"""Synthetic checks for folding the daytime volume's exact reprints."""

import unittest

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import reprints

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}
XML_ID = "{http://www.w3.org/XML/1998/namespace}id"
TEXT = "urn:x-opensiddur:text:"
HOME = "prayer:sarnu"
REPRINT = "prayer:sarnu/musaf_yom_kippur"
HOME_PLACE = "yom_kippur/daytime/minchah/rows/minchah_sarnu"
REPRINT_PLACE = "yom_kippur/daytime/musaf/rows/musaf_sarnu"
BOOK = "book-he"


def document(body):
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}"><tei:text><tei:body>'
        f"{body}</tei:body></tei:text></tei:TEI>"
    )


def provider(text, first, second, *, page, turn):
    """A passage of two rows; a page turn before the word ``turn``."""
    words = second.split()
    second = (
        " ".join(words[:turn])
        + f' <tei:pb ed="1965" n="{page + 1}"/>'
        + " ".join(words[turn:])
    )
    return document(
        f'<tei:div corresp="{TEXT}{text}"><tei:div>'
        f'<tei:pb ed="1965" n="{page}"/>'
        f'<tei:milestone unit="row" corresp="{TEXT}{text}/row_1"/>'
        f'<tei:p><tei:pb ed="1965" n="{page}"/>{first}</tei:p>'
        f'<tei:milestone unit="row" corresp="{TEXT}{text}/row_2"/>'
        f"<tei:p>{second}</tei:p>"
        "</tei:div></tei:div>"
    )


def caller(place, text, rows=(1, 2)):
    calls = "".join(
        f'<tei:div corresp="{TEXT}siddur:{place}/row_{n}">'
        f'<j:transclude type="external" target="{TEXT}{text}/row_{n}@{BOOK}"/></tei:div>'
        for n in rows
    )
    return document(f'<tei:div corresp="{TEXT}siddur:{place}">{calls}</tei:div>')


FIRST = "סַֽרְנוּ מִמִּצְוֹתֶֽיךָ"
SECOND = "וְלֹא שָֽׁוָה לָֽנוּ וְאַתָּה צַדִּיק"


def books(reprint_second=SECOND, reprint_turn=3):
    return {
        "minchah_sarnu.xml": provider(HOME, FIRST, SECOND, page=10, turn=1),
        "minchah_sarnu_service_rows.xml": caller(HOME_PLACE, HOME),
        "musaf_sarnu.xml": provider(
            REPRINT, FIRST, reprint_second, page=20, turn=reprint_turn
        ),
        "musaf_sarnu_service_rows.xml": caller(REPRINT_PLACE, REPRINT),
    }


class TestFold(unittest.TestCase):
    def test_the_reprint_is_set_from_the_home_with_its_own_page_breaks(self):
        documents = books()
        removed, changed, wordings = reprints.fold_group(
            documents, HOME, [REPRINT], BOOK
        )
        self.assertEqual(removed, ["musaf_sarnu.xml"])
        self.assertEqual(wordings, {})
        self.assertEqual(changed, {"minchah_sarnu.xml", "musaf_sarnu_service_rows.xml"})
        calls = documents["musaf_sarnu_service_rows.xml"].findall(".//j:transclude", NS)
        self.assertEqual(
            [call.get("target") for call in calls],
            [f"{TEXT}{HOME}/row_1@{BOOK}", f"{TEXT}{HOME}/row_2@{BOOK}"],
        )
        home = documents["minchah_sarnu.xml"]
        breaks = [(pb.get("n"), pb.get("ed")) for pb in home.iter(f"{{{TEI}}}pb")]
        self.assertEqual(
            breaks,
            [
                # before the rows: not part of either printing's text
                ("10", "1965"),
                ("10", f"1965 {HOME_PLACE}"),
                ("20", f"1965 {REPRINT_PLACE}"),
                ("11", f"1965 {HOME_PLACE}"),
                ("21", f"1965 {REPRINT_PLACE}"),
            ],
        )
        # the reprint's turn is before the same word as in its own printing
        second = home.findall(".//tei:p", NS)[1]
        self.assertEqual("".join(second.itertext()).split()[:4], SECOND.split()[:4])
        turn = second.findall("tei:pb", NS)[1]
        self.assertEqual(turn.tail.split()[0], SECOND.split()[3])

    def test_a_reprint_with_other_words_is_an_error(self):
        documents = books(reprint_second=SECOND.replace("לָֽנוּ", "לִי"))
        with self.assertRaisesRegex(ValueError, "does not reprint"):
            reprints.fold_group(documents, HOME, [REPRINT], BOOK)

    def test_a_reprint_set_in_part_is_an_error(self):
        documents = books()
        documents["musaf_sarnu_service_rows.xml"] = caller(
            REPRINT_PLACE, REPRINT, rows=(1,)
        )
        call = documents["musaf_sarnu_service_rows.xml"].find(".//j:transclude", NS)
        call.set("target", f"{TEXT}{REPRINT}/row_1/he/part_1@{BOOK}")
        with self.assertRaisesRegex(ValueError, "set in part"):
            reprints.fold_group(documents, HOME, [REPRINT], BOOK)

    def test_a_second_reprint_keeps_the_homes_printing(self):
        documents = books()
        documents["neilah_sarnu.xml"] = provider(
            "prayer:sarnu/neilah_yom_kippur", FIRST, SECOND, page=30, turn=2
        )
        documents["neilah_sarnu_service_rows.xml"] = caller(
            "yom_kippur/daytime/neilah/rows/neilah_sarnu",
            "prayer:sarnu/neilah_yom_kippur",
        )
        reprints.fold_group(
            documents, HOME, [REPRINT, "prayer:sarnu/neilah_yom_kippur"], BOOK
        )
        eds = [
            pb.get("ed") for pb in documents["minchah_sarnu.xml"].iter(f"{{{TEI}}}pb")
        ]
        self.assertEqual(eds.count(f"1965 {HOME_PLACE}"), 2)
        self.assertEqual(
            eds.count("1965 yom_kippur/daytime/neilah/rows/neilah_sarnu"), 2
        )

    def test_another_pointing_is_a_wording_the_reprint_declares(self):
        documents = books(reprint_second=SECOND.replace("לָֽנוּ", "לָנוּ"))
        _, changed, wordings = reprints.fold_group(documents, HOME, [REPRINT], BOOK)
        home_wording = "urn:x-opensiddur:condition:prayer:sarnu/minchah_yom_kippur"
        own = "urn:x-opensiddur:condition:prayer:sarnu/musaf_yom_kippur"
        self.assertEqual(wordings, {home_wording: True, own: False})
        choice = documents["minchah_sarnu.xml"].find(".//tei:choice", NS)
        self.assertEqual(
            [(o.get("corresp"), o.text) for o in choice],
            [(home_wording, "לָֽנוּ"), (own, "לָנוּ")],
        )
        rows = documents["musaf_sarnu_service_rows.xml"]
        call = rows.find(".//j:transclude", NS)
        declare = call.getprevious()
        self.assertEqual(declare.tag, f"{{{J}}}declare")
        values = {
            f.get("name"): f.find("tei:binary", NS).get("value")
            for f in declare.iterfind(".//tei:f", NS)
        }
        self.assertEqual(values, {home_wording: "false", own: "true"})
        self.assertEqual(call.getnext().get("target"), "#" + declare.get(XML_ID))

    def test_a_reprint_with_other_notes_is_an_error(self):
        documents = books()
        paragraph = documents["musaf_sarnu.xml"].find(".//tei:p", NS)
        etree.SubElement(paragraph, f"{{{TEI}}}note").text = "נ״א"
        with self.assertRaisesRegex(ValueError, "other notes"):
            reprints.fold_group(documents, HOME, [REPRINT], BOOK)

    def test_the_table_folds_each_reprint_once(self):
        for home, reprints_of_home in reprints.load_reprints().items():
            self.assertNotIn(home, reprints_of_home)


if __name__ == "__main__":
    unittest.main()
