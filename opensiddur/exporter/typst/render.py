"""The Typst PDF engine: compiled JLPTEI to PDF with Typst (`print.engine: typst`).

A second backend beside LuaLaTeX (opensiddur-processor#86), for now a backup. It honours every
typography setting; where Typst cannot do what LuaLaTeX does (a fallback face scaled apart from
the first of its chain, section line numbering across facing runs), it says so as it builds.

It needs the ``typst`` command-line tool, at ``TYPST_VERSION`` (``$OPENSIDDUR_TYPST``, or
``typst`` on the PATH), and ``pdftotext``; ``install-typst.sh`` installs both.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from opensiddur.exporter.settings import SettingsYaml
from opensiddur.exporter.typst.build import (
    build_book,
    font_paths,
    typst_command,
    warn,
)
from opensiddur.exporter.typst.config import book_matter, layout_config
from opensiddur.exporter.typst.emit import convert
from opensiddur.exporter.typst.fonts import prepare_fonts

#: The Typst release the engine is written and tested against. Pinned in one place,
#: ``typst-version.txt``, which ``install-typst.sh`` reads too; the "Next Typst release"
#: workflow runs the engine's tests on a newer release before the pin moves.
TYPST_VERSION = (
    (Path(__file__).parent / "typst-version.txt").read_text(encoding="utf-8").strip()
)


def typst_version() -> str | None:
    """The installed typst's version, None if there is none."""
    command = typst_command()
    if shutil.which(command) is None:
        return None
    out = subprocess.run(
        [command, "--version"], capture_output=True, encoding="utf-8"
    ).stdout
    m = re.search(r"(\d+\.\d+\.\d+)", out)
    return m.group(1) if m else ""


def missing_tools() -> list[str]:
    """What the engine needs that is not installed, as messages."""
    missing = []
    if typst_version() is None:
        missing.append(
            f"typst {TYPST_VERSION} is not installed ($OPENSIDDUR_TYPST, or typst on the "
            "PATH); opensiddur/exporter/typst/install-typst.sh installs it"
        )
    if shutil.which("pdftotext") is None:
        missing.append("pdftotext (poppler-utils) is not installed")
    return missing


def export_to_pdf(
    input_file: Path,
    output_pdf: Path,
    settings: SettingsYaml,
    settings_file: Path | None,
    project_directory: Path,
    build_dir: Path | None = None,
) -> bool:
    """Typeset a compiled JLPTEI file with Typst. True on success."""
    if missing := missing_tools():
        for message in missing:
            print(f"Error: {message}", file=sys.stderr)
        return False
    version = typst_version()
    if version != TYPST_VERSION:
        warn(
            f"typst {version} is installed; the Typst engine is written for "
            f"{TYPST_VERSION}"
        )
    typography = settings.typography
    t0 = time.time()
    print(f"Converting {input_file} to Typst...", file=sys.stderr)
    cfg = layout_config(typography)
    units, meta = convert(
        str(input_file),
        cfg["layout"],
        cfg["cond_block"],
        cfg["note_placement"],
        {
            "headings": typography.headings.from_.value,
            "bookmarks": typography.bookmarks.from_.value,
            "instructions": typography.instructions.from_.value,
        }
        if typography is not None
        else None,
        cfg["skip_link"],
        cfg["scan_links"] != "none",
    )
    cfg = {
        "title": meta["title"],
        "front": meta["front"],
        "endnotes": meta["endnotes"],
        **cfg,
        **book_matter(
            settings.distribution, settings_file, input_file, project_directory
        ),
    }
    output_pdf.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        work = build_dir if build_dir is not None else Path(temp) / "work"
        # Faces Typst knows by another name than fontconfig's, renamed (fonts.py).
        fonts = Path(temp) / "fonts"
        cfg, font_warnings = prepare_fonts(cfg, typst_command(), fonts)
        for message in font_warnings:
            warn(message)
        try:
            with font_paths([fonts] if fonts.is_dir() else []):
                result = build_book(
                    units, cfg, work, str(output_pdf), settings.print.typst.window
                )
        except subprocess.CalledProcessError as e:
            print(
                f"Error: typst failed ({' '.join(map(str, e.cmd[:2]))}):\n{e.stderr}",
                file=sys.stderr,
            )
            return False
    summary = {k: v for k, v in result.items() if k not in ("labels", "toc")}
    print(
        f"Typst: {json.dumps(summary)}, {time.time() - t0:.0f}s in all",
        file=sys.stderr,
    )
    return True
