"""A book's priority.instructions selects the sources whose rubrics it prints (#501)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import yaml
from lxml import etree

from opensiddur.exporter.compiler import CompilerProcessor
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData, reset_linear_data
from opensiddur.exporter.refdb import ReferenceDatabase, UrnMapping
from opensiddur.exporter.settings import load_settings

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
ROLE = "urn:x-opensiddur:instruction:role/reader"


def _wrapper(content):
    return (
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}" xml:lang="he"><tei:text><tei:body>'
        f"{content}</tei:body></tei:text></tei:TEI>"
    )


class RubricSourceSelectionTests(unittest.TestCase):
    def compile(self, priority, other="note", processor_class=CompilerProcessor):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        for project in ["edition", "other"]:
            (base / project).mkdir()
        (base / "edition" / "text.xml").write_text(
            _wrapper(
                "<tei:p>Before "
                f'<tei:note type="description" corresp="{ROLE}">Own label</tei:note>'
                ' Words <tei:note type="instruction">Own direction</tei:note> After</tei:p>'
            )
        )
        if other == "note":
            version = (
                f'<tei:note type="description" corresp="{ROLE}">Other label</tei:note>'
            )
        else:
            # A role URN on something other than a rubric is not a version of one.
            version = (
                '<tei:note type="description"><tei:foreign xml:lang="en" '
                f'corresp="{ROLE}">Other gloss</tei:foreign></tei:note>'
            )
        root = etree.fromstring(_wrapper(f"<tei:p>{version}</tei:p>").encode())
        (base / "other" / "text.xml").write_bytes(etree.tostring(root))
        element = root.find(f".//{{{TEI}}}p")[0]
        if other != "note":
            element = element[0]
        mappings = {
            "edition": UrnMapping(
                urn=ROLE,
                project="edition",
                file_name="text.xml",
                element_path="/tei:TEI/tei:text/tei:body/tei:p/tei:note[1]",
                element_tag=f"{{{TEI}}}note",
                element_type="description",
            ),
            "other": UrnMapping(
                urn=ROLE,
                project="other",
                file_name="text.xml",
                element_path=root.getroottree()
                .getpath(element)
                .replace(f"{{{TEI}}}", "tei:"),
                element_tag=element.tag,
                element_type=element.get("type"),
            ),
        }
        refdb = MagicMock(spec=ReferenceDatabase)
        refdb.get_references_to.return_value = []
        refdb.get_urn_mappings.return_value = list(mappings.values())
        data = LinearData(instruction_priority=priority)
        data.xml_cache.base_path = base
        result = processor_class(
            "edition", "text.xml", linear_data=data, reference_database=refdb
        ).process()
        roots = result if isinstance(result, list) else [result]
        return " ".join(" ".join("".join(n.itertext()).split()) for n in roots)

    def test_a_selected_source_prints_its_own_rubrics(self):
        for cls in (CompilerProcessor, ExternalCompilerProcessor):
            with self.subTest(processor=cls.__name__):
                self.assertEqual(
                    self.compile(["edition"], processor_class=cls),
                    "Before Own label Words Own direction After",
                )

    def test_an_empty_selection_prints_no_rubrics_and_keeps_the_words(self):
        for cls in (CompilerProcessor, ExternalCompilerProcessor):
            with self.subTest(processor=cls.__name__):
                self.assertEqual(
                    self.compile([], processor_class=cls), "Before Words After"
                )

    def test_an_unselected_source_takes_a_selected_version_or_prints_nothing(self):
        self.assertEqual(self.compile(["other"]), "Before Other label Words After")

    def test_the_higher_ranked_edition_wins(self):
        self.assertEqual(
            self.compile(["edition", "other"]),
            "Before Own label Words Own direction After",
        )
        self.assertEqual(
            self.compile(["other", "edition"]),
            "Before Other label Words Own direction After",
        )

    def test_only_a_note_can_stand_in_for_a_rubric(self):
        self.assertEqual(
            self.compile(["other", "edition"], other="foreign"),
            "Before Own label Words Own direction After",
        )
        self.assertEqual(self.compile(["other"], other="foreign"), "Before Words After")


class InstructionSourceDefaultTests(unittest.TestCase):
    def load(self, priority, book=True, project=None):
        reset_linear_data()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        directory = Path(temp.name)
        for name in ("book", "other"):
            (directory / name).mkdir()
            (directory / name / "index.xml").write_text("<x/>")
        data = {"priority": priority}
        if book:
            data["book"] = {"project": "book", "file_name": "index.xml"}
        path = directory / "settings.yaml"
        path.write_text(yaml.dump(data))
        return load_settings(path, project_directory=directory, project=project)

    def test_left_out_the_sources_are_the_books_own_project(self):
        self.assertEqual(self.load({}).instruction_priority, ["book"])
        self.assertEqual(
            self.load({}, book=False, project="other").instruction_priority, ["other"]
        )

    def test_an_empty_list_selects_no_source(self):
        self.assertEqual(self.load({"instructions": []}).instruction_priority, [])

    def test_a_list_is_taken_as_given(self):
        self.assertEqual(
            self.load({"instructions": ["other", "book"]}).instruction_priority,
            ["other", "book"],
        )


if __name__ == "__main__":
    unittest.main()
