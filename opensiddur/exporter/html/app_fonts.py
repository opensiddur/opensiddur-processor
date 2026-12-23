"""The fonts an electronic book names, packaged with its web app (pwa.py).

The one-file book only names its fonts, and a phone has none of them. The app carries them, so
that it is set the same on every device, with or without a network: each family's regular, bold,
italic and bold italic, as far as it has them, compressed as WOFF2. The compression is lossless
and the fonts are whole, not cut down to the characters a book uses: a font under the SIL Open
Font License with a reserved name (Ezra SIL) may not keep its name if it is changed in any way
but that.

A font is packaged only if it came from a Debian or Ubuntu package that states its licence. That
statement goes into the app too (`FONT_LICENCES`), with the full text of the licences it refers
to. A font installed any other way is left to the reader's device: nothing here says whether it
may be redistributed (SBL Hebrew's licence, for one, is for non-commercial use only).
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from fontTools.ttLib import TTFont

from opensiddur.exporter.html.css import css_string
from opensiddur.exporter.typst.fonts import FcFace, fontconfig_faces

logger = logging.getLogger(__name__)

#: The licences of the packaged fonts, a file of the app.
FONT_LICENCES = "font-licences.txt"
DOCUMENTATION = Path("/usr/share/doc")
COMMON_LICENCES = Path("/usr/share/common-licenses")

_STYLE = re.compile(r"<style[^>]*>(.*?)</style>", re.S)
#: Where typography_css names fonts: the chain of a script, and of a text role.
_CHAIN = re.compile(
    r"--(?:font-[\w-]+|os-role-family):((?:\"(?:\\.|[^\"\\])*\"|[^;\"])*);"
)
_NAME = re.compile(r'"((?:\\.|[^"\\])*)"')

#: The weights a book uses, in fontconfig's scale, with the range that can stand for each: the
#: regular face of Frank Ruehl CLM is its Medium. In CSS, 400 and 700.
_WEIGHTS = ((400, 80, range(50, 101)), (700, 200, range(180, 211)))


@dataclass(frozen=True)
class AppFont:
    """One face of a family, as a file of the app."""

    family: str
    weight: int
    italic: bool
    source: Path
    index: int

    @property
    def filename(self) -> str:
        stem = re.sub(r"[^A-Za-z0-9]+", "-", self.family).strip("-").lower() or "font"
        return f"font-{stem}-{self.weight}{'-italic' if self.italic else ''}.woff2"

    @property
    def rule(self) -> str:
        return (
            f"@font-face {{ font-family: {css_string(self.family)}; "
            f"font-weight: {self.weight}; "
            f"font-style: {'italic' if self.italic else 'normal'}; "
            f'font-display: swap; src: url("{self.filename}") format("woff2"); }}'
        )


def named_fonts(page: str) -> list[str]:
    """The families a book's own styles name, in order."""
    head = page[: max(page.find("</head>"), 0)]
    names = (
        re.sub(r"\\(.)", r"\1", name)
        for style in _STYLE.findall(head)
        for chain in _CHAIN.findall(style)
        for name in _NAME.findall(chain)
    )
    return list(dict.fromkeys(names))


def select_faces(family: str, faces: tuple[FcFace, ...]) -> list[AppFont]:
    """The faces of a family that a book uses, one for each weight and slope it has."""
    chosen = []
    for italic in (False, True):
        for weight, target, near in _WEIGHTS:
            fitting = [
                face
                for face in faces
                if (face.slant > 0) == italic and face.weight in near
            ]
            if fitting:
                face = min(
                    fitting,
                    key=lambda f: (abs(f.width - 100), abs(f.weight - target), f.file),
                )
                chosen.append(
                    AppFont(family, weight, italic, Path(face.file), face.index)
                )
    return chosen


def licence_statement(font: Path) -> tuple[str, str] | None:
    """The package a font file was installed from, and what it says of its copyright and
    licence. None if no package says."""
    if shutil.which("dpkg-query") is None:
        return None
    found = subprocess.run(
        ["dpkg-query", "--search", str(font.resolve())],
        capture_output=True,
        text=True,
        check=False,
    )
    package = found.stdout.partition(":")[0].strip()
    statement = DOCUMENTATION / package / "copyright"
    if found.returncode or not package or not statement.is_file():
        return None
    return package, statement.read_text(encoding="utf-8", errors="replace")


def licences_text(families: dict[str, list[str]], statements: dict[str, str]) -> str:
    """`FONT_LICENCES`: what each package says, then the licences they refer to."""
    rule = "=" * 72
    parts = [
        "The fonts in this app, and their licences.\n\n"
        "Each font is complete and unmodified, except that its file is compressed as WOFF2.\n"
        "The source of each is that of the Debian or Ubuntu package it came from, which\n"
        "https://packages.ubuntu.com and https://packages.debian.org offer for download.\n"
    ]
    for package, statement in statements.items():
        names = ", ".join(families[package])
        parts.append(f"{rule}\n{names} (package {package})\n{rule}\n\n{statement}")
    referred = {
        name
        for statement in statements.values()
        for name in re.findall(
            re.escape(str(COMMON_LICENCES)) + r"/([\w.+-]*\w)", statement
        )
    }
    for name in sorted(referred):
        licence = COMMON_LICENCES / name
        if licence.is_file():
            text = licence.read_text(encoding="utf-8", errors="replace")
            parts.append(f"{rule}\n{name}\n{rule}\n\n{text}")
    return "\n\n".join(part.rstrip("\n") for part in parts) + "\n"


def compress(font: AppFont, directory: Path) -> None:
    with TTFont(
        font.source, fontNumber=font.index, recalcBBoxes=False, recalcTimestamp=False
    ) as face:
        face.flavor = "woff2"
        face.save(directory / font.filename)


def write_fonts(page: str, directory: Path) -> list[AppFont]:
    """Write the fonts a book names, and their licences, into its app's folder."""
    fonts: list[AppFont] = []
    families: dict[str, list[str]] = {}
    statements: dict[str, str] = {}
    for old in [*directory.glob("font-*.woff2"), directory / FONT_LICENCES]:
        old.unlink(missing_ok=True)
    for family in named_fonts(page):
        chosen = select_faces(family, fontconfig_faces(family) or ())
        if not chosen:
            logger.warning("%s is not installed: the app will not carry it", family)
            continue
        stated = [licence_statement(font.source) for font in chosen]
        if None in stated:
            logger.warning(
                "%s was not installed from a package that states its licence: "
                "the app will not carry it",
                family,
            )
            continue
        for package, statement in stated:
            statements[package] = statement
            if family not in families.setdefault(package, []):
                families[package].append(family)
        for font in chosen:
            compress(font, directory)
        fonts += chosen
    if fonts:
        (directory / FONT_LICENCES).write_text(
            licences_text(families, statements), encoding="utf-8"
        )
    return fonts
