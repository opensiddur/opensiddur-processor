"""Synthetic checks for the daytime volume's text-identity stage."""

import unittest

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import text_identities as ti

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": TEI, "j": J}
PLACE = "urn:x-opensiddur:text:siddur:yom_kippur/daytime/musaf/occurrences/poem_a"
ROWS = "urn:x-opensiddur:text:siddur:yom_kippur/daytime/musaf/rows/poem_a"


def document(body):
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}"><tei:text><tei:body>'
        f"{body}</tei:body></tei:text></tei:TEI>"
    )


def provider(lang):
    return document(
        f'<tei:div corresp="{PLACE}"><tei:lg>'
        f'<tei:milestone unit="prayer-part" corresp="{PLACE}/row_1/{lang}/part_1"/>'
        "<tei:l>first line</tei:l>"
        f'<tei:milestone unit="prayer-part" corresp="{PLACE}/row_1/{lang}/part_2"/>'
        '<tei:l>second <tei:milestone unit="verse" '
        'corresp="urn:x-opensiddur:text:bible:job/17/9"/>line</tei:l>'
        f'<tei:milestone unit="prayer-part" corresp="{PLACE}/row_2/{lang}/part_1"/>'
        "<tei:l>third line</tei:l>"
        "</tei:lg></tei:div>"
    )


def rows(second_row):
    return document(
        f'<tei:div corresp="{ROWS}">'
        f'<tei:div corresp="{ROWS}/row_1"><tei:p><tei:milestone unit="prayer-part"/>'
        '<tei:note type="instruction">Reader:</tei:note>first line '
        '<tei:milestone unit="prayer-part"/>second line</tei:p></tei:div>'
        f'<tei:lg corresp="{ROWS}/row_2">{second_row}</tei:lg>'
        f'<tei:milestone unit="stanza" corresp="{PLACE}/alignment/row_2"/>'
        "</tei:div>"
    )


NAMES = {"yom_kippur/daytime/musaf/occurrences/poem_a": "poem:poem_a"}


class TestRename(unittest.TestCase):
    def test_renames_the_passage_and_its_parts_but_not_alignment_places(self):
        root = rows("<tei:l>third line</tei:l>")
        root.find(".//tei:div", NS).set("corresp", PLACE + "/row_1/he/part_1")
        self.assertTrue(ti.rename(root, ti.renamer(NAMES)))
        self.assertEqual(
            root.find(".//tei:div", NS).get("corresp"),
            "urn:x-opensiddur:text:poem:poem_a/row_1/he/part_1",
        )
        self.assertEqual(
            root.find(".//tei:milestone[@unit='stanza']", NS).get("corresp"),
            PLACE + "/alignment/row_2",
        )

    def test_a_longer_address_is_not_renamed_by_its_prefix(self):
        rewrite = ti.renamer(NAMES)
        self.assertEqual(rewrite(PLACE + "_b/row_1"), PLACE + "_b/row_1")


class TestRowsAsTransclusions(unittest.TestCase):
    def run_stage(self, second_row, keep=frozenset()):
        documents = {
            "poem_a.xml": provider("he"),
            "poem_a_service_rows.xml": rows(second_row),
        }
        for root in documents.values():
            ti.rename(root, ti.renamer(NAMES))
        result = ti.rows_as_transclusions(documents, "book-he", keep=keep)
        return documents, result

    def test_rows_transclude_language_neutral_row_ranges(self):
        documents, (changed, rewritten, left) = self.run_stage(
            "<tei:l>third line</tei:l>"
        )
        self.assertEqual((rewritten, left), (2, []))
        self.assertEqual(changed, {"poem_a.xml", "poem_a_service_rows.xml"})
        row_rows = documents["poem_a_service_rows.xml"]
        targets = [t.get("target") for t in row_rows.iterfind(".//j:transclude", NS)]
        self.assertEqual(
            targets,
            [
                "urn:x-opensiddur:text:poem:poem_a/row_1@book-he",
                "urn:x-opensiddur:text:poem:poem_a/row_2@book-he",
            ],
        )
        # the row's own caption stays before its transclusion
        first = row_rows.find(".//tei:div[@corresp='" + ROWS + "/row_1']", NS)
        self.assertEqual(
            [etree.QName(c).localname for c in first], ["note", "transclude"]
        )
        # the second row was a line group; it becomes a division of the place
        self.assertEqual(
            row_rows.find(".//*[@corresp='" + ROWS + "/row_2']", NS).tag,
            f"{{{TEI}}}div",
        )
        milestones = [
            (m.get("corresp") or "")
            for m in documents["poem_a.xml"].iterfind(
                ".//tei:milestone[@unit='row']", NS
            )
        ]
        self.assertEqual(
            milestones,
            [
                "urn:x-opensiddur:text:poem:poem_a/row_1",
                "",
                "urn:x-opensiddur:text:poem:poem_a/row_2",
            ],
        )

    def test_line_groups_that_held_rows_become_divisions(self):
        grouped = document(
            f'<tei:div corresp="{ROWS}"><tei:lg><tei:lg corresp="{ROWS}/row_1">'
            "<tei:l>first line</tei:l><tei:l>second line</tei:l></tei:lg><tei:lg>"
            f'<tei:lg corresp="{ROWS}/row_2"><tei:l>third line</tei:l></tei:lg>'
            "</tei:lg></tei:lg></tei:div>"
        )
        documents = {"poem_a.xml": provider("he"), "poem_a_service_rows.xml": grouped}
        for root in documents.values():
            ti.rename(root, ti.renamer(NAMES))
        _changed, rewritten, _left = ti.rows_as_transclusions(documents, "book-he")
        self.assertEqual(rewritten, 2)
        self.assertIsNone(grouped.find(".//tei:lg", NS))
        self.assertEqual(len(grouped.findall(".//tei:div", NS)), 5)

    def test_a_note_between_the_words_stays_with_the_call(self):
        documents, (_changed, rewritten, left) = self.run_stage(
            "<tei:l>third <tei:note type='description'>Congregation:</tei:note>line</tei:l>"
        )
        self.assertEqual((rewritten, left), (2, []))
        passage = documents["poem_a.xml"]
        self.assertIsNone(passage.find(".//tei:note[@type='description']", NS))
        anchor = passage.find(".//tei:anchor", NS)
        self.assertEqual((anchor.getparent().text, anchor.tail), ("third ", "line"))
        call = documents["poem_a_service_rows.xml"].findall(".//j:transclude", NS)[1]
        caption = call.find("tei:standOff[@type='notes']/tei:note", NS)
        self.assertEqual(caption.text, "Congregation:")
        self.assertEqual(
            caption.get("target"),
            "/book-he/poem_a#" + anchor.get("{http://www.w3.org/XML/1998/namespace}id"),
        )

    def test_different_words_keep_the_row(self):
        _documents, (_changed, rewritten, left) = self.run_stage(
            "<tei:l>other line</tei:l>"
        )
        self.assertEqual((rewritten, left), (1, [ROWS + "/row_2"]))

    def test_rows_the_other_language_keeps_are_kept(self):
        _documents, (_changed, rewritten, left) = self.run_stage(
            "<tei:l>third line</tei:l>", keep={ROWS + "/row_2"}
        )
        self.assertEqual((rewritten, left), (1, [ROWS + "/row_2"]))

    def test_a_kept_row_names_its_words_by_the_text(self):
        documents, (changed, _rewritten, _left) = self.run_stage(
            '<tei:l>other <tei:milestone unit="verse" '
            f'corresp="{ROWS}/he/quotation_2"/>line</tei:l>'
        )
        self.assertIn("poem_a_service_rows.xml", changed)
        row = documents["poem_a_service_rows.xml"].find(
            ".//*[@corresp='" + ROWS + "/row_2']", NS
        )
        # the row stays a place; a line group inside it names its words
        (inner,) = row
        self.assertEqual(inner.tag, f"{{{TEI}}}lg")
        self.assertEqual(
            inner.get("corresp"), "urn:x-opensiddur:text:poem:poem_a/row_2"
        )
        self.assertEqual(inner.find("tei:l", NS).text, "other ")
        self.assertEqual(
            inner.find(".//tei:milestone", NS).get("corresp"),
            "urn:x-opensiddur:text:poem:poem_a/row_2/he/quotation_2",
        )
        self.assertEqual(
            ti.urn_registry.siddur_words_in_file(documents["poem_a_service_rows.xml"])[
                0
            ],
            0,
        )

    def test_a_row_of_a_factored_poem_is_named_not_transcluded(self):
        factored = document(
            '<tei:div><tei:lg corresp="urn:x-opensiddur:text:poem:poem_a">'
            '<tei:l xml:id="printed_block_1">first line</tei:l></tei:lg></tei:div>'
        )
        documents = {
            "poem_a.xml": factored,
            "poem_a_service_rows.xml": document(
                f'<tei:div corresp="{ROWS}"><tei:lg corresp="{ROWS}/row_1">'
                "<tei:l>first line</tei:l></tei:lg></tei:div>"
            ),
        }
        _changed, rewritten, left = ti.rows_as_transclusions(documents, "book-he")
        self.assertEqual((rewritten, left), (0, [ROWS + "/row_1"]))
        self.assertIsNone(
            documents["poem_a_service_rows.xml"].find(".//j:transclude", NS)
        )
        self.assertIsNotNone(
            documents["poem_a_service_rows.xml"].find(
                ".//tei:lg[@corresp='urn:x-opensiddur:text:poem:poem_a/row_1']", NS
            )
        )

    def test_a_kept_row_in_a_dry_run_is_unchanged(self):
        documents = {
            "poem_a.xml": provider("he"),
            "poem_a_service_rows.xml": rows("<tei:l>other line</tei:l>"),
        }
        before = etree.tostring(documents["poem_a_service_rows.xml"])
        ti.rows_as_transclusions(documents, "book-he", dry_run=True)
        self.assertEqual(etree.tostring(documents["poem_a_service_rows.xml"]), before)


class TestProviderText(unittest.TestCase):
    def test_an_unnamed_division_is_named_by_its_one_line_group(self):
        body = document(
            '<tei:div><tei:lg corresp="urn:x-opensiddur:text:poem:poem_b">'
            "<tei:l>line</tei:l></tei:lg></tei:div>"
        ).find(".//tei:body", NS)
        self.assertIsNone(ti._provider_text(body))
        self.assertEqual(ti._provider_text(body, inner=True), "poem:poem_b")

    def test_an_unnamed_division_of_several_blocks_names_nothing(self):
        body = document(
            '<tei:div><tei:lg corresp="urn:x-opensiddur:text:poem:poem_b">'
            "<tei:l>line</tei:l></tei:lg><tei:p>more</tei:p></tei:div>"
        ).find(".//tei:body", NS)
        self.assertIsNone(ti._provider_text(body, inner=True))


if __name__ == "__main__":
    unittest.main()
