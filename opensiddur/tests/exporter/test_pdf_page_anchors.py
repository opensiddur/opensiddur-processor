"""Page destinations must survive printed folio resets without collisions."""

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader

from opensiddur.tests.exporter.stylesheet_helpers import transform

DOCUMENT = """<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0"
    xmlns:p="http://jewishliturgy.org/ns/processing" xml:lang="en">
  <tei:text><tei:front>
    <tei:titlePage><tei:docTitle><tei:titlePart type="main">First title</tei:titlePart></tei:docTitle></tei:titlePage>
    <tei:titlePage><tei:docTitle><tei:titlePart type="main">Second title</tei:titlePart></tei:docTitle></tei:titlePage>
    <tei:titlePage><tei:docImprint>Invented copyright</tei:docImprint></tei:titlePage>
  </tei:front><tei:body>
    <tei:div><tei:head>First section</tei:head><tei:p>Opening words. See page
      <tei:ref type="page" target="closing"/>.
      <tei:ref p:local-target="closing">Jump to closing</tei:ref>.</tei:p></tei:div>
    <tei:div><tei:head>Closing section</tei:head><tei:p>
      <tei:anchor type="page-label" n="closing"/>Closing body words.</tei:p></tei:div>
  </tei:body></tei:text>
</tei:TEI>"""


class PageAnchorPreambleTests(unittest.TestCase):
    def test_page_destinations_use_the_independent_counter(self):
        tex = transform(DOCUMENT)
        option = r"\hypersetup{hypertexnames=false}"
        self.assertIn(option, tex)
        self.assertLess(tex.index(r"\usepackage{hyperref}"), tex.index(option))
        self.assertLess(tex.index(option), tex.index(r"\begin{document}"))


@unittest.skipUnless(shutil.which("lualatex"), "requires LuaLaTeX")
class PageAnchorPdfTests(unittest.TestCase):
    def test_page_link_targets_the_passage_not_the_previous_heading(self):
        before = "</tei:p></tei:div>\n    <tei:div><tei:head>Closing section</tei:head><tei:p>"
        # The destination falls on a later page without an intervening heading.
        # Its displayed number was already correct before the hyperlink fix.
        middle = "</tei:p>" + "<tei:p>Body filler text.</tei:p>" * 125 + "<tei:p>"
        tex = transform(DOCUMENT.replace(before, middle))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "book.tex").write_text(tex, encoding="utf-8")
            for _ in range(3):
                run = subprocess.run(
                    [
                        "lualatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "book.tex",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stdout[-3000:])
            reader = PdfReader(root / "book.pdf")
            source = next(
                i
                for i, page in enumerate(reader.pages)
                if "Opening words." in page.extract_text()
            )
            target = next(
                i
                for i, page in enumerate(reader.pages)
                if "Closing body words." in page.extract_text()
            )
            self.assertLess(source, target)
            links = []
            for ref in reader.pages[source].get("/Annots", []):
                annotation = ref.get_object()
                destination = annotation.get("/Dest")
                if (
                    destination is None
                    and annotation.get("/A", {}).get("/S") == "/GoTo"
                ):
                    destination = annotation["/A"]["/D"]
                if isinstance(destination, str):
                    links.append(
                        reader.get_destination_page_number(
                            reader.named_destinations[destination]
                        )
                    )
            self.assertEqual(links, [target, target])

    @unittest.skipUnless(shutil.which("pdftotext"), "requires Poppler")
    def test_rtl_page_reference_displays_digits_in_reading_order(self):
        document = """<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" xml:lang="he">
          <tei:text><tei:body><tei:div>
            <tei:p><tei:note type="instruction" xml:lang="de-Hebr">זייטע
              <tei:ref type="page" target="closing"/> דא.</tei:note>תחילה.</tei:p>
            <tei:p><tei:anchor type="page-label" n="closing"/>סיום.</tei:p>
          </tei:div></tei:body></tei:text>
        </tei:TEI>"""
        tex = transform(document).replace(
            r"\pstart", r"\setcounter{page}{35}\pstart", 1
        )
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "book.tex").write_text(tex, encoding="utf-8")
            for _ in range(2):
                run = subprocess.run(
                    [
                        "lualatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "book.tex",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stdout[-3000:])
            extracted = subprocess.check_output(
                ["pdftotext", "-layout", "book.pdf", "-"], cwd=root, text=True
            )
            text = extracted.translate(
                dict.fromkeys(map(ord, "\u202a\u202b\u202c\u202d\u202e"))
            )
            self.assertRegex(text, r"זייטע\s*35\s*דא")
            self.assertNotRegex(text, r"זייטע\s*53\s*דא")
            reader = PdfReader(root / "book.pdf")
            (link,) = reader.pages[0]["/Annots"]
            name = link.get_object()["/A"]["/D"]
            self.assertEqual(
                reader.get_destination_page_number(reader.named_destinations[name]), 0
            )

    def test_a_parallel_paragraphs_page_anchor_follows_its_first_line(self):
        rows = []
        for i in range(1, 61):
            plain = "Plain text crosses two synchronized columns whenever a page winds down. "
            links = ""
            if i == 1:
                links = (
                    " See "
                    + " ".join(
                        f'<tei:ref type="page" target="row-{n:02}"/>'
                        for n in range(2, 61)
                    )
                    + "."
                )
            rows.append(f"""<p:parallel column-order="primary_first">
              <p:parallelItem role="primary" xml:lang="he">
                <tei:p>הטקסט מסודר בשורות מקבילות והקוראים יכולים למצוא כל פסקה.</tei:p>
              </p:parallelItem>
              <p:parallelItem role="parallel" xml:lang="en">
                <tei:p><tei:anchor type="page-label" n="row-{i:02}"/>
                  WordsTarget{i:02}. {plain * (1 + i % 4)}{links}</tei:p>
              </p:parallelItem></p:parallel>""")
        xml = (
            """<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0"
                    xmlns:p="http://jewishliturgy.org/ns/processing" xml:lang="he">
                  <tei:text><tei:body>"""
            + "".join(rows)
            + "</tei:body></tei:text></tei:TEI>"
        )
        tex = transform(xml, layout="pairs")
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "book.tex").write_text(tex, encoding="utf-8")
            for _ in range(2):
                run = subprocess.run(
                    [
                        "lualatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "book.tex",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stdout[-3000:])
            book = PdfReader(root / "book.pdf")
            expected = {
                i: n
                for n, page in enumerate(book.pages)
                for i in re.findall(r"WordsTarget(\d{2})\.", page.extract_text())
            }
            labels = re.findall(
                r"\\newlabel\{row-(\d{2})\}\{\{\}\{(\d+)\}\{\}\{(section\*\.\d+)\}",
                (root / "book.aux").read_text(encoding="utf-8"),
            )
            self.assertEqual(len(labels), 60)
            self.assertEqual(len(expected), 60)
            self.assertGreater(len(set(expected.values())), 1)
            for row, folio, destination in labels:
                page = expected[row]
                self.assertEqual(folio, book.page_labels[page], row)
                self.assertEqual(
                    book.get_destination_page_number(
                        book.named_destinations[destination]
                    ),
                    page,
                    row,
                )

    def test_repeated_folios_have_unique_physical_destinations_and_working_links(self):
        tex = transform(DOCUMENT, {"table_of_contents": {"enabled": True}})
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "book.tex").write_text(tex, encoding="utf-8")
            for _ in range(3):
                run = subprocess.run(
                    [
                        "lualatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "book.tex",
                    ],
                    cwd=root,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(run.returncode, 0, run.stdout[-3000:])
                self.assertNotIn("ignoring duplicate destination", run.stdout)
            reader = PdfReader(root / "book.pdf")
            # Title pages reset the displayed folio; identities must not reset.
            self.assertLess(len(set(reader.page_labels)), len(reader.page_labels))
            page_targets = {
                name: destination
                for name, destination in reader.named_destinations.items()
                if name.startswith("page.")
            }
            self.assertEqual(
                set(page_targets),
                {f"page.{n}" for n in range(1, len(reader.pages) + 1)},
            )
            for name, destination in page_targets.items():
                self.assertEqual(
                    reader.get_destination_page_number(destination), int(name[5:]) - 1
                )

            body_page = next(
                n
                for n, page in enumerate(reader.pages)
                if "Closing body words." in page.extract_text()
            )
            self.assertEqual(reader.page_labels[body_page], "1")
            self.assertRegex(reader.pages[body_page].extract_text(), r"See page\s*1")
            linked_pages = []
            for page in reader.pages:
                for reference in page.get("/Annots", []):
                    annotation = reference.get_object()
                    destination = annotation.get("/Dest")
                    if (
                        destination is None
                        and annotation.get("/A", {}).get("/S") == "/GoTo"
                    ):
                        destination = annotation["/A"]["/D"]
                    if isinstance(destination, str):
                        self.assertIn(destination, reader.named_destinations)
                        linked_pages.append(
                            reader.get_destination_page_number(
                                reader.named_destinations[destination]
                            )
                        )
            # Two contents entries plus the generated page number and literal link.
            self.assertGreaterEqual(linked_pages.count(body_page), 4)
            outline = [item for item in reader.outline if not isinstance(item, list)]
            self.assertEqual(
                [item.title for item in outline], ["First section", "Closing section"]
            )
            self.assertTrue(
                all(
                    reader.get_destination_page_number(item) == body_page
                    for item in outline
                )
            )
