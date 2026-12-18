import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965 import text_urns

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
S = "urn:x-opensiddur:text:siddur:"
P = "urn:x-opensiddur:text:prayer:"
DAY_ONE = "prayerbook_for_the_new_year-heidenheim-1965-he"


def names(text):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "names.tsv"
        path.write_text(text, encoding="utf-8")
        return text_urns.load_names(path)


TABLE = (
    "# old\tnew\n"
    "rosh_hashanah/musaf/avot\tprayer:amidah/musaf_rosh_hashanah/avot\n"
    "rosh_hashanah/shacharit/repetition\tprayer:amidah/shacharit_rosh_hashanah_repetition\n"
    "rosh_hashanah/shacharit/repetition/hodaah\t=\n"
    "chol/shacharit/pesuqei_dezimrah/az_yashir\t+prayer:az_yashir\n"
    "yom_kippur/eve/arvit/confession/anenu\t>prayer:anenu/arvit_leil_yom_kippur\n"
)


class TestLoadNames(unittest.TestCase):
    def test_reads_names_kept_places_and_wraps(self):
        loaded = names(TABLE)
        self.assertEqual(
            loaded["rosh_hashanah/musaf/avot"], "prayer:amidah/musaf_rosh_hashanah/avot"
        )
        self.assertEqual(
            loaded["rosh_hashanah/shacharit/repetition/hodaah"],
            "siddur:rosh_hashanah/shacharit/repetition/hodaah",
        )
        self.assertEqual(
            loaded["chol/shacharit/pesuqei_dezimrah/az_yashir"], "+prayer:az_yashir"
        )

    def test_reads_a_name_for_what_is_below_a_place(self):
        self.assertEqual(
            names(TABLE)["yom_kippur/eve/arvit/confession/anenu"],
            ">prayer:anenu/arvit_leil_yom_kippur",
        )
        with self.assertRaisesRegex(ValueError, "text URN"):
            names("a/b\t>siddur:c\n")

    def test_refuses_a_shared_name(self):
        with self.assertRaisesRegex(ValueError, "share a text URN"):
            names("a/b\tprayer:x\nc/d\tprayer:x\n")

    def test_refuses_an_address_named_twice(self):
        with self.assertRaisesRegex(ValueError, "named twice"):
            names("a/b\tprayer:x\na/b\tprayer:y\n")

    def test_refuses_a_siddur_name(self):
        with self.assertRaisesRegex(ValueError, "text URN"):
            names("a/b\tsiddur:c\n")

    def test_the_shipped_table_loads(self):
        loaded = text_urns.load_names()
        self.assertGreater(len(loaded), 200)
        self.assertFalse(
            any(new.startswith("siddur:prayer") for new in loaded.values())
        )


class TestRenamer(unittest.TestCase):
    def setUp(self):
        self.rewrite = text_urns.renamer(names(TABLE))

    def test_renames_an_address_and_the_paths_below_it(self):
        self.assertEqual(
            self.rewrite(S + "rosh_hashanah/musaf/avot"),
            P + "amidah/musaf_rosh_hashanah/avot",
        )
        self.assertEqual(
            self.rewrite(S + "rosh_hashanah/musaf/avot/zokhrenu"),
            P + "amidah/musaf_rosh_hashanah/avot/zokhrenu",
        )

    def test_leaves_a_longer_sibling(self):
        self.assertEqual(
            self.rewrite(S + "rosh_hashanah/musaf/avot_close"),
            S + "rosh_hashanah/musaf/avot_close",
        )

    def test_a_kept_place_below_a_renamed_address_stays(self):
        for urn in (
            S + "rosh_hashanah/shacharit/repetition/hodaah",
            S + "rosh_hashanah/shacharit/repetition/hodaah/modim",
        ):
            self.assertEqual(self.rewrite(urn), urn)
        self.assertEqual(
            self.rewrite(S + "rosh_hashanah/shacharit/repetition/avot"),
            P + "amidah/shacharit_rosh_hashanah_repetition/avot",
        )

    def test_a_wrapped_place_keeps_its_own_address_only(self):
        place = S + "chol/shacharit/pesuqei_dezimrah/az_yashir"
        self.assertEqual(self.rewrite(place), place)
        self.assertEqual(self.rewrite(place + "/quote_1"), P + "az_yashir/quote_1")
        self.assertEqual(self.rewrite.wrapped, {place: P + "az_yashir"})

    def test_a_place_named_below_keeps_its_address_and_is_not_wrapped(self):
        place = S + "yom_kippur/eve/arvit/confession/anenu"
        self.assertEqual(self.rewrite(place), place)
        self.assertEqual(
            self.rewrite(place + "/petition_01"),
            P + "anenu/arvit_leil_yom_kippur/petition_01",
        )
        self.assertNotIn(place, self.rewrite.wrapped)


class TestRename(unittest.TestCase):
    def setUp(self):
        self.rewrite = text_urns.renamer(names(TABLE))

    def document(self, body):
        return etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><teiHeader><fileDesc><publicationStmt>'
            f'<idno type="urn">{S}rosh_hashanah/musaf/avot@{DAY_ONE}</idno>'
            f"</publicationStmt></fileDesc></teiHeader><text><body>{body}</body></text></TEI>"
        )

    def test_renames_attributes_and_idno(self):
        root = self.document(
            f'<div corresp="{S}rosh_hashanah/musaf/avot"><p>words</p></div>'
            f'<j:transclude target="{S}rosh_hashanah/musaf/avot@{DAY_ONE}"/>'
        )
        self.assertTrue(text_urns.rename(root, self.rewrite))
        self.assertEqual(
            root.find(f".//{{{TEI}}}div").get("corresp"),
            P + "amidah/musaf_rosh_hashanah/avot",
        )
        self.assertEqual(
            root.find(f".//{{{J}}}transclude").get("target"),
            P + f"amidah/musaf_rosh_hashanah/avot@{DAY_ONE}",
        )
        self.assertEqual(
            root.find(f".//{{{TEI}}}idno").text,
            P + f"amidah/musaf_rosh_hashanah/avot@{DAY_ONE}",
        )

    def test_a_target_pinned_to_another_edition_keeps_its_place(self):
        target = S + "rosh_hashanah/musaf/avot@hasiddur_hashalem-birnbaum-1949-he"
        root = self.document(f'<j:transclude target="{target}"/>')
        text_urns.rename(root, self.rewrite)
        self.assertEqual(root.find(f".//{{{J}}}transclude").get("target"), target)

    def test_a_target_pinned_to_a_project_of_the_named_volumes_is_renamed(self):
        eve = "prayerbook_for_the_eve_of_atonement-heidenheim-1965-he"
        place = S + "yom_kippur/eve/arvit/confession/anenu"
        root = self.document(f'<j:transclude target="{place}/petition_01@{eve}"/>')
        text_urns.rename(root, self.rewrite)
        self.assertEqual(
            root.find(f".//{{{J}}}transclude").get("target"),
            f"{place}/petition_01@{eve}",
        )
        text_urns.rename(root, self.rewrite, frozenset({eve}))
        self.assertEqual(
            root.find(f".//{{{J}}}transclude").get("target"),
            P + f"anenu/arvit_leil_yom_kippur/petition_01@{eve}",
        )

    def test_a_range_is_renamed_end_by_end(self):
        root = self.document(
            f'<j:transclude target="{S}chol/shacharit/pesuqei_dezimrah/az_yashir/q_1-'
            '/shacharit/pesuqei_dezimrah/az_yashir/q_18"/>'
        )
        text_urns.rename(root, self.rewrite)
        self.assertEqual(
            root.find(f".//{{{J}}}transclude").get("target"),
            P + "az_yashir/q_1-/q_18",
        )

    def test_a_wrapped_place_holds_its_words_in_a_text_division(self):
        place = S + "chol/shacharit/pesuqei_dezimrah/az_yashir"
        root = self.document(
            f'<div corresp="{place}"><milestone unit="verse" corresp="{place}/q_1"/>'
            "<p>words</p></div>"
        )
        text_urns.rename(root, self.rewrite)
        outer = root.find(f".//{{{TEI}}}body/{{{TEI}}}div")
        self.assertEqual(outer.get("corresp"), place)
        (inner,) = list(outer)
        self.assertEqual(inner.get("corresp"), P + "az_yashir")
        self.assertEqual(
            inner.find(f"{{{TEI}}}milestone").get("corresp"), P + "az_yashir/q_1"
        )
        # Renaming again changes nothing.
        self.assertFalse(text_urns.rename(root, self.rewrite))


if __name__ == "__main__":
    unittest.main()
