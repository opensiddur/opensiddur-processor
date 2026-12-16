import unittest
import unittest.mock

from opensiddur.importer.birnbaum_scan.build import printing_variants as v

HOME = "urn:x-opensiddur:text:prayer:example"
WORDINGS = {
    HOME: [
        v.Wording("he", "נְצֹר", "defective", "נְצוֹר", "plene"),
        v.Wording("he", "אֱלֹהֵֽינוּ", "with_meteg", "אֱלֹהֵינוּ", "without_meteg"),
        v.Wording("he", "סֶֽלָה", "selah_meteg", "סֶלָה", "selah", 2),
    ]
}
PRINTED = {"other": {HOME: ("plene", "selah")}}


@unittest.mock.patch.dict(v.WORDINGS, WORDINGS, clear=True)
@unittest.mock.patch.dict(v.PRINTED, PRINTED, clear=True)
class PrintingVariantsTest(unittest.TestCase):
    def test_each_reading_becomes_a_choice_inside_the_home_only(self):
        body = (
            "<tei:p>נְצֹר</tei:p>"
            f'<tei:div corresp="{HOME}"><tei:p>נְצֹר וּנְצֹר סֶֽלָה '
            "<j:divineName>אֱלֹהֵֽינוּ</j:divineName> סֶֽלָה.</tei:p></tei:div>"
        )
        result = v.apply(body, HOME, "he")
        self.assertTrue(result.startswith("<tei:p>נְצֹר</tei:p>"))
        self.assertEqual(result.count("<tei:choice>"), 4)  # not inside וּנְצֹר
        self.assertIn(
            f'<j:option corresp="{v.condition(HOME, "without_meteg")}">'
            "<j:divineName>אֱלֹהֵינוּ</j:divineName></j:option>",
            result,
        )
        self.assertNotIn("<j:divineName><tei:choice>", result)

    def test_a_missing_or_extra_reading_fails(self):
        body = f'<tei:div corresp="{HOME}"><tei:p>סֶֽלָה</tei:p></tei:div>'
        with self.assertRaisesRegex(ValueError, "expected 1"):
            v.apply(body, HOME, "he")

    def test_a_milestone_scope_ends_at_the_next_milestone(self):
        body = (
            f'<tei:milestone unit="part" corresp="{HOME}"/><tei:p>נְצֹר סֶֽלָה '
            '<j:divineName>אֱלֹהֵֽינוּ</j:divineName> סֶֽלָה</tei:p><tei:milestone unit="part"/>'
            "<tei:p>נְצֹר</tei:p>"
        )
        result = v.apply(body, HOME, "he")
        self.assertTrue(result.endswith("<tei:p>נְצֹר</tei:p>"))

    def test_a_place_declares_its_readings_and_rules_out_the_home_ones(self):
        xml = v.declared("other", "id1", "<j:transclude/>")
        self.assertIn(
            f'<tei:f name="{v.condition(HOME, "plene")}"><tei:binary value="true"/>',
            xml,
        )
        self.assertIn(
            f'<tei:f name="{v.condition(HOME, "defective")}"><tei:binary value="false"/>',
            xml,
        )
        self.assertTrue(xml.endswith('<j:transclude/><j:endDeclare target="#id1"/>'))

    def test_a_reading_the_home_does_not_have_fails(self):
        with unittest.mock.patch.dict(v.PRINTED, {"bad": {HOME: ("unknown",)}}):
            with self.assertRaises(ValueError):
                v.declaration("bad", "x")
