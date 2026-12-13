"""Comparing a build with committed files, with invented documents only."""

import argparse
import contextlib
import io
import shutil
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.scan import roundtrip
from opensiddur.importer.scan.authoring import TEI, element, normalized_xml

J = "http://jewishliturgy.org/ns/jlptei/2"


def document(text):
    root = etree.Element(f"{{{TEI}}}TEI", nsmap={"tei": TEI, "j": J})
    element(root, "p", text)
    return root


class ClassifyTest(unittest.TestCase):
    def test_statuses_from_equal_to_differs(self):
        built = '<a xmlns="x"><b>גד</b></a>'
        self.assertEqual(
            roundtrip.classify(built, '<a xmlns="x">\n <b>גד</b>\n</a>'), "equal"
        )
        self.assertEqual(
            roundtrip.classify(
                '<a xmlns="x" xmlns:j="%s">x<j:divineName>יה</j:divineName></a>' % J,
                '<a xmlns="x" xmlns:j="%s">xיה</a>' % J,
            ),
            "divine-names",
        )
        # Precomposed in the committed file, decomposed in the build.
        self.assertEqual(
            roundtrip.classify('<a xmlns="x">é</a>', '<a xmlns="x">é</a>'),
            "unicode",
        )
        self.assertEqual(
            roundtrip.classify(
                '<p xmlns="x">x<s>a</s><s>b</s></p>',
                '<p xmlns="x">x<s>a</s>\n  <s>b</s>\n</p>',
            ),
            "whitespace",
        )
        self.assertEqual(
            roundtrip.classify(built, '<a xmlns="x"><b>דג</b></a>'), "differs"
        )


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.project = self.tmp / "project"
        (self.project / "p").mkdir(parents=True)

    def write(self, name, text):
        path = self.project / "p" / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_every_status_is_counted_and_nothing_is_written(self):
        same = self.write("same.xml", normalized_xml(document("one")))
        changed = self.write("changed.xml", normalized_xml(document("old")))
        stale = self.write("stale.xml", "<x/>")
        text = self.write("v.yaml", "a: 1\n")
        before = {
            p: p.read_text(encoding="utf-8")
            for p in self.project.rglob("*")
            if p.is_file()
        }
        with contextlib.redirect_stdout(io.StringIO()) as out:
            counts = roundtrip.check(
                [
                    (same, document("one")),
                    (changed, document("new")),
                    (self.project / "p" / "new.xml", document("two")),
                ],
                base=self.tmp,
                files=[(text, "a: 2\n"), (self.project / "p" / "w.yaml", "b\n")],
                obsolete=[stale, self.project / "p" / "gone.xml"],
            )
        after = {
            p: p.read_text(encoding="utf-8")
            for p in self.project.rglob("*")
            if p.is_file()
        }
        self.assertEqual(
            counts, {"equal": 1, "differs": 2, "missing": 2, "obsolete": 1}
        )
        self.assertEqual(before, after)
        printed = out.getvalue()
        self.assertIn("differs\tproject/p/changed.xml", printed)
        self.assertIn("missing\tproject/p/new.xml", printed)
        self.assertIn("obsolete\tproject/p/stale.xml", printed)
        self.assertNotIn("same.xml", printed)
        self.assertNotIn("gone.xml", printed)

    def test_a_path_outside_the_base_prints_in_full_and_diffs_show_both(self):
        elsewhere = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, elsewhere)
        outside = elsewhere / "manifest.json"
        outside.write_text("[1]\n", encoding="utf-8")
        changed = self.write("changed.xml", normalized_xml(document("old")))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            roundtrip.check(
                [(changed, document("new"))],
                base=self.tmp,
                files=[(outside, "[2]\n")],
                show_diff=True,
            )
        printed = out.getvalue()
        self.assertIn(f"differs\t{outside}", printed)
        self.assertIn("-[1]", printed)
        self.assertIn("+[2]", printed)
        self.assertIn("old", printed)
        self.assertIn("new", printed)

    def test_counts_are_kept_per_group(self):
        a = self.write("a.xml", normalized_xml(document("a")))
        b = self.write("b.xml", normalized_xml(document("b")))
        with contextlib.redirect_stdout(io.StringIO()):
            counts = roundtrip.check(
                [(a, document("a")), (b, document("changed"))],
                base=self.tmp,
                group=lambda path: path.stem,
            )
        self.assertEqual(counts, {"a": {"equal": 1}, "b": {"differs": 1}})
        self.assertFalse(roundtrip.all_equal(counts))
        self.assertTrue(roundtrip.all_equal({"a": {"equal": 1}}))
        self.assertTrue(roundtrip.all_equal({}))


class ArgumentsTest(unittest.TestCase):
    def parser(self, **options):
        parser = argparse.ArgumentParser()
        roundtrip.add_check_arguments(parser, **options)
        return parser

    def test_check_diff_and_overwrite(self):
        parser = self.parser()
        args = parser.parse_args(["--check", "--diff"])
        self.assertTrue(roundtrip.check_requested(parser, args))
        self.assertFalse(roundtrip.check_requested(parser, parser.parse_args([])))
        self.assertTrue(parser.parse_args(["--overwrite"]).overwrite)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(["--check", "--overwrite"])
            with self.assertRaises(SystemExit):
                roundtrip.check_requested(parser, parser.parse_args(["--diff"]))

    def test_without_overwrite(self):
        parser = self.parser(overwrite=False)
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                parser.parse_args(["--overwrite"])

    def test_exit_status_prints_counts(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(roundtrip.exit_status({"equal": 2}, "stage"), 0)
            self.assertEqual(roundtrip.exit_status({"g": {"differs": 1}}), 1)
            # Nothing to compare is nothing that differs.
            self.assertEqual(roundtrip.exit_status({}), 0)
        self.assertIn("stage {'equal': 2}", out.getvalue())
        self.assertIn("g {'differs': 1}", out.getvalue())


if __name__ == "__main__":
    unittest.main()
