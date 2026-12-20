"""An extracted canonical provider keeps provenance without a self-source label."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2.assembly import extract_document
from opensiddur.importer.scan.authoring import normalized_xml

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
URN = "urn:x-opensiddur:text:prayer:kaddish/titqabbal/text"
FIRST_DAY = "prayerbook_for_the_new_year-heidenheim-1965-he"
SPEC = {
    "file": "kaddish_titqabbal",
    "project": "machzor_expanded-opensiddur-he",
    "from": FIRST_DAY + "/morning_full_kaddish",
    "urn": URN,
    "title": "תתקבל",
    "lang": "arc",
    "note": "Exact Titqabbal petition.",
}
WORDS = "תִּתְקַבַּל צְלוֹתְהוֹן וּבָעוּתְהוֹן דְּכָל־יִשְׂרָאֵל קֳדָם אֲבוּהוֹן דִּי בִשְׁמַיָּא, וְאִמְרוּ אָמֵן:"


class SharedTitqabbalTests(unittest.TestCase):
    def test_the_page_is_the_kaddish_own_printings_not_a_reprints(self):
        # a reprint folded into the Kaddish has its break in its wording's option
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            path = base / FIRST_DAY / "morning_full_kaddish.xml"
            path.parent.mkdir()
            option = f'<j:option xmlns:j="{J}" corresp="urn:c/'
            path.write_text(
                f'<TEI xmlns="{T}" xml:lang="he"><teiHeader><fileDesc><titleStmt>'
                "<title>Kaddish</title></titleStmt><editionStmt><edition>Edition"
                "</edition></editionStmt><publicationStmt><idno>old</idno>"
                "</publicationStmt><sourceDesc/></fileDesc></teiHeader><text><body>"
                f'<div><p><choice>{option}own"><pb ed="1965 a/shacharit" '
                'facs="https://example.test/n159.jpg" n="69"/></j:option>'
                f'{option}reprint"><pb ed="1965 a/musaf" '
                'facs="https://example.test/n317.jpg" n="149"/></j:option></choice>'
                f'<seg source="{URN}">{WORDS}</seg></p></div></body></text></TEI>',
                encoding="utf-8",
            )
            root = etree.fromstring(
                normalized_xml(extract_document(SPEC, base)).encode()
            )
            # the expanded book carries no page break of its own (#453); its words
            # still cite the Kaddish's own page
            self.assertIsNone(root.find(f".//{{{T}}}pb"))
            cited = root.find(f".//{{{T}}}seg[@facs]")
            self.assertEqual(cited.get("facs"), "https://example.test/n159.jpg")

    def test_provider_marks_epithet_and_preserves_original_dependency(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            path = base / FIRST_DAY / "morning_full_kaddish.xml"
            path.parent.mkdir()
            data = f'<TEI xmlns="{T}" xml:lang="he"><teiHeader><fileDesc><titleStmt><title>Kaddish</title></titleStmt><editionStmt><edition>Edition</edition></editionStmt><publicationStmt><idno>old</idno></publicationStmt><sourceDesc/></fileDesc></teiHeader><text><body><div><pb facs="https://example.test/n159.jpg" n="69"/><p><seg source="{URN}">{WORDS}</seg><note type="description">A later direction.</note></p></div></body></text></TEI>'.encode()
            path.write_bytes(data)
            root = etree.fromstring(
                normalized_xml(extract_document(SPEC, base)).encode()
            )
            self.assertEqual(path.read_bytes(), data)
            self.assertEqual(root.find(f".//{{{T}}}div").get("corresp"), URN)
            seg = root.find(f".//{{{T}}}p/{{{T}}}seg")
            self.assertIsNone(seg.get("source"))
            self.assertEqual(seg.get("facs"), "https://example.test/n159.jpg")
            self.assertEqual("".join(seg.itertext()), WORDS)
            self.assertEqual(
                ["".join(n.itertext()) for n in seg.iter(f"{{{J}}}divineName")],
                ["אֲבוּהוֹן דִּי בִשְׁמַיָּא"],
            )
            self.assertNotIn("A later direction.", "".join(root.itertext()))
            ptr = root.find(f".//{{{T}}}sourceDesc/{{{T}}}bibl/{{{T}}}ptr")
            self.assertEqual(
                ptr.get("target"), f"/{FIRST_DAY}/index#project_source_bibl"
            )

    def test_the_manifest_names_the_title_note_and_language(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            path = base / FIRST_DAY / "morning_full_kaddish.xml"
            path.parent.mkdir()
            path.write_text(
                f'<TEI xmlns="{T}" xml:lang="he"><teiHeader><fileDesc><titleStmt>'
                "<title>Kaddish</title></titleStmt><editionStmt><edition>Edition"
                "</edition></editionStmt><publicationStmt><idno>old</idno>"
                "</publicationStmt><sourceDesc/></fileDesc></teiHeader><text><body>"
                '<div><pb facs="https://example.test/n159.jpg" n="69"/>'
                f'<p><seg source="{URN}">{WORDS}</seg></p></div></body></text></TEI>',
                encoding="utf-8",
            )
            root = extract_document(SPEC, base)
            self.assertEqual(
                root.findtext(f".//{{{T}}}titleStmt/{{{T}}}title"), "תתקבל"
            )
            self.assertEqual(
                root.findtext(f".//{{{T}}}publicationStmt/{{{T}}}idno"),
                URN + "@machzor_expanded-opensiddur-he",
            )
            self.assertEqual(
                root.findtext(f".//{{{T}}}sourceDesc/{{{T}}}bibl/{{{T}}}note"),
                "Exact Titqabbal petition.",
            )
            paragraph = root.find(f".//{{{T}}}body/{{{T}}}div/{{{T}}}p")
            self.assertEqual(
                paragraph.get("{http://www.w3.org/XML/1998/namespace}lang"), "arc"
            )

    def test_a_missing_span_is_refused(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            path = base / FIRST_DAY / "morning_full_kaddish.xml"
            path.parent.mkdir()
            path.write_text(f'<TEI xmlns="{T}"><text><body/></text></TEI>')
            with self.assertRaisesRegex(ValueError, "needs one exact"):
                extract_document(SPEC, base)
