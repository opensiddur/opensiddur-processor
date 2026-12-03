"""Marginal provenance must remain usable across changes of writing direction."""

import html
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from opensiddur.exporter.html.css import typography_css
from opensiddur.exporter.typography import TypographyConfig


@unittest.skipUnless(
    shutil.which("google-chrome"), "Chrome is required for layout checks"
)
class TestBidirectionalScanGutters(unittest.TestCase):
    def test_opposite_direction_passages_keep_full_click_targets(self):
        css = typography_css(
            TypographyConfig.model_validate(
                {"markers": {"scan_links": {"placement": "margin"}}}
            )
        )
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for width in (390, 1280):
                for direction, opposite in (("rtl", "ltr"), ("ltr", "rtl")):
                    with self.subTest(width=width, direction=direction):
                        document = directory / "book.html"
                        document.write_text(
                            '<!doctype html><meta charset="utf-8"><style>'
                            "body {margin:16px} .os-book {max-width:72rem;margin:auto}"
                            + css
                            + "</style>"
                            + f'<main class="os-book" dir="{direction}">'
                            + f'<section dir="{opposite}"><p>'
                            '<a class="scan-link scan-link-margin" href="#source">↗</a>'
                            "Opposite direction source passage</p></section></main>"
                            '<pre id="geometry"></pre><script>'
                            'onload=()=>{const a=document.querySelector("a");'
                            "const r=a.getBoundingClientRect();"
                            "const hit=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);"
                            'document.querySelector("pre").textContent=JSON.stringify('
                            "{left:r.left,right:r.right,width:r.width,viewport:innerWidth,hit:hit===a})}"
                            "</script>",
                            encoding="utf-8",
                        )
                        output = subprocess.run(
                            [
                                shutil.which("google-chrome"),
                                "--headless",
                                "--no-sandbox",
                                "--disable-gpu",
                                "--disable-dev-shm-usage",
                                "--user-data-dir=" + str(directory / "chrome"),
                                f"--window-size={width},800",
                                "--dump-dom",
                                document.as_uri(),
                            ],
                            capture_output=True,
                            text=True,
                            timeout=30,
                            check=True,
                        ).stdout
                        match = re.search(r'<pre id="geometry">(.*?)</pre>', output)
                        self.assertIsNotNone(match, output)
                        geometry = json.loads(html.unescape(match[1]))
                        self.assertGreaterEqual(geometry["left"], 0)
                        self.assertLessEqual(geometry["right"], geometry["viewport"])
                        self.assertGreaterEqual(geometry["width"], 8)
                        self.assertTrue(geometry["hit"], geometry)
