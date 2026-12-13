"""Render a compiled book with the Typst spike, from its settings file."""

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, "spikes/typst")
import shim
from build import build_book
from emit import convert

from opensiddur.exporter.cli_common import load_output_settings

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
cfg = {"title": meta["title"], "front": meta["front"], **cfg}
r = build_book(units, cfg, Path(out).with_suffix(".work"), out, window)
print(
    json.dumps({k: v for k, v in r.items() if k not in ("labels", "toc")}),
    f"total {time.time() - t0:.0f}s",
)
