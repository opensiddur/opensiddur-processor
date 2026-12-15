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
        self.composer = Composer(root)

    def test_a_section_keeps_its_name(self):
        composed = self.composer.source(S + "chol/arvit")
        self.assertIn(f'corresp="{S}chol/arvit"', composed)
        self.assertIn(f'corresp="{S}chol/arvit/shema"', composed)

    def test_breaks_before_a_text_are_left_to_the_text(self):
        composed = self.composer.source(S + "chol/arvit")
        self.assertNotIn('n="11"', composed)
        self.assertNotIn('n="12"', composed)

    def test_a_break_before_a_container_it_expands_stays(self):
        composed = self.composer.source(S + "chol/arvit")
        self.assertIn('n="10"', composed)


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
