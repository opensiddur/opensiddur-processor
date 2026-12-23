import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from opensiddur.exporter.html.pwa import (
    FILES,
    app_page,
    book_title,
    main,
    write_index,
    write_site,
)

BOOK = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Siddur &amp; more</title>
<style>p{}</style>
</head>
<body>
<main><p>text</p></main>
<script>var a = "</body>";</script>
</body>
</html>
"""


class TestAppPage(unittest.TestCase):
    def test_adds_the_manifest_in_the_head_and_the_worker_at_the_end(self):
        page = app_page(BOOK, "Siddur & more")
        head, body = page.split("</head>", 1)
        self.assertIn('<link rel="manifest" href="manifest.webmanifest">', head)
        self.assertIn('content="Siddur &amp; more"', head)
        self.assertIn('register("sw.js")', body)
        # After the book's own scripts, before the last </body>.
        self.assertLess(
            body.index('var a = "</body>"'), body.index('register("sw.js")')
        )
        self.assertTrue(page.endswith("</body>\n</html>\n"))
        # The book is otherwise unchanged.
        self.assertIn("<main><p>text</p></main>", page)

    def test_refuses_a_page_that_is_not_a_book(self):
        with self.assertRaises(ValueError):
            app_page("<p>no head</p>", "x")

    def test_book_title(self):
        self.assertEqual(book_title(BOOK), "Siddur & more")


class TestSite(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.book = self.root / "book.html"
        self.book.write_text(BOOK, encoding="utf-8")

    def test_writes_the_folder(self):
        site = self.root / "site" / "proj" / "variant"
        index = write_site(self.book, site, "v20270115", description="A siddur")
        self.assertEqual(index, site / "index.html")
        manifest = json.loads((site / "manifest.webmanifest").read_text("utf-8"))
        self.assertEqual(manifest["name"], "Siddur & more")
        self.assertEqual(manifest["start_url"], "./")
        self.assertEqual(manifest["description"], "A siddur")
        for entry in manifest["icons"]:
            with Image.open(site / entry["src"]) as image:
                self.assertEqual(f"{image.width}x{image.height}", entry["sizes"])
        worker = (site / "sw.js").read_text("utf-8")
        self.assertIn('var EDITION = "v20270115";', worker)
        self.assertIn(json.dumps(list(FILES)), worker)
        # Every file the worker keeps is in the folder.
        for name in FILES:
            self.assertTrue((site / name).exists() or name == "./", name)

    def test_index_lists_every_book(self):
        write_site(self.book, self.root / "site" / "b" / "two", "v1", description="B")
        write_site(self.book, self.root / "site" / "a" / "one", "v1")
        page = write_index(self.root / "site").read_text("utf-8")
        self.assertLess(page.index('href="a/one/"'), page.index('href="b/two/"'))
        self.assertIn("<p>B</p>", page)
        self.assertIn('src="b/two/icon-192.png"', page)
        with Image.open(self.root / "site" / "logo.png") as logo:
            self.assertEqual(logo.size, (240, 240))

    def test_index_is_written_for_readers(self):
        write_site(self.book, self.root / "site" / "a" / "one", "v1")
        page = write_index(self.root / "site").read_text("utf-8")
        self.assertIn("<h3>Siddur &amp; more</h3>", page)
        for device in ("iPhone or iPad", "Android", "Computer"):
            self.assertIn(f"<dt>{device}</dt>", page)
        # Nothing of how the books are made, such as an issue or the software's name.
        self.assertNotRegex(page, r"opensiddur-processor|[Rr]elease|pull request")

    def test_main(self):
        site = self.root / "site"
        self.assertEqual(
            main([str(self.book), str(site / "a" / "one"), "--tag", "v1"]), 0
        )
        self.assertEqual(main(["--index", str(site)]), 0)
        self.assertTrue((site / "index.html").exists())
        with self.assertRaises(SystemExit):
            main([str(self.book), str(site / "x")])


if __name__ == "__main__":
    unittest.main()
