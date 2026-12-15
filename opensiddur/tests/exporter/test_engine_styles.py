"""typography.styles and the markers' settings do what they say, in every PDF engine.

Each test changes one role from its default and measures the PDF: a size changes the
height of the role's words, an alignment where its line starts, a hidden marker leaves
nothing printed, a marker's text is the text printed.
"""

import unittest
from unittest.mock import patch

from opensiddur.exporter import typography
from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)
from opensiddur.tests.exporter.registry_helpers import unchecked_registry

_BODY = words_text("w", 80)
_HEADED = document(
    '<tei:div><tei:head p:heading-level="1">Headword</tei:head>'
    f"<tei:p>{_BODY}</tei:p></tei:div>"
)
_HIGHLIGHTED = document(
    f'<tei:div><tei:p>{_BODY} <tei:hi rend="large">Bigword</tei:hi> {_BODY}</tei:p></tei:div>'
)
_VERSES = document(
    '<tei:div type="book"><tei:p><tei:milestone unit="chapter" n="7"/>'
    '<tei:milestone unit="verse" n="1"/>Alpha beta gamma. '
    '<tei:milestone unit="verse" n="2"/>Delta epsilon zeta.</tei:p></tei:div>'
)

_CONDITION = (
    '<j:conditional xml:id="{id}" type="marked"><j:any><tei:fs type="opensiddur:x">'
    '<tei:f name="y"><tei:string>z</tei:string></tei:f></tei:fs></j:any></j:conditional>'
)
_INLINE_CONDITION = document(
    "<tei:div><tei:p>Alpha beta "
    + _CONDITION.format(id="c1")
    + 'gamma delta<j:endConditional target="#c1"/> epsilon.</tei:p></tei:div>'
)


def _one(words, text):
    return next(w for w in words if w.text == text)


def _heading(words):
    # The heading itself, not the running head above it that repeats its title.
    return max((w for w in words if w.text == "Headword"), key=lambda w: w.y1)


def _body_height(words):
    return _one(words, "w10").height


class TestHeadingStyle(EngineTestCase):
    def test_heading_size_follows_its_style(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                default = self.render(_HEADED, None, engine)
                small = self.render(
                    _HEADED,
                    {"styles": {"heading1": {"size": "small", "align": "center"}}},
                    engine,
                )
                self.assertGreater(
                    _heading(default).height, _body_height(default) * 1.3
                )
                self.assertLess(_heading(small).height, _body_height(small) * 0.97)

    def test_heading_alignment_follows_its_style(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                default = self.render(_HEADED, None, engine)
                left = self.render(
                    _HEADED,
                    {"styles": {"heading1": {"size": "xx-large", "align": "left"}}},
                    engine,
                )
                margin = _one(default, "w0").x0
                self.assertGreater(_heading(default).x0, margin + 50)
                self.assertAlmostEqual(_heading(left).x0, margin, delta=2)


class TestHighlightStyle(EngineTestCase):
    def test_large_highlight_size_follows_its_style(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                default = self.render(_HIGHLIGHTED, None, engine)
                small = self.render(
                    _HIGHLIGHTED,
                    {"styles": {"highlight_large": {"size": "x-small"}}},
                    engine,
                )
                self.assertGreater(
                    _one(default, "Bigword").height, _body_height(default) * 1.15
                )
                self.assertLess(
                    _one(small, "Bigword").height, _body_height(small) * 0.9
                )


class TestStyleFontFamily(EngineTestCase):
    def test_a_role_set_in_a_family_takes_its_normal_size(self):
        # A family's own normal_size: normal-size text in its face is set at that size.
        # The face need not be installed (CI's test job has no fonts): the settings
        # check against fontconfig is switched off, and Typst falls back to its own.
        patcher = patch.object(
            typography, "_installed_font_families", return_value=None
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        for engine in self.engines():
            for normal, ratio in ((10.95, 1.0), (16.4, 16.4 / 10.95)):
                with self.subTest(engine=engine, normal_size=normal):
                    words = self.render(
                        _HIGHLIGHTED,
                        {
                            "fonts": {
                                "display": [
                                    {"name": "Linux Libertine O", "normal_size": normal}
                                ]
                            },
                            "styles": {
                                "highlight_large": {"font": "display", "size": "normal"}
                            },
                        },
                        engine,
                    )
                    self.assertAlmostEqual(
                        _one(words, "Bigword").height / _body_height(words),
                        ratio,
                        delta=0.06,
                    )


class TestVerseAndChapterNumbers(EngineTestCase):
    def test_hidden_numbers_print_nothing(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                shown = [w.text for w in self.render(_VERSES, None, engine)]
                hidden = [
                    w.text
                    for w in self.render(
                        _VERSES,
                        {
                            "markers": {
                                "verse_numbers": "hidden",
                                "chapter_numbers": "hidden",
                            }
                        },
                        engine,
                    )
                ]
                self.assertTrue(
                    any("7" in t for t in shown) and any("2" in t for t in shown)
                )
                self.assertFalse(any("7" in t or "2" in t for t in hidden), hidden)


class TestConditionalMarkers(EngineTestCase):
    def test_inline_markers_are_the_settings_text(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                with unchecked_registry():
                    default = " ".join(
                        w.text for w in self.render(_INLINE_CONDITION, None, engine)
                    )
                    braces = " ".join(
                        w.text
                        for w in self.render(
                            _INLINE_CONDITION,
                            {
                                "markers": {
                                    "conditional": {
                                        "inline_open": "{",
                                        "inline_close": "}",
                                    }
                                }
                            },
                            engine,
                        )
                    )
                self.assertIn("[gamma delta]", default)
                self.assertIn("{gamma delta}", braces)


if __name__ == "__main__":
    unittest.main()
