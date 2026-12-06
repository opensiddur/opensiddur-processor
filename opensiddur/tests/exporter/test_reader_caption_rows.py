"""Resolved condition captions leave no empty mobile reading row."""

import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from opensiddur.exporter.html.html import build_book
from opensiddur.tests.exporter.test_html_book import INDEX, _compiled, _cond
from opensiddur.tests.exporter.test_html_typography import CHROME

SCRIPT = """
<script>
window.addEventListener('load', function () {
  const book = JSON.parse(document.getElementById('os-book').textContent);
  const rows = document.querySelectorAll('.os-book .par');
  rows.forEach(row => row.classList.add('os-near'));
  const proof = {};
  [null, true, false].forEach(value => {
    document.getElementById('os-cond-live').textContent = OSCond.scopeCss(book, {'opensiddur:override': {wedding: value}}, book.defaults).css;
    proof[String(value)] = {caption: rows[0].getBoundingClientRect().height, body: rows[1].getBoundingClientRect().height};
  });
  const pre = document.createElement('pre'); pre.id = 'caption-proof'; pre.textContent = JSON.stringify(proof); document.body.appendChild(pre);
});
</script>
"""


@unittest.skipUnless(CHROME, "Chrome/Chromium is required for caption geometry")
class TestReaderCaptionRows(unittest.TestCase):
    def test_unknown_caption_remains_and_known_states_collapse_the_whole_row(self):
        body = (
            '<p:parallel><p:parallelItem role="primary" xml:lang="he"><tei:div>'
            + _cond("h", "wedding", rubric="At a wedding:")
            + '</tei:div></p:parallelItem><p:parallelItem role="parallel" xml:lang="en"><tei:div>'
            + _cond("e", "wedding", rubric="At a wedding:")
            + "</tei:div></p:parallelItem></p:parallel>"
            '<p:parallel><p:parallelItem role="primary" xml:lang="he">'
            '<tei:p>Hebrew words.</tei:p><j:endConditional target="#h"/></p:parallelItem>'
            '<p:parallelItem role="parallel" xml:lang="en"><tei:p>English words.</tei:p>'
            '<j:endConditional target="#e"/></p:parallelItem></p:parallel>'
            "<tei:p>Outside words.</tei:p>"
        )
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            (base / "proj").mkdir()
            (base / "proj/index.xml").write_text(INDEX)
            source = base / "compiled.xml"
            source.write_bytes(_compiled(body, lang="he"))
            settings = base / "settings.yaml"
            settings.write_text(
                yaml.safe_dump(
                    {
                        "book": {"project": "proj", "file_name": "index.xml"},
                        "distribution": {"notice": "none", "back_notice": "none"},
                    }
                )
            )
            page = build_book(source, settings, base)
            output = base / "book.html"
            output.write_text(page.replace("</body>", SCRIPT + "</body>"))
            for width in (390, 1280):
                with self.subTest(width=width):
                    result = subprocess.run(
                        [
                            CHROME,
                            "--headless=new",
                            "--no-sandbox",
                            "--disable-gpu",
                            "--disable-dev-shm-usage",
                            f"--user-data-dir={base / str(width)}",
                            f"--window-size={width},850",
                            "--virtual-time-budget=2000",
                            "--dump-dom",
                            output.as_uri(),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=45,
                        check=True,
                    )
                    match = re.search(
                        r'<pre id="caption-proof">(.*?)</pre>', result.stdout
                    )
                    self.assertIsNotNone(match, result.stderr[-2000:])
                    proof = json.loads(html.unescape(match[1]))
                    self.assertGreater(proof["null"]["caption"], 1)
                    self.assertGreater(proof["null"]["body"], 1)
                    self.assertEqual(proof["true"]["caption"], 0)
                    self.assertGreater(proof["true"]["body"], 1)
                    self.assertEqual(proof["false"]["caption"], 0)
                    self.assertEqual(proof["false"]["body"], 0)
