"""The Typst engine selects each face as fontconfig names it (opensiddur-processor#456)."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont

from opensiddur.exporter.typst import build, fonts

# `typst fonts --variants` as Typst 0.15 prints it.
TYPST_FONTS = """\
Ezra SIL SR
  ├ /fonts/SILEOTSR.ttf
  │   Style: Normal, Weight: 400, Stretch: 100%
  ├ /fonts/Shlomo.ttf
  │   Style: Normal, Weight: 400, Stretch: 100%
  └ /fonts/ShlomoStam.ttf
      Style: Normal, Weight: 400, Stretch: 100%

FreeSerif
  ├ /fonts/FreeSerif.ttf
  │   Style: Normal, Weight: 400, Stretch: 100%
  ├ /pack/FreeSerif.otf
  │   Style: Normal, Weight: 400, Stretch: 100%
  └ /fonts/FreeSerifBold.ttf
      Style: Normal, Weight: 700, Stretch: 100%

Libertinus Serif
  └ <embedded>
      Style: Normal, Weight: 400, Stretch: 100%

Mplus 1p
  ├ /fonts/MPLUS1p-Regular.ttf
  │   Style: Normal, Weight: 400, Stretch: 100%
  └ /fonts/MPLUS1p-Bold.ttf
      Style: Normal, Weight: 700, Stretch: 100%
"""

# What fontconfig lists for each family name: file, index, weight, slant, width, PostScript name.
FONTCONFIG = {
    "Ezra SIL SR": [
        ("/fonts/SILEOTSR.ttf", 0, 80, 0, 100, "EzraSILSR"),
        ("/fonts/Shlomo.ttf", 0, 80, 0, 100, "Shlomo"),
        ("/fonts/ShlomoStam.ttf", 0, 80, 0, 100, "Shlomo-Stam"),
    ],
    "Shlomo": [("/fonts/Shlomo.ttf", 0, 80, 0, 100, "Shlomo")],
    "FreeSerif": [
        ("/fonts/FreeSerif.ttf", 0, 80, 0, 100, "FreeSerif"),
        ("/pack/FreeSerif.otf", 0, 80, 0, 100, "FreeSerif"),
        ("/fonts/FreeSerifBold.ttf", 0, 200, 0, 100, "FreeSerifBold"),
    ],
    "Mplus 1p": [
        ("/fonts/MPLUS1p-Regular.ttf", 0, 80, 0, 100, "Mplus1p-Regular"),
        ("/type1/MPLUS1p-Regular.pfa", 0, 80, 0, 100, "Mplus1p-Regular"),
    ],
    "Mplus 1p Bold": [("/fonts/MPLUS1p-Bold.ttf", 0, 200, 0, 100, "Mplus1p-Bold")],
}


def _fake_run(args):
    if args[1:] == ["fonts", "--variants"]:
        return TYPST_FONTS
    if args[0] == "fc-list":
        name = args[-1].removeprefix(":family=").replace("\\", "")
        return "".join(
            "\t".join(map(str, face)) + "\n" for face in FONTCONFIG.get(name, [])
        )
    if args[0] == "fc-match":
        return "/fonts/SILEOTSR.ttf\t0"
    raise AssertionError(args)


class FakeTools(unittest.TestCase):
    def setUp(self):
        fonts.typst_families.cache_clear()
        fonts.fontconfig_faces.cache_clear()
        for target, replacement in (
            ("opensiddur.exporter.typst.fonts._run", _fake_run),
            ("opensiddur.exporter.typst.fonts.shutil.which", lambda _: "/bin/x"),
        ):
            patcher = patch(target, side_effect=replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.addCleanup(fonts.typst_families.cache_clear)
        self.addCleanup(fonts.fontconfig_faces.cache_clear)


class TestTypstFamilies(FakeTools):
    def test_each_family_lists_its_files_and_variants(self):
        families = fonts.typst_families("typst")
        self.assertEqual(
            families["mplus 1p"],
            [
                (
                    "/fonts/MPLUS1p-Regular.ttf",
                    "Style: Normal, Weight: 400, Stretch: 100%",
                ),
                (
                    "/fonts/MPLUS1p-Bold.ttf",
                    "Style: Normal, Weight: 700, Stretch: 100%",
                ),
            ],
        )
        self.assertEqual(len(families["ezra sil sr"]), 3)


class TestPlan(FakeTools):
    def test_a_name_typst_selects_as_fontconfig_does_is_kept(self):
        plan = fonts.plan_fonts(["Mplus 1p"], "typst")
        self.assertEqual(plan.typst_name("Mplus 1p"), "Mplus 1p")
        self.assertEqual(plan.copies, [])

    def test_faces_typst_cannot_read_are_left_out(self):
        files = [f.file for f in fonts.fontconfig_faces("Mplus 1p")]
        self.assertEqual(files, ["/fonts/MPLUS1p-Regular.ttf"])

    def test_two_copies_of_one_face_are_not_ambiguous(self):
        plan = fonts.plan_fonts(["FreeSerif"], "typst")
        self.assertEqual(plan.typst_name("FreeSerif"), "FreeSerif")

    def test_a_weight_typst_files_under_a_shorter_family_is_renamed(self):
        plan = fonts.plan_fonts(["Mplus 1p Bold"], "typst")
        self.assertEqual(plan.typst_name("Mplus 1p Bold"), "Mplus 1p Bold (fontconfig)")
        self.assertEqual(
            plan.copies,
            [("/fonts/MPLUS1p-Bold.ttf", 0, "Mplus 1p Bold (fontconfig)")],
        )

    def test_a_face_typst_files_under_another_family_is_renamed(self):
        plan = fonts.plan_fonts(["Shlomo"], "typst")
        self.assertEqual(plan.copies, [("/fonts/Shlomo.ttf", 0, "Shlomo (fontconfig)")])

    def test_of_faces_typst_cannot_tell_apart_fontconfigs_choice_is_given(self):
        plan = fonts.plan_fonts(["Ezra SIL SR"], "typst")
        self.assertEqual(
            plan.copies, [("/fonts/SILEOTSR.ttf", 0, "Ezra SIL SR (fontconfig)")]
        )

    def test_a_face_neither_finds_is_missing(self):
        plan = fonts.plan_fonts(["SBL Hebrew", "Libertinus Serif"], "typst")
        self.assertEqual(plan.missing, ["SBL Hebrew"])
        self.assertEqual(plan.names, {})

    def test_without_fontconfig_names_are_left_to_typst(self):
        with patch("opensiddur.exporter.typst.fonts.shutil.which", return_value=None):
            fonts.fontconfig_faces.cache_clear()
            plan = fonts.plan_fonts(["Shlomo", "SBL Hebrew"], "typst")
        self.assertEqual((plan.names, plan.missing), ({}, []))


class TestPrepare(FakeTools):
    def test_chains_name_the_renamed_faces_and_the_skipped_ones_are_reported(self):
        cfg = {
            "hebrew_fonts": [["SBL Hebrew", None], ["Shlomo", 12.0]],
            "latin_fonts": [["Mplus 1p", None]],
            "styles": {"heading": {"font": ["Mplus 1p Bold", "FreeSerif"]}, "note": {}},
        }
        with patch(
            "opensiddur.exporter.typst.fonts.write_font_directory", return_value=[]
        ) as write:
            out, warnings = fonts.prepare_fonts(cfg, "typst", Path("/nowhere"))
        write.assert_called_once()
        self.assertEqual(
            out["hebrew_fonts"], [["SBL Hebrew", None], ["Shlomo (fontconfig)", 12.0]]
        )
        self.assertEqual(out["latin_fonts"], [["Mplus 1p", None]])
        self.assertEqual(
            out["styles"]["heading"]["font"],
            ["Mplus 1p Bold (fontconfig)", "FreeSerif"],
        )
        self.assertEqual(out["styles"]["note"], {})
        self.assertEqual(
            warnings,
            [
                "typography.fonts.hebrew: Typst cannot find `SBL Hebrew`; "
                "it sets the text in `Shlomo`"
            ],
        )
        self.assertEqual(cfg["hebrew_fonts"][1][0], "Shlomo")  # the input is untouched

    def test_a_chain_of_missing_faces_is_reported(self):
        _, warnings = fonts.prepare_fonts(
            {"hebrew_fonts": [["SBL Hebrew", None]]}, "typst", Path("/nowhere")
        )
        self.assertEqual(
            warnings, ["typography.fonts.hebrew: Typst cannot find any of `SBL Hebrew`"]
        )


def _font(path: Path, family: str, typographic_family: str) -> None:
    """A one-glyph TrueType font whose family names are as given."""
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder([".notdef", "A"])
    fb.setupCharacterMap({ord("A"): "A"})
    pen = TTGlyphPen(None)
    pen.moveTo((0, 0))
    pen.lineTo((0, 500))
    pen.lineTo((500, 0))
    pen.closePath()
    glyph = pen.glyph()
    fb.setupGlyf({".notdef": glyph, "A": glyph})
    fb.setupHorizontalMetrics({".notdef": (500, 0), "A": (500, 0)})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable(
        {
            "familyName": family,
            "styleName": "Regular",
            "typographicFamily": typographic_family,
            "psName": "TestFace-Regular",
        }
    )
    fb.setupOS2()
    fb.setupPost()
    fb.save(str(path))


class TestFontDirectory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.source = self.tmp / "source.ttf"
        _font(self.source, "Test Face Light", "Test Family")

    def _plan(self, alias="Test Face Light (fontconfig)"):
        return fonts.FontPlan(
            names={"Test Face Light": alias}, copies=[(str(self.source), 0, alias)]
        )

    def test_a_copy_carries_only_the_alias_as_its_family(self):
        plan = self._plan()
        warnings = fonts.write_font_directory(plan, self.tmp / "fonts")
        self.assertEqual(warnings, [])
        (copy,) = (self.tmp / "fonts").iterdir()
        names = {(r.nameID, str(r)) for r in TTFont(copy)["name"].names}
        self.assertIn((1, "Test Face Light (fontconfig)"), names)
        self.assertIn(
            (6, "TestFace-Regular"), names
        )  # the PDF's name is the font's own
        self.assertFalse({n for n, _ in names} & {16, 17, 21, 22})
        self.assertEqual(
            plan.names, {"Test Face Light": "Test Face Light (fontconfig)"}
        )

    def test_a_face_that_cannot_be_read_is_not_mapped(self):
        plan = fonts.FontPlan(
            names={"Gone": "Gone (fontconfig)"},
            copies=[(str(self.tmp / "gone.ttf"), 0, "Gone (fontconfig)")],
        )
        warnings = fonts.write_font_directory(plan, self.tmp / "fonts")
        self.assertEqual(len(warnings), 1)
        self.assertEqual(plan.names, {})

    @unittest.skipIf(shutil.which(build.typst_command()) is None, "requires typst")
    def test_typst_finds_the_copy_by_its_alias(self):
        fonts.write_font_directory(self._plan(), self.tmp / "fonts")
        with build.font_paths([self.tmp / "fonts"]):
            listed = build.run(["fonts", "--ignore-system-fonts"]).stdout
        self.assertIn("Test Face Light (fontconfig)", listed.splitlines())


class TestFontPaths(unittest.TestCase):
    def test_typst_runs_inside_the_block_search_the_font_directories(self):
        with patch("opensiddur.exporter.typst.build.subprocess.run") as run:
            with build.font_paths([Path("/a"), Path("/b")]):
                build.run(["fonts"])
            build.run(["fonts"])
        inside, outside = run.call_args_list
        self.assertEqual(
            inside.kwargs["env"]["TYPST_FONT_PATHS"], os.pathsep.join(["/a", "/b"])
        )
        self.assertNotIn("env", outside.kwargs)


if __name__ == "__main__":
    unittest.main()
