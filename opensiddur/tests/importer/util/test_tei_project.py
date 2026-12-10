import tempfile
import unittest
from pathlib import Path
from unittest import mock

from opensiddur.importer.util.tei_project import (
    validate_and_write,
    validate_and_write_all,
)

MODULE = "opensiddur.importer.util.tei_project"
DOC = '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xml:lang="en"><tei:p>{}</tei:p></tei:TEI>'


def all_valid(paths, schema_file=None):
    return {Path(p): [] for p in paths}


class TestValidateAndWrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_validates_once_and_writes_what_it_validated(self):
        with mock.patch(f"{MODULE}.validate", return_value=(True, [])) as validate:
            path = validate_and_write(DOC.format("a"), "a", self.dir)
        validate.assert_called_once()
        self.assertEqual(path.read_text(encoding="utf-8"), validate.call_args.args[0])

    def test_an_invalid_document_is_not_written(self):
        with (
            mock.patch(f"{MODULE}.validate", return_value=(False, ["bad"])),
            self.assertRaises(RuntimeError),
        ):
            validate_and_write(DOC.format("a"), "a", self.dir)
        self.assertFalse((self.dir / "a.xml").exists())

    def test_divine_names_are_marked_after_formatting(self):
        # Two names that are all an element holds keep the space between them: marking
        # before formatting would leave it whitespace-only text, which formatting drops.
        doc = (
            '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
            'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he"><tei:text>'
            "<tei:body><tei:p><tei:hi>יְיָ אֱלֹהֵינוּ</tei:hi></tei:p></tei:body>"
            "</tei:text></tei:TEI>"
        )
        with mock.patch(f"{MODULE}.validate", return_value=(True, [])):
            path = validate_and_write(doc, "a", self.dir, divine_names=True)
        self.assertIn(
            "<j:divineName>יְיָ</j:divineName> <j:divineName>אֱלֹהֵינוּ</j:divineName>",
            path.read_text(encoding="utf-8"),
        )

    def test_divine_names_are_not_marked_unless_asked(self):
        with mock.patch(f"{MODULE}.validate", return_value=(True, [])):
            path = validate_and_write(DOC.format("God"), "a", self.dir)
        self.assertNotIn("divineName", path.read_text(encoding="utf-8"))


class TestValidateAndWriteAll(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def documents(self):
        # Two projects with a file of the same name.
        return [
            (self.root / "one", "index", DOC.format("one index")),
            (self.root / "one", "text", DOC.format("one text")),
            (self.root / "two", "index", DOC.format("two index")),
        ]

    def test_one_relaxng_run_for_every_document(self):
        with (
            mock.patch(
                f"{MODULE}.relaxng_validate_files", side_effect=all_valid
            ) as relaxng,
            mock.patch(f"{MODULE}.schematron_validate", return_value=(True, [])),
        ):
            written = validate_and_write_all(self.documents(), make_directories=True)
        relaxng.assert_called_once()
        self.assertEqual(len(relaxng.call_args.args[0]), 3)
        self.assertEqual(
            written,
            [
                self.root / "one/index.xml",
                self.root / "one/text.xml",
                self.root / "two/index.xml",
            ],
        )
        self.assertIn("two index", (self.root / "two/index.xml").read_text())
        self.assertIn("one index", (self.root / "one/index.xml").read_text())

    def test_nothing_is_written_when_one_document_is_invalid(self):
        def one_invalid(paths, schema_file=None):
            errors = all_valid(paths)
            errors[Path(paths[2])] = ["XML:1:1: error: bad"]
            return errors

        with (
            mock.patch(f"{MODULE}.relaxng_validate_files", side_effect=one_invalid),
            mock.patch(f"{MODULE}.schematron_validate", return_value=(True, [])),
            self.assertRaisesRegex(RuntimeError, "two/index"),
        ):
            validate_and_write_all(self.documents(), make_directories=True)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_after_formatting_sees_the_formatted_text(self):
        # A mark that is all a line holds stays on the line: marking after formatting.
        def mark(text):
            return text.replace(">ה׳<", "><j:divineName>ה׳</j:divineName><")

        doc = (
            '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
            'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he">'
            "<tei:text><tei:body><tei:lg><tei:l>ה׳</tei:l></tei:lg></tei:body></tei:text>"
            "</tei:TEI>"
        )
        with (
            mock.patch(f"{MODULE}.relaxng_validate_files", side_effect=all_valid),
            mock.patch(f"{MODULE}.schematron_validate", return_value=(True, [])),
        ):
            (written,) = validate_and_write_all(
                [(self.root / "p", "a", doc)],
                keep_blank_text=True,
                make_directories=True,
                after_formatting=mark,
            )
        self.assertIn(
            "<tei:l><j:divineName>ה׳</j:divineName></tei:l>",
            written.read_text(encoding="utf-8"),
        )

    def test_schematron_failures_count(self):
        with (
            mock.patch(f"{MODULE}.relaxng_validate_files", side_effect=all_valid),
            mock.patch(
                f"{MODULE}.schematron_validate", return_value=(False, ["rule broken"])
            ),
            self.assertRaisesRegex(RuntimeError, "rule broken"),
        ):
            validate_and_write_all(self.documents(), make_directories=True)

    def test_writes_exactly_the_validated_text(self):
        seen = {}

        def record(paths, schema_file=None):
            for path in paths:
                seen[Path(path).parent.name] = Path(path).read_text(encoding="utf-8")
            return all_valid(paths)

        with (
            mock.patch(f"{MODULE}.relaxng_validate_files", side_effect=record),
            mock.patch(f"{MODULE}.schematron_validate", return_value=(True, [])),
        ):
            written = validate_and_write_all(self.documents(), make_directories=True)
        self.assertEqual(
            [p.read_text(encoding="utf-8") for p in written],
            [seen[str(n)] for n in range(3)],
        )


if __name__ == "__main__":
    unittest.main()
