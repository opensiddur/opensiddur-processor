"""The expanded siddur keeps the edition's sections and leaves its pages to the texts."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.birnbaum_scan.build.common import PROJECT_EN, PROJECT_HE
from opensiddur.importer.siddur_expanded.build import unique_sections
from opensiddur.importer.siddur_expanded.compose import Composer
from opensiddur.importer.siddur_expanded.xml import J, T

S = "urn:x-opensiddur:text:siddur:"
TEXT = "urn:x-opensiddur:text:prayer:"


def document(body):
    return (
        f'<tei:TEI xmlns:tei="{T}" xmlns:j="{J}"><tei:text><tei:body>{body}'
        "</tei:body></tei:text></tei:TEI>"
    )


class TestSections(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        for project in (PROJECT_HE, PROJECT_EN):
            (root / project).mkdir()
        (root / PROJECT_HE / "spine.xml").write_text(
            document(
                f'<tei:div corresp="{S}chol/arvit">'
                f'<tei:div corresp="{S}chol/arvit/shema">'
                '<tei:pb n="10" ed="1949 chol/arvit"/>'
                f'<j:transclude target="{S}chol/arvit/blessings"/>'
                '<tei:pb n="11" ed="1949 chol/arvit"/><tei:pb n="12" ed="1949 chol/arvit"/>'
                f'<j:transclude target="{TEXT}shema"/></tei:div></tei:div>'
                f'<tei:div corresp="{S}chol/arvit/blessings">'
                f'<j:transclude target="{TEXT}maariv_aravim"/></tei:div>'
            ),
            encoding="utf-8",
        )
        (root / PROJECT_HE / "shema.xml").write_text(
            document(f'<tei:div corresp="{TEXT}shema"><tei:p>Shema</tei:p></tei:div>'),
            encoding="utf-8",
        )
        self.root = root
        self.composer = Composer(root)

    def test_a_section_keeps_its_name(self):
        composed = self.composer.source(S + "chol/arvit")
        self.assertIn(f'corresp="{S}chol/arvit"', composed)
        self.assertIn(f'corresp="{S}chol/arvit/shema"', composed)

    def test_a_text_the_book_expands_is_marked_and_not_named(self):
        # The edition names the text; its notes find this setting by `@sameAs`.
        (self.root / PROJECT_HE / "hallel.xml").write_text(
            document(
                f'<tei:div corresp="{TEXT}hallel">'
                f'<tei:milestone unit="section" corresp="{S}hosafot/hallel/opening"/>'
                f'<j:transclude target="{TEXT}hallel/blessing"/></tei:div>'
            ),
            encoding="utf-8",
        )
        root = etree.fromstring(document(Composer(self.root).source(TEXT + "hallel")))
        self.assertEqual(root.xpath("//@corresp"), [])
        self.assertEqual(
            root.xpath("//@sameAs"), [TEXT + "hallel", S + "hosafot/hallel/opening"]
        )

    def test_the_book_carries_no_page_breaks_of_its_own(self):
        # Its pages come only from the texts it transcludes (#453).
        composed = self.composer.source(S + "chol/arvit")
        self.assertNotIn("pb", composed)


class TestUniqueSections(unittest.TestCase):
    def test_a_section_set_twice_in_a_file_is_named_once_and_marked_the_same_after(
        self,
    ):
        tree = etree.fromstring(
            document(
                f'<tei:div corresp="{S}chol/minchah/amidah"><tei:p>a</tei:p></tei:div>'
                f'<tei:div corresp="{S}chol/minchah/amidah"><tei:p>b</tei:p></tei:div>'
                f'<tei:div corresp="{S}chol/arvit"/>'
            )
        )
        unique_sections(tree)
        self.assertEqual(
            [d.get("corresp") for d in tree.iter(f"{{{T}}}div")],
            [S + "chol/minchah/amidah", None, S + "chol/arvit"],
        )
        self.assertEqual(
            [d.get("sameAs") for d in tree.iter(f"{{{T}}}div")],
            [None, S + "chol/minchah/amidah", None],
        )


if __name__ == "__main__":
    unittest.main()
