"""Rendered regression for source poetry transcluded into an arranged line."""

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
class TestNestedPoetryLayout(unittest.TestCase):
    def test_role_and_response_share_the_arranged_line_but_standalone_lines_stay_separate(
        self,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            page = base / "fixture.html"
            page.write_text(
                """<!doctype html><meta charset="utf-8"><style>
            :root {--paragraph-spacing:1em;--line-spacing:1.5;--paragraph-indent:0;}
            body {font:16px serif;width:1000px;}
            """
                + CSS.read_text()
                + """</style><main class="os-book">
            <div class="lg"><div class="l"><span id="first">First standalone line</span></div>
            <div class="l"><span id="second">Second standalone line</span></div></div>
            <div class="lg"><div class="l">Reader words <span class="rubric" id="role">Congregation:</span>
            <span class="seg"><span class="tr"><span class="lg"><span class="l"><span id="response">Response words</span></span></span></span></span>
            </div></div><div class="lg"><div class="l">Reader words
            <span class="rubric" id="wrapped-role">Congregation:</span>
            <span class="seg"><span class="tr"><span class="div"><span class="lg"><span class="l"><span id="wrapped-response">Wrapped response</span></span></span></span></span></span>
            </div></div>
            <p><span class="rubric" id="prose-role">Reader:</span>
            <span class="seg"><span class="tr"><span class="div"><span class="np"><span id="prose-response">A single source paragraph.</span></span></span></span></span></p>
            <p><span class="rubric" id="range-role">Reader:</span>
            <span class="tr"><span class="div"><span class="np"><span id="range-response">Ranged paragraph.</span></span>
            <span class="np"></span></span></span><span id="range-tail">Following words.</span></p>
            <p><span class="rubric" id="multi-role">Reader:</span>
            <span class="seg"><span class="tr"><span class="div"><span class="np"><span id="multi-first">First source paragraph.</span></span>
            <span class="np"><span id="multi-second">Second source paragraph.</span></span><span class="np"></span></span></span></span></p>
            <span class="div"><span class="np"><span id="standalone-prose-first">First standalone source paragraph.</span></span></span>
            <span class="div"><span class="np"><span id="standalone-prose-second">Second standalone source paragraph.</span></span></span>
            </main><script>
            const elementTop=id=>document.getElementById(id).getBoundingClientRect().top;
            const result={role:elementTop('role'),response:elementTop('response'),first:elementTop('first'),second:elementTop('second'),wrappedRole:elementTop('wrapped-role'),wrappedResponse:elementTop('wrapped-response'),proseRole:elementTop('prose-role'),proseResponse:elementTop('prose-response'),multiFirst:elementTop('multi-first'),multiSecond:elementTop('multi-second'),standaloneProseFirst:elementTop('standalone-prose-first'),standaloneProseSecond:elementTop('standalone-prose-second')};
            for (const id of ['range-role', 'range-response', 'range-tail']) result[id] = elementTop(id);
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
                    "--no-proxy-server",
                    "--disable-extensions",
                    "--disable-component-update",
                    "--no-first-run",
                    "--timeout=10000",
                    "--virtual-time-budget=1000",
                    "--user-data-dir=" + str(base / "chrome"),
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
            self.assertAlmostEqual(metrics["role"], metrics["response"], delta=1)
            self.assertAlmostEqual(
                metrics["wrappedRole"], metrics["wrappedResponse"], delta=1
            )
            self.assertGreater(metrics["second"], metrics["first"] + 10)

            self.assertAlmostEqual(
                metrics["proseRole"], metrics["proseResponse"], delta=1
            )
            for id_ in ("range-response", "range-tail"):
                self.assertAlmostEqual(metrics["range-role"], metrics[id_], delta=1)
            self.assertGreater(metrics["multiSecond"], metrics["multiFirst"] + 10)
            self.assertGreater(
                metrics["standaloneProseSecond"], metrics["standaloneProseFirst"] + 10
            )
