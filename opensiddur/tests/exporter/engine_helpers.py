"""Render a synthetic document with each PDF engine and measure where its words fell.

A test of the normal flow of text, or of what a typography setting does, is written once and
run against every engine installed (LuaLaTeX needs ``lualatex``, Typst ``typst``; both need
``pdftotext``). It measures the PDF, never the TeX or Typst source, so the same assertion
holds for both:

    class TestLineSpacing(EngineTestCase):
        def test_it(self):
            for engine in self.engines():
                with self.subTest(engine=engine):
                    words = self.render(DOCUMENT, {"paragraphs": {"line_spacing": 1.5}}, engine)
"""

from __future__ import annotations

import re
import shutil
import statistics
import subprocess
import tempfile
import unittest
from dataclasses import dataclass
from html import unescape
from pathlib import Path
from unittest.mock import patch

import yaml

from opensiddur.exporter.pdf.pdf import export_to_pdf
from opensiddur.exporter.typst.render import missing_tools

TEI_NS = 'xmlns:tei="http://www.tei-c.org/ns/1.0"'
J_NS = 'xmlns:j="http://jewishliturgy.org/ns/jlptei/2"'
P_NS = 'xmlns:p="http://jewishliturgy.org/ns/processing"'


def document(body: str, lang: str = "en", title: str = "Test book") -> str:
    """A compiled document holding ``body`` in its tei:body."""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<tei:TEI {TEI_NS} {J_NS} {P_NS} xml:lang="{lang}">
  <tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>{title}</tei:title>
  </tei:titleStmt></tei:fileDesc></tei:teiHeader>
  <tei:text><tei:body>{body}</tei:body></tei:text>
</tei:TEI>"""


def words_text(prefix: str, count: int) -> str:
    """``count`` distinct words: ``prefix0 prefix1 ...``."""
    return " ".join(f"{prefix}{n}" for n in range(count))


def available_engines() -> list[str]:
    if shutil.which("pdftotext") is None:
        return []
    engines = []
    if shutil.which("lualatex"):
        engines.append("latex")
    if not missing_tools():
        engines.append("typst")
    return engines


@dataclass(frozen=True)
class Word:
    page: int
    x0: float
    y0: float
    x1: float
    y1: float
    text: str

    @property
    def height(self) -> float:
        return self.y1 - self.y0


_WORD = re.compile(
    r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>'
)


def pdf_words(pdf: Path) -> list[Word]:
    """Every word in the PDF, in reading order, with its page (from 1) and box in points."""
    out = subprocess.run(
        ["pdftotext", "-bbox", str(pdf), "-"],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    words = []
    for n, page in enumerate(out.split("<page ")[1:], 1):
        for m in _WORD.finditer(page):
            x0, y0, x1, y1 = (float(v) for v in m.groups()[:4])
            words.append(Word(n, x0, y0, x1, y1, unescape(m.group(5))))
    return words


def baseline_gaps(words: list[Word], prefix: str) -> list[float]:
    """The distances between successive lines of the words starting with ``prefix`` on
    their first page, measured between the bottoms of their boxes."""
    ws = [w for w in words if w.text.startswith(prefix)]
    if not ws:
        return []
    page = ws[0].page
    ys = sorted({round(w.y1, 1) for w in ws if w.page == page})
    return [b - a for a, b in zip(ys, ys[1:])]


def median_gap(words: list[Word], prefix: str) -> float:
    return statistics.median(baseline_gaps(words, prefix))


class EngineTestCase(unittest.TestCase):
    """A test run against every PDF engine that is installed."""

    def engines(self) -> list[str]:
        engines = available_engines()
        if not engines:
            self.skipTest("requires pdftotext and lualatex or typst")
        return engines

    def render(
        self,
        xml: str,
        typography: dict | None,
        engine: str,
        settings: dict | None = None,
    ) -> list[Word]:
        """Typeset ``xml`` (a whole compiled document) with ``engine`` under ``typography``,
        and return its words."""
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "in.xml").write_text(xml, encoding="utf-8")
            data = {
                "print": {"engine": engine},
                "distribution": {"notice": "none", "back_notice": "none"},
                **(settings or {}),
            }
            if typography:
                data["typography"] = typography
            (work / "settings.yaml").write_text(
                yaml.safe_dump(data, allow_unicode=True), encoding="utf-8"
            )
            with patch("sys.stderr"):
                ok = export_to_pdf(
                    work / "in.xml",
                    work / "out.pdf",
                    settings_file=work / "settings.yaml",
                    project_directory=work,
                )
            self.assertTrue(ok, f"{engine} could not typeset the document")
            return pdf_words(work / "out.pdf")
