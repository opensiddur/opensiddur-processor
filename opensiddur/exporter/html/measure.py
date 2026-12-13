"""How heavy an electronic book is for the device that opens it.

A browser builds every element of a page before its scripts run, and a low-memory phone or
tablet runs out while it does: the number of elements, more than the size of the file, is what
decides whether a book opens (opensiddur-processor#423). This reports, for each book, its size,
its element count, and the sections of its contents that hold the most elements, and fails a book
over a budget:

    python -m opensiddur.exporter.html.measure book.html [book.html ...] [--max-elements N]

A book in parts (`electronic.layout: parts`) builds only some of its parts at once, so for it the
report adds what reading it costs: the page without its parts, plus the heaviest run of
`WINDOW` parts in a row (the parts showing text that the device keeps built as the reader reads,
assets/parts.js MAX_BUILT), and the heaviest run of `HELD` (MAX_HELD, the most it ever holds,
when the parts near the screen show little). A book in parts is over the budget when loading it
or reading it through the window is.

Known points: the Birnbaum siddur (92,000 elements) opens on a Kindle Fire HD 8 with Android 10;
the expanded siddur of release v20261201 (1.1 million) does not.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path

from lxml import etree

#: Elements a heading of this level or above opens a section for, in the report.
DEFAULT_SECTION_LEVEL = 3
_HEADING = re.compile(r"h([1-6])")
_CHUNK = 1 << 20
#: assets/parts.js: MAX_BUILT and MAX_HELD.
WINDOW = 3
HELD = 6


@dataclass
class Section:
    level: int
    title: str
    elements: int = 0


@dataclass
class Measurement:
    path: str
    bytes: int
    gzip_bytes: int
    elements: int
    sections: list[Section] = field(default_factory=list)
    #: A book in parts: each part's elements, and what reading it costs.
    parts: list[int] = field(default_factory=list)
    window_elements: int | None = None
    held_elements: int | None = None

    @property
    def heaviest(self) -> int:
        """The most elements the device builds at once, loading or reading."""
        return max(self.elements, self.window_elements or 0)

    def largest(self, count: int) -> list[Section]:
        return sorted(self.sections, key=lambda s: s.elements, reverse=True)[:count]


class _Counter:
    """An lxml parser target that counts elements, and the elements under each heading.

    A section runs from its heading to the next heading of the same level or above, so the
    counts of the sections at the top level add up to the book's, less what comes before the
    first heading.
    """

    def __init__(self, section_level: int):
        self.section_level = section_level
        self.elements = 0
        self.sections: list[Section] = []
        self._heading: Section | None = None
        self._title: list[str] = []
        self._depth_in_heading = 0
        self._open: list[Section] = []
        self._parts: list[str] | None = None
        self.parts_json: str | None = None

    def start(self, tag, attrib):
        if tag == "script" and attrib.get("id") == "os-parts":
            self._parts = []
        self.elements += 1
        if self._heading is not None:
            # Inside a heading: it counts for its own section and those around it.
            self._heading.elements += 1
            self._depth_in_heading += 1
        else:
            match = _HEADING.fullmatch(tag) if isinstance(tag, str) else None
            if match and int(match.group(1)) <= self.section_level:
                level = int(match.group(1))
                self._open = [s for s in self._open if s.level < level]
                self._heading = Section(level, "", 1)
                self._title = []
                self._depth_in_heading = 1
        for section in self._open:
            section.elements += 1

    def end(self, tag):
        if self._parts is not None and tag == "script":
            self.parts_json = "".join(self._parts)
            self._parts = None
        if self._heading is None:
            return
        self._depth_in_heading -= 1
        if self._depth_in_heading == 0:
            self._heading.title = " ".join("".join(self._title).split())
            self.sections.append(self._heading)
            self._open.append(self._heading)
            self._heading = None

    def data(self, text):
        if self._parts is not None:
            self._parts.append(text)
        if self._heading is not None:
            self._title.append(text)

    def comment(self, text):
        pass

    def close(self):
        return self


def measure(path: Path, section_level: int = DEFAULT_SECTION_LEVEL) -> Measurement:
    """Count a book's elements, in one pass that holds no tree."""
    counter = _Counter(section_level)
    parser = etree.HTMLParser(target=counter, huge_tree=True, encoding="utf-8")
    size = 0
    compressor_out = _CountingSink()
    with (
        open(path, "rb") as source,
        gzip.GzipFile(fileobj=compressor_out, mode="wb", mtime=0) as compressor,
    ):
        while chunk := source.read(_CHUNK):
            size += len(chunk)
            compressor.write(chunk)
            parser.feed(chunk)
    parser.close()
    result = Measurement(
        path=str(path),
        bytes=size,
        gzip_bytes=compressor_out.count,
        elements=counter.elements,
        sections=counter.sections,
    )
    if counter.parts_json:
        result.parts = [
            p["elements"] for p in json.loads(counter.parts_json)["outline"]
        ]
        # The first part is written into the page; the rest of the page stays as parts come
        # and go.
        page = counter.elements - (result.parts[0] if result.parts else 0)
        result.window_elements = page + _heaviest_run(result.parts, WINDOW)
        result.held_elements = page + _heaviest_run(result.parts, HELD)
    return result


def _heaviest_run(counts: list[int], length: int) -> int:
    if len(counts) <= length:
        return sum(counts)
    return max(sum(counts[i : i + length]) for i in range(len(counts) - length + 1))


class _CountingSink:
    """A write-only file that keeps only how much was written to it."""

    def __init__(self):
        self.count = 0

    def write(self, data) -> int:
        self.count += len(data)
        return len(data)

    def flush(self):
        pass


def _megabytes(count: int) -> str:
    return f"{count / 1_000_000:.1f} MB"


def report(
    measurements: Iterable[Measurement],
    max_elements: int | None,
    top: int,
    out=sys.stdout,
) -> bool:
    """Print each book's weight; return whether every book is within the budget."""
    ok = True
    for m in measurements:
        over = max_elements is not None and m.heaviest > max_elements
        ok = ok and not over
        verdict = f"  OVER the budget of {max_elements:,}" if over else ""
        print(
            f"{m.path}: {m.elements:,} elements, {_megabytes(m.bytes)}"
            f" ({_megabytes(m.gzip_bytes)} gzipped){verdict}",
            file=out,
        )
        if m.parts:
            print(
                f"  in {len(m.parts)} parts of at most {max(m.parts):,} elements; reading:"
                f" {m.window_elements:,} elements with {WINDOW} parts built,"
                f" at most {m.held_elements:,} with {HELD}",
                file=out,
            )
        for section in m.largest(top):
            share = section.elements / m.elements if m.elements else 0
            print(
                f"  {section.elements:>10,}  {share:5.1%}  h{section.level}  {section.title}",
                file=out,
            )
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Report how many elements an electronic book makes its reader's browser build."
    )
    parser.add_argument("books", nargs="+", type=Path, help="electronic books (.html)")
    parser.add_argument(
        "--max-elements",
        type=int,
        default=None,
        help="fail a book with more elements than this",
    )
    parser.add_argument(
        "--section-level",
        type=int,
        default=DEFAULT_SECTION_LEVEL,
        help="headings of this level and above open a section in the report (default 3)",
    )
    parser.add_argument(
        "--top", type=int, default=10, help="how many of the largest sections to list"
    )
    parser.add_argument(
        "--json", action="store_true", help="write the measurements as JSON"
    )
    args = parser.parse_args(argv)
    measurements = [measure(book, args.section_level) for book in args.books]
    if args.json:
        json.dump(
            [asdict(m) for m in measurements], sys.stdout, ensure_ascii=False, indent=1
        )
        print()
        within = args.max_elements is None or all(
            m.heaviest <= args.max_elements for m in measurements
        )
    else:
        within = report(measurements, args.max_elements, args.top)
    return 0 if within else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
