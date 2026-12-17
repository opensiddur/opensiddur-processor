"""A compound Divine Name must fit a narrow bilingual text column."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from lxml import html

CHROME = shutil.which("google-chrome") or shutil.which("chromium")
CSS = Path(__file__).parents[2] / "exporter/html/assets/reader.css"


@unittest.skipUnless(CHROME, "Headless Chrome is needed for actual CSS geometry")
class TestDivineNameLayout(unittest.TestCase):
    def test_compound_names_wrap_without_splitting_a_hebrew_word(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            page = base / "fixture.html"
            page.write_text(
                """<!doctype html><meta charset="utf-8"><style>
            body {font:16px serif;} .column {width:170px;}
            """
                + CSS.read_text()
                + """</style><main class="os-book">
            <div class="column"><p><span class="divineName" id="compound">Lofty, Exalted, Great and Awe-inspiring One</span></p>
            <p dir="rtl"><span class="divineName" id="word">יְהֹוָה</span></p></div></main>
            <pre id="result"></pre><script>
            const col=document.querySelector('.column').getBoundingClientRect();
            const name=document.getElementById('compound'),word=document.getElementById('word');
            const rects=[...name.getClientRects()];
            document.getElementById('result').textContent=JSON.stringify({
              compound:name.textContent,word:word.textContent,lines:rects.length,
              wordLines:word.getClientRects().length,
              overflow:rects.some(r=>r.left<col.left-1||r.right>col.right+1)});
            </script>""",
                encoding="utf-8",
            )
            result = subprocess.run(
                [
                    CHROME,
                    "--headless",
                    "--no-sandbox",
                    "--disable-gpu",
                    f"--user-data-dir={base / 'chrome'}",
                    "--dump-dom",
                    page.as_uri(),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(
                html.fromstring(result.stdout)
                .get_element_by_id("result")
                .text_content()
            )
            self.assertFalse(data["overflow"])
            self.assertGreater(data["lines"], 1)
            self.assertEqual(data["wordLines"], 1)
            self.assertEqual(data["word"], "יְהֹוָה")
            self.assertEqual(
                data["compound"], "Lofty, Exalted, Great and Awe-inspiring One"
            )
