"""Tests for check_book: every transclusion a compile would fail on, found without compiling."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml

from opensiddur.exporter.check_book import check_book, format_report, main
from opensiddur.exporter.refdb import ReferenceDatabase

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
URN = "urn:x-opensiddur:test:"

PARATEXT_INCLUDE = (
    '<tei:fs type="opensiddur:paratext"><tei:f name="include">'
    '<tei:binary value="true"/></tei:f></tei:fs>'
)


def _document(body: str, lang: str = "en") -> str:
    return (
        f'<tei:TEI xmlns:tei="{TEI}" xmlns:j="{J}" xml:lang="{lang}">'
        "<tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>T</tei:title>"
        "</tei:titleStmt></tei:fileDesc></tei:teiHeader>"
        f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
    )


def _transclude(name: str, end: str | None = None) -> str:
    target_end = f' targetEnd="{URN}{end}"' if end else ""
    return f'<j:transclude target="{URN}{name}"{target_end}/>'


def _text(name: str, content: str = "<tei:p>words</tei:p>") -> str:
    return f'<tei:div corresp="{URN}{name}">{content}</tei:div>'


def _paratext(content: str, xml_id: str = "gate") -> str:
    return (
        f'<j:conditional xml:id="{xml_id}">{PARATEXT_INCLUDE}</j:conditional>'
        f'{content}<j:endConditional target="#{xml_id}"/>'
    )


OPTION = "urn:x-opensiddur:condition:test/x"


def _variant_book() -> str:
    """A transclusion in a wording that print leaves out and an electronic book keeps."""
    return (
        "<tei:p><tei:choice>"
        f'<j:option corresp="{OPTION}">{_transclude("missing")}</j:option>'
        '<j:option corresp="urn:x-opensiddur:condition:test/y">words</j:option>'
        "</tei:choice></tei:p>"
    )


OPTION_OFF = {"opensiddur:variant": {"urn:x-opensiddur:condition:test/x": False}}


class _Projects(unittest.TestCase):
    """Synthetic projects, a settings file and a reference database built from them."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.projects = self.base / "project"
        self.projects.mkdir()
        self.db_path = self.base / "reference.db"

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, project: str, file_name: str, body: str) -> None:
        directory = self.projects / project
        directory.mkdir(exist_ok=True)
        (directory / file_name).write_text(_document(body), encoding="utf-8")

    def settings(self, priority=None, declarations=None, **extra) -> Path:
        data = {"book": {"project": "book", "file_name": "index.xml"}}
        if priority is not None:
            data["priority"] = {"transclusion": priority}
        if declarations is not None:
            data["declarations"] = declarations
        data.update(extra)
        path = self.base / "settings.yaml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        return path

    def check(self, settings: Path, destinations=("print", "electronic")):
        db = ReferenceDatabase(self.db_path)
        try:
            db.sync_projects(self.projects)
            return check_book(
                settings,
                project_directory=self.projects,
                reference_db=db,
                destinations=destinations,
            )
        finally:
            db.close()

    def errors(self, problems):
        return [p for p in problems if p.severity == "error"]


class CheckBookTest(_Projects):
    def test_every_transclusion_resolves(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("texts", "a.xml", _text("a"))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual(problems, [])

    def test_a_source_missing_from_the_priority_names_the_project_that_carries_it(self):
        self.write("book", "index.xml", _transclude("a") + _transclude("b"))
        self.write("texts", "a.xml", _text("a"))
        self.write("other", "b.xml", _text("b"))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual(len(problems), 1)
        problem = problems[0]
        self.assertEqual(problem.code, "unresolved-transclusion")
        self.assertEqual(problem.urn, f"{URN}b")
        self.assertEqual(problem.suggested_projects, ["other"])
        self.assertEqual(problem.add_after, "texts")
        self.assertIn("Add other to priority.transclusion, after texts.", problem.fix)
        self.assertEqual(problem.destinations, ["print", "electronic"])
        self.assertEqual(problem.places[0].project, "book")
        self.assertEqual(problem.places[0].file_name, "index.xml")

    def test_every_missing_transclusion_is_reported_not_only_the_first(self):
        self.write(
            "book", "index.xml", _transclude("a") + _transclude("b") + _transclude("c")
        )
        self.write("other", "a.xml", _text("a") + _text("b") + _text("c"))
        problems = self.check(self.settings(["book"]))
        self.assertEqual([p.urn for p in problems], [f"{URN}a", f"{URN}b", f"{URN}c"])

    def test_one_urn_met_in_several_places_is_one_problem(self):
        self.write("book", "index.xml", _transclude("a") + _transclude("a"))
        self.write("other", "a.xml", _text("a"))
        problems = self.check(self.settings(["book"]))
        self.assertEqual(len(problems), 1)
        self.assertEqual(len(problems[0].places), 2)

    def test_a_urn_no_project_carries_is_a_text_error(self):
        self.write("book", "index.xml", _transclude("nowhere"))
        problems = self.check(self.settings(["book"]))
        self.assertEqual([p.code for p in problems], ["target-not-found"])
        self.assertIsNone(problems[0].fix)

    def test_a_scope_the_settings_make_false_is_not_walked(self):
        self.write("book", "index.xml", _paratext(_transclude("front")))
        self.write("other", "front.xml", _text("front"))
        settings = self.settings(
            ["book"], declarations={"opensiddur:paratext": {"include": False}}
        )
        self.assertEqual(self.check(settings, destinations=("print",)), [])

    def test_an_electronic_book_leaves_out_what_print_leaves_out(self):
        # The compiler settles the scope (_settle_unavailable_scope): no failure in either.
        self.write("book", "index.xml", _paratext(_transclude("front")))
        self.write("other", "front.xml", _text("front"))
        settings = self.settings(
            ["book"], declarations={"opensiddur:paratext": {"include": False}}
        )
        self.assertEqual(self.check(settings), [])

    def test_the_rest_of_a_settled_scope_is_not_walked(self):
        self.write(
            "book",
            "index.xml",
            _paratext(_transclude("front") + _transclude("nowhere")),
        )
        self.write("other", "front.xml", _text("front"))
        settings = self.settings(
            ["book"], declarations={"opensiddur:paratext": {"include": False}}
        )
        self.assertEqual(self.check(settings, destinations=("electronic",)), [])

    def test_paratext_can_be_left_out(self):
        self.write("book", "index.xml", _paratext(_transclude("front")))
        self.write("other", "front.xml", _text("front"))
        problems = self.check(self.settings(["book"]))
        self.assertEqual(problems[0].destinations, ["print", "electronic"])
        self.assertEqual(problems[0].leave_out, ["opensiddur:paratext/include"])
        self.assertIn("opensiddur:paratext/include: false", problems[0].fix)

    def test_leaving_paratext_out_is_offered_only_if_it_covers_every_place(self):
        self.write(
            "book", "index.xml", _paratext(_transclude("front")) + _transclude("front")
        )
        self.write("other", "front.xml", _text("front"))
        problems = self.check(self.settings(["book"]), destinations=("print",))
        self.assertEqual(problems[0].leave_out, [])

    def test_a_scope_a_document_declares_false_is_not_walked(self):
        declare = (
            '<j:declare xml:id="d"><tei:fs type="opensiddur:paratext">'
            '<tei:f name="include"><tei:binary value="false"/></tei:f></tei:fs>'
            "</j:declare>"
        )
        self.write(
            "book",
            "index.xml",
            declare + _paratext(_transclude("front")) + '<j:endDeclare target="#d"/>',
        )
        self.write("other", "front.xml", _text("front"))
        self.assertEqual(self.check(self.settings(["book"])), [])

    def test_nested_transclusions_are_walked_and_their_chain_reported(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("texts", "a.xml", _text("a", _transclude("b")))
        self.write("texts", "b.xml", _text("b", _transclude("c")))
        self.write("other", "c.xml", _text("c"))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual([p.urn for p in problems], [f"{URN}c"])
        place = problems[0].places[0]
        self.assertEqual((place.project, place.file_name), ("texts", "b.xml"))
        self.assertEqual(place.via, [f"{URN}a", f"{URN}b"])

    def test_only_the_range_transcluded_is_walked(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write(
            "texts",
            "a.xml",
            _text("before", _transclude("missing1"))
            + _text("a")
            + _text("after", _transclude("missing2")),
        )
        self.assertEqual(self.check(self.settings(["book", "texts"])), [])

    def test_a_target_end_range_is_walked_to_its_end(self):
        self.write("book", "index.xml", _transclude("a", end="b"))
        self.write(
            "texts",
            "a.xml",
            _text("a") + _text("b", _transclude("missing")) + _text("after"),
        )
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual([p.urn for p in problems], [f"{URN}missing"])

    def test_a_target_naming_its_project_ignores_the_priority(self):
        self.write("book", "index.xml", f'<j:transclude target="{URN}a@other"/>')
        self.write("other", "a.xml", _text("a"))
        self.assertEqual(self.check(self.settings(["book"])), [])

    def test_a_target_naming_a_project_without_it_is_a_text_error(self):
        self.write("book", "index.xml", f'<j:transclude target="{URN}a@texts"/>')
        self.write("texts", "x.xml", _text("x"))
        self.write("other", "a.xml", _text("a"))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual([p.code for p in problems], ["target-not-found"])

    def test_a_sub_verse_target_coarsened_to_its_verse_is_a_warning(self):
        bible = "urn:x-opensiddur:text:bible:"
        self.write("book", "index.xml", f'<j:transclude target="{bible}ruth/1/1/a"/>')
        self.write(
            "texts", "ruth.xml", f'<tei:div corresp="{bible}ruth/1/1">w</tei:div>'
        )
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual(
            [(p.severity, p.code) for p in problems], [("warning", "coarsened")]
        )

    def test_a_transclusion_cycle_is_reported(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("texts", "a.xml", _text("a", _transclude("a")))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual([p.code for p in problems], ["transclusion-cycle"])

    def standoff_book(self):
        standoff = (
            '<tei:standOff type="notes"><tei:note>'
            + _transclude("missing")
            + "</tei:note></tei:standOff>"
        )
        return _document(_transclude("a")).replace(
            "</tei:text>", "</tei:text>" + standoff
        )

    def test_a_whole_file_is_walked_standoff_and_all(self):
        directory = self.projects / "book"
        directory.mkdir()
        (directory / "index.xml").write_text(self.standoff_book(), encoding="utf-8")
        self.write("texts", "a.xml", _text("a"))
        problems = self.check(self.settings(["book", "texts"]))
        self.assertEqual([p.urn for p in problems], [f"{URN}missing"])

    def test_a_ranges_standoff_lies_outside_it(self):
        self.write("book", "index.xml", _transclude("a"))
        directory = self.projects / "texts"
        directory.mkdir()
        (directory / "a.xml").write_text(
            self.standoff_book().replace(_transclude("a"), _text("a")),
            encoding="utf-8",
        )
        self.assertEqual(self.check(self.settings(["book", "texts"])), [])

    def test_only_the_selected_alternate_wording_is_walked(self):
        option = "urn:x-opensiddur:condition:test/x"
        self.write(
            "book",
            "index.xml",
            "<tei:p><tei:choice>"
            f'<j:option corresp="{option}">{_transclude("missing")}</j:option>'
            '<j:option corresp="urn:x-opensiddur:condition:test/y">words</j:option>'
            "</tei:choice></tei:p>",
        )
        settings = self.settings(
            ["book"], declarations={"opensiddur:variant": {option: False}}
        )
        self.assertEqual(self.check(settings, destinations=("print",)), [])
        # An electronic book leaves the variant to its reader, and keeps both wordings.
        problems = self.check(settings, destinations=("electronic",))
        self.assertEqual([p.urn for p in problems], [f"{URN}missing"])

    def test_an_error_read_as_corrected_skips_the_printed_form(self):
        self.write(
            "book",
            "index.xml",
            "<tei:p><tei:choice><tei:sic>"
            + _transclude("missing")
            + "</tei:sic><tei:corr>words</tei:corr></tei:choice></tei:p>",
        )
        self.assertEqual(self.check(self.settings(["book"])), [])

    def test_a_replaced_instruction_is_walked_as_its_replacement(self):
        def rubric(content):
            return f'<tei:note type="instruction" corresp="{URN}rubric">{content}</tei:note>'

        self.write("book", "index.xml", rubric(_transclude("missing")))
        self.write("rub", "r.xml", rubric(_transclude("also_missing")))
        settings = self.settings(["book"])
        data = yaml.safe_load(settings.read_text())
        data["priority"]["instructions"] = ["rub", "book"]
        settings.write_text(yaml.safe_dump(data))
        problems = self.check(settings)
        self.assertEqual([p.urn for p in problems], [f"{URN}also_missing"])
        self.assertEqual(problems[0].places[0].via, [f"{URN}rubric"])

    def test_paratext_is_offered_only_where_declaring_it_false_leaves_the_text_out(
        self,
    ):
        # Undecided, so walked; declaring include false leaves it true, not false.
        gate = (
            '<j:conditional xml:id="g"><j:any><j:none><tei:fs type="opensiddur:paratext">'
            '<tei:f name="include"><tei:binary value="true"/></tei:f>'
            '</tei:fs></j:none><tei:fs type="opensiddur:recitation">'
            '<tei:f name="silent"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:any></j:conditional>"
            + _transclude("front")
            + '<j:endConditional target="#g"/>'
        )
        self.write("book", "index.xml", gate)
        self.write("other", "front.xml", _text("front"))
        problems = self.check(self.settings(["book"]), destinations=("print",))
        self.assertEqual(problems[0].leave_out, [])

    def test_a_file_gone_since_indexing_is_reported_not_raised(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("texts", "a.xml", _text("a"))
        db = ReferenceDatabase(self.db_path)
        db.sync_projects(self.projects)
        db.close()
        (self.projects / "texts" / "a.xml").unlink()
        db = ReferenceDatabase(self.db_path)
        try:
            problems = check_book(
                self.settings(["book", "texts"]),
                project_directory=self.projects,
                reference_db=db,
            )
        finally:
            db.close()
        self.assertEqual([p.code for p in problems], ["transclusion-error"])

    def test_a_stale_range_in_a_file_without_transclusions_is_reported(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("texts", "a.xml", _text("x") + _text("a"))
        db = ReferenceDatabase(self.db_path)
        db.sync_projects(self.projects)
        db.close()
        self.write("texts", "a.xml", _text("a"))  # the indexed path now names nothing
        db = ReferenceDatabase(self.db_path)
        try:
            problems = check_book(
                self.settings(["book", "texts"]),
                project_directory=self.projects,
                reference_db=db,
            )
        finally:
            db.close()
        self.assertEqual([p.code for p in problems], ["transclusion-error"])

    def test_the_books_formats_choose_the_destinations(self):
        self.write("book", "index.xml", _variant_book())
        self.write("other", "missing.xml", _text("missing"))
        settings = self.settings(["book"], declarations=OPTION_OFF, formats=["pdf"])
        db = ReferenceDatabase(self.db_path)
        try:
            db.sync_projects(self.projects)
            problems = check_book(
                settings, project_directory=self.projects, reference_db=db
            )
        finally:
            db.close()
        self.assertEqual(problems, [])

    def test_a_carrier_must_have_both_ends_of_a_range(self):
        self.write("book", "index.xml", _transclude("a", end="b"))
        self.write("half", "a.xml", _text("a"))
        self.write("whole", "ab.xml", _text("a") + _text("b"))
        problems = self.check(self.settings(["book"]))
        self.assertEqual(problems[0].suggested_projects, ["whole"])

    def test_without_a_priority_the_books_own_project_is_used(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("book", "a.xml", _text("a"))
        self.assertEqual(self.check(self.settings()), [])

    def test_every_settings_error_is_reported(self):
        self.write("book", "index.xml", _transclude("a"))
        settings = self.settings(
            ["book", "no-such-project"], unknown_key=1, annotations=["also-missing"]
        )
        problems = self.check(settings)
        self.assertTrue(all(p.code == "settings-invalid" for p in problems))
        self.assertGreaterEqual(len(problems), 3)
        joined = " ".join(p.message for p in problems)
        self.assertIn("unknown_key", joined)
        self.assertIn("no-such-project", joined)
        self.assertIn("also-missing", joined)

    def test_an_unreadable_settings_file_is_one_error(self):
        problems = check_book(
            self.base / "absent.yaml", project_directory=self.projects
        )
        self.assertEqual([p.code for p in problems], ["settings-invalid"])


class ReportAndCliTest(_Projects):
    def test_report_lists_every_problem_and_a_summary(self):
        self.write("book", "index.xml", _transclude("a") + _transclude("b"))
        self.write("other", "a.xml", _text("a") + _text("b"))
        settings = self.settings(["book"])
        report = format_report(self.check(settings), settings)
        self.assertIn(f"1. [error] The book includes {URN}a", report)
        self.assertIn(f"2. [error] The book includes {URN}b", report)
        self.assertIn("Fix: Add other to priority.transclusion", report)
        self.assertTrue(report.rstrip().endswith("2 errors, 0 warnings."))

    def test_report_says_when_a_problem_is_in_one_destination_only(self):
        option = "urn:x-opensiddur:condition:test/x"
        self.write(
            "book",
            "index.xml",
            "<tei:p><tei:choice>"
            f'<j:option corresp="{option}">{_transclude("missing")}</j:option>'
            '<j:option corresp="urn:x-opensiddur:condition:test/y">words</j:option>'
            "</tei:choice></tei:p>",
        )
        self.write("other", "missing.xml", _text("missing"))
        settings = self.settings(
            ["book"], declarations={"opensiddur:variant": {option: False}}
        )
        report = format_report(self.check(settings), settings)
        self.assertIn("Only in the electronic compile.", report)

    def test_a_clean_report(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("book", "a.xml", _text("a"))
        settings = self.settings(["book"])
        report = format_report(self.check(settings), settings)
        self.assertIn("No problems found.", report)

    def run_main(self, *arguments):
        db = ReferenceDatabase(self.db_path)
        db.sync_projects(self.projects)
        db.close()
        out = io.StringIO()
        with redirect_stdout(out):
            status = main(
                [
                    *arguments,
                    "--reference-db",
                    str(self.db_path),
                    "--project-directory",
                    str(self.projects),
                ]
            )
        return status, out.getvalue()

    def test_cli_exits_2_on_an_error_and_writes_json(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("other", "a.xml", _text("a"))
        json_path = self.base / "check.json"
        status, out = self.run_main(
            str(self.settings(["book"])), "--json", str(json_path)
        )
        self.assertEqual(status, 2)
        self.assertIn("1 error, 0 warnings.", out)
        problems = json.loads(json_path.read_text())["problems"]
        self.assertEqual(problems[0]["code"], "unresolved-transclusion")
        self.assertEqual(problems[0]["suggested_projects"], ["other"])
        self.assertEqual(problems[0]["places"][0]["project"], "book")

    def test_cli_exits_0_when_the_book_compiles(self):
        self.write("book", "index.xml", _transclude("a"))
        self.write("book", "a.xml", _text("a"))
        status, _ = self.run_main(str(self.settings(["book"])))
        self.assertEqual(status, 0)

    def test_cli_checks_only_the_destinations_named(self):
        self.write("book", "index.xml", _variant_book())
        self.write("other", "missing.xml", _text("missing"))
        settings = self.settings(["book"], declarations=OPTION_OFF)
        status, _ = self.run_main(str(settings), "--destination", "print")
        self.assertEqual(status, 0)
        status, _ = self.run_main(str(settings), "--destination", "electronic")
        self.assertEqual(status, 2)


if __name__ == "__main__":
    unittest.main()
