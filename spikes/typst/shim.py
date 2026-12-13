"""Run the repository's LuaLaTeX rendering tests against Typst (opensiddur-processor#86 spike).

The geometry tests build a TeX file from synthetic TEI (``transform`` or
``transform_xml_to_tex``) and run ``lualatex`` on it. ``install(module)`` replaces both in a
test module: the "TeX" written is the TEI and its typography, and the "lualatex" run converts
that with ``emit.py`` and typesets it with ``build.py``. A test that edits the TeX itself, or
writes its own TeX body, cannot run this way and is reported as such.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

from build import build_book as build
from emit import convert

MARK = "%TYPST-SHIM\n"


def _em(length) -> float | None:
    m = re.fullmatch(r"([\d.]+)em", str(length).strip())
    return float(m.group(1)) if m else None


# The book class's 11pt sizes, as a fraction of \\normalsize (10.95pt).
_SIZE_EM = {
    "xxx-small": 6 / 10.95,
    "xx-small": 8 / 10.95,
    "x-small": 9 / 10.95,
    "small": 10 / 10.95,
    "normal": 1.0,
    "large": 12 / 10.95,
    "x-large": 14.4 / 10.95,
    "xx-large": 17.28 / 10.95,
    "xxx-large": 20.74 / 10.95,
    "xxxx-large": 24.88 / 10.95,
}
TITLE_ROLES = (
    "title_main",
    "title_sub",
    "title_alt",
    "byline",
    "edition",
    "imprint",
    "epigraph",
    "imprimatur",
    "title_page_block",
)


def _len_em(v) -> float:
    """A TeX length in em (1ex taken as 0.43em); 0 when it is unset or unreadable."""
    m = re.fullmatch(r"([\d.]+)(em|ex|pt)", str(v or "").strip())
    if not m:
        return 0.0
    n = float(m.group(1))
    return n * {"em": 1, "ex": 0.43, "pt": 1 / 10.95}[m.group(2)]


def title_styles(t) -> dict:
    out = {}
    for role in TITLE_ROLES:
        st = getattr(t.styles, role)
        val = lambda x: getattr(x, "value", x)  # noqa: E731
        out[role] = {
            "size": _SIZE_EM.get(str(val(st.size)), 1.0)
            if st.size is not None
            else 1.0,
            "bold": str(val(st.weight)) == "bold",
            "italic": str(val(st.style)) == "italic",
            "before": _len_em(st.space_before),
            "after": _len_em(st.space_after),
        }
    return out


def cfg_from_typography(t) -> dict:
    """The settings osd.typ reads, from a TypographyConfig."""
    if t is None:
        from opensiddur.exporter.typography import TypographyConfig

        t = TypographyConfig()
    cfg: dict = {
        "layout": t.parallel.layout.value,
        "binding": t.page.binding.value if t.page.sides.value == "two" else "left",
        "par_spacing_em": _em(t.paragraphs.spacing),
        "hebrew_fonts": [[f.name, f.normal_size] for f in t.fonts["hebrew"].entries],
        "latin_fonts": [[f.name, f.normal_size] for f in t.fonts["latin"].entries],
        "ln_margin": t.line_numbers.margin.value,
        "toc_enabled": t.table_of_contents.enabled,
        "toc_depth": t.table_of_contents.depth,
        "il_line_numbers": t.parallel.interleaved.line_numbers.value,
        "il_indent_em": _em(t.parallel.interleaved.translation_indent),
        "il_spacing_em": _em(t.parallel.interleaved.spacing),
        "column_width": t.parallel.column_width,
        "ln_first": t.line_numbers.first,
        "ln_increment": t.line_numbers.increment,
        "ln_enabled": t.line_numbers.enabled,
        "scan_links": t.markers.scan_links.placement.value,
        "title_styles": title_styles(t),
        "cond_block": t.markers.conditional.block.value,
        "paper": {
            "letterpaper": "us-letter",
            "a4paper": "a4",
            "a5paper": "a5",
            "legalpaper": "us-legal",
            "b5paper": "iso-b5",
            "executivepaper": "us-executive",
        }.get(t.page.paper.value, "us-letter"),
    }

    def side(s):
        if s is None:
            return None
        out = {}
        for pos in ("left", "center", "right"):
            p = getattr(s, pos)
            if p is None or not p.text:
                continue
            parts = [
                ["code", m] if i % 2 else ["lit", m]
                for i, m in enumerate(re.split(r"\{([a-z0-9-]+)\}", p.text))
                if m
            ]
            out[pos] = {"lang": (p.language or "he"), "parts": parts}
        return out

    for key in ("page_header", "page_footer"):
        rh = getattr(t, key)
        spec = {
            k: side(getattr(rh, k)) for k in ("all", "odd", "even") if getattr(rh, k)
        }
        cfg["header" if key == "page_header" else "footer"] = spec
    return cfg


def _encode(xml: str | bytes, typography) -> str:
    if isinstance(xml, bytes):
        xml = xml.decode("utf-8")
    return MARK + json.dumps(
        {"xml": xml, "cfg": cfg_from_typography(_config(typography))}
    )


def _config(typography):
    from opensiddur.exporter.typography import TypographyConfig

    if typography is None or isinstance(typography, TypographyConfig):
        return typography
    return TypographyConfig.model_validate(typography)


def fake_transform(xml, typography=None, **params):
    if "layout" in params and typography is None:
        typography = {"parallel": {"layout": params["layout"]}}
    return _encode(xml, typography)


def fake_transform_xml_to_tex(
    input_file,
    xslt_file=None,
    output_file=None,
    settings_file=None,
    typography=None,
    project_directory=None,
    distribution=None,
):
    tex = _encode(Path(input_file).read_text(), typography)
    if output_file:
        Path(output_file).write_text(tex)
    return tex


_real_run = subprocess.run


def fake_run(args, *a, cwd=None, **kw):
    if not args or args[0] not in ("lualatex", "bibtex", "biber"):
        return _real_run(args, *a, cwd=cwd, **kw)
    empty = "" if (kw.get("text") or kw.get("encoding")) else b""
    done = SimpleNamespace(returncode=0, stdout=empty, stderr=empty)
    if args[0] != "lualatex":
        return done
    tex = Path(cwd or ".") / args[-1]
    if not tex.suffix:
        tex = tex.with_suffix(".tex")
    src = tex.read_text()
    if not src.startswith(MARK):
        raise NotPortable("the test writes or edits TeX itself")
    pdf = tex.with_suffix(".pdf")
    if pdf.exists() and pdf.stat().st_mtime >= tex.stat().st_mtime:
        return done  # later "passes"
    if "\\begin{document}" in src or "\\documentclass" in src:
        raise NotPortable("the test splices its own TeX into the stylesheet's output")
    try:
        job = json.loads(src[len(MARK) :])
    except json.JSONDecodeError as e:
        raise NotPortable(
            "the test splices its own TeX into the stylesheet's output"
        ) from e
    for ext in (".log", ".aux"):  # tests read these for TeX's own warnings
        tex.with_suffix(ext).write_text("")
    with tempfile.TemporaryDirectory() as tmp:
        xml = Path(tmp) / "in.xml"
        xml.write_text(job["xml"])
        units, meta = convert(
            str(xml),
            job["cfg"].get("layout", "pairs"),
            job["cfg"].get("cond_block", "rule"),
        )
        build(
            units,
            {"title": meta["title"], "front": meta["front"], **job["cfg"]},
            Path(tmp) / "work",
            str(pdf),
        )
    return done


class NotPortable(Exception):
    pass


def install(module) -> None:
    if hasattr(module, "transform"):
        module.transform = fake_transform
    if hasattr(module, "transform_xml_to_tex"):
        module.transform_xml_to_tex = fake_transform_xml_to_tex
    module.subprocess = SimpleNamespace(**{**vars(subprocess), "run": fake_run})
    import shutil

    module.shutil = SimpleNamespace(
        **{**vars(shutil), "which": lambda name: f"/usr/bin/{name}"}
    )
