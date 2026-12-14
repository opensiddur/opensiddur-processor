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

# The book class's 11pt sizes, as a fraction of \normalsize (10.95pt).
SIZE_EM = {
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
    "page.paper",
    "page.sides",
    "page.binding",
    "paragraphs.spacing",
    "paragraphs.line_spacing",
    "notes.anchor",
    "line_numbers.enabled",
    "line_numbers.first",
    "line_numbers.increment",
    "parallel.layout",
    "parallel.column_width",
    "parallel.interleaved.translation_indent",
    "parallel.interleaved.spacing",
    "parallel.interleaved.line_numbers",
    "table_of_contents",
    "markers.scan_links.placement",
    "markers.conditional.block",
    "page_header",
    "page_footer",
    *(
        f"styles.{role}.{attribute}"
        for role in TITLE_ROLES
        for attribute in ("size", "weight", "style", "space_before", "space_after")
    ),
)


def _value(v):
    return getattr(v, "value", v)


def _em(length) -> float | None:
    m = re.fullmatch(r"([\d.]+)em", str(length).strip())
    return float(m.group(1)) if m else None


def _len_em(v) -> float:
    """A TeX length in em (1ex taken as 0.43em); 0 when it is unset or unreadable."""
    m = re.fullmatch(r"([\d.]+)(em|ex|pt)", str(v or "").strip())
    if not m:
        return 0.0
    n = float(m.group(1))
    return n * {"em": 1, "ex": 0.43, "pt": 1 / 10.95}[m.group(2)]


def title_styles(t: TypographyConfig) -> dict:
    out = {}
    for role in TITLE_ROLES:
        st = getattr(t.styles, role)
        out[role] = {
            "size": SIZE_EM.get(str(_value(st.size)), 1.0)
            if st.size is not None
            else 1.0,
            "bold": str(_value(st.weight)) == "bold",
            "italic": str(_value(st.style)) == "italic",
            "before": _len_em(st.space_before),
            "after": _len_em(st.space_after),
        }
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
        "scan_links": t.markers.scan_links.placement.value,
        "title_styles": title_styles(t),
        "cond_block": t.markers.conditional.block.value,
        "paper": PAPER.get(t.page.paper.value, "us-letter"),
    }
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
