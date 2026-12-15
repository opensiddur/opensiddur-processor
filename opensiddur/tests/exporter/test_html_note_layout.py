"""Footnote callers stay attached to their preceding word when prose wraps."""

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from lxml import etree, html

from opensiddur.exporter.html.css import typography_css
from opensiddur.exporter.typography import TypographyConfig
from opensiddur.tests.exporter.test_html_book import _render

CHROME = shutil.which("google-chrome") or shutil.which("chromium")
CSS = Path(__file__).parents[2] / "exporter/html/assets/reader.css"


@unittest.skipUnless(CHROME, "Headless Chrome is needed for actual line geometry")
class TestNoteCallerLayout(unittest.TestCase):
    def test_callers_follow_the_word_in_wrapping_rtl_and_ltr_prose(self):
        body = "".join(
            f'<tei:div xml:lang="{lang}"><tei:p xml:id="{lang}">{prefix} '
            f'<tei:seg xml:id="{lang}-word">{word}</tei:seg>'
            '<tei:note type="commentary">A popover explanation.</tei:note>'
            f": {suffix}</tei:p></tei:div>"
            for lang, prefix, word, suffix in (
                (
                    "en",
                    "These words introduce the final",
                    "petition",
                    "and continue afterward.",
                ),
                ("he", "אלה הדברים שלפני המלה", "תפילה", "ואלה הדברים שלאחריה."),
            )
        )
        body += "<tei:p>Alpha <tei:note>Hidden note</tei:note> beta</tei:p><tei:p>Alpha beta</tei:p>"
        configs = {
            anchor: typography_css(
                TypographyConfig.model_validate(
                    {
                        "notes": {"anchor": anchor},
                        "styles": {"note_mark": {"size": "12pt"}},
                    },
                    context={"resolve_fonts": False},
                )
            )
            for anchor in ("superscript", "inline", "interlinear")
        }
        rendered = etree.tostring(_render(body), encoding="unicode", method="html")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            page = base / "fixture.html"
            page.write_text(
                '<!doctype html><meta charset="utf-8"><style>'
                + CSS.read_text()
                + "body{font:20px serif;} .os-book{margin:0;padding:0;} "
                + "p{font-size:20px;line-height:32px;} [lang=he]{direction:rtl;}"
                + '</style><main class="os-book">'
                + rendered
                + """</main><script>
                const configs=CONFIGS;
                const style=document.createElement('style');document.head.append(style);
                const result={failures:[],wrapped:0,checked:0};
                for (const anchor of ['superscript','inline']) {
                style.textContent=configs[anchor];
                for (const lang of ['en','he']) {
                  const p=document.querySelector('section[lang='+lang+'] p'), word=p.querySelector('.seg');
                  const button=p.querySelector('.note-ref'), mark=p.querySelector('.note-mark')||button;
                  if (Math.abs(parseFloat(getComputedStyle(mark).fontSize)-16)>0.1)
                    result.failures.push({lang,anchor,typography:'note mark size lost'});
                  for (let width=120;width<=390;width++) {
                    p.style.width=width+'px';
                    const w=word.getBoundingClientRect(), b=button.getBoundingClientRect();
                    result.checked++;
                    const m=mark.getBoundingClientRect();
                    const tail=p.querySelector('.note-anchor').nextSibling;
                    const start=tail.textContent.indexOf(':');
                    if (start<0) throw new Error('Missing punctuation fixture');
                    const range=document.createRange();range.setStart(tail,start);range.setEnd(tail,start+1);
                    const colon=range.getBoundingClientRect();
                    if (lang==='he' ? colon.right>m.left+1 : colon.left<m.right-1)
                      result.failures.push({lang,width,punctuation:'wrong visual order'});
                    const hit=document.elementFromPoint(m.left+m.width/2,m.top+m.height/2);
                    if (hit!==button) result.failures.push({lang,width,hit:'misses native button'});
                    if (b.left>m.left+1||b.right<m.right-1||b.bottom<m.top||b.top>m.bottom)
                      result.failures.push({lang,width,hitArea:'misses marker'});
                    if (p.scrollWidth>width+1) result.failures.push({lang,width,overflow:p.scrollWidth});
                    if (!(b.top <= w.bottom && b.bottom >= w.top))
                      result.failures.push({lang,width,word:w.toJSON(),caller:b.toJSON()});
                    if (p.getBoundingClientRect().height>48) result.wrapped++;
                  }
                  button.focus();
                  if (document.activeElement!==button) result.failures.push({lang,focus:'lost'});
                  button.click();
                  if (!p.querySelector('[popover]').matches(':popover-open'))
                    result.failures.push({lang,popover:'did not open'});
                  p.querySelector('[popover]').hidePopover();
                }
                }
                style.textContent=configs.interlinear;
                for (const lang of ['en','he']) {
                  const p=document.querySelector('section[lang='+lang+'] p'), caller=p.querySelector('.note-caller')||p.querySelector('.note-ref');
                  if (getComputedStyle(caller).position!=='absolute') result.failures.push({lang,interlinear:'not overprinted'});
                  const tail=p.querySelector('.note-anchor').nextSibling;
                  function tailLeft(){const r=document.createRange();r.selectNodeContents(tail);return r.getBoundingClientRect().left;}
                  const before=tailLeft();p.querySelector('.note-anchor').style.display='none';
                  if (Math.abs(before-tailLeft())>1) result.failures.push({lang,interlinear:'reserves width'});
                  p.querySelector('.note-anchor').style.display='';
                }
                const paragraphs=[...document.querySelectorAll('.body > p')];
                const hidden=paragraphs[0], control=paragraphs[1];hidden.querySelector('.note-anchor').style.display='none';
                function betaOffset(p){const tail=p.lastChild,start=tail.textContent.indexOf('beta'),r=document.createRange();r.setStart(tail,start);r.setEnd(tail,start+1);return r.getBoundingClientRect().left-p.getBoundingClientRect().left;}
                if(Math.abs(betaOffset(hidden)-betaOffset(control))>1) result.failures.push({hidden:'changes spaces'});
                const pre=document.createElement('pre');pre.id='metrics';
                pre.textContent=JSON.stringify(result);document.body.append(pre);
                </script>""".replace("CONFIGS", json.dumps(configs)),
                encoding="utf-8",
            )
            run = subprocess.run(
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
                html.fromstring(run.stdout).get_element_by_id("metrics").text
            )
            self.assertEqual(metrics["checked"], 1084)
            self.assertGreater(metrics["wrapped"], 400)
            self.assertEqual(metrics["failures"], [])
