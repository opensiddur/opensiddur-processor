"""Configured font chains also supply glyphs absent from the primary face."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from opensiddur.exporter import typography
from opensiddur.exporter.tex.typography_tex import _font_declaration, _fonts_section
from opensiddur.exporter.typography import TypographyConfig


class TestGlyphFallback(unittest.TestCase):
    def test_single_face_has_no_fallback_feature(self):
        self.assertEqual(
            _font_declaration(r"\setmainfont", "", ["Only"], at_compile_time=True),
            [r"\setmainfont{Only}"],
        )

    def test_tail_faces_are_guarded_ordered_and_lua_escaped(self):
        with patch.object(
            typography, "_installed_font_families", return_value=frozenset({"first"})
        ):
            tex = "\n".join(
                _font_declaration(
                    r"\setmainfont", "", ["First", 'A "quoted" face', "Last"]
                )
            )
        self.assertIn(r'\IfFontExistsTF{A "quoted" face}', tex)
        self.assertIn(r'\luaescapestring{A "quoted" face}', tex)
        self.assertLess(
            tex.index("name:\\luaescapestring{A"),
            tex.index("name:\\luaescapestring{Last}"),
        )
        self.assertIn("RawFeature={fallback=osfallback", tex)
        self.assertRegex(tex, r"\\setmainfont\[.*\]\{First\}")

    @unittest.skipUnless(shutil.which("lualatex"), "LuaLaTeX is unavailable")
    def test_real_missing_glyph_uses_tail_and_keeps_hebrew_primary(self):
        installed = typography._installed_font_families() or set()
        if not {"frank ruehl clm", "freeserif"}.issubset(installed):
            self.skipTest("Proof requires Frank Ruehl CLM and FreeSerif")
        for deferred in (False, True):
            with (
                self.subTest(deferred=deferred),
                tempfile.TemporaryDirectory() as folder,
            ):
                root = Path(folder)
                config = TypographyConfig.model_validate(
                    {
                        "fonts": {
                            "hebrew": [
                                "Frank Ruehl CLM",
                                "Unavailable Fallback Face",
                                "FreeSerif",
                            ]
                        }
                    }
                )
                with patch.object(
                    typography,
                    "_installed_font_families",
                    return_value=None if deferred else frozenset(installed),
                ):
                    preamble = "\n".join(_fonts_section(config))
                source = (
                    r"\documentclass{article}\usepackage{fontspec}"
                    + preamble
                    + r"""
\begin{document}
\setbox0=\hbox{\hebrewfont אֱיָלוּתֶךָ⁘}
\directlua{for n in node.traverse(tex.box[0].head) do
 if n.id == node.id("glyph") then
 texio.write_nl("GLYPH:" .. n.char .. ":" .. font.getfont(n.font).fullname)
 end end}
\box0
\end{document}
"""
                )
                (root / "proof.tex").write_text(source)
                result = subprocess.run(
                    [
                        "lualatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "proof.tex",
                    ],
                    cwd=root,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    timeout=120,
                    env={
                        **os.environ,
                        "TEXMFVAR": str(root / "cache"),
                        "TEXMFCACHE": str(root / "cache"),
                    },
                )
                self.assertEqual(result.returncode, 0, result.stdout[-6000:])
                glyphs = dict(re.findall(r"GLYPH:(\d+):([^\n\r]+)", result.stdout))
                self.assertIn("FreeSerif", glyphs[str(0x2058)])
                self.assertIn("Frank", glyphs[str(0x05D0)])
                self.assertNotIn("Missing character:", result.stdout)
