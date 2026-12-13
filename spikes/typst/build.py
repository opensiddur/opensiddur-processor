"""Build a converted book with Typst, whole or in windows (opensiddur-processor#86 spike).

    python spikes/typst/build.py compiled.xml out.pdf [--window 1500] [--units A:B] [--cfg cfg.json]

Each Typst run is the ``typst`` command-line tool ($TYPST, or ``typst`` on the PATH) in a
child process, so the peak memory reported is the largest single run.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

from pypdf import PdfReader, PdfWriter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from emit import Unit, convert  # noqa: E402

TYPST = os.environ.get("TYPST", "typst")
TOP_SLACK = 1.0  # pt: a block "starts the page" if its marker is this close to the top


def write_doc(
    work: Path, name: str, units: list[Unit], first: int, facing: bool = False
) -> Path:
    src = ['#import "osd.typ": *\n#show: setup\n']
    run: list[str] = []

    def flush():
        if run:
            src.append("#facing((\n" + "".join(run) + "))\n")
            run.clear()

    for k, u in enumerate(units):
        i = first + k
        if facing and u.kind == "pair":
            left, right = u.parts
            if u.sticky:
                run.append(f"([{left}], [{right}], true),\n")
            else:
                run.append(f"([#blkpos({i});{left}], [{right}]),\n")
            continue
        if facing and u.kind in ("head", "marker"):
            run.append(f"([#blkpos({i});{u.src.strip()}], []),\n")
            continue
        flush()
        if u.kind == "pair":
            # the marker goes inside the block, so it lands on the page the block starts on
            src.append(u.src.replace("#pair[", f"#pair[#blkpos({i});", 1))
        else:
            src.append(f"#blkpos({i})\n" + u.src)
    flush()
    path = work / f"{name}.typ"
    path.write_text("".join(src))
    return path


def run(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(
        [TYPST, *args], check=True, capture_output=True, text=True, **kw
    )


def inputs(d: dict) -> list[str]:
    return sum((["--input", f"{k}={v}"] for k, v in d.items()), [])


def compile_window(work: Path, name: str, units, first, state, cfg) -> list:
    facing = cfg.get("layout") == "pages"
    doc = write_doc(work, name, units, first, facing)
    base = {
        "cfg": json.dumps(cfg),
        "page": state["page"],
        "fn": state["fn"],
        "carry": json.dumps(state["carry"]),
    }
    root = ["--root", str(work), "--font-path", "/usr/share/fonts"]
    if facing:  # one text per page: native line numbers, one pass
        run(
            [
                "compile",
                *root,
                *inputs({**base, "ln-pass": "final"}),
                str(doc),
                str(work / f"{name}.pdf"),
            ]
        )
        return json.loads(
            run(
                [
                    "query",
                    *root,
                    *inputs({**base, "ln-pass": "final"}),
                    str(doc),
                    "<blk>",
                    "--field",
                    "value",
                ]
            ).stdout
        )
    # Pass 1: the left column numbered natively; record where its numbers and the blocks fell.
    marks = json.loads(
        run(
            [
                "query",
                *root,
                *inputs({**base, "ln-pass": "L"}),
                str(doc),
                "selector(<ln>).or(<blk>)",
                "--field",
                "value",
            ]
        ).stdout
    )
    lines: dict[str, list] = {}
    blocks = []
    for m in marks:
        if len(m) == 4:  # (page, y, x, n): a left-column line number
            lines.setdefault(str(m[0]), []).append([m[1], m[2], m[3]])
        else:  # (i, page, y): a block start
            blocks.append(m)
    (work / f"{name}-ln.json").write_text(json.dumps(lines))
    # Pass 2: the right column numbered natively, the left column's numbers placed.
    run(
        [
            "compile",
            *root,
            *inputs({**base, "ln-pass": "final", "ln-file": f"{name}-ln.json"}),
            str(doc),
            str(work / f"{name}.pdf"),
        ]
    )
    return blocks


def page_text(pdf: Path, p: int) -> str:
    return subprocess.run(
        ["pdftotext", "-f", str(p), "-l", str(p), "-layout", str(pdf), "-"],
        capture_output=True,
        text=True,
    ).stdout


def build(
    units: list[Unit],
    cfg: dict,
    work: Path,
    output: str,
    window: int = 0,
    lookahead: int = 300,
) -> dict:
    """Typeset ``units`` to ``output``, in windows of ``window`` blocks (0: one compile)."""
    t0 = time.time()
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "osd.typ", work / "osd.typ")
    n = len(units)
    window = window or n
    state = {"page": 1, "fn": 0, "carry": {}}
    a0, k, retries, parts = 0, 0, 0, []
    blocks = compile_window(
        work, "w0", units[0 : min(n, window + lookahead)], 0, state, cfg
    )
    while True:
        blank = 1 if state["page"] % 2 == 0 else 0
        end = min(n, a0 + window + lookahead)
        if end == n:
            parts.append((work / f"w{k}.pdf", blank, None))
            break
        cands = [
            (i, p)
            for (i, p, y) in reversed(blocks)
            if a0 < i <= a0 + window and y < cut_top(cfg) + TOP_SLACK
        ]
        for i, p in cands:
            nstate = carry(state, units, a0, i, p, blank)
            nblocks = compile_window(
                work,
                f"w{k + 1}",
                units[i : min(n, i + window + lookahead)],
                i,
                nstate,
                cfg,
            )
            nblank = 1 if nstate["page"] % 2 == 0 else 0
            before = page_text(work / f"w{k}.pdf", p)
            after = page_text(work / f"w{k + 1}.pdf", 1 + nblank)
            if before == after:
                break
            retries += 1
            (work / f"seam-{k}-{retries}.diff").write_text(
                "".join(
                    difflib.unified_diff(
                        before.splitlines(True),
                        after.splitlines(True),
                        f"w{k} p{p}",
                        f"w{k + 1} p{1 + nblank}",
                    )
                )
            )
        else:
            raise SystemExit(f"no clean seam between blocks {a0} and {a0 + window}")
        parts.append((work / f"w{k}.pdf", blank, p - 1))
        a0, state, blocks, k = i, nstate, nblocks, k + 1
    out = PdfWriter()
    for f, blank, last in parts:
        r = PdfReader(f)
        for qn in range(blank, last if last is not None else len(r.pages)):
            out.add_page(r.pages[qn])
    out.write(output)
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return {
        "units": n,
        "windows": k + 1,
        "retries": retries,
        "pages": len(out.pages),
        "seconds": round(time.time() - t0, 1),
        "peak_mb": round(rss),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("compiled")
    ap.add_argument("output")
    ap.add_argument(
        "--window", type=int, default=0, help="blocks per window; 0 = one compile"
    )
    ap.add_argument("--lookahead", type=int, default=300)
    ap.add_argument("--units", default="", help="A:B, a slice of the units to build")
    ap.add_argument(
        "--cfg", default="", help="JSON file of layout settings for osd.typ"
    )
    ap.add_argument("--work", default="")
    a = ap.parse_args()
    t0 = time.time()
    units, meta = convert(a.compiled)
    if a.units:
        lo, hi = (int(x) if x else None for x in a.units.split(":"))
        units = units[lo:hi]
    cfg = {"title": meta["title"]}
    if a.cfg:
        cfg.update(json.loads(Path(a.cfg).read_text()))
    work = Path(a.work or (Path(a.output).with_suffix("").as_posix() + "-work"))
    print(f"converted {len(units)} units in {time.time() - t0:.1f}s", flush=True)
    r = build(units, cfg, work, a.output, a.window, a.lookahead)
    print(
        f"{r['units']} units, {r['windows']} windows, {r['retries']} seam retries, "
        f"{r['pages']} pages, {r['seconds']}s, peak {r['peak_mb']} MB per typst run"
    )


def cut_top(cfg: dict) -> float:
    return float(cfg.get("margins_pt", {}).get("top", 95.0))


def carry(state, units, a0, i, p, blank):
    carry = dict(state["carry"])
    for u in units[a0:i]:
        for level, text in u.heads.items():
            carry[level if isinstance(level, str) else f"head{level}"] = text
            if not isinstance(level, str):
                carry["section"] = text
    return {
        "page": state["page"] + (p - 1 - blank),
        "fn": state["fn"] + sum(u.notes for u in units[a0:i]),
        "carry": carry,
    }


if __name__ == "__main__":
    main()
