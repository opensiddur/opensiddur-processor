"""The PDF engine setting (`print.engine`) and the Typst engine (opensiddur-processor#86)."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from opensiddur.exporter.pdf.pdf import export_to_pdf
from opensiddur.exporter.settings import SettingsYaml
from opensiddur.exporter.typography import TypographyConfig
from opensiddur.exporter.typst.config import layout_config, unsupported_settings
from opensiddur.exporter.typst.emit import convert
from opensiddur.exporter.typst.render import missing_tools

TEI_NS = 'xmlns:tei="http://www.tei-c.org/ns/1.0"'
J_NS = 'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"'
P_NS = 'xmlns:p="http://jewishliturgy.org/ns/processing"'


def _document(body: str, lang: str = "en") -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<tei:TEI {TEI_NS} {J_NS} {P_NS} xml:lang="{lang}">
  <tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Test book</tei:title>
  </tei:titleStmt></tei:fileDesc></tei:teiHeader>
  <tei:text><tei:body>{body}</tei:body></tei:text>
</tei:TEI>"""


# A silent condition between blocks, as the humash's triennial divisions are compiled: its
# feature values (TSS, SST) are data, not text.
_SILENT_CONDITION = """
  <tei:div>
    <tei:head>Heading</tei:head>
    <tei:p>Before the condition.</tei:p>
    <j:conditional xml:id="c1"><j:any>
      <tei:fs type="opensiddur:torah-reading">
        <tei:f name="triennial-pattern"><tei:string>TSS</tei:string></tei:f>
        <tei:f name="triennial-pattern"><tei:string>SST</tei:string></tei:f>
      </tei:fs>
    </j:any></j:conditional>
    <tei:p>Inside the condition.</tei:p>
    <j:endConditional target="#c1"/>
    <tei:p>After the condition.</tei:p>
  </tei:div>"""


class TestPrintSettings(unittest.TestCase):
    def test_the_engine_defaults_to_latex(self):
        self.assertEqual(SettingsYaml().print.engine, "latex")

    def test_typst_can_be_chosen(self):
        settings = SettingsYaml.model_validate({"print": {"engine": "typst"}})
        self.assertEqual(settings.print.engine, "typst")

    def test_an_unknown_engine_is_refused(self):
        with self.assertRaises(ValidationError):
            SettingsYaml.model_validate({"print": {"engine": "tex"}})

    def test_an_unknown_print_setting_is_refused(self):
        with self.assertRaises(ValidationError):
            SettingsYaml.model_validate({"print": {"engines": "typst"}})

    def test_the_typst_window_is_not_negative(self):
        self.assertEqual(SettingsYaml().print.typst.window, 800)
        with self.assertRaises(ValidationError):
            SettingsYaml.model_validate({"print": {"typst": {"window": -1}}})


class TestUnsupportedSettings(unittest.TestCase):
    def test_the_defaults_are_not_reported(self):
        self.assertEqual(unsupported_settings(TypographyConfig()), [])

    def test_a_supported_setting_is_not_reported(self):
        t = TypographyConfig.model_validate(
            {"page": {"paper": "a5paper"}, "parallel": {"layout": "interleaved"}}
        )
        self.assertEqual(unsupported_settings(t), [])

    def test_an_unsupported_setting_is_reported_by_its_path(self):
        t = TypographyConfig.model_validate(
            {"parallel": {"column_position": "left"}, "headings": {"from": "primary"}}
        )
        self.assertEqual(
            sorted(unsupported_settings(t)),
            ["headings.from", "parallel.column_position"],
        )

    def test_the_layout_config_reads_the_typography(self):
        t = TypographyConfig.model_validate(
            {"page": {"paper": "a4paper"}, "parallel": {"layout": "pages"}}
        )
        cfg = layout_config(t)
        self.assertEqual(cfg["paper"], "a4")
        self.assertEqual(cfg["layout"], "pages")
        self.assertEqual(cfg["styles"]["title_main"]["weight"], "bold")


class TestConvert(unittest.TestCase):
    def _convert(self, body: str, lang: str = "en"):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "in.xml"
            path.write_text(_document(body, lang), encoding="utf-8")
            return convert(str(path))

    def test_a_conditions_feature_values_are_not_set_as_text(self):
        units, meta = self._convert(_SILENT_CONDITION)
        src = "".join(u.src for u in units)
        self.assertNotIn("TSS", src)
        self.assertNotIn("SST", src)
        for words in ("Before", "Inside", "After"):
            self.assertIn(words, src)
        self.assertEqual(meta["title"], "Test book")

    def test_a_heading_is_a_unit_of_its_own(self):
        units, _ = self._convert(_SILENT_CONDITION)
        self.assertEqual(units[0].kind, "head")
        self.assertIn("Heading", units[0].src)


class TestEngineChoice(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.input = Path(self.tmp.name) / "in.xml"
        self.input.write_text(_document("<tei:p>Text.</tei:p>"), encoding="utf-8")
        self.settings = Path(self.tmp.name) / "settings.yaml"

    def _export(self, settings_text: str | None, **kwargs):
        if settings_text is not None:
            self.settings.write_text(settings_text, encoding="utf-8")
        with (
            patch(
                "opensiddur.exporter.typst.render.export_to_pdf", return_value=True
            ) as typst,
            patch("opensiddur.exporter.pdf.pdf.generate_tex", return_value=True) as tex,
            patch("opensiddur.exporter.pdf.pdf.compile_tex_to_pdf", return_value=True),
        ):
            ok = export_to_pdf(
                self.input,
                Path(self.tmp.name) / "out.pdf",
                settings_file=self.settings if settings_text is not None else None,
                project_directory=Path(self.tmp.name),
                **kwargs,
            )
        return ok, typst, tex

    def test_latex_is_used_when_nothing_is_set(self):
        ok, typst, tex = self._export(None)
        self.assertTrue(ok)
        tex.assert_called_once()
        typst.assert_not_called()

    def test_the_settings_choose_typst(self):
        ok, typst, tex = self._export("print:\n  engine: typst\n")
        self.assertTrue(ok)
        typst.assert_called_once()
        tex.assert_not_called()

    def test_the_command_line_overrides_the_settings(self):
        ok, typst, tex = self._export("print:\n  engine: typst\n", engine="latex")
        self.assertTrue(ok)
        tex.assert_called_once()
        typst.assert_not_called()

    def test_typst_writes_no_tex(self):
        ok, typst, _ = self._export(
            None, engine="typst", tex_output=Path(self.tmp.name) / "out.tex"
        )
        self.assertFalse(ok)
        typst.assert_not_called()


@unittest.skipIf(missing_tools(), "requires typst and pdftotext")
class TestTypstBuild(unittest.TestCase):
    def test_a_book_is_typeset_and_an_unsupported_setting_is_a_warning(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "in.xml").write_text(_document(_SILENT_CONDITION), encoding="utf-8")
            (work / "settings.yaml").write_text(
                "print:\n  engine: typst\n"
                "typography:\n  parallel:\n    column_position: left\n"
                "distribution:\n  notice: none\n  back_notice: none\n",
                encoding="utf-8",
            )
            with patch("sys.stderr") as stderr:
                ok = export_to_pdf(
                    work / "in.xml",
                    work / "out.pdf",
                    settings_file=work / "settings.yaml",
                    project_directory=work,
                )
            self.assertTrue(ok)
            written = "".join(c.args[0] for c in stderr.write.call_args_list)
            self.assertIn("typography.parallel.column_position", written)
            text = subprocess.run(
                ["pdftotext", str(work / "out.pdf"), "-"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            for words in ("Heading", "Before", "Inside", "After"):
                self.assertIn(words, text)
            self.assertNotIn("SST", text)


if __name__ == "__main__":
    unittest.main()
