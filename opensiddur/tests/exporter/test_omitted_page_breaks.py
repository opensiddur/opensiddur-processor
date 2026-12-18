"""The page breaks of a passage a compile leaves out (#412).

A page that begins inside a left-out passage -- Monday's psalm, in a book for Thursday -- is
still the page the text after the passage is on. The compiler keeps the passage's last page
break of each printing, empty, where the passage ends, and the scan links treat it as the
page the book is on, never as a page the book sets.
"""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.compiler import P_OMITTED
from opensiddur.exporter.constants import JLPTEI_NAMESPACE, PROCESSING_NAMESPACE, TEI_NS
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.omitted_page_breaks import page_breaks_in, range_nodes
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.scan_links import SCAN_LINK, mark_scan_links
from opensiddur.exporter.settings import load_settings

J = JLPTEI_NAMESPACE
P = PROCESSING_NAMESPACE
TEI = f"{{{TEI_NS}}}"
DAY = "opensiddur:day-of-week"
PSALM = "urn:x-opensiddur:text:bible:psalms/48"


def _document(body: str) -> str:
    return (
        f'<tei:TEI xmlns:tei="{TEI_NS}" xmlns:j="{J}" xml:lang="he">'
        "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Synthetic</tei:title>"
        "</tei:titleStmt></tei:fileDesc></tei:teiHeader>"
        f"<tei:text><tei:body><tei:div>{body}</tei:div></tei:body></tei:text></tei:TEI>"
    )


def _pb(n: str, ed: str = "1965") -> str:
    return f'<tei:pb n="{n}" ed="{ed}" facs="https://scan.example/{n}"/>'


def _day(xml_id: str, day: int, body: str) -> str:
    return (
        f'<j:conditional xml:id="{xml_id}"><tei:fs type="{DAY}">'
        f'<tei:f name="hebrew-day"><tei:numeric value="{day}"/></tei:f></tei:fs>'
        f'</j:conditional>{body}<j:endConditional target="#{xml_id}"/>'
    )


#: Monday's psalm is a module of its own, and a page begins in the middle of it.
MODULE = _document(
    f'<tei:div corresp="{PSALM}"><tei:p>MONDAY-OPENING'
    f'{_pb("351")}MONDAY-CLOSE<tei:note type="comment">{_pb("999")}</tei:note>'
    f'<tei:choice><j:option corresp="urn:x-opensiddur:condition:x/y">{_pb("998")}'
    "</j:option></tei:choice></tei:p></tei:div>"
)

#: The appendix: Sunday's psalm on page 350, Monday's from 350 to 351, Thursday's on 351.
APPENDIX = (
    f"{_pb('350')}"
    + _day("sunday", 1, "<tei:p>SUNDAY-PSALM</tei:p>")
    + _day("monday", 2, f'<j:transclude type="external" target="{PSALM}"/>')
    + _day("thursday", 5, "<tei:p>THURSDAY-PSALM</tei:p>")
)


class _Compiling(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.base = Path(temp_dir.name)
        self.db = ReferenceDatabase(self.base / "refs.sqlite")
        self.addCleanup(self.db.close)
        self._write("psalm.xml", MODULE)

    def _write(self, file_name: str, content: str) -> None:
        directory = self.base / "book"
        directory.mkdir(exist_ok=True)
        path = directory / file_name
        path.write_text(content, encoding="utf-8")
        self.db.index_file(path, "book", file_name)

    def _compile(self, body: str, day: int) -> etree.ElementBase:
        self._write("index.xml", _document(body))
        settings = self.base / "settings.yaml"
        settings.write_text(
            f"priority:\n  transclusion: [book]\n"
            f"declarations:\n  {DAY}:\n    hebrew-day: {day}\n",
            encoding="utf-8",
        )
        linear_data = LinearData()
        linear_data.xml_cache.base_path = self.base
        load_settings(settings, linear_data=linear_data, project_directory=self.base)
        return ExternalCompilerProcessor(
            "book", "index.xml", linear_data=linear_data, reference_database=self.db
        ).process()[0]

    @staticmethod
    def _breaks(root: etree.ElementBase) -> list[tuple[str, bool]]:
        return [
            (pb.get("n"), pb.get(P_OMITTED) == "true") for pb in root.iter(f"{TEI}pb")
        ]


class TestTheCompilerKeepsTheBreaks(_Compiling):
    def test_a_left_out_module_leaves_its_last_page_break(self):
        root = self._compile(APPENDIX, day=5)
        self.assertEqual([("350", False), ("351", True)], self._breaks(root))
        self.assertNotIn("MONDAY", "".join(root.itertext()))

    def test_the_kept_break_stands_where_the_passage_ended(self):
        root = self._compile(APPENDIX, day=5)
        kept = next(pb for pb in root.iter(f"{TEI}pb") if pb.get(P_OMITTED))
        following = "".join(kept.itertext()) + (kept.tail or "")
        for later in kept.itersiblings():
            following += "".join(later.itertext()) + (later.tail or "")
        self.assertIn("THURSDAY-PSALM", following)

    def test_a_passage_the_book_sets_keeps_its_break_in_place(self):
        root = self._compile(APPENDIX, day=2)
        breaks = self._breaks(root)
        self.assertEqual([("350", False), ("351", False)], breaks[:2])
        self.assertNotIn(True, [kept for _n, kept in breaks])

    def test_the_last_break_of_each_printing_is_kept(self):
        body = (
            _day(
                "monday",
                2,
                f"<tei:p>A{_pb('10', '1965 a')}B{_pb('20', '1965 b')}C"
                f"{_pb('11', '1965 a')}D{_pb('12')}</tei:p>",
            )
            + "<tei:p>AFTER</tei:p>"
        )
        root = self._compile(body, day=5)
        self.assertEqual([("20", True), ("11", True), ("12", True)], self._breaks(root))

    def test_a_nested_left_out_passage_keeps_its_breaks_to_the_outer_end(self):
        body = (
            _day(
                "monday",
                2,
                _day("inner", 3, f"<tei:p>X{_pb('30')}Y</tei:p>") + "<tei:p>Z</tei:p>",
            )
            + "<tei:p>AFTER</tei:p>"
        )
        root = self._compile(body, day=5)
        self.assertEqual([("30", True)], self._breaks(root))

    def test_a_printing_the_book_does_not_set_keeps_no_page(self):
        printing = "urn:x-opensiddur:condition:synthetic/translated"
        body = (
            f'<j:declare xml:id="other"><tei:fs type="opensiddur:variant">'
            f'<tei:f name="{printing}"><tei:binary value="false"/></tei:f></tei:fs>'
            "</j:declare>"
            f'<j:conditional xml:id="printing"><tei:fs type="opensiddur:variant">'
            f'<tei:f name="{printing}"><tei:binary value="true"/></tei:f></tei:fs>'
            f"</j:conditional><tei:p>A{_pb('40')}B</tei:p>"
            '<j:endConditional target="#printing"/><tei:p>AFTER</tei:p>'
            '<j:endDeclare target="#other"/>'
        )
        root = self._compile(body, day=5)
        self.assertEqual([], self._breaks(root))


class TestFindingTheBreaks(unittest.TestCase):
    def test_breaks_in_notes_and_wording_options_are_not_the_running_text(self):
        root = etree.fromstring(MODULE)
        self.assertEqual(
            ["351"], [pb.get("n") for pb in page_breaks_in(root, lambda _: None)]
        )

    def test_a_transclusion_is_followed_once(self):
        module = etree.fromstring(MODULE)
        div = module.find(f".//{TEI}div[@corresp]")
        passage = etree.fromstring(
            f'<tei:p xmlns:tei="{TEI_NS}" xmlns:j="{J}">'
            f'<j:transclude target="{PSALM}"/></tei:p>'
        )
        found = page_breaks_in(passage, lambda _: (div, div))
        self.assertEqual(["351"], [pb.get("n") for pb in found])

    def test_a_milestone_range_runs_to_the_end_of_its_last_element(self):
        root = etree.fromstring("<r><a/><m/><b><c/></b><d><e/></d><f/></r>")
        start, end = root.find("m"), root.find("d")
        self.assertEqual(
            ["m", "b", "c", "d", "e"], [n.tag for n in range_nodes(start, end)]
        )


def _tree(body: str) -> etree.ElementBase:
    return etree.fromstring(
        f'<tei:TEI xmlns:tei="{TEI_NS}" xmlns:p="{P}" xml:lang="he">'
        f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )


def _kept(n: str, ed: str = "1965") -> str:
    return (
        f'<tei:pb n="{n}" ed="{ed}" facs="https://scan.example/{n}" p:omitted="true"/>'
    )


def _linked(body: str) -> list[str]:
    root = _tree(body)
    mark_scan_links(root)
    return [pb.get("n") for pb in root.iter(f"{TEI}pb") if pb.get(SCAN_LINK)]


class TestScanLinks(unittest.TestCase):
    def test_a_kept_break_links_the_page_the_text_after_it_is_on(self):
        self.assertEqual(
            ["350", "352"],
            _linked(
                f"<tei:p>{_pb('350')}SUNDAY</tei:p>{_kept('352')}<tei:p>THURSDAY</tei:p>"
            ),
        )

    def test_a_kept_break_of_the_page_the_book_is_on_adds_nothing(self):
        self.assertEqual(
            ["350"],
            _linked(
                f"<tei:p>{_pb('350')}SUNDAY</tei:p>{_kept('350')}<tei:p>THURSDAY</tei:p>"
            ),
        )

    def test_a_kept_break_of_another_edition_says_nothing_of_this_page(self):
        self.assertEqual(
            ["25"],
            _linked(
                f"<tei:p>{_pb('25', '1912')}SELICHAH</tei:p>{_kept('273', '1949')}"
                "<tei:p>MORE</tei:p>"
            ),
        )

    def test_the_editions_next_break_before_any_words_supersedes_a_kept_one(self):
        self.assertEqual(
            ["350", "353"],
            _linked(
                f"<tei:p>{_pb('350')}SUNDAY</tei:p>"
                f"<tei:div>{_kept('352', '1965 daily/94')}</tei:div>"
                f"<tei:div>{_pb('353')}</tei:div><tei:p>NEXT</tei:p>"
            ),
        )

    def test_a_superseded_kept_break_takes_no_link_from_the_books_own(self):
        self.assertEqual(
            ["415", "679"],
            _linked(
                f"<tei:p>{_pb('415', '1949 shabbat musaf')}"
                f"{_kept('417', '1949 shabbat musaf')}"
                f"{_pb('679', '1949 sukkot rites')}HOSHANOT</tei:p>"
            ),
        )

    def test_a_kept_break_after_a_page_with_no_words_takes_its_link(self):
        self.assertEqual(
            ["352"],
            _linked(
                f"<tei:p>{_pb('350')}</tei:p>{_kept('352')}<tei:p>THURSDAY</tei:p>"
            ),
        )


if __name__ == "__main__":
    unittest.main()
