"""Marginal provenance stays visible and clickable across direction and poetry."""

import html
import itertools
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from opensiddur.exporter.html.css import typography_css
from opensiddur.exporter.typography import TypographyConfig

CHROME = next(
    (
        path
        for name in ("google-chrome", "chromium", "chromium-browser")
        if (path := shutil.which(name))
    ),
    None,
)


@unittest.skipUnless(CHROME, "Chrome/Chromium is required for layout checks")
class TestBidirectionalScanGutters(unittest.TestCase):
    def test_click_box_contains_the_glyph_in_prose_poetry_and_columns(self):
        css = typography_css(
            TypographyConfig.model_validate(
                {"markers": {"scan_links": {"placement": "margin"}}}
            )
        )
        reader_css = (
            Path(__file__).resolve().parents[2] / "exporter/html/assets/reader.css"
        ).read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            for width, direction, opposite, poetry, parallel in itertools.product(
                (390, 1280), ("rtl", "ltr"), (False, True), (False, True), (False, True)
            ):
                child_direction = (
                    ("ltr" if direction == "rtl" else "rtl") if opposite else direction
                )
                with self.subTest(
                    width=width,
                    direction=direction,
                    opposite=opposite,
                    poetry=poetry,
                    parallel=parallel,
                ):
                    tag = 'div class="l"' if poetry else "p"
                    end = "div" if poetry else "p"
                    content = (
                        f'<{tag}><a class="scan-link scan-link-margin" href="#source">'
                        "↗</a>Opposite direction source passage"
                        f"</{end}>"
                    )
                    content = (
                        f'<div class="par os-near"><div class="col col-primary" dir="{child_direction}">'
                        + content
                        + '</div><div class="col col-parallel"></div></div>'
                        if parallel
                        else f'<section dir="{child_direction}">{content}</section>'
                    )
                    document = directory / "book.html"
                    # A literal glyph enables Range measurement. Disable only the
                    # pseudo glyph; inherited indentation and all box CSS are real.
                    document.write_text(
                        '<!doctype html><meta charset="utf-8"><style>'
                        + reader_css
                        + css
                        + ".scan-link::before {content:none !important}</style>"
                        + f'<main class="os-book" dir="{direction}">{content}</main>'
                        '<pre id="geometry"></pre><script>'
                        'onload=()=>{const a=document.querySelector("a");'
                        "const r=a.getBoundingClientRect();const range=document.createRange();"
                        "range.selectNodeContents(a);const g=range.getBoundingClientRect();"
                        "const hit=document.elementFromPoint((g.left+g.right)/2,(g.top+g.bottom)/2);"
                        "const box=b=>({left:b.left,right:b.right,top:b.top,bottom:b.bottom,width:b.width});"
                        'document.querySelector("pre").textContent=JSON.stringify('
                        "{box:box(r),glyph:box(g),viewport:innerWidth,hit:hit===a})}"
                        "</script>",
                        encoding="utf-8",
                    )
                    output = subprocess.run(
                        [
                            CHROME,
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
                    box, glyph = geometry["box"], geometry["glyph"]
                    self.assertGreaterEqual(box["left"], 0)
                    self.assertLessEqual(box["right"], geometry["viewport"])
                    self.assertGreaterEqual(box["width"], 8)
                    self.assertGreater(glyph["width"], 0)
                    self.assertGreaterEqual(glyph["left"], box["left"] - 0.5)
                    self.assertLessEqual(glyph["right"], box["right"] + 0.5)
                    self.assertGreaterEqual(glyph["top"], box["top"] - 0.5)
                    self.assertLessEqual(glyph["bottom"], box["bottom"] + 0.5)
                    self.assertTrue(geometry["hit"], geometry)
