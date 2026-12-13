# Typst renderer spike (opensiddur-processor#86)

Throwaway code from the spike: enough to typeset real compiled books with Typst and to
run the LuaLaTeX rendering regression tests against it. Not an exporter.

- `emit.py` — compiled (linear) JLPTEI XML → Typst markup, one unit per heading, block
  or parallel pair.
- `osd.typ` — the layout library: page geometry matching the LuaLaTeX book class,
  running heads, footnotes, `pairs` with a line-number series per column (two passes),
  `interleaved`, and `pages` (facing pages: pairs measured and packed into spreads, each
  side set as its own document so that a block longer than a page flows; the two are
  interleaved by `build.py`).
- `build.py` — typesets the units, whole or in windows cut at page tops with a seam check
  (facing pages: cut where a spread begins), and merges the windows with `pypdf`.
- `shim.py`, `run_regression.py` — run the `lualatex` + `pdftotext -bbox` geometry tests
  with the TeX stage replaced by Typst.

Needs the Typst 0.15.1 CLI (`$TYPST`), pypdf, and the release workflow's fonts.

```bash
uv run python -m opensiddur.exporter.compiler -s <settings.yaml> -o book.xml
TYPST=/path/to/typst uv run python spikes/typst/build.py book.xml book.pdf --window 800 --cfg cfg.json
TYPST=/path/to/typst uv run python spikes/typst/run_regression.py [test_module ...]
```

`cfg.json` holds the settings `osd.typ` reads; `shim.cfg_from_typography` makes it from a
`TypographyConfig`.
