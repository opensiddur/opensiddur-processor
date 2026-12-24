"""Typeset converted units with Typst, whole or in windows, and join them into one PDF.

Each Typst run is the ``typst`` command-line tool (``$OPENSIDDUR_TYPST``, or ``typst`` on the
PATH) in a child process. A long book is set in windows cut where a block starts a page; each
cut is checked by comparing the page's text in both windows (the seam check), and the windows
are joined with pypdf, which also makes the named destinations, links and outline that span
them.
"""

from __future__ import annotations

import contextlib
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

from opensiddur.exporter.typst.emit import Unit

HERE = Path(__file__).resolve().parent


def warn(message: str) -> None:
    print(f"Warning: {message}", file=sys.stderr)


class NoCleanSeam(Exception):
    """No page top in a window where the next window sets the same page."""


def typst_command() -> str:
    return os.environ.get("OPENSIDDUR_TYPST") or "typst"


TOP_SLACK = 1.0  # pt: a block "starts the page" if its marker is this close to the top


def _heads(hl) -> str:
    """Headings as a Typst array of (side, level, text), for the side documents' running heads."""
    items = "".join(
        f"({json.dumps(sd)}, {lv}, {json.dumps(t, ensure_ascii=False)}),"
        for sd, lv, t in hl
    )
    return f"({items})"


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
            hl = _heads(u.hl)
            if u.sticky:
                run.append(f"([{left}], [{right}], true, {i}, {hl}),\n")
            else:
                run.append(f"([#blkpos({i});{left}], [{right}], false, {i}, {hl}),\n")
            continue
        if facing and u.kind in ("head", "marker"):
            hl = _heads(
                [("L", lv, t) for lv, t in u.heads.items() if isinstance(lv, int)]
            )
            run.append(f"([#blkpos({i});{u.src.strip()}], [], false, none, {hl}),\n")
            continue
        flush()
        if u.kind == "pair":
            # the marker goes inside the block, so it lands on the page the block starts on
            src.append(u.src.replace("#pair[", f"#pair[#blkpos({i});", 1))
        else:
            src.append(f"#blkpos({i})\n" + u.src)
    flush()
    path = work / f"{name}.typ"
    path.write_text("".join(src), encoding="utf-8")
    return path


#: Font directories every Typst run of the current book searches besides the system's:
#: the renamed copies of faces Typst knows by another name (fonts.py). Set by
#: ``font_paths``.
_font_paths: list[str] = []


@contextlib.contextmanager
def font_paths(paths: list[Path]):
    """Let the Typst runs inside the block search ``paths`` for fonts too."""
    saved = list(_font_paths)
    _font_paths[:] = [str(p) for p in paths]
    try:
        yield
    finally:
        _font_paths[:] = saved


def run(args: list[str], **kw) -> subprocess.CompletedProcess:
    if _font_paths:
        kw.setdefault("env", {**os.environ})
        given = kw["env"].get("TYPST_FONT_PATHS")
        kw["env"]["TYPST_FONT_PATHS"] = os.pathsep.join(
            _font_paths + ([given] if given else [])
        )
    return subprocess.run(
        [typst_command(), *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
        **kw,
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
        "lnL": state.get("lnL", 0),
        "lnR": state.get("lnR", 0),
    }
    root = ["--root", str(work)]
    if facing:  # one text per page: native line numbers
        # Lines pass: record the line heights of any block longer than a page.
        recs = json.loads(
            run(
                [
                    "query",
                    *root,
                    *inputs({**base, "ln-pass": "L"}),
                    str(doc),
                    "<lf>",
                    "--field",
                    "value",
                ]
            ).stdout
        )
        tops = {r[0]: r[2] for r in recs if len(r) == 3}
        lines: dict[str, list[float]] = {}
        for r in recs:
            if len(r) == 2 and r[0] in tops:
                lines.setdefault(r[0], []).append(r[1] - tops[r[0]])
        lf = work / f"{name}-lf.json"
        lf.write_text(json.dumps(lines), encoding="utf-8")
        base["lf-file"] = lf.name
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
    # Pass 1: the left column numbered natively; record where its numbers, the blocks, the
    # page labels and the bookmarks fell. The line numbers the final pass adds are set in
    # the margins and move nothing, so the labels and bookmarks are where they will be.
    found = json.loads(
        run(
            [
                "query",
                *root,
                *inputs({**base, "ln-pass": "L"}),
                str(doc),
                "selector(<ln>).or(<blk>).or(<osd-anchor>).or(<osd-bm>)",
            ]
        ).stdout
    )
    lines: dict[str, list] = {}
    blocks = []
    marks = []
    for el in found:
        m, label = el["value"], el.get("label")
        if label == "<ln>":  # (page, y, x, n, kind): a line of the first text
            lines.setdefault(str(m[0]), []).append([m[1], m[2], m[3], m[4]])
        elif label == "<blk>":  # (i, page, y): a block start
            blocks.append(m)
        else:
            marks.append(m)
    (work / f"{name}-ln.json").write_text(json.dumps(lines), encoding="utf-8")
    (work / f"{name}-marks.json").write_text(
        json.dumps(marks, ensure_ascii=False), encoding="utf-8"
    )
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
    if cfg.get("ln_unit") == "section":
        # The second column's lines, (page, n), so the next window can count on.
        rlines = json.loads(
            run(
                [
                    "query",
                    *root,
                    *inputs({**base, "ln-pass": "final", "ln-file": f"{name}-ln.json"}),
                    str(doc),
                    "<lnr>",
                    "--field",
                    "value",
                ]
            ).stdout
        )
        (work / f"{name}-lnr.json").write_text(json.dumps(rlines), encoding="utf-8")
    return blocks


def lines_before(work: Path, name: str, page: int) -> tuple[int, int]:
    """How many lines of each series (the first text, the second column) a window set on
    its pages before ``page``: what the next window, starting there, counts on from."""
    first = json.loads((work / f"{name}-ln.json").read_text(encoding="utf-8"))
    n1 = max(
        (r[2] for p, rows in first.items() if int(p) < page for r in rows),
        default=0,
    )
    path = work / f"{name}-lnr.json"
    second = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    n2 = max((n for p, n in second if p < page), default=0)
    return n1, n2


def save_marks(work: Path, root: list, inp: dict, doc: Path, key: str) -> None:
    """Record where a document's page labels and bookmarks fell: (value, physical page)."""
    marks = json.loads(
        run(
            [
                "query",
                *root,
                *inputs(inp),
                str(doc),
                "selector(<osd-anchor>).or(<osd-bm>)",
                "--field",
                "value",
            ]
        ).stdout
    )
    (work / f"{key}-marks.json").write_text(
        json.dumps(marks, ensure_ascii=False), encoding="utf-8"
    )


def add_destination(out: PdfWriter, name: str, index: int, y: float) -> None:
    """A named destination on the page at ``index``, ``y`` points below its top."""
    from pypdf.generic import ArrayObject, NameObject, NumberObject, TextStringObject

    page = out.pages[index]
    out.add_named_destination_array(
        TextStringObject(name),
        ArrayObject(
            [
                page.indirect_reference,
                NameObject("/XYZ"),
                NumberObject(0),
                NumberObject(round(float(page.mediabox.height) - y)),
                NumberObject(0),
            ]
        ),
    )


def finish(out: PdfWriter, page_src: list, work: Path) -> dict:
    """Make the merged windows one book: named destinations for the page labels, links that
    point at them, and the PDF outline. Returns the labels' printed page numbers."""
    from pypdf.generic import (
        ArrayObject,
        NameObject,
        NumberObject,
        TextStringObject,
    )

    where: dict = {}
    for idx, src in enumerate(page_src):
        if src is not None:
            where[src] = idx
    labels: dict[str, int] = {}
    bms: list = []
    keys = sorted(
        {k for k, _ in (s for s in page_src if s is not None)},
        key=lambda k: min(i for i, s in enumerate(page_src) if s and s[0] == k),
    )
    for key in keys:
        f = work / f"{key}-marks.json"
        if not f.exists():
            continue
        for m in json.loads(f.read_text(encoding="utf-8")):
            idx = where.get((key, m[2]))
            if idx is None:  # on a page beyond this window's cut
                continue
            if isinstance(m[0], str):
                if m[0] not in labels:
                    labels[m[0]] = m[1]
                    add_destination(out, m[0], idx, m[3])
            else:
                bms.append((idx, m[3], m[0], m[1], m[4]))
    link_labels(out)
    parents: dict[int, object] = {}
    toc = []
    for n, (idx, y, level, text, folio) in enumerate(
        sorted(bms, key=lambda b: (b[0], b[1]))
    ):
        parent = next(
            (parents[lv] for lv in range(level - 1, 0, -1) if lv in parents), None
        )
        parents[level] = out.add_outline_item(text, idx, parent=parent)
        for lv in [lv for lv in parents if lv > level]:
            del parents[lv]
        # A destination per heading, for the table of contents.
        h = float(out.pages[idx].mediabox.height)
        out.add_named_destination_array(
            TextStringObject(f"osd-bm-{n}"),
            ArrayObject(
                [
                    out.pages[idx].indirect_reference,
                    NameObject("/XYZ"),
                    NumberObject(0),
                    NumberObject(round(h - y + 12)),
                    NumberObject(0),
                ]
            ),
        )
        toc.append([level, text, folio, n])
    out._osd_toc = toc
    return labels


def link_labels(out: PdfWriter) -> None:
    """Turn the "osd-label:" links on every page into links to named destinations."""
    from pypdf.generic import DictionaryObject, NameObject, TextStringObject

    for page in out.pages:
        for a in page.get("/Annots", []) or []:
            ann = a.get_object()
            act = ann.get("/A")
            uri = act.get("/URI") if act is not None else None
            if uri and str(uri).startswith("osd-label:"):
                ann[NameObject("/A")] = DictionaryObject(
                    {
                        NameObject("/S"): NameObject("/GoTo"),
                        NameObject("/D"): TextStringObject(
                            str(uri)[len("osd-label:") :]
                        ),
                    }
                )


def page_text(pdf: Path, p: int) -> str:
    return subprocess.run(
        ["pdftotext", "-f", str(p), "-l", str(p), "-layout", str(pdf), "-"],
        capture_output=True,
        encoding="utf-8",
    ).stdout


def build_book(
    units: list[Unit],
    cfg: dict,
    work: Path,
    output: str,
    window: int = 0,
    lookahead: int = 300,
) -> dict:
    """Build, then build again while page references point at labels whose pages a window
    could not see, or whose pages moved: each pass feeds the last one's map of the book.

    A window is set with up to ``lookahead`` blocks after it, for a cut when no block in the
    window starts a page; never more than the window itself, so that a small window cuts."""
    if window:
        lookahead = min(lookahead, window)
    front = list(cfg.get("front") or [])
    matter = {
        k: cfg.get(k) for k in ("dist_notice", "back_notice", "colophon", "endnotes")
    }
    cfg = {k: v for k, v in cfg.items() if k not in ("front", *matter)}
    if matter["dist_notice"]:
        # On the verso of the first title page; a book with none has it first.
        at = next(
            (i + 1 for i, f in enumerate(front) if f.startswith("#titlepage(")), 0
        )
        front.insert(at, "#distnotice()\n")
    refs = any(
        "#page-ref(" in u.src or any("#page-ref(" in p for p in (u.parts or ()))
        for u in units
    )
    try:
        r = build(units, cfg, work, output, window, lookahead)
    except NoCleanSeam as e:
        # A text in long running paragraphs (a humash without its translation) rarely
        # starts a block at a page top; set it in one run.
        warn(f"{e}; setting the book in one Typst run")
        window = 0
        r = build(units, cfg, work, output, window, lookahead)
    passes = 1
    while refs and passes < 4 and r["labels"] != cfg.get("labels"):
        cfg = {**cfg, "labels": r["labels"]}
        r = build(units, cfg, work, output, window, lookahead)
        passes += 1
    r["passes"] = passes
    if matter["colophon"] or matter["back_notice"] or matter["endnotes"]:
        # The notices, which are set after it, link to its sections.
        labels = {**r["labels"], **add_back(matter, cfg, work, output)}
        cfg = {**cfg, "labels": labels}
    if front or cfg.get("toc_enabled"):
        shown = {k: v for k, v in matter.items() if k != "endnotes"}
        add_front(front, r["toc"], {**cfg, **shown}, work, output)
        r["pages"] = len(PdfReader(output).pages)
    return r


def add_back(matter: dict, cfg: dict, work: Path, output: str) -> dict[str, int]:
    """The metadata appendix (licences, credits, sources) and the back notice, after the
    text, numbered on from it, as reledmac.xslt sets them. Returns the printed page of each
    label in them, which is made a named destination."""
    body = PdfReader(output)
    n = len(body.pages)
    doc = work / "back.typ"
    # Endnotes (notes.placement: endnote) first, as the stylesheet prints them: their
    # sources are Typst markup, so they are written into the document, not the settings.
    notes = matter.get("endnotes") or []
    endnotes = (
        "#endnotes-head()\n"
        + "".join(
            f"#endnote({n}, {'true' if rtl else 'false'})[{src}]\n"
            for n, rtl, src in notes
        )
        if notes
        else ""
    )
    doc.write_text(
        '#import "osd.typ": *\n#show: setup\n' + endnotes + "#backmatter()\n",
        encoding="utf-8",
    )
    matter = {k: v for k, v in matter.items() if k != "endnotes"}
    bcfg = json.dumps({**cfg, **matter, "header": {}}, ensure_ascii=False)
    root = ["--root", str(work)]
    run(
        [
            "compile",
            *root,
            *inputs({"cfg": bcfg, "page": n + 1}),
            str(doc),
            str(work / "back.pdf"),
        ]
    )
    back = PdfReader(work / "back.pdf")
    out = PdfWriter()
    out.append(body)
    # A window opening on an even page starts with a parity blank (see setup).
    blank = 1 if (n + 1) % 2 == 0 else 0
    for pg in back.pages[blank:]:
        out.add_page(pg)
    save_marks(work, root, {"cfg": bcfg, "page": n + 1}, doc, "back")
    labels = {}
    for mark in json.loads((work / "back-marks.json").read_text(encoding="utf-8")):
        if isinstance(mark[0], str) and mark[0] not in labels:
            labels[mark[0]] = mark[1]
            add_destination(out, mark[0], n + mark[2] - 1 - blank, mark[3])
    link_labels(out)
    with open(output, "wb") as fh:
        out.write(fh)
    return labels


def add_front(front: list, toc: list, cfg: dict, work: Path, output: str) -> None:
    """Put the front matter (title pages and prose, set as one small document) and the
    table of contents in front of the book, padded to an even number of pages so that the
    book's first page stays a recto. Front pages are numbered in roman, counted again after
    each title page as the book class's titlepage does; the book's pages from 1."""
    notice = cfg.get("dist_notice")
    if notice and notice.get("logo"):
        # Typst reads only files under its root.
        logo = Path(notice["logo"])
        shutil.copy(logo, work / ("logo" + logo.suffix))
        cfg = {**cfg, "dist_notice": {**notice, "logo": "logo" + logo.suffix}}
    root = ["--root", str(work)]
    roman = {"all": {"center": {"lang": "en", "parts": [["code", "page-roman"]]}}}
    parts = []  # (reader, title-page physical pages)
    if front:
        doc = work / "front.typ"
        doc.write_text(
            '#import "osd.typ": *\n#show: setup\n' + "".join(front), encoding="utf-8"
        )
        fcfg = json.dumps({**cfg, "header": {}, "footer": roman}, ensure_ascii=False)
        run(
            [
                "compile",
                *root,
                *inputs({"cfg": fcfg}),
                str(doc),
                str(work / "front.pdf"),
            ]
        )
        titles = json.loads(
            run(
                [
                    "query",
                    *root,
                    *inputs({"cfg": fcfg}),
                    str(doc),
                    "<osd-title>",
                    "--field",
                    "value",
                ]
            ).stdout
        )
        parts.append((PdfReader(work / "front.pdf"), set(titles)))
    if cfg.get("toc_enabled"):
        doc = work / "toc.typ"
        doc.write_text(
            '#import "osd.typ": *\n#show: setup\n#osd-toc()\n', encoding="utf-8"
        )
        tcfg = {**cfg, "toc": toc, "header": {}, "footer": roman}
        run(
            [
                "compile",
                *root,
                *inputs({"cfg": json.dumps(tcfg, ensure_ascii=False)}),
                str(doc),
                str(work / "toc.pdf"),
            ]
        )
        parts.append((PdfReader(work / "toc.pdf"), set()))
    if not parts:
        return
    body = PdfReader(output)
    out = PdfWriter()
    folios = []  # the roman count of each front page
    n = 0
    for reader, titles in parts:
        for i, pg in enumerate(reader.pages, 1):
            out.add_page(pg)
            n += 1
            folios.append(n)
            if i in titles:
                n = 0
    nfront = len(out.pages)
    if nfront % 2:
        out.add_blank_page(*_size(out))
        folios.append(n + 1)
        nfront += 1
    out.append(body)
    link_labels(out)
    # One label range per run of consecutive roman folios.
    start = 0
    for i in range(1, nfront + 1):
        if i == nfront or folios[i] != folios[i - 1] + 1:
            out.set_page_label(start, i - 1, style="/r", start=folios[start])
            start = i
    out.set_page_label(nfront, len(out.pages) - 1, style="/D", start=1)
    with open(output, "wb") as fh:
        out.write(fh)


def build(
    units: list[Unit],
    cfg: dict,
    work: Path,
    output: str,
    window: int = 0,
    lookahead: int = 300,
) -> dict:
    """Typeset ``units`` to ``output``, in windows of ``window`` blocks (0: one compile)."""
    if cfg.get("layout") == "pages":
        return build_facing(units, cfg, work, output, window, lookahead)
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
        tops = [
            (i, p)
            for (i, p, y) in blocks
            if y < cut_top(cfg) + TOP_SLACK and a0 < i < end
        ]
        # The last block that starts a page within the window; failing that, the first after
        # it (the lookahead), so that blocks that rarely start a page still find a cut.
        cands = [c for c in reversed(tops) if c[0] <= a0 + window] or [
            c for c in tops if c[0] > a0 + window
        ]
        for i, p in cands:
            nstate = carry(state, units, a0, i, p, blank)
            if cfg.get("ln_unit") == "section":
                n1, n2 = lines_before(work, f"w{k}", p)
                nstate["lnL"] = state.get("lnL", 0) + n1
                nstate["lnR"] = state.get("lnR", 0) + n2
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
                ),
                encoding="utf-8",
            )
        else:
            raise NoCleanSeam(f"no clean seam between blocks {a0} and {a0 + window}")
        parts.append((work / f"w{k}.pdf", blank, p - 1))
        a0, state, blocks, k = i, nstate, nblocks, k + 1
    out = PdfWriter()
    page_src = []
    for f, blank, last in parts:
        r = PdfReader(f)
        for qn in range(blank, last if last is not None else len(r.pages)):
            out.add_page(r.pages[qn])
            page_src.append((f.stem, qn + 1))
    labels = finish(out, page_src, work)
    toc = out._osd_toc
    out.write(output)
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return {
        "units": n,
        "labels": labels,
        "toc": toc,
        "windows": k + 1,
        "retries": retries,
        "pages": len(out.pages),
        "seconds": round(time.time() - t0, 1),
        "peak_mb": round(rss),
    }


def cut_top(cfg: dict) -> float:
    return float(cfg.get("margins_pt", {}).get("top", 95.0))


def build_facing(
    units: list[Unit],
    cfg: dict,
    work: Path,
    output: str,
    window: int = 0,
    lookahead: int = 300,
) -> dict:
    """Facing pages: each run of pairs is set as two documents, the versos and the rectos,
    whose pages are interleaved; what lies outside the runs is set as ordinary pages.

    A block longer than a page flows over as many pages as it needs on each side. A first
    pass records where it ends on each side (it always starts at the top of a spread, so
    that does not depend on what came before), and the final pass pads the side that ends
    first to where the other ends."""
    if cfg.get("ln_unit") == "section":
        warn(
            "line_numbers.unit: section is not counted on across the facing-pages "
            "layout's runs and windows in the Typst engine; each starts again at 1"
        )
    t0 = time.time()
    work.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "osd.typ", work / "osd.typ")
    root = ["--root", str(work)]
    segs: list[tuple[bool, list[tuple[int, Unit]]]] = []
    for i, u in enumerate(units):
        f = u.kind in ("pair", "head", "marker")
        if not segs or segs[-1][0] != f:
            segs.append((f, []))
        segs[-1][1].append((i, u))
    state = {"page": 1, "fn": 0, "carry": {}}
    out = PdfWriter()
    page_src: list = []
    for k, (f, seg) in enumerate(segs):
        idx = [i for i, _ in seg]
        sub = [u for _, u in seg]
        if f and state["page"] % 2 == 1:
            # The first text is on a verso, an even page: a recto left over is blank.
            out.add_blank_page(*_size(out))
            page_src.append(None)
            state["page"] += 1
        base = {
            "cfg": json.dumps(cfg),
            "page": state["page"],
            "fn": state["fn"],
            "carry": json.dumps(state["carry"]),
        }
        doc = write_doc(work, f"s{k}", sub, idx[0], facing=True)
        if not f:
            run(["compile", *root, *inputs(base), str(doc), str(work / f"s{k}.pdf")])
            save_marks(work, root, base, doc, f"s{k}")
            r = PdfReader(work / f"s{k}.pdf")
            skip = 1 if state["page"] % 2 == 0 else 0  # setup's parity page
            for qn, pg in enumerate(r.pages[skip:], skip + 1):
                out.add_page(pg)
                page_src.append((f"s{k}", qn))
            npages = len(r.pages) - skip
        else:
            # A long run is set in windows cut where a spread begins: the packing of a
            # spread depends only on what is set from its start, so the cut is clean.
            a, w = 0, window or len(sub)
            # Each side numbers its own notes.
            fn_side = {"L": state["fn"], "R": state["fn"]}
            npages = 0
            st = dict(state)
            while True:
                end = min(len(sub), a + w + lookahead)
                name = f"s{k}w{a}"
                doc = write_doc(work, name, sub[a:end], idx[a], facing=True)
                fb = {
                    **base,
                    "page": st["page"],
                    "fn": st["fn"],
                    "carry": json.dumps(st["carry"]),
                    "fnL": fn_side["L"],
                    "fnR": fn_side["R"],
                }
                pdfs, blocks = facing_window(work, name, doc, root, fb, cfg)
                last = None
                if end < len(sub):
                    top = cut_top(cfg) + TOP_SLACK
                    cands = [
                        (i, p)
                        for (i, p, y) in blocks
                        if idx[a] < i <= idx[a] + w and y < top
                    ]
                    last = max(cands) if cands else None
                n = (
                    max(len(pdfs[0].pages), len(pdfs[1].pages))
                    if last is None
                    else last[1] - 1
                )
                for j in range(n):
                    for side, r in zip("LR", pdfs):
                        if j < len(r.pages):
                            out.add_page(r.pages[j])
                            page_src.append((f"{name}{side}", j + 1))
                        else:
                            out.add_blank_page(*_size(out))
                            page_src.append(None)
                npages += 2 * n
                if last is None:
                    break
                for u in units[idx[a] : last[0]]:
                    for sd, part in zip("LR", u.parts or (u.src, "")):
                        fn_side[sd] += part.count("#footnote[")
                st = carry(st, units, idx[a], last[0], 2 * n + 1, 0)
                a = last[0] - idx[0]
        state = carry(state, units, idx[0], idx[-1] + 1, npages + 1, 0)
    labels = finish(out, page_src, work)
    toc = out._osd_toc
    with open(output, "wb") as fh:
        out.write(fh)
    rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return {
        "units": len(units),
        "labels": labels,
        "toc": toc,
        "windows": len(segs),
        "retries": 0,
        "pages": len(out.pages),
        "seconds": round(time.time() - t0, 1),
        "peak_mb": round(rss),
    }


def facing_window(work, name, doc, root, base, cfg):
    """Both sides of a run of facing pages: the measuring pass, then the two documents."""
    recs = []
    for side in "LR":
        recs += json.loads(
            run(
                [
                    "query",
                    *root,
                    *inputs(
                        {**base, "fside": side, "fn": base.get(f"fn{side}", base["fn"])}
                    ),
                    str(doc),
                    "<lf>",
                    "--field",
                    "value",
                ]
            ).stdout
        )
    starts = {(r[0], r[1]): r for r in recs if r[2] == "start"}
    lf: dict = {}
    for key, side, what, pg, y in recs:
        if what == "end":
            st = starts[(key, side)]
            lf.setdefault(key, {})[side] = [pg - st[3], y - cfg_top(cfg)]
    (work / f"{name}-lf.json").write_text(json.dumps(lf), encoding="utf-8")
    # A spread whose text (or notes) overflowed its page on either side would put the two
    # documents out of step: find the first, make its last block start the next spread, and
    # set it again.
    fbreaks: list[int] = []
    # The final layout of each side, by its inputs: the spreads, and where the page labels,
    # bookmarks and blocks fell. The last round of the check below is the final layout, so
    # its query serves the rest, and the compile is the only other run.
    found: dict[tuple[str, str], dict] = {}

    def final(side: str, extra: dict) -> dict:
        key = (side, json.dumps(extra))
        if key not in found:
            got: dict = {"<spread>": [], "<blk>": [], "marks": []}
            for el in json.loads(
                run(
                    [
                        "query",
                        *root,
                        *inputs(
                            {
                                **base,
                                "fside": side,
                                "fn": base.get(f"fn{side}", base["fn"]),
                                **extra,
                            }
                        ),
                        str(doc),
                        "selector(<spread>).or(<blk>).or(<osd-anchor>).or(<osd-bm>)",
                    ]
                ).stdout
            ):
                label = el.get("label")
                got[label if label in ("<spread>", "<blk>") else "marks"].append(
                    el["value"]
                )
            found[key] = got
        return found[key]

    for _ in range(50):
        extra = {"lf-file": f"{name}-lf.json", "fbreaks": json.dumps(fbreaks)}
        bad = None
        for side in "LR":
            sp = final(side, extra)["<spread>"]
            for (k0, p0, _), (k1, p1, _) in zip(sp, sp[1:]):
                if p1 - k1 != p0 - k0:
                    bad = (k0, [e for e in sp if e[0] == k0][0][2])
                    break
            if bad:
                break
        if not bad or len(bad[1]) < 2:
            break
        fbreaks.append(bad[1][-1])
    pdfs = []
    for side in "LR":
        pdf = work / f"{name}{side}.pdf"
        args = inputs(
            {**base, "fside": side, "fn": base.get(f"fn{side}", base["fn"]), **extra}
        )
        run(["compile", *root, *args, str(doc), str(pdf)])
        (work / f"{name}{side}-marks.json").write_text(
            json.dumps(final(side, extra)["marks"], ensure_ascii=False),
            encoding="utf-8",
        )
        pdfs.append(PdfReader(pdf))
    blocks = final("L", extra)["<blk>"]
    return pdfs, blocks


def _size(out: PdfWriter) -> tuple[float, float]:
    if out.pages:
        b = out.pages[-1].mediabox
        return float(b.width), float(b.height)
    return 612.0, 792.0


def cfg_top(cfg: dict) -> float:
    return cfg.get("margins_pt", {}).get("top", 95.0)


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
