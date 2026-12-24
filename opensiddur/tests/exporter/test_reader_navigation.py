"""Reader links keep opening paired headings clear of the sticky toolbar."""

import html
import json
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

from opensiddur.exporter.html.html import build_book
from opensiddur.tests.exporter.test_html_book import INDEX, _compiled
from opensiddur.tests.exporter.test_html_typography import CHROME

SCRIPT = """
<script>
window.addEventListener('unhandledrejection', function(e) {const pre=document.createElement('pre');pre.id='navigation-error';pre.textContent=String(e.reason.stack || e.reason);document.body.appendChild(pre);});
window.addEventListener('load', async function () {
  // Metrics are deliberately separated by CSS, independent of font loading.
  const proof = {};
  const wait = () => new Promise(resolve => setTimeout(resolve, 700));
  const first = document.querySelector('.col-primary [data-heading-level]');
  const translated = first.closest('.par').querySelector('.col-parallel [data-heading-level]');
  const nested = Array.from(document.querySelectorAll('.head:not(.head-translation)')).find(h => h.textContent === 'Nested target');
  async function contents(heading) {
    document.getElementById('os-open-contents').click();
    const link = Array.from(document.querySelectorAll('#os-contents a')).find(a => a.getAttribute('href') === '#' + heading.id);
    if (!link) throw new Error('Missing contents destination: ' + heading.textContent);
    link.click();
    await wait();
  }
  await contents(first);
  proof.opening = {primary: first.getBoundingClientRect().top, parallel: translated.getBoundingClientRect().top};
  await contents(nested);
  proof.nested = nested.getBoundingClientRect().top;
  const bodyTarget = Array.from(document.querySelectorAll('p')).find(p => p.textContent === 'Body words.');
  bodyTarget.id = 'body-target';
  const link = document.createElement('a'); link.href = '#body-target'; document.body.appendChild(link); link.click();
  await wait();
  proof.body = document.getElementById('body-target').getBoundingClientRect().top;
  proof.toolbar = document.querySelector('.os-toolbar').getBoundingClientRect().bottom;
  const pre = document.createElement('pre'); pre.id = 'navigation-proof'; pre.textContent = JSON.stringify(proof); document.body.appendChild(pre);
});
</script>
"""


@unittest.skipUnless(CHROME, "Chrome/Chromium is required for navigation checks")
class TestReaderNavigation(unittest.TestCase):
    def test_opening_pair_nested_heading_and_body_link(self):
        filler = "<tei:p>Spacing words before the destination.</tei:p>" * 35
        body = (
            filler
            + (
                '<p:parallel><p:parallelItem role="primary" xml:lang="he">'
                "<tei:div><tei:head>Primary opening</tei:head><tei:p>Opening words.</tei:p></tei:div>"
                '</p:parallelItem><p:parallelItem role="parallel" xml:lang="en">'
                "<tei:div><tei:head>Translated opening</tei:head><tei:p>Translated words.</tei:p></tei:div>"
                "</p:parallelItem></p:parallel>"
            )
            + filler
            + (
                '<p:parallel><p:parallelItem role="primary" xml:lang="he"><tei:div>'
                "<tei:head>Other opening</tei:head>"
                + filler
                + "<tei:div><tei:head>Nested target</tei:head><tei:p>Nested words.</tei:p></tei:div>"
                "<tei:p>Body words.</tei:p></tei:div></p:parallelItem>"
                '<p:parallelItem role="parallel" xml:lang="en"><tei:div>'
                "<tei:head>Other translation</tei:head>"
                + filler
                + "<tei:p>Other words.</tei:p></tei:div></p:parallelItem></p:parallel>"
            )
            + filler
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
            # Deliberately different heading metrics expose the same clipping
            # independently of which system fonts a test runner has installed.
            page = page.replace(
                "</head>",
                "<style>.col-primary .head {margin-top:60px} .col-parallel .head {margin-top:0}</style></head>",
            )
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
                            "--virtual-time-budget=7000",
                            "--dump-dom",
                            output.as_uri(),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=45,
                        check=True,
                    )
                    match = re.search(
                        r'<pre id="navigation-proof">(.*?)</pre>', result.stdout
                    )
                    error = re.search(
                        r'<pre id="navigation-error">(.*?)</pre>', result.stdout, re.S
                    )
                    self.assertIsNotNone(
                        match,
                        html.unescape(error[1]) if error else result.stderr[-2000:],
                    )
                    proof = json.loads(html.unescape(match[1]))
                    for key, top in proof["opening"].items():
                        self.assertGreaterEqual(top, proof["toolbar"] - 1, (key, proof))
                        self.assertLess(top, 750, proof)
                    for key in ["nested", "body"]:
                        self.assertGreaterEqual(proof[key], proof["toolbar"] - 1, proof)
                        self.assertLess(proof[key], proof["toolbar"] + 100, proof)

    def test_adjacent_bilingual_headings_keep_both_counterparts_visible(self):
        filler = "<tei:p>Spacing words before the destination.</tei:p>" * 35
        script = """
<script>
window.addEventListener('load', async function () {
  const proof = {};
  const wait = () => new Promise(resolve => setTimeout(resolve, 700));
  const headings = Array.from(document.querySelectorAll('[data-heading-level]'));
  const first = headings.find(h => h.textContent === 'First counterpart');
  const second = headings.find(h => h.textContent === 'Second counterpart');
  const nested = headings.find(h => h.textContent === 'Nested destination');
  async function contents(heading) {
    document.getElementById('os-open-contents').click();
    const link = Array.from(document.querySelectorAll('#os-contents a')).find(a => a.getAttribute('href') === '#' + heading.id);
    if (!link) throw new Error('Missing contents destination: ' + heading.textContent);
    link.click(); await wait();
  }
  for (const heading of [first, second]) {
    await contents(heading);
    proof[heading.textContent] = [first, second].map(h => h.getBoundingClientRect().top);
  }
  await contents(nested);
  proof.nested = nested.getBoundingClientRect().top;
  proof.outer = first.getBoundingClientRect().top;
  const word = Array.from(document.querySelectorAll('.seg')).find(s => s.textContent === 'Anchor words.');
  word.id = 'word-target';
  const link = document.createElement('a'); link.href = '#word-target'; document.body.appendChild(link); link.click(); await wait();
  proof.word = word.getBoundingClientRect().top;
  proof.toolbar = document.querySelector('.os-toolbar').getBoundingClientRect().bottom;
  const pre = document.createElement('pre'); pre.id = 'navigation-proof'; pre.textContent = JSON.stringify(proof); document.body.appendChild(pre);
});
</script>
"""
        for languages in (("he", "en"), ("en", "he")):
            with tempfile.TemporaryDirectory() as temporary:
                base = Path(temporary)
                (base / "proj").mkdir()
                (base / "proj/index.xml").write_text(INDEX)
                body = (
                    filler
                    + '<tei:div><tei:head xml:lang="'
                    + languages[0]
                    + '">First counterpart</tei:head>'
                    + '<tei:head xml:lang="'
                    + languages[1]
                    + '">Second counterpart</tei:head>'
                    + "<tei:p>Opening words.</tei:p>"
                    + filler
                    + "<tei:div><tei:head>Nested destination</tei:head><tei:p>Nested words.</tei:p>"
                    + filler
                    + "<tei:p><tei:seg>Anchor words.</tei:seg></tei:p></tei:div></tei:div>"
                    + filler
                )
                source = base / "compiled.xml"
                source.write_bytes(_compiled(body, lang=languages[0]))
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
                output.write_text(page.replace("</body>", script + "</body>"))
                for width in (390, 1280):
                    with self.subTest(languages=languages, width=width):
                        result = subprocess.run(
                            [
                                CHROME,
                                "--headless=new",
                                "--no-sandbox",
                                "--disable-gpu",
                                "--disable-dev-shm-usage",
                                f"--user-data-dir={base / str(width)}",
                                f"--window-size={width},850",
                                "--virtual-time-budget=9000",
                                "--dump-dom",
                                output.as_uri(),
                            ],
                            capture_output=True,
                            text=True,
                            timeout=45,
                            check=True,
                        )
                        match = re.search(
                            r'<pre id="navigation-proof">(.*?)</pre>', result.stdout
                        )
                        self.assertIsNotNone(match, result.stderr[-2000:])
                        proof = json.loads(html.unescape(match[1]))
                        for pair in ("First counterpart", "Second counterpart"):
                            for top in proof[pair]:
                                self.assertGreaterEqual(
                                    top, proof["toolbar"] - 1, proof
                                )
                                self.assertLess(top, 750, proof)
                        for key in ("nested", "word"):
                            self.assertGreaterEqual(
                                proof[key], proof["toolbar"] - 1, proof
                            )
                            self.assertLess(proof[key], proof["toolbar"] + 100, proof)
                        self.assertLess(proof["outer"], 0, proof)

    def test_contents_open_and_close(self):
        """Every heading is in the contents, open at first down to the depth the settings give."""

        def section(level, he, en, inside=""):
            return (
                f'<tei:div><tei:head xml:lang="he" p:heading-level="{level}">{he}</tei:head>'
                f'<tei:head xml:lang="en" p:heading-level="{level}">{en}</tei:head>'
                f"<tei:p>Words.</tei:p>{inside}</tei:div>"
            )

        # Deeper headings than the settings show, and a level missing between two others.
        body = section(
            1,
            "ספר",
            "Book",
            section(2, "שחרית", "Morning", section(3, "שמע", "Shema"))
            + section(2, "מנחה", "Afternoon", section(6, "פסוק", "Verse")),
        )
        script = """
<script>
window.addEventListener('load', function () {
  const proof = [];
  const toggle = name => document.querySelector(
    '#os-contents .os-contents-toggle[aria-label="Sections of ' + name + '"]');
  const shown = () => Array.from(document.querySelectorAll('#os-contents .os-contents-row'))
    .filter(row => row.getClientRects().length)
    .map(row => {
      const button = row.querySelector('button');
      return (button ? (button.getAttribute('aria-expanded') === 'true' ? '- ' : '+ ') : '') +
        Array.from(row.querySelectorAll('a')).map(a => a.textContent).join(' / ');
    });
  const open = () => document.getElementById('os-open-contents').click();
  open();
  proof.push(shown());
  toggle('Morning').click();
  proof.push(shown());
  // Kept when the contents are opened again.
  document.querySelector('#os-contents .os-x').click();
  open();
  proof.push(shown());
  toggle('Book').click();
  proof.push(shown());
  const pre = document.createElement('pre');
  pre.id = 'navigation-proof';
  pre.textContent = JSON.stringify(proof);
  document.body.appendChild(pre);
});
</script>
"""
        for layout in ("whole", "parts"):
            with (
                self.subTest(layout=layout),
                tempfile.TemporaryDirectory() as temporary,
            ):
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
                            "electronic": {"layout": layout},
                            "typography": {"table_of_contents": {"depth": 2}},
                        }
                    )
                )
                page = build_book(source, settings, base)
                output = base / "book.html"
                output.write_text(page.replace("</body>", script + "</body>"))
                result = subprocess.run(
                    [
                        CHROME,
                        "--headless=new",
                        "--no-sandbox",
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        f"--user-data-dir={base / 'chrome'}",
                        "--virtual-time-budget=3000",
                        "--dump-dom",
                        output.as_uri(),
                    ],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    check=True,
                )
                match = re.search(
                    r'<pre id="navigation-proof">(.*?)</pre>', result.stdout
                )
                self.assertIsNotNone(match, result.stderr[-2000:])
                first, opened, again, closed = json.loads(html.unescape(match[1]))
                self.assertEqual(
                    first,
                    [
                        "- ספר / Book",
                        "+ שחרית / Morning",
                        "+ מנחה / Afternoon",
                    ],
                )
                self.assertEqual(
                    opened,
                    [
                        "- ספר / Book",
                        "- שחרית / Morning",
                        "שמע / Shema",
                        "+ מנחה / Afternoon",
                    ],
                )
                self.assertEqual(again, opened)
                self.assertEqual(closed, ["+ ספר / Book"])
