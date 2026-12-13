"""An electronic book compiles wherever print would, and offers nothing it cannot contain.

An electronic compile leaves the reader's features undecided, so it keeps every passage that
turns on them -- including one the settings file leaves out, whose text the volume's priority
list need not reach (a preface written only in a project the volume does not use). Print
compiles without that passage. The electronic book does too: the scope is pinned to the values
print used, so that the reader's device leaves it out, and its settings panel does not offer a
setting that would bring back nothing.
"""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.client_settings import resolve
from opensiddur.exporter.compiler import (
    UnresolvedTarget,
    drop_empty_scopes,
    settle_unavailable_scopes,
)
from opensiddur.exporter.condition_eval import TriState
from opensiddur.exporter.conditional_markers import check_pairing
from opensiddur.exporter.constants import JLPTEI_NAMESPACE, PROCESSING_NAMESPACE, TEI_NS
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.html.markers import prepare
from opensiddur.exporter.linear import ConditionalScope, LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.settings import load_settings

J = JLPTEI_NAMESPACE
P = PROCESSING_NAMESPACE
DEDICATION = "urn:x-opensiddur:text:front:dedication"
PARATEXT = "opensiddur:paratext"


def _document(body: str, lang: str = "he") -> str:
    return (
        f'<tei:TEI xmlns:tei="{TEI_NS}" xmlns:j="{J}" xml:lang="{lang}">'
        "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Synthetic</tei:title>"
        "</tei:titleStmt></tei:fileDesc></tei:teiHeader>"
        f"<tei:text><tei:body><tei:div>{body}</tei:div></tei:body></tei:text></tei:TEI>"
    )


def _gate(xml_id: str, feature: str = "include") -> str:
    return (
        f'<j:conditional xml:id="{xml_id}"><tei:fs type="{PARATEXT}">'
        f'<tei:f name="{feature}"><tei:binary value="true"/></tei:f></tei:fs></j:conditional>'
    )


TRANSCLUSION = f'<j:transclude type="external" target="{DEDICATION}"/>'

#: A gated transclusion and nothing else in its scope, as the Birnbaum front matter has it.
ALONE = (
    f'{_gate("dedication")}{TRANSCLUSION}<j:endConditional target="#dedication"/>'
    "<tei:p>BODY-TEXT</tei:p>"
)

#: Words before and after the transclusion, and a scope opened inside it before the failure,
#: which still has to close.
SURROUNDED = (
    f"{_gate('dedication')}<tei:p>BEFORE-TEXT</tei:p>"
    f"{_gate('nested', 'title-page')}<tei:p>NESTED-TEXT</tei:p>"
    f"{TRANSCLUSION}<tei:p>AFTER-TEXT</tei:p>"
    '<j:endConditional target="#nested"/>'
    '<j:endConditional target="#dedication"/>'
    "<tei:p>BODY-TEXT</tei:p>"
)


class _Compiling(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.base = Path(temp_dir.name)
        self.db = ReferenceDatabase(self.base / "refs.sqlite")
        self.addCleanup(self.db.close)
        self._write(
            "en",
            _document(
                f'<tei:div corresp="{DEDICATION}"><tei:p>DEDICATION-TEXT</tei:p></tei:div>',
                lang="en",
            ),
        )

    def _write(self, project: str, content: str) -> None:
        directory = self.base / project
        directory.mkdir(exist_ok=True)
        path = directory / "index.xml"
        path.write_text(content, encoding="utf-8")
        self.db.index_file(path, project, "index.xml")

    def _compile(
        self,
        body: str,
        *,
        electronic: bool,
        include: str | None = "false",
        priority: tuple[str, ...] = ("he",),
        declarations: str | None = None,
    ) -> etree.ElementBase:
        self._write("he", _document(body))
        if declarations is None:
            declarations = (
                f"declarations:\n  {PARATEXT}:\n    include: {include}\n"
                if include is not None
                else ""
            )
        settings = self.base / "settings.yaml"
        settings.write_text(
            f"priority:\n  transclusion: [{', '.join(priority)}]\n{declarations}",
            encoding="utf-8",
        )
        linear_data = LinearData(defer_reader_settings=electronic)
        linear_data.xml_cache.base_path = self.base
        load_settings(settings, linear_data=linear_data, project_directory=self.base)
        result = ExternalCompilerProcessor(
            "he", "index.xml", linear_data=linear_data, reference_database=self.db
        ).process()[0]
        settle_unavailable_scopes(result, linear_data)
        drop_empty_scopes(result)
        return result

    @staticmethod
    def _text(root: etree.ElementBase) -> str:
        """The words of the book's body, without its header."""
        body = root.find(f".//{{{TEI_NS}}}body")
        return " ".join("".join(body.itertext()).split())

    @staticmethod
    def _offered(root: etree.ElementBase) -> set[tuple[str, str]]:
        """The features the book's settings panel would offer its reader."""
        return {(f.fs, f.name) for f in prepare(root).features}


class TestPrint(_Compiling):
    def test_print_leaves_the_passage_out(self):
        root = self._compile(ALONE, electronic=False)
        self.assertEqual(self._text(root), "BODY-TEXT")

    def test_print_fails_when_the_passage_is_kept(self):
        with self.assertRaises(UnresolvedTarget):
            self._compile(ALONE, electronic=False, include="true")


class TestUnavailableInTheElectronicBook(_Compiling):
    def test_a_scope_holding_only_the_passage_goes_altogether(self):
        root = self._compile(ALONE, electronic=True)
        self.assertEqual(self._text(root), "BODY-TEXT")
        self.assertEqual(root.findall(f".//{{{J}}}conditional"), [])
        self.assertEqual(root.findall(f".//{{{P}}}transclude"), [])
        self.assertNotIn((PARATEXT, "include"), self._offered(root))

    def test_the_rest_of_the_scope_is_left_out(self):
        root = self._compile(SURROUNDED, electronic=True)
        text = self._text(root)
        self.assertIn("BEFORE-TEXT", text)
        self.assertIn("BODY-TEXT", text)
        self.assertNotIn("AFTER-TEXT", text)
        self.assertEqual(root.findall(f".//{{{P}}}transclude"), [])

    def test_every_opener_still_closes(self):
        root = self._compile(SURROUNDED, electronic=True)
        self.assertEqual(check_pairing(root), [])
        self.assertEqual(
            len(root.findall(f".//{{{J}}}conditional")),
            len(root.findall(f".//{{{J}}}endConditional")),
        )

    def test_the_scope_is_pinned_to_what_print_used(self):
        root = self._compile(SURROUNDED, electronic=True)
        book = prepare(root)
        pinned = [e for e in book.expressions if PARATEXT in e["pinned"]]
        self.assertEqual(len(pinned), 1)
        self.assertEqual(pinned[0]["pinned"][PARATEXT], {"include": False})
        # Not even the reader's own choice brings it back.
        reader = {PARATEXT: {"include": True}}
        self.assertEqual(
            resolve(pinned[0]["cond"], pinned=pinned[0]["pinned"], reader=reader),
            TriState.FALSE,
        )

    def test_the_panel_does_not_offer_it(self):
        root = self._compile(SURROUNDED, electronic=True)
        offered = self._offered(root)
        self.assertNotIn((PARATEXT, "include"), offered)
        # The nested scope's own feature is still the reader's.
        self.assertIn((PARATEXT, "title-page"), offered)

    def test_no_compile_markers_are_left(self):
        root = self._compile(SURROUNDED, electronic=True)
        serialized = etree.tostring(root, encoding="unicode")
        self.assertNotIn("print-excluded", serialized)
        self.assertNotIn("unavailable", serialized)

    def test_fails_where_print_would_keep_the_passage(self):
        """The static default keeps paratext: print would fail, and so does the e-book."""
        with self.assertRaises(UnresolvedTarget):
            self._compile(ALONE, electronic=True, include=None)

    def test_fails_where_the_settings_file_keeps_the_passage(self):
        with self.assertRaises(UnresolvedTarget):
            self._compile(ALONE, electronic=True, include="true")


#: The second year of the triennial cycle: print derives it from the date and the cycle.
TRIENNIAL_YEAR_2 = (
    '<j:conditional xml:id="year2"><tei:fs type="opensiddur:reading-cycle">'
    '<tei:f name="triennial-year-2"><tei:binary value="true"/></tei:f></tei:fs>'
    f'</j:conditional>{TRANSCLUSION}<j:endConditional target="#year2"/>'
    "<tei:p>BODY-TEXT</tei:p>"
)
A_TRIENNIAL_SHABBAT = (
    "declarations:\n"
    "  opensiddur:gregorian-date:\n    year: 2026\n    month: 11\n    day: 7\n"
    "  opensiddur:reading-cycle:\n    triennial: true\n"
)


class TestDerivedSettings(_Compiling):
    """A reader's feature a derivation writes is not known from the settings file alone."""

    def test_print_keeps_the_derived_passage(self):
        with self.assertRaises(UnresolvedTarget):
            self._compile(
                TRIENNIAL_YEAR_2, electronic=False, declarations=A_TRIENNIAL_SHABBAT
            )

    def test_the_electronic_book_fails_as_print_does(self):
        """Not left out on a guess: the static default says annual, print derives year 2."""
        with self.assertRaises(UnresolvedTarget):
            self._compile(
                TRIENNIAL_YEAR_2, electronic=True, declarations=A_TRIENNIAL_SHABBAT
            )


BOOK = "urn:x-opensiddur:text:synthetic_book"


class TestParallelColumn(_Compiling):
    def _settling(self, *, compilation_depth: int, column_floors: list[int]) -> bool:
        linear_data = LinearData(defer_reader_settings=True)
        linear_data.conditional_scope_stack.append(
            ConditionalScope(
                scoped_id="outer",
                result="undefined",
                retained=True,
                print_excluded_pins={PARATEXT: {"include": False}},
            )
        )
        linear_data.parallel_compilation_depth = compilation_depth
        linear_data.parallel_column_scope_floors = column_floors
        self._write("he", _document("<tei:p>BODY-TEXT</tei:p>"))
        linear_data.xml_cache.base_path = self.base
        processor = ExternalCompilerProcessor(
            "he", "index.xml", linear_data=linear_data, reference_database=self.db
        )
        settled = processor._settle_unavailable_scope(UnresolvedTarget("missing"))
        self.assertEqual(linear_data.conditional_scope_stack[0].unavailable, settled)
        return settled

    def test_a_column_decides_nothing_about_the_scopes_around_it(self):
        """A column resolves against its own projects only; its failure falls back to the
        primary text, and must not mark the enclosing scope unavailable."""
        self.assertFalse(self._settling(compilation_depth=1, column_floors=[1]))

    def test_a_column_settles_the_scopes_it_opened_itself(self):
        """A whole-book column's front matter is its own, as it would be alone."""
        self.assertTrue(self._settling(compilation_depth=1, column_floors=[0]))

    def test_the_primary_text_of_a_parallel_compilation_settles_its_scopes(self):
        """The primary text is compiled inside the parallel sub-compilation too, but resolves
        against the volume's own priority list, as it would alone."""
        self.assertTrue(self._settling(compilation_depth=1, column_floors=[]))

    def test_a_parallel_book_compiles_without_what_print_leaves_out(self):
        """The whole book paired with its translation, as Birnbaum's Hebrew volume is with its
        English: the dedication, which only a third project carries, is left out."""
        self._write(
            "bookhe",
            _document("<tei:p>BODY-TEXT</tei:p>").replace(
                "<tei:div>",
                f'<tei:div corresp="{BOOK}">'
                + ALONE.replace("<tei:p>BODY-TEXT</tei:p>", ""),
                1,
            ),
        )
        self._write(
            "booken",
            _document("<tei:p>BODY-TRANSLATION</tei:p>", lang="en").replace(
                "<tei:div>", f'<tei:div corresp="{BOOK}">', 1
            ),
        )
        settings = self.base / "settings.yaml"
        settings.write_text(
            "priority:\n  transclusion: [bookhe]\n"
            "parallel:\n  projects: [booken]\n"
            f"declarations:\n  {PARATEXT}:\n    include: false\n",
            encoding="utf-8",
        )
        linear_data = LinearData(defer_reader_settings=True)
        linear_data.xml_cache.base_path = self.base
        load_settings(settings, linear_data=linear_data, project_directory=self.base)
        result = ExternalCompilerProcessor(
            "bookhe", "index.xml", linear_data=linear_data, reference_database=self.db
        ).process()[0]
        self.assertTrue(result.xpath("//*[local-name()='parallel']"))
        settle_unavailable_scopes(result, linear_data)
        drop_empty_scopes(result)
        text = "".join(result.itertext())
        self.assertIn("BODY-TEXT", text)
        self.assertNotIn("DEDICATION-TEXT", text)


class TestPairedTransclusion(_Compiling):
    """A volume with no counterpart of its own, whose transclusions pair one by one."""

    PASSAGE = "urn:x-opensiddur:text:synthetic_passage"

    def _passage(self, project: str, body: str, lang: str) -> None:
        self._write(
            project,
            _document(f'<tei:div corresp="{self.PASSAGE}">{body}</tei:div>', lang=lang),
        )

    def _compile_volume(self, linear_data: LinearData) -> etree.ElementBase:
        self._write(
            "he",
            _document(
                f'{_gate("front")}<j:transclude type="external" target="{self.PASSAGE}"/>'
                '<j:endConditional target="#front"/><tei:p>BODY-TEXT</tei:p>'
            ),
        )
        settings = self.base / "settings.yaml"
        settings.write_text(
            "priority:\n  transclusion: [he, hetexts]\n"
            "parallel:\n  projects: [entexts]\n"
            f"declarations:\n  {PARATEXT}:\n    include: false\n",
            encoding="utf-8",
        )
        linear_data.xml_cache.base_path = self.base
        load_settings(settings, linear_data=linear_data, project_directory=self.base)
        result = ExternalCompilerProcessor(
            "he", "index.xml", linear_data=linear_data, reference_database=self.db
        ).process()[0]
        settle_unavailable_scopes(result, linear_data)
        drop_empty_scopes(result)
        return result

    def test_the_primary_text_settles_the_scope_around_the_pair(self):
        self._passage("hetexts", f"<tei:p>PASSAGE-TEXT</tei:p>{TRANSCLUSION}", "he")
        self._passage("entexts", "<tei:p>PASSAGE-TRANSLATION</tei:p>", "en")
        linear_data = LinearData(defer_reader_settings=True)
        result = self._compile_volume(linear_data)
        self.assertTrue(result.xpath("//*[local-name()='parallel']"))
        self.assertEqual(len(linear_data.unavailable_scopes), 1)
        self.assertNotIn("DEDICATION-TEXT", "".join(result.itertext()))
        self.assertIn("BODY-TEXT", "".join(result.itertext()))

    def test_a_failing_column_settles_nothing_around_it(self):
        self._passage("hetexts", "<tei:p>PASSAGE-TEXT</tei:p>", "he")
        self._passage(
            "entexts",
            '<tei:p>PASSAGE-TRANSLATION</tei:p><j:transclude type="external" '
            'target="urn:x-opensiddur:text:nowhere"/>',
            "en",
        )
        linear_data = LinearData(defer_reader_settings=True)
        result = self._compile_volume(linear_data)
        self.assertEqual(linear_data.unavailable_scopes, {})
        self.assertIn("PASSAGE-TEXT", "".join(result.itertext()))


class TestAvailableInTheElectronicBook(_Compiling):
    def test_a_passage_the_book_can_contain_stays_the_readers(self):
        root = self._compile(ALONE, electronic=True, priority=("he", "en"))
        self.assertIn("DEDICATION-TEXT", self._text(root))
        self.assertIn((PARATEXT, "include"), self._offered(root))
        book = prepare(root)
        self.assertEqual(
            [e["pinned"] for e in book.expressions if PARATEXT in str(e["cond"])],
            [{}],
        )


class TestLabelOnlyScopes(_Compiling):
    """An undecided selection label is still content when its prayer range is empty."""

    def _labelled_scope(self, label):
        return (
            '<j:conditional xml:id="label">'
            f'<tei:note type="instruction">{label}</tei:note>'
            '<tei:fs type="opensiddur:rite"><tei:f name="frankfurt_am_main">'
            '<tei:binary value="true"/></tei:f></tei:fs></j:conditional>'
            '<j:endConditional target="#label"/>\n<tei:p>BODY-TEXT</tei:p>'
        )

    def test_undecided_label_survives_complete_compiler_cleanup(self):
        for electronic in (False, True):
            with self.subTest(electronic=electronic):
                result = self._compile(
                    self._labelled_scope(
                        'Begin with <tei:foreign xml:lang="he">גדלו</tei:foreign>,'
                    ),
                    electronic=electronic,
                    declarations="",
                )
                self.assertEqual(self._text(result), "Begin with גדלו, BODY-TEXT")
                self.assertEqual(len(result.findall(f".//{{{J}}}conditional")), 1)
                self.assertEqual(len(result.findall(f".//{{{J}}}endConditional")), 1)
                check_pairing(result)

    def test_a_decided_empty_range_does_not_print_its_selection_label(self):
        for include in ("true", "false"):
            with self.subTest(include=include):
                result = self._compile(
                    self._labelled_scope("Only when selected,"),
                    electronic=False,
                    declarations=(
                        "declarations:\n  opensiddur:rite:\n"
                        f"    frankfurt_am_main: {include}\n"
                    ),
                )
                self.assertEqual(self._text(result), "BODY-TEXT")
                self.assertFalse(result.findall(f".//{{{J}}}conditional"))

    def test_an_empty_or_whitespace_label_does_not_keep_an_empty_scope(self):
        for label in ("", "  ", "<tei:seg> </tei:seg>"):
            with self.subTest(label=label):
                root = etree.fromstring(_document(self._labelled_scope(label)).encode())
                drop_empty_scopes(root)
                self.assertFalse(root.findall(f".//{{{J}}}conditional"))
                self.assertFalse(root.findall(f".//{{{J}}}endConditional"))
                self.assertEqual(self._text(root), "BODY-TEXT")

    def test_outer_scope_still_controls_an_inner_label_only_scope(self):
        inner = self._labelled_scope("SELECTED-LABEL").replace(
            "<tei:p>BODY-TEXT</tei:p>", ""
        )
        body = (
            '<j:conditional xml:id="outer"><tei:fs type="opensiddur:rite">'
            '<tei:f name="metz"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:conditional>"
            + inner
            + '<j:endConditional target="#outer"/>\n<tei:p>BODY-TEXT</tei:p>'
        )
        result = self._compile(body, electronic=True, declarations="")
        self.assertEqual(len(result.findall(f".//{{{J}}}conditional")), 2)
        self.assertEqual(len(result.findall(f".//{{{J}}}endConditional")), 2)
        self.assertEqual(check_pairing(result), [])
        book = prepare(result)
        label = result.find(f".//{{{TEI_NS}}}note")
        governing = {
            int(cid)
            for element in [label, *label.iterancestors()]
            for cid in element.get(f"{{{P}}}scopes", "").split()
        }
        reader = {"opensiddur:rite": {"metz": False}}
        self.assertTrue(
            any(
                resolve(
                    book.expressions[book.scopes[cid]]["cond"],
                    pinned=book.expressions[book.scopes[cid]]["pinned"],
                    reader=reader,
                )
                == TriState.FALSE
                for cid in governing
            )
        )
        decided = self._compile(
            body,
            electronic=False,
            declarations="declarations:\n  opensiddur:rite:\n    metz: false\n",
        )
        self.assertEqual(self._text(decided), "BODY-TEXT")


if __name__ == "__main__":
    unittest.main()
