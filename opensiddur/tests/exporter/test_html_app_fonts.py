"""The fonts a book's web app carries. No font need be installed: fontconfig and dpkg are
stood in for, and the font is made here."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from opensiddur.exporter.html import app_fonts
from opensiddur.exporter.html.css import typography_css
from opensiddur.exporter.html.pwa import app_page, write_site
from opensiddur.exporter.typography import TypographyConfig
from opensiddur.exporter.typst.fonts import FcFace


def page(styles: str) -> str:
    return (
        f"<html><head><title>B</title><style>{styles}</style></head><body><main>"
        '<p>"--font-latin: "Not A Font";"</p></main><footer class="os-about"><p>About</p>'
        "</footer></body></html>"
    )


def face(file: str, weight: int = 80, slant: int = 0, width: int = 100) -> FcFace:
    return FcFace(file, 0, weight, slant, width)


def make_font(path: Path) -> None:
    builder = FontBuilder(1000, isTTF=True)
    builder.setupGlyphOrder([".notdef", "alef"])
    builder.setupCharacterMap({0x5D0: "alef"})
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((500, 0))
    pen.lineTo((500, 500))
    pen.closePath()
    builder.setupGlyf({".notdef": TTGlyphPen(None).glyph(), "alef": pen.glyph()})
    builder.setupHorizontalMetrics({".notdef": (500, 0), "alef": (600, 0)})
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({"familyName": "Test Serif", "styleName": "Regular"})
    builder.setupOS2()
    builder.setupPost()
    builder.save(path)


class TestNamedFonts(unittest.TestCase):
    def test_every_font_the_settings_name(self):
        typography = TypographyConfig.model_validate(
            {
                "fonts": {
                    "hebrew": ["One CLM", 'Quo"te; Serif'],
                    "latin": ["Two O", "One CLM"],
                    "display": ["Three"],
                },
                "styles": {"heading1": {"font": "display"}},
            },
            context={"resolve_fonts": False},
        )
        self.assertEqual(
            sorted(app_fonts.named_fonts(page(typography_css(typography)))),
            ["One CLM", 'Quo"te; Serif', "Three", "Two O"],
        )

    def test_a_page_with_no_styles_names_none(self):
        self.assertEqual(app_fonts.named_fonts("<p>x</p>"), [])


class TestSelectFaces(unittest.TestCase):
    def chosen(self, *faces):
        return {
            (f.weight, f.italic): f.source.name
            for f in app_fonts.select_faces("F", faces)
        }

    def test_regular_bold_and_their_italics(self):
        self.assertEqual(
            self.chosen(
                face("r", 80),
                face("light", 40),
                face("semibold", 180),
                face("b", 200),
                face("i", 80, 100),
                face("bi", 200, 100),
                face("narrow", 80, 0, 75),
            ),
            {
                (400, False): "r",
                (700, False): "b",
                (400, True): "i",
                (700, True): "bi",
            },
        )

    def test_a_medium_face_is_a_familys_regular(self):
        self.assertEqual(self.chosen(face("m", 100)), {(400, False): "m"})


class TestLicences(unittest.TestCase):
    def test_a_font_no_package_owns_has_no_statement(self):
        for output, code in (("", 1), ("some-package: /f.ttf\n", 0)):
            done = subprocess.CompletedProcess([], code, stdout=output, stderr="")
            with (
                self.subTest(output=output),
                patch.object(app_fonts.shutil, "which", return_value="dpkg-query"),
                patch.object(app_fonts.subprocess, "run", return_value=done),
                patch.object(app_fonts, "DOCUMENTATION", Path("/nonexistent")),
            ):
                self.assertIsNone(app_fonts.licence_statement(Path("/f.ttf")))
        with patch.object(app_fonts.shutil, "which", return_value=None):
            self.assertIsNone(app_fonts.licence_statement(Path("/f.ttf")))

    def test_the_licences_a_statement_refers_to_are_given_in_full(self):
        with tempfile.TemporaryDirectory() as directory:
            common = Path(directory)
            (common / "GPL-2").write_text("THE WHOLE LICENCE", encoding="utf-8")
            with patch.object(app_fonts, "COMMON_LICENCES", common):
                text = app_fonts.licences_text(
                    {"pkg": ["A", "B"]}, {"pkg": f"Copyright X. See {common}/GPL-2."}
                )
        self.assertIn("A, B (package pkg)", text)
        self.assertIn("Copyright X.", text)
        self.assertIn("THE WHOLE LICENCE", text)


class TestAppWithFonts(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.font = self.root / "test.ttf"
        make_font(self.font)
        self.site = self.root / "site"
        self.book = self.root / "book.html"
        self.book.write_text(
            page('--font-hebrew: "Test Serif", "Unlicensed", "Absent", serif;'),
            encoding="utf-8",
        )
        unlicensed = self.root / "unlicensed.ttf"
        installed = {
            "Test Serif": (face(str(self.font)),),
            "Unlicensed": (face(str(unlicensed)),),
        }
        for name, stand_in in (
            ("fontconfig_faces", installed.get),
            (
                "licence_statement",
                lambda f: ("pkg", "Free to share") if f == self.font else None,
            ),
        ):
            patcher = patch.object(app_fonts, name, stand_in)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self) -> str:
        with self.assertLogs(app_fonts.logger, "WARNING") as logs:
            index = write_site(self.book, self.site, "v1")
        self.assertEqual(len(logs.output), 2)
        return index.read_text("utf-8")

    def test_the_app_carries_and_caches_the_fonts_it_may(self):
        text = self.write()
        self.assertEqual(
            [p.name for p in self.site.glob("*.woff2")], ["font-test-serif-400.woff2"]
        )
        self.assertIn('font-family: "Test Serif"; font-weight: 400', text)
        self.assertEqual(text.count("@font-face"), 1)
        worker = (self.site / "sw.js").read_text("utf-8")
        self.assertIn('"font-test-serif-400.woff2", "font-licences.txt"]', worker)
        self.assertIn(
            "Free to share", (self.site / "font-licences.txt").read_text("utf-8")
        )
        # The colophon says where the licences are.
        about = text[text.index('<footer class="os-about">') : text.index("</footer>")]
        self.assertIn('href="font-licences.txt"', about)

    def test_the_font_is_whole(self):
        self.write()
        with (
            TTFont(self.font) as before,
            TTFont(self.site / "font-test-serif-400.woff2") as after,
        ):
            self.assertEqual(after.flavor, "woff2")
            self.assertEqual(before.getGlyphOrder(), after.getGlyphOrder())
            self.assertEqual(before["glyf"]["alef"], after["glyf"]["alef"])

    def test_a_font_the_book_no_longer_names_is_removed(self):
        self.write()
        self.book.write_text(page(""), encoding="utf-8")
        text = write_site(self.book, self.site, "v2").read_text("utf-8")
        self.assertEqual(list(self.site.glob("font-*")), [])
        self.assertNotIn("font-licences.txt", text)
        self.assertNotIn("@font-face", text)

    def test_a_font_name_cannot_close_the_style(self):
        font = app_fonts.AppFont("</style>", 400, False, self.font, 0)
        self.assertEqual(app_page(page(""), "B", [font]).count("</style>"), 3)


if __name__ == "__main__":
    unittest.main()
