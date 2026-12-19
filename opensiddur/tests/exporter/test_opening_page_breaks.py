"""The page a transcluded text begins on (#453).

A book that sets another project's text (an expanded book setting an edition's prayers) has
no page breaks of its own. A transcluded range that begins mid-page holds no break of the
page it begins on, so the compiler sets the page in force there, empty and marked
``p:opening``, in front of the range, and the scan links link it where the page the book is
on changes.
"""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.compiler import P_OPENING
from opensiddur.exporter.constants import JLPTEI_NAMESPACE, PROCESSING_NAMESPACE, TEI_NS
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.omitted_page_breaks import page_in_force
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.scan_links import SCAN_LINK, mark_scan_links
from opensiddur.exporter.settings import load_settings

J = JLPTEI_NAMESPACE
P = PROCESSING_NAMESPACE
TEI = f"{{{TEI_NS}}}"
A = "urn:x-opensiddur:text:prayer:first"
B = "urn:x-opensiddur:text:prayer:second"


def _document(body: str) -> str:
    return (
        f'<tei:TEI xmlns:tei="{TEI_NS}" xmlns:j="{J}" xml:lang="he">'
        "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Synthetic</tei:title>"
        "</tei:titleStmt></tei:fileDesc></tei:teiHeader>"
        f"<tei:text><tei:body><tei:div>{body}</tei:div></tei:body></tei:text></tei:TEI>"
    )


def _pb(n: str, ed: str = "1949") -> str:
    return f'<tei:pb n="{n}" ed="{ed}" facs="https://scan.example/{n}"/>'


#: The edition prints the first text on page 10 and the second from the middle of page 11.
EDITION = _document(
    f'{_pb("10")}<tei:div corresp="{A}"><tei:p>FIRST</tei:p></tei:div>'
    f"{_pb('11')}<tei:p>BETWEEN</tei:p>"
    f'<tei:div corresp="{B}"><tei:p>SECOND</tei:p></tei:div>'
)


def _call(target: str) -> str:
    return f'<j:transclude type="external" target="{target}"/>'


class _Compiling(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.base = Path(temp_dir.name)
        self.db = ReferenceDatabase(self.base / "refs.sqlite")
        self.addCleanup(self.db.close)
        self._write("edition", "texts.xml", EDITION)
        (self.base / "book").mkdir()

    def _write(self, project: str, file_name: str, content: str) -> None:
        directory = self.base / project
        directory.mkdir(exist_ok=True)
        path = directory / file_name
        path.write_text(content, encoding="utf-8")
        self.db.index_file(path, project, file_name)

    def _compile(self, project: str, body: str) -> etree.ElementBase:
        self._write(project, "index.xml", _document(body))
        settings = self.base / "settings.yaml"
        settings.write_text(
            "priority:\n  transclusion: [book, edition]\n", encoding="utf-8"
        )
        linear_data = LinearData()
        linear_data.xml_cache.base_path = self.base
        load_settings(settings, linear_data=linear_data, project_directory=self.base)
        return ExternalCompilerProcessor(
            project, "index.xml", linear_data=linear_data, reference_database=self.db
        ).process()[0]

    @staticmethod
    def _breaks(root: etree.ElementBase) -> list[tuple[str, bool]]:
        return [
            (pb.get("n"), pb.get(P_OPENING) == "true") for pb in root.iter(f"{TEI}pb")
        ]


class TestTheCompilerSetsTheOpeningPage(_Compiling):
    def test_a_text_beginning_mid_page_gets_the_page_in_force(self):
        root = self._compile("book", _call(B))
        self.assertEqual([("11", True)], self._breaks(root))
        opening = next(root.iter(f"{TEI}pb"))
        following = "".join("".join(e.itertext()) for e in opening.itersiblings())
        self.assertIn("SECOND", following)
        self.assertNotIn("BETWEEN", "".join(root.itertext()))

    def test_each_transclusion_gets_its_own(self):
        root = self._compile("book", _call(A) + _call(B))
        self.assertEqual([("10", True), ("11", True)], self._breaks(root))

    def test_a_project_setting_its_own_text_keeps_its_own_pages(self):
        root = self._compile("edition", _call(B))
        self.assertEqual([], self._breaks(root))

    def test_the_last_break_of_each_printing_is_in_force(self):
        source = etree.fromstring(
            _document(
                _pb("5", "1949 a")
                + _pb("6", "1949 b")
                + _pb("7", "1949 a")
                + f'<tei:note>{_pb("99")}</tei:note><tei:p xml:id="here">X</tei:p>'
            )
        )
        start = source.xpath("//*[@xml:id='here']")[0]
        self.assertEqual(
            [("6", "1949 b"), ("7", "1949 a")],
            [(pb.get("n"), pb.get("ed")) for pb in page_in_force(start)],
        )


def _opening(n: str, ed: str = "1949") -> str:
    return (
        f'<tei:pb n="{n}" ed="{ed}" facs="https://scan.example/{n}" p:opening="true"/>'
    )


def _linked(body: str) -> list[str]:
    root = etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI_NS}" xmlns:j="{J}" xmlns:p="{P}"><tei:text>'
        f"<tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )
    mark_scan_links(root)
    return [pb.get("n") for pb in root.iter(f"{TEI}pb") if pb.get(SCAN_LINK)]


class TestScanLinks(unittest.TestCase):
    def test_a_new_page_links_where_the_transclusion_begins(self):
        self.assertEqual(
            ["10", "11"],
            _linked(
                f"{_opening('10')}<tei:p>FIRST</tei:p>{_opening('11')}<tei:p>SECOND</tei:p>"
            ),
        )

    def test_another_editions_page_links_too(self):
        self.assertEqual(
            ["10", "3"],
            _linked(
                f"{_opening('10')}<tei:p>FIRST</tei:p>"
                f"{_opening('3', '1917')}<tei:p>VERSE</tei:p>"
            ),
        )

    def test_the_page_the_book_is_on_adds_nothing(self):
        self.assertEqual(
            ["10"],
            _linked(
                f"{_opening('10')}<tei:p>FIRST</tei:p>{_opening('10')}<tei:p>AGAIN</tei:p>"
            ),
        )

    def test_the_texts_own_first_break_supersedes_it(self):
        self.assertEqual(
            ["12"],
            _linked(f"{_opening('11')}<tei:p>{_pb('12')}SECOND</tei:p>"),
        )


if __name__ == "__main__":
    unittest.main()
