"""Actual source ranges render inside their authored rows without losing markup."""

import unittest

from lxml import etree

from opensiddur.exporter.caller_layout import ALIGNMENT_TARGET, LAYOUT
from opensiddur.exporter.caller_layout import project as project_caller_layout
from opensiddur.exporter.compiler import UnresolvedTarget
from opensiddur.exporter.external_compiler import _canonical_row_overrides
from opensiddur.importer.util.validation import validate
from opensiddur.tests.exporter import test_transclusion_annotations as fixtures

NS, ROOT, X = fixtures.NS, fixtures.ROOT, fixtures.X
WORK = "urn:x-opensiddur:text:poem:caller_layout_example"


class TestCallerLayout(unittest.TestCase):
    setUp = fixtures.TestTransclusionAnnotations.setUp
    write = fixtures.TestTransclusionAnnotations.write
    compile = fixtures.TestTransclusionAnnotations.compile

    def fixture(
        self, *, literal_parallel=False, repeat=False, maqaf=False, reverse=False
    ):
        for project in ("he", "en"):
            source_lines = []
            parts = (
                ("second", "first")
                if reverse and project == "en"
                else ("first", "second")
            )
            for part in parts:
                label = part.upper() + "-" + project
                seam = "־" if maqaf else ""
                source_lines.append(
                    f'<tei:l><tei:milestone unit="stanza" corresp="{WORK}/{part}"/>'
                    f'<tei:pb facs="{part}-{project}-one"/>'
                    f"<j:divineName>NAME-{project}</j:divineName> "
                    f'<tei:seg type="acrostic">{label[0]}</tei:seg>{label[1:]}{seam}</tei:l>'
                    f'<tei:l><tei:pb facs="{part}-{project}-two"/>'
                    '<tei:seg type="quotation" source="urn:x-opensiddur:text:bible:ruth/1/1">'
                    f'ECHO-{project}</tei:seg><tei:milestone unit="stanza"/></tei:l>'
                )
            work = f'<tei:div corresp="{WORK}"><tei:lg>{"".join(source_lines)}</tei:lg></tei:div>'
            if literal_parallel and project == "en":
                self.write(
                    project, "index.xml", f'<tei:div corresp="{ROOT}">{work}</tei:div>'
                )
                continue
            self.write(project, "words.xml", work)
            rows = []
            for i, part in enumerate(("first", "first" if repeat else "second"), 1):
                rows.append(
                    f'<tei:lg corresp="{ROOT}/row_{i}"><tei:l>'
                    f'<tei:note type="description">LEAD-{project}-{i}:</tei:note>'
                    f'<j:transclude xml:id="call_{i}" layout="caller" target="{WORK}/{part}@{project}"/>'
                    "</tei:l></tei:lg>"
                )
            self.write(
                project,
                "index.xml",
                f'<tei:div corresp="{ROOT}">{"".join(rows)}</tei:div>',
                f'<tei:note type="citation" target="#call_1"><tei:p>CITE-{project}</tei:p></tei:note>',
            )

    def test_exact_local_source_blocks_use_the_existing_parallel_row_key(self):
        for project in ("he", "en"):
            self.write(
                project,
                "words.xml",
                '<tei:lg><tei:l xml:id="local_row">'
                f'<tei:pb facs="scan-{project}"/><j:divineName>NAME-{project}</j:divineName> words'
                "</tei:l><tei:l>Outside the bound block.</tei:l></tei:lg>",
            )
            self.write(
                project,
                "index.xml",
                f'<tei:div corresp="{ROOT}"><tei:lg corresp="{ROOT}/row_1"><tei:l>'
                f'<j:transclude layout="caller" target="/{project}/words#local_row"/>'
                "</tei:l></tei:lg></tei:div>",
            )
        root = self.compile(parallel=True)
        calls = root.xpath(".//p:transclude[@p:layout='caller']", namespaces=NS)
        self.assertEqual(len(calls), 2)
        self.assertFalse(root.xpath(".//p:transclude//tei:l", namespaces=NS))
        self.assertEqual(
            root.xpath(".//tei:pb/@facs", namespaces=NS), ["scan-he", "scan-en"]
        )
        self.assertEqual(
            sorted(root.xpath(".//j:divineName/text()", namespaces=NS)),
            ["NAME-en", "NAME-he"],
        )
        self.assertNotIn("Outside the bound block.", "".join(root.itertext()))
        self.assertFalse(root.xpath(".//*[@p:alignment-target]", namespaces=NS))
        self.write(
            "he",
            "index.xml",
            '<tei:l><j:transclude layout="caller" target="/en/words#local_row"/></tei:l>',
        )
        with self.assertRaisesRegex(ValueError, "its own project"):
            self.compile()

    def test_inline_traversal_of_a_local_block_excludes_text_after_it(self):
        self.write(
            "he",
            "words.xml",
            '<tei:p xml:id="local_row">BOUND WORDS</tei:p>'
            "UNBOUND TAIL<tei:p>UNRELATED BLOCK</tei:p>",
        )
        self.write(
            "he",
            "wrapper.xml",
            f'<tei:div corresp="{WORK}"><tei:p>'
            '<j:transclude layout="caller" target="/he/words#local_row"/>'
            "</tei:p></tei:div>",
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:p><j:transclude type="inline" target="{WORK}"/></tei:p>',
        )
        root = self.compile()
        output = " ".join("".join(root.itertext()).split())
        self.assertIn("BOUND WORDS", output)
        self.assertNotIn("UNBOUND TAIL", output)
        self.assertNotIn("UNRELATED BLOCK", output)

    def test_projection_keeps_inline_semantics_and_source_cache(self):
        self.fixture()
        output = self.compile()
        rows = output.xpath(".//tei:l", namespaces=NS)
        self.assertEqual(len(rows), 2)
        calls = output.xpath(".//p:transclude[@p:layout='caller']", namespaces=NS)
        self.assertEqual(len(calls), 2)
        self.assertFalse(
            output.xpath(".//p:transclude[@p:layout='caller']//tei:l", namespaces=NS)
        )
        self.assertEqual(calls[0].get(LAYOUT), "caller")
        self.assertEqual(
            calls[0].xpath(".//tei:pb/@facs", namespaces=NS),
            ["first-he-one", "first-he-two"],
        )
        self.assertEqual(
            calls[0].xpath(
                ".//j:divineName/text()[string-length() > 0]", namespaces=NS
            ),
            ["NAME-he"],
        )
        self.assertEqual(
            calls[0].xpath(".//tei:seg[@type='acrostic']/text()", namespaces=NS), ["F"]
        )
        self.assertEqual(
            calls[0].xpath(".//tei:seg[@type='quotation']/@source", namespaces=NS),
            ["urn:x-opensiddur:text:bible:ruth/1/1"],
        )
        self.assertEqual(
            calls[0].xpath(".//tei:note/tei:p/text()", namespaces=NS), ["CITE-he"]
        )
        self.assertIn("FIRST-he ECHO-he", "".join(calls[0].itertext()))
        cached = self.last_state.xml_cache.parse_xml("he", "words.xml")
        self.assertEqual(len(cached.xpath(".//tei:l", namespaces=NS)), 4)
        # The caller's annotation remains attached without modifying the provider.
        self.assertFalse(cached.xpath(".//tei:note", namespaces=NS))

    def test_prefatory_captions_stay_in_their_parallel_rows(self):
        self.fixture()
        output = self.compile(parallel=True)
        for project in ("he", "en"):
            for i in (1, 2):
                note = output.xpath(
                    f".//tei:note[text()='LEAD-{project}-{i}:']", namespaces=NS
                )[0]
                item = note.xpath("ancestor::p:parallelItem[1]", namespaces=NS)[0]
                self.assertEqual(item.get("{" + X + "}lang"), project)
                self.assertIn(
                    ("FIRST" if i == 1 else "SECOND") + "-" + project,
                    "".join(item.itertext()),
                )
        self.assertFalse(output.xpath(".//p:parallel//p:parallel", namespaces=NS))

    def test_same_canonical_units_align_without_local_row_ids(self):
        self.fixture(literal_parallel=True)
        output = self.compile(parallel=True)
        for label in ("FIRST", "SECOND"):
            groups = [
                node
                for node in output.xpath(".//p:parallel", namespaces=NS)
                if label + "-he" in "".join(node.itertext())
            ]
            self.assertEqual(len(groups), 1)
            self.assertIn(label + "-en", "".join(groups[0].itertext()))

    def test_canonical_hints_cannot_reverse_an_edition(self):
        self.fixture(literal_parallel=True, reverse=True)
        words = "".join(self.compile(parallel=True).itertext())
        self.assertLess(words.index("SECOND-en"), words.index("FIRST-en"))
        self.assertLess(words.index("FIRST-he"), words.index("SECOND-he"))

    def test_repeated_calls_keep_distinct_shared_occurrences(self):
        self.fixture(repeat=True)
        output = self.compile(parallel=True)
        words = "".join(output.itertext())
        self.assertEqual(words.count("FIRST-he"), 2)
        self.assertEqual(words.count("FIRST-en"), 2)

    def test_shared_occurrence_with_leading_rubric_beats_canonical_hint(self):
        tei, p = "{" + NS["tei"] + "}", "{" + NS["p"] + "}"
        shared, canonical = ROOT + "/row", WORK + "/first"
        rubric = etree.Element(tei + "note", type="description")
        rubric.text = "Reader:"
        primary = etree.Element(tei + "lg", corresp=shared)
        primary.set(p + "start", "primary")
        primary.set(ALIGNMENT_TARGET, canonical)
        parallel = etree.Element(tei + "lg", corresp=shared)
        parallel.set(p + "start", "parallel")
        marker = etree.Element(tei + "milestone", unit="stanza", corresp=canonical)
        self.assertEqual(
            _canonical_row_overrides([rubric, primary], [parallel, marker]), ({}, {})
        )

    def test_maqaf_is_not_split_at_projected_source_line_boundary(self):
        self.fixture(maqaf=True)
        output = self.compile()
        self.assertIn("FIRST-he־ECHO-he", "".join(output.itertext()))

    def test_source_indentation_does_not_become_space_after_page_backlink(self):
        self.write(
            "he",
            "words.xml",
            f'<tei:div corresp="{WORK}">\n  '
            '<tei:pb facs="source_scan"/>\n  '
            "<tei:p>First <tei:hi>real space</tei:hi>.</tei:p>\n</tei:div>",
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:p><j:transclude layout="caller" target="{WORK}@he"/></tei:p>',
        )
        compiled = self.compile()
        call = compiled.xpath(".//p:transclude[@p:layout='caller']", namespaces=NS)[0]
        self.assertEqual("".join(call.itertext()), "First real space.")
        self.assertEqual(call.xpath(".//tei:pb/@facs", namespaces=NS), ["source_scan"])

    def test_projection_respects_xml_space_and_mixed_paragraph_content(self):
        tei = NS["tei"]
        root = etree.fromstring(
            f'<tei:div xmlns:tei="{tei}" xml:space="preserve">\n'
            '<tei:div>\n<tei:p><tei:pb facs="scan"/> First</tei:p>\n</tei:div>'
            '<tei:div xml:space="default">\n<tei:p>Second</tei:p>\n</tei:div>'
            "</tei:div>"
        )
        project_caller_layout(root)
        self.assertEqual(root[0].text, "\n")
        self.assertEqual(root[0][0][0].tail, " First")
        self.assertIsNone(root[1].text)
        self.assertIsNone(root[1][0].tail)

    def test_explicit_bible_range_keeps_one_block_and_does_not_fill_english(self):
        chapter = "urn:x-opensiddur:text:bible:psalms/148"
        for project, words in (
            ("he", ("אבג", "דהו", "זחט")),
            ("en", ("ONE", "TWO", "THREE")),
        ):
            verses = "".join(
                f'<tei:p><tei:milestone unit="verse" corresp="{chapter}/{i}"/>'
                f'<tei:pb facs="{project}{i}"/>{word}<tei:milestone unit="verse"/></tei:p>'
                for i, word in enumerate(words, 1)
            )
            self.write(
                project, "psalm.xml", f'<tei:div corresp="{chapter}">{verses}</tei:div>'
            )
        body = (
            f'<tei:div corresp="{ROOT}"><tei:p><j:transclude layout="caller"'
            f' target="{chapter}/1@he" targetEnd="{chapter}/2@he"/>'
            "</tei:p></tei:div>"
        )
        self.write("he", "index.xml", body)
        result = self.compile(parallel=True)
        calls = result.xpath(".//p:transclude[@p:layout='caller']", namespaces=NS)
        self.assertEqual(len(calls), 1)
        self.assertEqual(" ".join("".join(calls[0].itertext()).split()), "אבג דהו")
        self.assertEqual(
            calls[0].xpath(".//tei:pb/@facs", namespaces=NS), ["he1", "he2"]
        )
        self.assertFalse(result.xpath(".//p:parallel", namespaces=NS))
        self.write("he", "index.xml", body.replace("@he", "@edition-he"))
        valid, errors = validate((self.base / "he/index.xml").read_text())
        self.assertTrue(valid, errors)
        for wrong in (
            f"{chapter}/1@he",
            f"{chapter}/2@en",
            chapter.replace("/148", "/149") + "/2@he",
        ):
            with self.subTest(wrong=wrong):
                self.write("he", "index.xml", body.replace(f"{chapter}/2@he", wrong))
                with self.assertRaisesRegex(ValueError, "one exact external call"):
                    self.compile(parallel=True)

    def test_same_poem_range_keeps_only_the_reviewed_continuation_in_one_row(self):
        source = (
            f'<tei:div corresp="{WORK}"><tei:p>'
            f'<tei:milestone unit="stanza" corresp="{WORK}/opening"/>First. '
            f'<tei:milestone unit="stanza" corresp="{WORK}/appeal"/>'
            '<tei:pb facs="turn"/><j:divineName>NAME</j:divineName> appeal. '
            f'<tei:milestone unit="stanza" corresp="{WORK}/answer"/>Answer. '
            '<tei:milestone unit="stanza"/>Unrelated.</tei:p></tei:div>'
        )
        body = (
            f'<tei:div corresp="{ROOT}"><tei:p><j:transclude layout="caller" '
            f'target="{WORK}/appeal@he" targetEnd="{WORK}/answer@he"/></tei:p></tei:div>'
        )
        self.write("he", "words.xml", source)
        self.write("he", "index.xml", body)
        compiled = self.compile()
        call = compiled.xpath(".//p:transclude[@p:layout='caller']", namespaces=NS)[0]
        self.assertEqual(
            " ".join("".join(call.itertext()).split()), "NAME appeal. Answer."
        )
        self.assertEqual(call.xpath(".//j:divineName/text()", namespaces=NS), ["NAME"])
        self.assertEqual(call.xpath(".//tei:pb/@facs", namespaces=NS), ["turn"])
        self.assertFalse(compiled.xpath(".//*[@p:alignment-target]", namespaces=NS))
        self.write("he", "index.xml", body.replace("@he", "@edition-he"))
        valid, errors = validate((self.base / "he/index.xml").read_text())
        self.assertTrue(valid, errors)
        for invalid in (
            f"{WORK}/appeal/inside@he",
            f"{WORK}/answer@en",
            f"{WORK}/answer",
            "urn:x-opensiddur:text:poem:different/answer@he",
        ):
            with self.subTest(invalid=invalid):
                self.write(
                    "he", "index.xml", body.replace(f"{WORK}/answer@he", invalid)
                )
                with self.assertRaisesRegex(ValueError, "one exact external call"):
                    self.compile()
        self.write(
            "he", "index.xml", body.replace(f"{WORK}/answer@he", f"{WORK}/opening@he")
        )
        with self.assertRaisesRegex(ValueError, "ends before it starts"):
            self.compile()

    def test_interior_instruction_does_not_hide_source_line_seam(self):
        self.write(
            "he",
            "words.xml",
            f'<tei:div corresp="{WORK}"><tei:lg><tei:l>FIRST</tei:l>'
            '<tei:l><tei:anchor xml:id="middle"/>SECOND</tei:l></tei:lg></tei:div>',
        )
        self.write(
            "he",
            "index.xml",
            f'<tei:p><j:transclude layout="caller" target="{WORK}@he">'
            '<tei:standOff type="notes"><tei:note type="description" '
            'target="/he/words#middle">CAPTION</tei:note></tei:standOff>'
            "</j:transclude></tei:p>",
        )
        output = self.compile()
        note = output.xpath(".//tei:note", namespaces=NS)[0]
        self.assertEqual(note.text, "CAPTION")
        text = output.xpath(".//p:transclude//text()", namespaces=NS)
        self.assertIn(" SECOND", text)
        self.assertFalse(output.xpath(".//tei:l", namespaces=NS))

    def test_projection_does_not_expand_missing_subverse_to_full_verse(self):
        verse = "urn:x-opensiddur:text:bible:ruth/1/1"
        self.write("he", "words.xml", f'<tei:p corresp="{verse}">FULL</tei:p>')
        for mode in ("source", "caller"):
            with self.subTest(layout=mode):
                self.write(
                    "he",
                    "index.xml",
                    f'<tei:p><j:transclude layout="{mode}" target="{verse}/a@he"/></tei:p>',
                )
                if mode == "source":
                    self.assertIn("FULL", "".join(self.compile().itertext()))
                else:
                    with self.assertRaises(UnresolvedTarget):
                        self.compile()

    def test_schema_and_compiler_reject_an_unowned_block_or_extra_words(self):
        self.fixture()
        for path in self.base.glob("*/*.xml"):
            with self.subTest(valid=path):
                ok, errors = validate(path.read_text())
                self.assertTrue(ok, errors)
        call = f'<j:transclude layout="caller" target="{WORK}/first@he"/>'
        for body in (
            f"<tei:div>{call}</tei:div>",
            f"<tei:p>Extra {call}</tei:p>",
            "<tei:l>" + call.replace("layout=", 'type="inline" layout=') + "</tei:l>",
            "<tei:l>" + call.replace("/first@he", "/first-second@he") + "</tei:l>",
        ):
            with self.subTest(invalid=body):
                self.write(
                    "he", "index.xml", f'<tei:div corresp="{ROOT}">{body}</tei:div>'
                )
                self.assertFalse(validate((self.base / "he/index.xml").read_text())[0])
                with self.assertRaisesRegex(ValueError, "Caller layout requires"):
                    self.compile()


if __name__ == "__main__":
    unittest.main()
