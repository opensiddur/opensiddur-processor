"""Font names for the Typst engine: select each face as fontconfig names it.

Settings name font families as fontconfig spells them (``fc-list``), and LuaLaTeX finds them
that way. Typst finds fonts itself and names some families differently
(opensiddur-processor#456): it drops style words (``Mplus 1p Bold`` is a weight of
``Mplus 1p``), uses the short legacy names of some Noto fonts (``Noto Sans CanAborig``), and
files a font under its typographic family where fontconfig lists it under its own name (all
five Shlomo fonts are ``Ezra SIL SR``, indistinguishable from one another). A Typst book that
named such a family fell back to the next face of its chain.

So, before a book is set, each face a chain names is looked up in both. Where Typst's family of
that name is exactly fontconfig's files, the name is given to Typst as it is. Otherwise the
files fontconfig selects for the name are copied into a font directory of the build, renamed
to an alias that no other font has, and Typst is given the alias and that directory
(``--font-path``). Only the copies' family names change; the glyphs, metrics and the
PostScript name the PDF records are the font's own.

Where fontconfig is not installed, names are given to Typst as they are.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

#: Name-table records a copy loses: the typographic family and subfamily (16, 17) and the WWS
#: family and subfamily (21, 22), which Typst prefers to the legacy family (1) when present.
#: The legacy family is then the alias.
_DROPPED_NAME_IDS = (16, 17, 21, 22)

#: The font files Typst reads: TrueType and OpenType, single or collections.
_TYPST_FORMATS = {".ttf", ".otf", ".ttc", ".otc"}


@dataclass(frozen=True)
class FcFace:
    """One face fontconfig lists for a family name."""

    file: str
    index: int
    weight: int
    slant: int
    width: int
    postscript_name: str = ""


@dataclass
class FontPlan:
    """How the faces of a book's chains are given to Typst."""

    #: The name to give Typst for each face name a chain uses (only where it differs).
    names: dict[str, str] = field(default_factory=dict)
    #: (source file, face index, alias) for each copy to put in the font directory.
    copies: list[tuple[str, int, str]] = field(default_factory=list)
    #: Face names neither Typst nor fontconfig can find.
    missing: list[str] = field(default_factory=list)

    def typst_name(self, name: str) -> str:
        return self.names.get(name, name)


def _run(args: list[str]) -> str | None:
    try:
        return subprocess.run(
            args, capture_output=True, encoding="utf-8", check=True, timeout=120
        ).stdout
    except (subprocess.SubprocessError, OSError):
        return None


@lru_cache(maxsize=4)
def typst_families(typst: str) -> dict[str, list[tuple[str, str]]] | None:
    """Each family Typst finds (casefolded), as (file, variant) for each face.

    None if typst cannot be asked. Read from ``typst fonts --variants``: a family's name
    starts a line, each of its faces is an indented ``├``/``└`` line with the file's path,
    followed by its variant (``Style: Normal, Weight: 400, Stretch: 100%``). Typst's
    embedded fonts have no path.
    """
    out = _run([typst, "fonts", "--variants"])
    if out is None:
        return None
    families: dict[str, list[tuple[str, str]]] = {}
    current: list[tuple[str, str]] | None = None
    for line in out.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            current = families.setdefault(line.strip().casefold(), [])
            continue
        if current is None:
            continue
        m = re.match(r"\s*[├└]\s*(.+?)\s*$", line)
        if m:
            current.append((m.group(1), ""))
        elif "Style:" in line and current:
            current[-1] = (current[-1][0], line.strip(" │"))
    return families


def _typst_selects(
    typst_faces: list[tuple[str, str]], faces: tuple[FcFace, ...]
) -> bool:
    """Whether Typst's family of the name selects fontconfig's ``faces``.

    True when every one of them is in the family and no other face of the family has its
    variant: Typst then picks each by its weight and style. The family may have more
    weights than fontconfig lists under the name (``Mplus 1p``'s regular face is a weight
    of Typst's ``Mplus 1p``, as are its bold and light). Two copies of one face (the same
    PostScript name, installed twice) are not two faces.
    """
    by_file = dict(typst_faces)
    postscript = {f.file: f.postscript_name for f in faces}
    if not postscript.keys() <= by_file.keys():
        return False
    for file, name in postscript.items():
        variant = by_file[file]
        for other, other_variant in typst_faces:
            if other != file and other_variant == variant:
                if postscript.get(other) != name:
                    return False
    return True


@lru_cache(maxsize=256)
def fontconfig_faces(name: str) -> tuple[FcFace, ...] | None:
    """The faces fontconfig lists under ``name``, among any of their family names.

    None when fontconfig is not installed. A variable font's named instances are one face.
    Files Typst cannot read (Type 1, bitmap) are left out.
    """
    if shutil.which("fc-list") is None:
        return None
    # fontconfig patterns escape - : , \ with a backslash.
    pattern = re.sub(r"([-:,\\])", r"\\\1", name)
    out = _run(
        [
            "fc-list",
            "--format",
            "%{file}\t%{index}\t%{weight}\t%{slant}\t%{width}\t%{postscriptname}\n",
            f":family={pattern}",
        ]
    )
    if out is None:
        return None
    faces: dict[tuple[str, int], FcFace] = {}
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) != 6:
            continue
        file, index, weight, slant, width, postscript_name = parts
        if Path(file).suffix.lower() not in _TYPST_FORMATS:
            continue  # a Type 1 or bitmap face of the family, which Typst cannot read
        try:
            face = FcFace(
                file,
                int(index) & 0xFFFF,
                int(float(weight or 80)),
                int(float(slant or 0)),
                int(float(width or 100)),
                postscript_name,
            )
        except ValueError:
            continue
        faces.setdefault((face.file, face.index), face)
    return tuple(sorted(faces.values(), key=lambda f: (f.file, f.index)))


def _fc_match(name: str, face: FcFace) -> tuple[str, int] | None:
    pattern = re.sub(r"([-:,\\])", r"\\\1", name)
    out = _run(
        [
            "fc-match",
            "--format",
            "%{file}\t%{index}",
            f"{pattern}:weight={face.weight}:slant={face.slant}:width={face.width}",
        ]
    )
    if not out or "\t" not in out:
        return None
    file, index = out.split("\t", 1)
    try:
        return file, int(index) & 0xFFFF
    except ValueError:
        return None


def _selected_faces(name: str, faces: tuple[FcFace, ...]) -> list[FcFace]:
    """One face per weight, slant and width: the one fontconfig would choose.

    Typst cannot tell apart faces of one family with the same variant, so of several (the
    Shlomo fonts, which are all also ``Ezra SIL SR``, or two copies of one file), only
    fontconfig's choice is kept.
    """
    groups: dict[tuple[int, int, int], list[FcFace]] = {}
    for face in faces:
        groups.setdefault((face.weight, face.slant, face.width), []).append(face)
    chosen = []
    for group in groups.values():
        pick = group[0]
        if len(group) > 1:
            match = _fc_match(name, group[0])
            pick = next(
                (f for f in group if match == (f.file, f.index)),
                pick,
            )
        chosen.append(pick)
    return chosen


def alias(name: str) -> str:
    """The family name a renamed copy carries.

    It ends in a bracket because Typst trims style words (Bold, Light, Italic…) from the end
    of a family name, which would merge it again with the family it came from.
    """
    return f"{name} (fontconfig)"


def plan_fonts(names: list[str], typst: str) -> FontPlan:
    """How to give Typst each of ``names``, face names as fontconfig spells them."""
    plan = FontPlan()
    known = typst_families(typst)
    seen: set[str] = set()
    for name in names:
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        faces = fontconfig_faces(name)
        if faces is None or known is None:
            continue  # nothing to compare with: leave the name to Typst
        typst_faces = known.get(key)
        if not faces:
            if typst_faces is None:
                plan.missing.append(name)
            continue
        if typst_faces is not None and _typst_selects(typst_faces, faces):
            continue
        typst_alias = alias(name)
        plan.names[name] = typst_alias
        for face in _selected_faces(name, faces):
            plan.copies.append((face.file, face.index, typst_alias))
    return plan


def write_font_directory(plan: FontPlan, directory: Path) -> list[str]:
    """Write the plan's renamed copies into ``directory``. Returns warnings.

    A face that cannot be read or renamed is left out (its name falls back as before), and
    the plan stops mapping its name only if no face of it could be written.
    """
    from fontTools.ttLib import TTFont

    warnings = []
    directory.mkdir(parents=True, exist_ok=True)
    written: dict[str, int] = {}
    for k, (file, index, family) in enumerate(plan.copies):
        try:
            font = TTFont(file, fontNumber=index, lazy=True)
            table = font["name"]
            for name_id in (1, *_DROPPED_NAME_IDS):
                table.removeNames(nameID=name_id)
            table.setName(family, 1, 3, 1, 0x409)
            suffix = ".otf" if "CFF " in font or "CFF2" in font else ".ttf"
            font.save(directory / f"face-{k}{suffix}")
            font.close()
            written[family] = written.get(family, 0) + 1
        except Exception as e:  # noqa: BLE001 - any unreadable font is skipped, not fatal
            warnings.append(f"cannot prepare the font {file} for Typst: {e}")
    for name, family in list(plan.names.items()):
        if not written.get(family):
            del plan.names[name]
    return warnings


def _chains(cfg: dict) -> list[tuple[str, list[str]]]:
    """Each face chain of a layout config (config.layout_config), with where it is set."""
    chains = []
    for script in ("hebrew", "latin"):
        if cfg.get(f"{script}_fonts"):
            chains.append(
                (f"typography.fonts.{script}", [e[0] for e in cfg[f"{script}_fonts"]])
            )
    for role, style in (cfg.get("styles") or {}).items():
        if style.get("font"):
            chains.append((f"typography.styles.{role}.font", list(style["font"])))
    return chains


def prepare_fonts(cfg: dict, typst: str, directory: Path) -> tuple[dict, list[str]]:
    """``cfg`` with each face named as Typst knows it, and warnings.

    Renamed copies of the faces that need them are written to ``directory``, which every
    Typst run of the book must then search (``build.font_paths``). Warns of a face that
    neither Typst nor fontconfig finds where it comes before the face the chain falls back
    to, since that face is the one the settings asked for.
    """
    chains = _chains(cfg)
    plan = plan_fonts([n for _, names in chains for n in names], typst)
    warnings = write_font_directory(plan, directory) if plan.copies else []
    missing = {n.casefold() for n in plan.missing}
    for where, names in chains:
        for k, name in enumerate(names):
            if name.casefold() not in missing:
                if k:
                    skipped = ", ".join(f"`{n}`" for n in names[:k])
                    warnings.append(
                        f"{where}: Typst cannot find {skipped}; it sets the text in "
                        f"`{name}`"
                    )
                break
        else:
            warnings.append(
                f"{where}: Typst cannot find any of "
                + ", ".join(f"`{n}`" for n in names)
            )
    if not plan.names:
        return cfg, warnings
    out = dict(cfg)
    for script in ("hebrew", "latin"):
        if out.get(f"{script}_fonts"):
            out[f"{script}_fonts"] = [
                [plan.typst_name(e[0]), *e[1:]] for e in out[f"{script}_fonts"]
            ]
    if out.get("styles"):
        out["styles"] = {
            role: (
                {**style, "font": [plan.typst_name(n) for n in style["font"]]}
                if style.get("font")
                else style
            )
            for role, style in out["styles"].items()
        }
    return out, warnings
