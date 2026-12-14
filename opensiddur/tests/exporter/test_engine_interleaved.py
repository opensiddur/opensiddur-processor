"""The interleaved layout, in every PDF engine: each translation block follows its
original, indented on both sides; a translation block with no original is indented the
same way, since it is still the translation.

Every word names its block and side: ``L1w7`` is the eighth word of block 1's original.
"""

import unittest

from opensiddur.tests.exporter.engine_helpers import EngineTestCase, words_text


def _block(left: str, right: str) -> str:
    return f"""
    <p:parallel column-order="primary_first">
      <p:parallelItem role="primary" xml:lang="en">{left}</p:parallelItem>
      <p:parallelItem role="parallel" xml:lang="en">{right}</p:parallelItem>
    </p:parallel>"""


def _alone(right: str) -> str:
    return f"""
    <p:parallel column-order="primary_first">
      <p:parallelItem role="parallel" xml:lang="en">{right}</p:parallelItem>
    </p:parallel>"""


def _p(prefix: str) -> str:
    return f"<tei:p>{words_text(prefix, 60)}</tei:p>"


_DOCUMENT = f"""<?xml version="1.0" encoding="UTF-8"?>
<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0"
         xmlns:p="http://jewishliturgy.org/ns/processing" xml:lang="en">
  <tei:teiHeader><tei:fileDesc><tei:titleStmt><tei:title>Test book</tei:title>
  </tei:titleStmt></tei:fileDesc></tei:teiHeader>
  <tei:text><tei:body>
    {_block(_p("L1w"), _p("R1w"))}
    {_block(_p("L1x"), _p("R1x"))}
    {_alone(_p("R2w"))}
    {_block(_p("L3w"), _p("R3w"))}
  </tei:body></tei:text>
</tei:TEI>"""


class TestInterleaved(EngineTestCase):
    def test_translations_are_indented_paired_or_not(self):
        for engine in self.engines():
            with self.subTest(engine=engine):
                words = self.render(
                    _DOCUMENT, {"parallel": {"layout": "interleaved"}}, engine
                )

                def left_edge(prefix, words=words):
                    return min(w.x0 for w in words if w.text.startswith(prefix))

                def right_edge(prefix, words=words):
                    return max(w.x1 for w in words if w.text.startswith(prefix))

                margin = left_edge("L1w")
                for prefix in ("R1w", "R2w", "R3w"):
                    with self.subTest(block=prefix):
                        self.assertGreater(left_edge(prefix), margin + 5)
                        self.assertAlmostEqual(
                            left_edge(prefix), left_edge("R1w"), delta=1
                        )
                        self.assertLess(right_edge(prefix), right_edge("L1w") - 5)
                order = [w.text[:2] for w in words if w.text[:1] in "LR"]
                self.assertEqual(
                    [k for i, k in enumerate(order) if i == 0 or order[i - 1] != k],
                    ["L1", "R1", "L1", "R1", "R2", "L3", "R3"],
                )


if __name__ == "__main__":
    unittest.main()
