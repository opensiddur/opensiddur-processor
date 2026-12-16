"""A note on one call must not annotate every printing of its source words."""

import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.cache import XMLCache
from opensiddur.exporter.compiler import CompilerProcessor
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
P = "http://jewishliturgy.org/ns/processing"
X = "http://www.w3.org/XML/1998/namespace"
NS = {"tei": T, "j": J, "p": P}
VERSE = "urn:x-opensiddur:text:bible:jonah/1/1"
ROOT = "urn:x-opensiddur:text:siddur:synthetic/service"


class TestTransclusionAnnotations(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.database = ReferenceDatabase(self.base / "reference.sqlite")
        self.addCleanup(self.database.close)

    def write(self, project, name, body, notes=""):
        language = "he" if project == "he" else "en"
        path = self.base / project / name
        path.parent.mkdir(exist_ok=True)
        apparatus = (
            f'<tei:standOff type="notes">{notes}</tei:standOff>' if notes else ""
        )
        path.write_text(
            f'<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="{language}">'
            "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Test</tei:title>"
            "</tei:titleStmt><tei:publicationStmt><tei:distributor>Test</tei:distributor>"
            "</tei:publicationStmt><tei:sourceDesc><tei:bibl><tei:title>Source</tei:title>"
            "</tei:bibl></tei:sourceDesc></tei:fileDesc></tei:teiHeader>"
            f"<tei:text><tei:body>{body}</tei:body></tei:text>"
            f"{apparatus}</tei:TEI>",
            encoding="utf-8",
        )
        self.database.remove_file(name, project)
        self.database.index_file(path, project, name)

    def fixture(
        self,
        *,
        empty=False,
        marker_caller=False,
        conditional=None,
        inline=False,
        root_pair=True,
    ):
        for project in ("he", "en"):
            words = (
                ""
                if empty
                else f"FIRST-{project}<tei:pb facs='scan-two'/>LAST-{project}"
            )
            self.write(
                project,
                "verse.xml",
                '<tei:div><tei:p><tei:milestone unit="verse" '
                f'corresp="{VERSE}"/><tei:pb facs="scan-one"/>{words}'
                '<tei:milestone unit="verse"/></tei:p></tei:div>',
            )
            kind = ' type="inline"' if inline else ""
            first = f'<j:transclude xml:id="call" target="{VERSE}@{project}"{kind}/>'
            if conditional is not None:
                declaration = (
                    '<j:declare xml:id="setting"><tei:fs type="opensiddur:quorum">'
                    f'<tei:f name="minyan"><tei:binary value="{conditional}"/>'
                    "</tei:f></tei:fs></j:declare>"
                )
                if conditional == "undefined":
                    declaration = ""
                first = (
                    declaration
                    + '<j:conditional xml:id="gate"><tei:fs type="opensiddur:quorum">'
                    '<tei:f name="minyan"><tei:binary value="true"/></tei:f>'
                    "</tei:fs></j:conditional>"
                    + first
                    + '<j:endConditional target="#gate"/>'
                    + ('<j:endDeclare target="#setting"/>' if declaration else "")
                )
            identity = ROOT if root_pair or project == "he" else ROOT + "/other"
            outer = f'<tei:div corresp="{identity}">'
            if marker_caller:
                outer += (
                    '<tei:milestone unit="prayer-part" corresp="' + ROOT + '/first"/>'
                )
            outer += f"<tei:p>{first}</tei:p>"
            if marker_caller:
                outer += (
                    '<tei:milestone unit="prayer-part" corresp="' + ROOT + '/second"/>'
                )
            outer += (
                f'<tei:p><j:transclude target="{VERSE}@{project}"/></tei:p></tei:div>'
            )
            self.write(
                project,
                "index.xml",
                outer,
                f'<tei:note type="citation" target="#call"><tei:p>LOCAL-{project}</tei:p></tei:note>',
            )

    def compile(
        self, *, parallel=False, processor=ExternalCompilerProcessor, caller="he"
    ):
        state = LinearData(
            xml_cache=XMLCache(self.base),
            project_priority=["he", "en"],
            annotation_projects=["he", "en"],
            parallel_projects=["en"] if parallel else [],
        )
        self.last_state = state
        result = processor(
            caller, "index.xml", linear_data=state, reference_database=self.database
        ).process()
        output = etree.Element("output")
        if isinstance(result, list):
            output.extend(result)
        else:
            output.append(result)
        return output

    def test_first_call_only_and_source_tree_unchanged(self):
        for processor in (CompilerProcessor, ExternalCompilerProcessor):
            with self.subTest(processor=processor.__name__):
                self.fixture()
                original = (self.base / "he/verse.xml").read_bytes()
                output = self.compile(processor=processor)
                notes = output.xpath(
                    './/tei:text//tei:note[@type="citation"]', namespaces=NS
                )
                self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
                self.assertEqual(notes[0].tail, "FIRST-he")
                ids = set(output.xpath("//@xml:id", namespaces={"xml": X}))
                self.assertIn(notes[0].get("target")[1:], ids)
                self.assertEqual("".join(output.itertext()).count("FIRST-he"), 2)
                self.assertEqual((self.base / "he/verse.xml").read_bytes(), original)
                cached = self.last_state.xml_cache.parse_xml("he", "verse.xml")
                self.assertFalse(cached.xpath(".//tei:note", namespaces=NS))
                self.assertEqual(
                    len(output.xpath('//tei:pb[@facs="scan-two"]', namespaces=NS)), 2
                )

    def test_occurrence_annotation_fixture_passes_both_schema_validators(self):
        from opensiddur.importer.util.validation import validate

        self.fixture(marker_caller=True)
        for path in self.base.glob("*/*.xml"):
            with self.subTest(file=str(path.relative_to(self.base))):
                valid, errors = validate(path.read_text())
                self.assertTrue(valid, errors)

    def test_occurrence_id_survives_without_selected_apparatus(self):
        self.fixture()
        path = self.base / "he/index.xml"
        root = etree.parse(str(path)).getroot()
        root.remove(root.find(f"{{{T}}}standOff"))
        body = root.find(f"{{{T}}}text/{{{T}}}body/{{{T}}}div")
        link = etree.Element(f"{{{T}}}ref", target="#call")
        link.text = "This occurrence"
        body.find(f"{{{T}}}p").insert(0, link)
        path.write_bytes(etree.tostring(root))
        self.database.remove_file("index.xml", "he")
        self.database.index_file(path, "he", "index.xml")
        output = self.compile()
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertFalse(notes)
        target = output.xpath(".//tei:text//tei:ref/@target", namespaces=NS)[0]
        ids = set(output.xpath(".//tei:text//@xml:id", namespaces={**NS, "xml": X}))
        self.assertIn(target[1:], ids)

    def test_parallel_marker_calls_keep_each_local_note_with_its_words(self):
        self.fixture(marker_caller=True)
        output = self.compile(parallel=True)
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertCountEqual(
            ["".join(n.itertext()) for n in notes], ["LOCAL-he", "LOCAL-en"]
        )
        for note in notes:
            language = "he" if "LOCAL-he" in "".join(note.itertext()) else "en"
            self.assertEqual(note.tail, "FIRST-" + language)
        self.assertEqual("".join(output.itertext()).count("FIRST-he"), 2)
        self.assertEqual("".join(output.itertext()).count("FIRST-en"), 2)

    def test_false_call_has_no_apparatus(self):
        self.fixture(conditional="false")
        output = self.compile()
        self.assertFalse(
            output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        )
        self.assertEqual("".join(output.itertext()).count("FIRST-he"), 1)

    def test_empty_call_does_not_take_the_following_calls_words(self):
        self.fixture()
        empty = "urn:x-opensiddur:text:prayer:synthetic/empty"
        self.write("he", "empty.xml", f'<tei:div corresp="{empty}"/>')
        path = self.base / "he/index.xml"
        source = path.read_text().replace(VERSE + "@he", empty + "@he", 1)
        path.write_text(source)
        self.database.remove_file("index.xml", "he")
        self.database.index_file(path, "he", "index.xml")
        output = self.compile()
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
        self.assertNotIn("FIRST", "".join(notes[0].getparent().itertext()))
        self.assertIn("FIRST-he", "".join(output.itertext()))

    def test_foreign_caller_keeps_its_note_when_it_is_also_the_parallel_project(self):
        self.fixture(root_pair=False)
        path = self.base / "en/index.xml"
        path.write_text(path.read_text().replace(VERSE + "@en", VERSE + "@he"))
        self.database.remove_file("index.xml", "en")
        self.database.index_file(path, "en", "index.xml")
        output = self.compile(parallel=True, caller="en")
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-en"])
        self.assertEqual(notes[0].tail, "FIRST-he")
        self.assertEqual(notes[0].get(f"{{{X}}}lang"), "en")

    def test_callers_note_preserves_language_when_the_source_is_foreign(self):
        self.fixture()
        path = self.base / "he/index.xml"
        path.write_text(path.read_text().replace(VERSE + "@he", VERSE + "@en"))
        self.database.remove_file("index.xml", "he")
        self.database.index_file(path, "he", "index.xml")
        output = self.compile()
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
        self.assertEqual(notes[0].tail, "FIRST-en")
        self.assertEqual(notes[0].get(f"{{{X}}}lang"), "he")

    def test_callers_note_preserves_language_in_a_nested_foreign_source(self):
        self.fixture()
        work = "urn:x-opensiddur:text:prayer:synthetic/foreign_composite"
        self.write(
            "he",
            "composite.xml",
            f'<tei:div corresp="{work}"><tei:p>'
            f'<j:transclude target="{VERSE}@en"/></tei:p></tei:div>',
        )
        path = self.base / "he/index.xml"
        path.write_text(path.read_text().replace(VERSE + "@he", work + "@he"))
        self.database.remove_file("index.xml", "he")
        self.database.index_file(path, "he", "index.xml")
        output = self.compile()
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
        self.assertEqual(notes[0].tail, "FIRST-en")
        self.assertEqual(notes[0].get(f"{{{X}}}lang"), "he")

    def test_empty_primary_retains_its_note_without_borrowing_parallel_words(self):
        self.fixture()
        self.write(
            "he",
            "verse.xml",
            f'<tei:div><tei:p><tei:milestone unit="verse" corresp="{VERSE}"/>'
            '<tei:pb facs="scan-one"/><tei:milestone unit="verse"/></tei:p></tei:div>',
        )
        output = self.compile(parallel=True)
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertCountEqual(
            ["".join(n.itertext()) for n in notes], ["LOCAL-he", "LOCAL-en"]
        )
        he_note = next(n for n in notes if "LOCAL-he" in "".join(n.itertext()))
        self.assertFalse(he_note.tail and he_note.tail.strip())
        self.assertNotIn("FIRST-en", "".join(he_note.getparent().itertext()))

    def test_inline_call_places_note_before_its_text(self):
        self.fixture(inline=True)
        output = self.compile()
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].tail.startswith("FIRST-he"))

    def test_compound_provider_keeps_its_callers_note_with_nested_words(self):
        self.fixture(marker_caller=True)
        work = "urn:x-opensiddur:text:prayer:synthetic/composite"
        for project in ("he", "en"):
            self.write(
                project,
                "composite.xml",
                f'<tei:div corresp="{work}"><tei:p>'
                f'<j:transclude target="{VERSE}@{project}"/>'
                "</tei:p></tei:div>",
            )
            path = self.base / project / "index.xml"
            source = path.read_text().replace(VERSE + "@", work + "@")
            path.write_text(source)
            self.database.index_file(path, project, "index.xml")
        output = self.compile(parallel=True)
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertCountEqual(
            ["".join(n.itertext()) for n in notes], ["LOCAL-he", "LOCAL-en"]
        )
        for note in notes:
            self.assertTrue(note.tail.startswith("FIRST-"))
        self.assertEqual("".join(output.itertext()).count("FIRST-he"), 2)
        self.assertEqual("".join(output.itertext()).count("FIRST-en"), 2)

    def test_true_and_undefined_calls_retain_their_apparatus(self):
        for condition in ("true", "undefined"):
            with self.subTest(condition=condition):
                self.fixture(conditional=condition)
                output = self.compile()
                notes = output.xpath(
                    './/tei:text//tei:note[@type="citation"]', namespaces=NS
                )
                self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
                self.assertEqual(notes[0].tail, "FIRST-he")

    def test_callers_citation_does_not_acquire_callees_unknown_condition(self):
        for rubric in ("", '<tei:note type="instruction">IF MINYAN</tei:note>'):
            with self.subTest(rubric=bool(rubric)):
                self.fixture()
                self.write(
                    "he",
                    "verse.xml",
                    '<tei:div><tei:p><tei:milestone unit="verse" '
                    f'corresp="{VERSE}"/><j:conditional xml:id="inner">'
                    '<tei:fs type="opensiddur:quorum"><tei:f name="minyan">'
                    '<tei:binary value="true"/></tei:f></tei:fs>'
                    + rubric
                    + "</j:conditional>FIRST-he"
                    '<j:endConditional target="#inner"/>'
                    '<tei:milestone unit="verse"/></tei:p></tei:div>',
                )
                output = self.compile()
                notes = output.xpath(
                    './/tei:text//tei:note[@type="citation"]', namespaces=NS
                )
                self.assertEqual(len(notes), 1)
                self.assertFalse(list(notes[0].iterancestors(f"{{{J}}}conditional")))
                nodes = list(output.iter())
                opener = output.xpath(".//tei:text//j:conditional", namespaces=NS)[0]
                self.assertLess(nodes.index(notes[0]), nodes.index(opener))

    def test_per_call_parallel_has_only_the_primary_callers_annotation(self):
        self.fixture(root_pair=False)
        output = self.compile(parallel=True)
        notes = output.xpath('.//tei:text//tei:note[@type="citation"]', namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["LOCAL-he"])
        primary = next(notes[0].iterancestors(f"{{{P}}}parallelItem"))
        self.assertIn("FIRST-he", "".join(primary.itertext()))
        self.assertNotIn("FIRST-en", "".join(primary.itertext()))
