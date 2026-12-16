"""An extracted canonical provider keeps provenance without a self-source label."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_rosh_hashanah_2.evening import (
    FIRST_DAY,
    titqabbal_document,
)
from opensiddur.importer.scan.authoring import normalized_xml

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
URN = "urn:x-opensiddur:text:prayer:kaddish/titqabbal/text"
WORDS = "תִּתְקַבַּל צְלוֹתְהוֹן וּבָעוּתְהוֹן דְּכָל־יִשְׂרָאֵל קֳדָם אֲבוּהוֹן דִּי בִשְׁמַיָּא, וְאִמְרוּ אָמֵן:"


class SharedTitqabbalTests(unittest.TestCase):
    def test_provider_marks_epithet_and_preserves_original_dependency(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            path = base / FIRST_DAY / "morning_full_kaddish.xml"
            path.parent.mkdir()
            data = f'<TEI xmlns="{T}" xml:lang="he"><teiHeader><fileDesc><titleStmt><title>Kaddish</title></titleStmt><editionStmt><edition>Edition</edition></editionStmt><publicationStmt><idno>old</idno></publicationStmt><sourceDesc/></fileDesc></teiHeader><text><body><div><pb facs="https://example.test/n159.jpg" n="69"/><p><seg source="{URN}">{WORDS}</seg><note type="description">A later direction.</note></p></div></body></text></TEI>'.encode()
            path.write_bytes(data)
            root = etree.fromstring(normalized_xml(titqabbal_document(base)).encode())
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
