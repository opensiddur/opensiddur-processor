"""The settings ``osd.typ`` reads, made from a settings file, and the settings it cannot honour.

``osd.typ`` takes its settings as one JSON object (``--input cfg=...``). ``layout_config``
makes it from a `TypographyConfig`; ``book_matter`` adds what LuaLaTeX sets around the text
(the distribution notice, the metadata appendix and the back notice). ``unsupported_settings``
lists the typography settings a book sets that the Typst engine does not do yet: the PDF is
built without them, with a warning for each.
"""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import BaseModel

from opensiddur.exporter import notices
from opensiddur.exporter.metadata import build_colophon
from opensiddur.exporter.settings import DistributionSettings
from opensiddur.exporter.typography import TypographyConfig

#: The named sizes, smallest first, each pinned to one of the book class's size commands
#: (\tiny ... \Huge), as typography_tex does.
NAMED_SIZES = (
    "xxx-small",
    "xx-small",
    "x-small",
    "small",
    "normal",
    "large",
    "x-large",
    "xx-large",
    "xxx-large",
    "xxxx-large",
)
#: The book class's sizes (TeX points) for each base font size, in NAMED_SIZES order, and
#: its \baselineskip at \normalsize.
CLASS_SIZES = {
    "10pt": (5, 7, 8, 9, 10, 12, 14.4, 17.28, 20.74, 24.88),
    "11pt": (6, 8, 9, 10, 10.95, 12, 14.4, 17.28, 20.74, 24.88),
    "12pt": (6, 8, 10, 10.95, 12, 14.4, 17.28, 20.74, 24.88, 24.88),
}
CLASS_BASELINE = {"10pt": 12.0, "11pt": 13.6, "12pt": 14.5}

#: TeX points per PDF (big) point.
TEX_PT = 72.27 / 72


def size_em(base_font_size: str) -> dict[str, float]:
    """Each named size as a fraction of \normalsize, for a base font size."""
    sizes = CLASS_SIZES[base_font_size]
    normal = sizes[NAMED_SIZES.index("normal")]
    return {name: size / normal for name, size in zip(NAMED_SIZES, sizes)}


#: Paper sizes, width by height, in inches.
PAPER_IN = {
    "letterpaper": (8.5, 11),
    "a4paper": (210 / 25.4, 297 / 25.4),
    "a5paper": (148 / 25.4, 210 / 25.4),
    "legalpaper": (8.5, 14),
    "b5paper": (176 / 25.4, 250 / 25.4),
    "executivepaper": (7.25, 10.5),
}

#: The title page's roles, each styled by ``typography.styles.<role>``.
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

PAPER = {
    "letterpaper": "us-letter",
    "a4paper": "a4",
    "a5paper": "a5",
    "legalpaper": "us-legal",
    "b5paper": "iso-b5",
    "executivepaper": "us-executive",
}

#: The typography settings the Typst engine honours, as dotted paths; a path covers
#: everything under it. Any other setting a book changes from its default is reported.
SUPPORTED = (
    "fonts.hebrew",
    "fonts.latin",
    "page",
    "paragraphs.spacing",
    "paragraphs.indent",
    "paragraphs.alignment",
    "paragraphs.line_spacing",
    "notes",
    "line_numbers",
    "lists",
    "headings",
    "bookmarks",
    "instructions",
    "parallel.layout",
    "parallel.column_width",
    "parallel.interleaved.translation_indent",
    "parallel.interleaved.spacing",
    "parallel.interleaved.line_numbers",
    "table_of_contents",
    "markers.scan_links.placement",
    "markers.conditional",
    "markers.verse_numbers",
    "markers.chapter_numbers",
    "markers.section_separator",
    "page_header",
    "page_footer",
    "styles",
)


def _value(v):
    return getattr(v, "value", v)


def _em(length) -> float | None:
    m = re.fullmatch(r"([\d.]+)em", str(length).strip())
    return float(m.group(1)) if m else None


def length_bp(length: str, em_bp: float) -> float:
    """A length in PDF points; em and ex are the base font's (1ex taken as 0.43em)."""
    m = re.fullmatch(
        r"(-?(?:\d+(?:\.\d+)?|\.\d+))(pt|bp|mm|cm|in|pc|em|ex)", length.strip()
    )
    if not m:
        raise ValueError(f"not a length: {length!r}")
    n, unit = float(m.group(1)), m.group(2)
    return (
        n
        * {
            "pt": 1 / TEX_PT,
            "bp": 1.0,
            "mm": 72 / 25.4,
            "cm": 720 / 25.4,
            "in": 72.0,
            "pc": 12 / TEX_PT,
            "em": em_bp,
            "ex": 0.43 * em_bp,
        }[unit]
    )


def page_geometry(t: TypographyConfig) -> dict:
    """The page's size and margins in PDF points, as the book class with ``geometry`` sets
    them (typography_tex._geometry_section).

    geometry, loaded with no size, makes the text block 70% of the paper (less any binding
    offset) each way, and splits what is left 2:3 between the inner and outer margins (1:1
    on a one-sided book) and 2:3 between top and bottom. A margin the settings give is used
    as it is; when only one of a pair is given, the other keeps the share it would have had
    (measured against LuaLaTeX 1.x with geometry 5.9), and the text block takes the rest.
    """
    page = t.page
    em = CLASS_SIZES[page.base_font_size.value][NAMED_SIZES.index("normal")] / TEX_PT
    if page.paper.value == "custom":
        width, height = length_bp(page.width, em), length_bp(page.height, em)
    else:
        w_in, h_in = PAPER_IN[page.paper.value]
        width, height = w_in * 72, h_in * 72
    if page.orientation.value == "landscape":
        width, height = height, width
    m = page.margins

    def given(v):
        return None if v is None else length_bp(v, em)

    offset = given(m.binding_offset) or 0.0
    two = page.sides.value == "two"
    near_share = 0.4 if two else 0.5

    inner, outer = given(m.inner), given(m.outer)
    usable = width - offset
    if inner is None and outer is None:
        inner, outer = near_share * 0.3 * usable, (1 - near_share) * 0.3 * usable
    elif inner is None:
        inner = near_share * 0.3 * usable
    elif outer is None:
        outer = near_share * 0.3 * usable
    top, bottom = given(m.top), given(m.bottom)
    if top is None and bottom is None:
        top, bottom = 0.4 * 0.3 * height, 0.6 * 0.3 * height
    elif top is None:
        top = 0.4 * 0.3 * height
    elif bottom is None:
        bottom = 0.4 * 0.3 * height
    return {
        "width": round(width, 3),
        "height": round(height, 3),
        "margins": {
            "top": round(top, 3),
            "bottom": round(bottom, 3),
            "inside": round(inner + offset, 3),
            "outside": round(outer, 3),
        },
    }


def role_styles(t: TypographyConfig) -> dict:
    """Every ``typography.styles.<role>``, as osd.typ's ``styled`` reads it.

    Only what a role sets is given; a role that sets nothing keeps the look of the text
    around it. A named size is a fraction of the normal size (the book class's size
    commands for page.base_font_size); an absolute size and the vertical spaces are PDF
    points. A font names a family of ``typography.fonts``, given as its face chain.
    """
    base = t.page.base_font_size.value
    sizes = size_em(base)
    em_bp = CLASS_SIZES[base][NAMED_SIZES.index("normal")] / TEX_PT
    out = {}
    for role in type(t.styles).model_fields:
        st = getattr(t.styles, role)
        d: dict = {}
        if st.font is not None:
            family = t.fonts.get(st.font)
            d["font"] = family.names if family is not None else [st.font]
        if st.size is not None:
            size = str(_value(st.size))
            if size in sizes:
                d["size_em"] = sizes[size]
            else:
                d["size_pt"] = round(length_bp(size, em_bp), 3)
        if st.weight is not None:
            d["weight"] = "bold" if str(_value(st.weight)) == "bold" else "regular"
        if st.style is not None:
            d["style"] = str(_value(st.style))
        if st.variant is not None:
            d["smallcaps"] = str(_value(st.variant)) == "small-caps"
        if st.align is not None:
            d["align"] = str(_value(st.align))
        for key in ("space_before", "space_after"):
            v = getattr(st, key)
            if v is not None:
                d[key] = round(length_bp(str(v), em_bp), 3)
        out[role] = d
    return out


def _running_head_side(s):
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


def layout_config(t: TypographyConfig | None) -> dict:
    """The settings osd.typ reads, from a TypographyConfig."""
    if t is None:
        t = TypographyConfig()
    cfg: dict = {
        "layout": t.parallel.layout.value,
        "binding": t.page.binding.value if t.page.sides.value == "two" else "left",
        "par_spacing_em": _em(t.paragraphs.spacing),
        "line_spacing": t.paragraphs.line_spacing,
        "note_anchor": t.notes.anchor.value,
        "note_placement": t.notes.placement.value,
        "note_mark_series": t.notes.mark.value,
        "hebrew_fonts": [[f.name, f.normal_size] for f in t.fonts["hebrew"].entries],
        "latin_fonts": [[f.name, f.normal_size] for f in t.fonts["latin"].entries],
        "toc_enabled": t.table_of_contents.enabled,
        "toc_depth": t.table_of_contents.depth,
        "il_line_numbers": t.parallel.interleaved.line_numbers.value,
        "il_indent_em": _em(t.parallel.interleaved.translation_indent),
        "il_spacing_em": _em(t.parallel.interleaved.spacing),
        "column_width": t.parallel.column_width,
        "ln_first": t.line_numbers.first,
        "ln_increment": t.line_numbers.increment,
        "ln_enabled": t.line_numbers.enabled,
        "ln_unit": t.line_numbers.unit.value,
        "ln_margin": t.line_numbers.margin.value,
        "ln_numerals": t.line_numbers.numerals.value,
        "scan_links": t.markers.scan_links.placement.value,
        "styles": role_styles(t),
        "verse_numbers": t.markers.verse_numbers.value == "shown",
        "chapter_numbers": t.markers.chapter_numbers.value == "shown",
        "section_separator": t.markers.section_separator,
        "cond_block": t.markers.conditional.block.value,
        "cond_open": t.markers.conditional.inline_open,
        "cond_close": t.markers.conditional.inline_close,
        "cond_rule_width": float(str(t.markers.conditional.rule_width).rstrip("%")),
        "cond_rule_thickness": round(
            length_bp(str(t.markers.conditional.rule_thickness), 10.95 / TEX_PT), 3
        ),
        "paper": PAPER.get(t.page.paper.value, "us-letter"),
    }
    geometry = page_geometry(t)
    base = t.page.base_font_size.value
    normal = CLASS_SIZES[base][NAMED_SIZES.index("normal")]
    cfg.update(
        {
            "page_size": [geometry["width"], geometry["height"]],
            "margins_pt": geometry["margins"],
            "base_size": round(normal / TEX_PT, 3),
            "baseline_em": CLASS_BASELINE[base] / normal,
            "size_em": size_em(base),
            "one_sided": t.page.sides.value == "one",
            "list_indent_pt": round(
                length_bp(str(t.lists.item_indent), normal / TEX_PT), 3
            ),
            "ln_separation_pt": round(
                length_bp(str(t.line_numbers.separation), normal / TEX_PT), 3
            ),
            "par_indent_pt": round(
                length_bp(str(t.paragraphs.indent), normal / TEX_PT), 3
            ),
            "par_align": t.paragraphs.alignment.value,
        }
    )
    for key in ("page_header", "page_footer"):
        rh = getattr(t, key)
        spec = {
            k: _running_head_side(getattr(rh, k))
            for k in ("all", "odd", "even")
            if getattr(rh, k)
        }
        cfg["header" if key == "page_header" else "footer"] = spec
    return cfg


def _leaves(value, path: str = ""):
    """(dotted path, value) for every setting under ``value``."""
    if isinstance(value, BaseModel):
        for name in type(value).model_fields:
            yield from _leaves(getattr(value, name), f"{path}.{name}" if path else name)
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from _leaves(v, f"{path}.{k}" if path else str(k))
    else:
        yield path, value


def _covered(path: str) -> bool:
    return any(path == s or path.startswith(s + ".") for s in SUPPORTED)


def unsupported_settings(t: TypographyConfig | None) -> list[str]:
    """The typography settings a book sets, away from their defaults, that the Typst engine
    does not honour, as their dotted paths (``from_`` written as the file writes it)."""
    if t is None:
        return []
    defaults = dict(_leaves(TypographyConfig()))
    out = []
    for path, value in _leaves(t):
        if _covered(path):
            continue
        if path in defaults and defaults[path] == value:
            continue
        out.append(path.replace("from_", "from").replace("if_", "if"))
    return out


def _source_line(src) -> str:
    who = ", ".join(src.authors or src.editors or src.translators)
    parts = [
        who,
        src.title + (f": {src.subtitle}" if src.subtitle else ""),
        src.edition,
        ", ".join(src.address),
        src.publisher or src.distributor,
        src.date,
        src.url,
    ]
    return ". ".join(x for x in parts if x)


def book_matter(
    distribution: DistributionSettings,
    settings_file: Path | None,
    compiled: Path,
    project_directory: Path,
) -> dict:
    """What LuaLaTeX sets around the text: the distribution notice on the title page's
    verso, the metadata appendix (licences, credits, sources) and the back notice."""
    notice = notices.distribution_notice(distribution)
    logo = notices.resolve_logo(notice, settings_file) if notice else None
    colophon = build_colophon(compiled, project_directory)
    return {
        "dist_notice": None
        if notice is None
        else {
            "text": list(notice.text),
            "logo": str(logo) if logo else None,
            "logo_width": notice.logo_width,
            "position": notice.position,
        },
        "back_notice": notices.back_notice_items(distribution, "print"),
        "colophon": {
            "licenses": [[x.name, x.url] for x in colophon.licenses],
            "credits": [
                [
                    r.heading,
                    [
                        [g.namespace, [c.name_text for c in g.credits]]
                        for g in r.namespaces
                    ],
                ]
                for r in colophon.credits
            ],
            "sources": [_source_line(x) for x in colophon.sources],
        },
    }
