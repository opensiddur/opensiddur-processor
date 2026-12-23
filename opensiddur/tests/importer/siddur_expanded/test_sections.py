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

    def write_hallel(self):
        (self.root / PROJECT_HE / "hallel.xml").write_text(
            document(
                f'<tei:div corresp="{S}hosafot/hallel">'
                f'<tei:milestone unit="section" corresp="{S}hosafot/hallel/opening"/>'
                f'<tei:head xml:lang="he">Hallel</tei:head>'
                f'<j:transclude target="{TEXT}hallel"/></tei:div>'
                f'<tei:div corresp="{TEXT}hallel"><tei:head xml:lang="he">Hallel</tei:head>'
                f'<j:conditional xml:id="full"/><tei:note>Stand.</tei:note>'
                f'<j:transclude target="{TEXT}hallel/blessing"/>'
                f'<j:transclude target="{TEXT}hallel/psalm"/>'
                '<j:endConditional target="#full"/></tei:div>'
                f'<tei:div corresp="{TEXT}hallel/psalm">'
                '<j:transclude target="urn:x-opensiddur:text:bible:psalms/113"/></tei:div>'
            ),
            encoding="utf-8",
        )
        return Composer(self.root)

    def compose(self, urn, **kwargs):
        return etree.fromstring(document(self.write_hallel().source(urn, **kwargs)))

    def targets(self, root):
        return [e.get("target") for e in root.iter(f"{{{J}}}transclude")]

    def test_a_text_is_transcluded_whole(self):
        # With its edition's headings, notes and translation, though it holds no words.
        root = self.compose(S + "hosafot/hallel")
        self.assertEqual(self.targets(root), [TEXT + "hallel"])
        self.assertEqual(self.targets(self.compose(TEXT + "hallel")), [TEXT + "hallel"])
        # Its own title replaces the section's identical one.
        self.assertEqual(list(root.iter(f"{{{T}}}head")), [])

    def test_a_section_milestone_keeps_its_name(self):
        root = self.compose(S + "hosafot/hallel")
        self.assertEqual(
            [e.get("corresp") for e in root.iter(f"{{{T}}}milestone")],
            [S + "hosafot/hallel/opening"],
        )

    def test_a_text_the_book_changes_is_expanded_and_marked_not_named(self):
        psalm = TEXT + "hallel/psalm"
        blessing = TEXT + "hallel/blessing"
        bible = "urn:x-opensiddur:text:bible:psalms/113"
        for changes, expected in (
            ({"omit": (blessing,)}, [psalm]),
            ({"replace": {blessing: "<tei:p>x</tei:p>"}}, [psalm]),
            ({"conditions": {"full": "<j:all/>"}}, [blessing, psalm]),
            # A change deeper down expands every container on the way to it.
            ({"omit": (bible,)}, [blessing]),
        ):
            with self.subTest(changes=changes):
                root = self.compose(TEXT + "hallel", **changes)
                self.assertEqual(self.targets(root), expected)
                self.assertNotIn(TEXT + "hallel", root.xpath("//@corresp"))
                self.assertIn(TEXT + "hallel", root.xpath("//@sameAs"))
        root = self.compose(TEXT + "hallel", conditions={"elsewhere": "<j:all/>"})
        self.assertEqual(self.targets(root), [TEXT + "hallel"])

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
                f'<tei:milestone unit="section" corresp="{S}a"/>'
                f'<tei:milestone unit="section" corresp="{S}a"/>'
            )
        )
        unique_sections(tree)
        self.assertEqual(
            [dict(m.attrib) for m in tree.iter(f"{{{T}}}milestone")],
            [
                {"unit": "section", "corresp": S + "a"},
                {"unit": "section", "sameAs": S + "a"},
            ],
        )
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
