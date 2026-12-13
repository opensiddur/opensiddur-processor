"""Render a compiled book with the Typst spike, from its settings file."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "spikes/typst")
import shim
from build import build_book
from emit import convert

from opensiddur.exporter import notices
from opensiddur.exporter.cli_common import load_output_settings
from opensiddur.exporter.metadata import build_colophon


def source_line(src) -> str:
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


def book_matter(s, settings, xml) -> dict:
    """What LuaLaTeX sets around the text: the distribution notice on the title page's
    verso, the metadata appendix (licences, credits, sources) and the back notice."""
    notice = notices.distribution_notice(s.distribution)
    logo = notices.resolve_logo(notice, Path(settings)) if notice else None
    col = build_colophon(Path(xml), Path("opensiddur-projects/project").resolve())
    return {
        "dist_notice": None
        if notice is None
        else {
            "text": list(notice.text),
            "logo": str(logo) if logo else None,
            "logo_width": notice.logo_width,
            "position": notice.position,
        },
        "back_notice": notices.back_notice_items(s.distribution, "print"),
        "colophon": {
            "licenses": [[x.name, x.url] for x in col.licenses],
            "credits": [
                [
                    r.heading,
                    [
                        [g.namespace, [c.name_text for c in g.credits]]
                        for g in r.namespaces
                    ],
                ]
                for r in col.credits
            ],
            "sources": [source_line(x) for x in col.sources],
        },
    }


xml, settings, out, layout, window = (
    sys.argv[1],
    sys.argv[2],
    sys.argv[3],
    sys.argv[4],
    int(sys.argv[5]),
)
s = load_output_settings(Path(settings), resolve_fonts=False)
t = s.typography
if layout != "-":
    t = t.model_copy(
        update={
            "parallel": t.parallel.model_copy(
                update={"layout": type(t.parallel.layout)(layout)}
            )
        }
    )
cfg = shim.cfg_from_typography(t)
t0 = time.time()
units, meta = convert(xml, cfg["layout"], cfg["cond_block"])
cfg = {
    "title": meta["title"],
    "front": meta["front"],
    **cfg,
    **book_matter(s, settings, xml),
}
r = build_book(units, cfg, Path(out).with_suffix(".work"), out, window)
print(
    json.dumps({k: v for k, v in r.items() if k not in ("labels", "toc")}),
    f"total {time.time() - t0:.0f}s",
)
