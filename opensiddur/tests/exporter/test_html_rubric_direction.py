"""Opposite-direction rubrics retain their reading order when paragraphs wrap."""

import json
import shutil
import subprocess
import tempfile
import unittest
from itertools import product
from pathlib import Path

from lxml import html

from opensiddur.tests.exporter.test_html_book import NS, _cond, _render

CSS = Path(__file__).parents[2] / "exporter/html/assets/reader.css"
CHROME = shutil.which("google-chrome") or shutil.which("chromium")


def fixture(parent="he", rubric="en"):
    return (
        f'<tei:p xml:lang="{parent}">'
        f'<tei:note type="instruction" xml:lang="{rubric}">'
        "Before reading from the Torah, the individual called upon says the following:"
        "</tei:note> "
        f'<tei:note type="description" xml:lang="{rubric}">Congregation:</tei:note> '
        "<tei:seg>בָּרְכוּ אֶת־יְיָ הַמְבֹרָךְ</tei:seg></tei:p>"
    )


class TestRubricDirection(unittest.TestCase):
    def test_only_counterdirection_running_rubrics_gain_block_class(self):
        for parent, language, opposite in [
            ("he", "en", True),
            ("en", "he", True),
            ("he", "de-Hebr", False),
            ("en", "he-Latn", False),
            ("he", "he", False),
        ]:
            with self.subTest(parent=parent, language=language):
                main = _render(fixture(parent, language))
                notes = main.xpath("//h:span[contains(@class,'rubric')]", namespaces=NS)
                self.assertEqual(len(notes), 2)
                self.assertTrue(
                    all(
                        ("rubric-counterdirection" in n.get("class")) == opposite
                        for n in notes
                    )
                )
                self.assertEqual(notes[0].get("lang"), language)
                self.assertIn("called upon", "".join(notes[0].itertext()))
                self.assertTrue(main.xpath("//h:p/h:span[@class='seg']", namespaces=NS))

    def test_inline_conditional_rubric_keeps_scope_and_phrasing_markup(self):
        opening = _cond("a", "wedding", rubric="Say this:").replace(
            '<tei:note type="instruction">',
            '<tei:note type="instruction" xml:lang="en">',
        )
        main = _render(
            '<tei:p xml:lang="he">'
            + opening
            + "תפילה"
            + '<j:endConditional target="#a"/>'
            + "</tei:p>"
        )
        notes = main.xpath(
            "//h:span[contains(@class,'rubric-counterdirection')]", namespaces=NS
        )
        self.assertEqual(len(notes), 1)
        self.assertEqual("".join(notes[0].itertext()), "Say this:")
        self.assertTrue(
            main.xpath("//h:p//h:span[contains(@class,'c0')]", namespaces=NS)
        )
        self.assertFalse(main.xpath("//h:p//h:p", namespaces=NS))

    @unittest.skipUnless(
        CHROME, "Headless Chrome is needed for actual wrapping geometry"
    )
    def test_adjacent_foreign_rubrics_do_not_interleave_at_phone_or_desktop_width(self):
        for width, poetry in product([390, 1280], [False, True]):
            source = fixture()
            if poetry:
                source = source.replace(
                    '<tei:p xml:lang="he">', '<tei:lg xml:lang="he"><tei:l>'
                ).replace("</tei:p>", "</tei:l></tei:lg>")
            rendered = html.tostring(_render(source), encoding="unicode")
            with (
                self.subTest(width=width, poetry=poetry),
                tempfile.TemporaryDirectory() as temporary,
            ):
                base = Path(temporary)
                page = base / "test.html"
                page.write_text(
                    '<!doctype html><meta charset="utf-8"><style>'
                    ":root{--paragraph-spacing:1em;--line-spacing:1.5;--paragraph-indent:0;}"
                    f"body{{font:16px serif;width:{width - 32}px;margin:16px}}"
                    + CSS.read_text()
                    + "</style>"
                    + rendered
                    + """<script>
                    const notes=[...document.querySelectorAll('.rubric')];
                    const box=e=>{const r=e.getBoundingClientRect();return {left:r.left,top:r.top,bottom:r.bottom,width:r.width,display:getComputedStyle(e).display,direction:getComputedStyle(e).direction}};
                    const range=document.createRange();range.setStart(notes[0].firstChild,0);range.setEnd(notes[0].firstChild,1);
                    const result={firstGlyphLeft:range.getBoundingClientRect().left,notes:notes.map(box),prayer:box(document.querySelector('.seg')),overflow:document.documentElement.scrollWidth>innerWidth};
                    const p=document.createElement('pre');p.id='metrics';p.textContent=JSON.stringify(result);document.body.append(p);
                    </script>""",
                    encoding="utf-8",
                )
                result = subprocess.run(
                    [
                        CHROME,
                        "--headless=new",
                        "--no-sandbox",
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        "--disable-background-networking",
                        "--no-first-run",
                        "--user-data-dir=" + str(base / "chrome"),
                        f"--window-size={width},1000",
                        "--virtual-time-budget=1000",
                        "--dump-dom",
                        page.as_uri(),
                    ],
                    check=True,
                    text=True,
                    capture_output=True,
                    timeout=90,
                )
                metrics = json.loads(
                    html.fromstring(result.stdout).get_element_by_id("metrics").text
                )
                first, second = metrics["notes"]
                self.assertEqual(first["display"], "block")
                self.assertEqual(first["direction"], "ltr")
                self.assertGreaterEqual(metrics["firstGlyphLeft"], first["left"] - 0.5)
                self.assertGreaterEqual(second["top"], first["bottom"] - 1)
                self.assertGreaterEqual(metrics["prayer"]["top"], second["bottom"] - 1)
                self.assertFalse(metrics["overflow"])
