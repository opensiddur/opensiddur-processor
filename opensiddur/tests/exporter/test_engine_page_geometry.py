"""The page's size and margins follow `typography.page`, in every PDF engine.

The text block is measured from where a long justified paragraph's words fall on a recto
(page 1) and a verso (page 2), and compared with ``typst.config.page_geometry``, which
reproduces what the book class and ``geometry`` make of the same settings.
"""

import unittest

from opensiddur.exporter.typography import TypographyConfig
from opensiddur.exporter.typst.config import page_geometry
from opensiddur.tests.exporter.engine_helpers import (
    EngineTestCase,
    document,
    words_text,
)

_LONG = document(f"<tei:div><tei:p>{words_text('w', 1400)}</tei:p></tei:div>")

_CASES = {
    "the class's default": {},
    "a5 paper with an inner margin": {
        "page": {"paper": "a5paper", "margins": {"inner": "1in"}}
    },
    "one-sided": {"page": {"sides": "one"}},
    "bound at the left": {"page": {"binding": "left"}},
    "a binding offset": {"page": {"margins": {"binding_offset": "0.5in"}}},
    "custom paper": {"page": {"paper": "custom", "width": "6in", "height": "9in"}},
}


class TestPageGeometry(EngineTestCase):
    def test_the_text_block_is_where_the_settings_put_it(self):
        for engine in self.engines():
            for name, typography in _CASES.items():
                with self.subTest(engine=engine, case=name):
                    geometry = page_geometry(
                        TypographyConfig.model_validate(typography)
                    )
                    m = geometry["margins"]
                    page = typography.get("page", {})
                    one_sided = page.get("sides") == "one"
                    bound_right = page.get("binding", "right") == "right"
                    words = self.render(_LONG, typography, engine)
                    for number in (1, 2):
                        ws = [
                            w
                            for w in words
                            if w.page == number and w.text.startswith("w")
                        ]
                        left = min(w.x0 for w in ws)
                        right = max(w.x1 for w in ws)
                        recto = number % 2 == 1
                        if one_sided:
                            expected = m["inside"]
                        elif recto == bound_right:
                            # The binding is at this page's right: its left margin is
                            # the outer one.
                            expected = m["outside"]
                        else:
                            expected = m["inside"]
                        self.assertAlmostEqual(left, expected, delta=0.5)
                        text_width = geometry["width"] - m["inside"] - m["outside"]
                        self.assertAlmostEqual(right - left, text_width, delta=0.5)
                        # Nothing below the bottom margin but descenders.
                        self.assertLess(
                            max(w.y1 for w in ws), geometry["height"] - m["bottom"] + 6
                        )


if __name__ == "__main__":
    unittest.main()
