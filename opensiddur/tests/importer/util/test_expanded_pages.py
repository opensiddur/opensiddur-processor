import unittest

from lxml import etree

from opensiddur.importer.util.expanded_pages import drop_page_breaks

TEI = "http://www.tei-c.org/ns/1.0"


class TestDropPageBreaks(unittest.TestCase):
    def test_every_break_goes_and_its_text_stays(self):
        root = etree.fromstring(
            f'<div xmlns="{TEI}"><pb n="1" ed="a"/>one <p>two<pb n="2"/> three</p></div>'
        )
        self.assertEqual(2, drop_page_breaks(root))
        self.assertEqual([], root.findall(f".//{{{TEI}}}pb"))
        self.assertEqual("one two three", "".join(root.itertext()))


if __name__ == "__main__":
    unittest.main()
