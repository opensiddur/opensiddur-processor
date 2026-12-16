"""Occurrence instructions inside a coherent transcluded work stay local."""

import unittest

from lxml import etree

from opensiddur.tests.exporter import test_transclusion_annotations as fixtures
from opensiddur.tests.exporter.test_transclusion_annotations import (
    NS,
    ROOT,
    VERSE,
    J,
    T,
    X,
)

ROLE = "urn:x-opensiddur:instruction:role/reader"


class TestLocalInstructions(unittest.TestCase):
    setUp = fixtures.TestTransclusionAnnotations.setUp
    write = fixtures.TestTransclusionAnnotations.write
    compile = fixtures.TestTransclusionAnnotations.compile

    def run_processor(self, processor):
        result = processor.process()
        output = etree.Element("output")
        output.extend(result if isinstance(result, list) else [result])
        return output

    def fixture(self, *, gate="", target="/he/verse#middle", second=True, **kwargs):
        self.write(
            "he",
            "verse.xml",
            f'<tei:div corresp="{VERSE}"><tei:p>FIRST'
            '<tei:anchor xml:id="middle"/>LAST</tei:p></tei:div>',
        )
        call = (
            f'<j:transclude target="{VERSE}@he"><tei:standOff type="notes">'
            f'<tei:note type="description" corresp="{ROLE}" target="{target}">'
            f"{gate}LOCAL</tei:note></tei:standOff></j:transclude>"
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:div corresp="{ROOT}">{call}'
            + (f'<j:transclude target="{VERSE}@he"/>' if second else "")
            + "</tei:div>",
        )

    def test_local_caption_only_at_first_interior_anchor(self):
        self.fixture()
        output = self.compile()
        notes = output.xpath(
            './/tei:text//tei:note[@type="description"]', namespaces=NS
        )
        self.assertEqual(len(notes), 1, etree.tostring(output).decode())
        self.assertEqual("".join(notes[0].itertext()), "LOCAL")
        self.assertEqual(notes[0].tail, None)
        ids = output.xpath("//@xml:id", namespaces={"xml": X})
        self.assertIn(notes[0].get("target")[1:], ids)
        self.assertEqual("".join(output.itertext()).count("FIRST"), 2)
        self.assertEqual(self.last_state.local_instruction_calls, [])

    def test_invalid_anchor_fails(self):
        for target in ("/he/verse#absent", "/he/other#middle", "#middle"):
            with self.subTest(target=target):
                self.fixture(target=target)
                with self.assertRaises(ValueError):
                    self.compile()
                self.assertEqual(self.last_state.local_instruction_calls, [])

    def test_false_place_condition_suppresses_caption_only(self):
        self.fixture(
            gate='<j:condition><tei:fs type="opensiddur:quorum">'
            '<tei:f name="minyan"><tei:binary value="false"/></tei:f>'
            "</tei:fs></j:condition>"
        )
        # Declare minyan true so this caption's opposite condition is false.
        path = self.base / "he/index.xml"
        tree = etree.parse(str(path))
        div = tree.find(f".//{{{T}}}body/{{{T}}}div")
        declaration = etree.fromstring(
            f'<j:declare xmlns:j="{J}" xmlns:tei="{T}" xml:id="setting">'
            '<tei:fs type="opensiddur:quorum"><tei:f name="minyan">'
            '<tei:binary value="true"/></tei:f></tei:fs></j:declare>'
        )
        div.insert(0, declaration)
        etree.SubElement(div, f"{{{J}}}endDeclare", target="#setting")
        path.write_bytes(etree.tostring(tree))
        self.database.remove_file("index.xml", "he")
        self.database.index_file(path, "he", "index.xml")
        output = self.compile()
        self.assertFalse(output.xpath(".//tei:text//tei:note", namespaces=NS))
        self.assertEqual("".join(output.itertext()).count("FIRST"), 2)

    def test_unknown_condition_survives_around_whole_caption(self):
        from opensiddur.exporter.cache import XMLCache
        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData

        self.fixture(
            gate='<j:condition><tei:fs type="opensiddur:quorum">'
            '<tei:f name="minyan"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:condition>"
        )
        state = LinearData(
            xml_cache=XMLCache(self.base),
            project_priority=["he"],
            defer_reader_settings=True,
        )
        output = self.run_processor(
            ExternalCompilerProcessor(
                "he", "index.xml", linear_data=state, reference_database=self.database
            )
        )
        groups = output.xpath('.//tei:seg[@p:local-instruction="true"]', namespaces=NS)
        self.assertEqual(len(groups), 1)
        self.assertEqual(
            [etree.QName(n).localname for n in groups[0]],
            ["conditional", "note", "endConditional"],
        )
        self.assertEqual("".join(groups[0][1].itertext()), "LOCAL")
        self.assertEqual(state.local_instruction_calls, [])

    def test_repeated_same_call_has_distinct_targets_and_no_cache_mutation(self):
        self.fixture(second=False)
        self.write(
            "he",
            "outer.xml",
            "<tei:div>"
            f'<j:transclude target="{ROOT}@he"/>'
            f'<j:transclude target="{ROOT}@he"/></tei:div>',
        )
        from opensiddur.exporter.cache import XMLCache
        from opensiddur.exporter.linear import LinearData

        state = LinearData(
            xml_cache=XMLCache(self.base),
            project_priority=["he"],
            annotation_print_once_types=["description"],
        )
        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor

        original = (self.base / "he/index.xml").read_bytes()
        output = self.run_processor(
            ExternalCompilerProcessor(
                "he", "outer.xml", linear_data=state, reference_database=self.database
            )
        )
        notes = output.xpath(
            './/tei:text//tei:note[@type="description"]', namespaces=NS
        )
        self.assertEqual(len(notes), 2)
        self.assertEqual(len({n.get("target") for n in notes}), 2)
        ids = set(output.xpath("//@xml:id", namespaces={"xml": X}))
        self.assertTrue(all(n.get("target")[1:] in ids for n in notes))
        self.assertEqual((self.base / "he/index.xml").read_bytes(), original)
        self.assertEqual(state.local_instruction_calls, [])

    def test_caption_is_not_global_instruction_provider(self):
        self.fixture()
        self.assertEqual(self.database.get_urn_mappings(ROLE), [])

    def test_instruction_wording_priority(self):
        from opensiddur.exporter.cache import XMLCache
        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData

        self.fixture()
        self.write(
            "en",
            "labels.xml",
            f'<tei:div><tei:note type="description" corresp="{ROLE}">'
            "READER</tei:note></tei:div>",
        )
        for priority, expected in ((["he", "en"], "LOCAL"), (["en", "he"], "READER")):
            with self.subTest(priority=priority):
                state = LinearData(
                    xml_cache=XMLCache(self.base),
                    project_priority=["he"],
                    instruction_priority=priority,
                )
                output = self.run_processor(
                    ExternalCompilerProcessor(
                        "he",
                        "index.xml",
                        linear_data=state,
                        reference_database=self.database,
                    )
                )
                notes = output.xpath(
                    './/tei:text//tei:note[@type="description"]', namespaces=NS
                )
                self.assertEqual(["".join(n.itertext()) for n in notes], [expected])

    def test_fixture_validates(self):
        from opensiddur.importer.util.validation import validate

        self.fixture(
            gate='<j:condition><tei:fs type="opensiddur:quorum">'
            '<tei:f name="minyan"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:condition>"
        )
        for path in self.base.glob("*/*.xml"):
            with self.subTest(path=str(path)):
                valid, errors = validate(path.read_text())
                self.assertTrue(valid, errors)

    def test_nested_call_in_caption_keeps_its_own_local_caption(self):
        self.fixture(second=False)
        other = "urn:x-opensiddur:text:prayer:other"
        self.write(
            "he",
            "other.xml",
            f'<tei:div corresp="{other}"><tei:p>'
            'OTHERFIRST<tei:anchor xml:id="entry"/>OTHERLAST</tei:p></tei:div>',
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:div corresp="{ROOT}">'
            f'<j:transclude target="{VERSE}@he"><tei:standOff type="notes">'
            f'<tei:note type="description" corresp="{ROLE}" target="/he/verse#middle">'
            f'OUTER<j:transclude target="{other}@he"><tei:standOff type="notes">'
            '<tei:note type="description" target="/he/other#entry">INNER</tei:note>'
            "</tei:standOff></j:transclude></tei:note></tei:standOff></j:transclude></tei:div>",
        )
        output = self.compile()
        notes = output.xpath(".//tei:text//tei:note", namespaces=NS)
        self.assertEqual(len(notes), 2)
        self.assertEqual("".join(notes[1].itertext()), "INNER")
        ids = set(output.xpath("//@xml:id", namespaces={"xml": X}))
        self.assertTrue(all(n.get("target")[1:] in ids for n in notes))
        self.assertEqual(self.last_state.local_instruction_calls, [])
        self.assertEqual(self.last_state.compiling_local_instructions, set())

    def test_caption_may_quote_source_words_without_annotating_itself(self):
        part = VERSE + "/a"
        self.write(
            "he",
            "verse.xml",
            f'<tei:div corresp="{VERSE}"><tei:p>FIRST'
            f'<tei:milestone unit="half-verse" corresp="{part}"/>'
            '<tei:anchor xml:id="middle"/>LAST<tei:milestone unit="half-verse"/>'
            "</tei:p></tei:div>",
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:div corresp="{ROOT}">'
            f'<j:transclude target="{VERSE}@he"><tei:standOff type="notes">'
            '<tei:note type="instruction" target="/he/verse#middle">SAY '
            f'<j:transclude type="inline" target="{part}@he"/>'
            "</tei:note></tei:standOff></j:transclude></tei:div>",
        )
        output = self.compile()
        notes = output.xpath(".//tei:text//tei:note", namespaces=NS)
        self.assertEqual(["".join(n.itertext()) for n in notes], ["SAY LAST"])
        self.assertEqual(self.last_state.local_instruction_calls, [])
        self.assertEqual(self.last_state.compiling_local_instructions, set())

    def test_anchor_must_be_inside_the_actual_selected_range(self):
        self.write(
            "he",
            "verse.xml",
            '<tei:div><tei:p><tei:anchor xml:id="before"/>'
            f'<tei:milestone unit="verse" corresp="{VERSE}"/>FIRST'
            '<tei:anchor xml:id="middle"/>LAST<tei:milestone unit="verse"/>'
            '<tei:anchor xml:id="after"/>OUTSIDE</tei:p></tei:div>',
        )
        for anchor, allowed in (("before", False), ("middle", True), ("after", False)):
            with self.subTest(anchor=anchor):
                self.write(
                    "he",
                    "index.xml",
                    f'<tei:div corresp="{ROOT}">'
                    f'<j:transclude target="{VERSE}@he"><tei:standOff type="notes">'
                    f'<tei:note type="instruction" target="/he/verse#{anchor}">'
                    "LOCAL</tei:note></tei:standOff></j:transclude></tei:div>",
                )
                if allowed:
                    self.compile()
                else:
                    with self.assertRaises(ValueError):
                        self.compile()
                self.assertEqual(self.last_state.local_instruction_calls, [])
                self.assertEqual(self.last_state.compiling_local_instructions, set())

    def test_transparent_condition_envelope_keeps_hebrew_rubric_direction(self):
        from opensiddur.exporter.cache import XMLCache
        from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
        from opensiddur.exporter.linear import LinearData
        from opensiddur.tests.exporter.test_html_book import _render

        self.fixture(
            gate='<j:condition><tei:fs type="opensiddur:quorum">'
            '<tei:f name="minyan"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:condition>"
        )
        state = LinearData(
            xml_cache=XMLCache(self.base),
            project_priority=["he"],
            defer_reader_settings=True,
        )
        output = self.run_processor(
            ExternalCompilerProcessor(
                "he", "index.xml", linear_data=state, reference_database=self.database
            )
        )
        group = output.xpath('.//tei:seg[@p:local-instruction="true"]', namespaces=NS)[
            0
        ]
        html = _render(etree.tostring(group, encoding="unicode"))
        captions = html.xpath('.//*[contains(concat(" ",@class," ")," rubric ")]')
        self.assertEqual(len(captions), 1)
        self.assertEqual(captions[0].get("lang"), "he")
        self.assertEqual(captions[0].get("dir"), "rtl")
        self.assertIn("c0", captions[0].get("class").split())
        self.assertEqual("".join(captions[0].itertext()).strip(), "LOCAL")
        separator = captions[0].getparent()[-1]
        self.assertEqual(separator.text, " ")
        self.assertIn("c0", separator.get("class").split())
