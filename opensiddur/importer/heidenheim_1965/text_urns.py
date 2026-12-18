"""The text URNs of the Rosh Hashanah volumes' passages that were first addressed by place.

A `siddur:` URN names a place in the book's order and holds no words of its own
(`specs/SIDDUR_URN_SCHEME.md`). The two Rosh Hashanah volumes' recipes address many
printed passages by their place (``rosh_hashanah/musaf/avot``, ``rosh_hashanah/morning_ashrei``
and the like). :data:`NAMES_FILE` gives each such passage, by that old address, the text URN
it is known by, and :func:`renamed` applies it to what every stage of both volumes writes or
checks, so a passage's parts keep their paths below its new name.

The table is shared by both days because the second day reuses many of the first day's
addresses. Rules (those of the Yom Kippur daytime volume): a passage takes its text's
name (``prayer:chatzi_kaddish``, ``prayer:hotzaat_sefer_torah/vayehi_binsoa``); a text
printed in more than one place in the volumes is qualified by the place it is printed
(``prayer:ashrei/minchah_rosh_hashanah``), until its printings are folded into one home;
the Amidah's parts are ``prayer:amidah/<service>_rosh_hashanah[_repetition][_day_two]/<part>``.

The recipes in sourcetexts keep the old addresses: they are reviewed records, and the
stages that read each other's files compare them by those addresses.

The Yom Kippur eve volume names its passages the same way, from its own table
(``marmorstein_yom_kippur_eve/text_urns.tsv``), with :func:`load_names`, :func:`renamer`
and :func:`rename` given that volume's projects.
"""

import collections
import re
from pathlib import Path

from opensiddur.exporter.urn import split_range
from opensiddur.importer.marmorstein_rosh_hashanah_1 import EXPANDED
from opensiddur.importer.marmorstein_rosh_hashanah_1 import PROJECTS as FIRST_DAY
from opensiddur.importer.marmorstein_rosh_hashanah_2 import PROJECTS as SECOND_DAY

NAMES_FILE = Path(__file__).with_name("text_urns.tsv")

TEXT = "urn:x-opensiddur:text:"
SIDDUR = TEXT + "siddur:"
_TEI = "{http://www.tei-c.org/ns/1.0}"

#: The projects these volumes write; a transclusion pinned to any other keeps its target.
PROJECTS = frozenset({*FIRST_DAY.values(), *SECOND_DAY.values(), EXPANDED})

#: The name that keeps an address a place.
KEEP = "="

#: The mark of a name that wraps the words of a place instead of renaming it.
WRAP = "+"

#: The mark of a name for what is below a place that keeps its own address: the
#: division already holds the text's own (or an enclosing text's) URN, and needs no wrap.
BELOW = ">"

#: Attributes that hold URNs.
URN_ATTRIBUTES = ("corresp", "target", "targetEnd", "source", "ref", "sameAs")


def load_names(path=NAMES_FILE):
    """Old `siddur:` address (without the URN prefix) -> text URN (``prayer:…``).

    Two addresses may not share a name: each printing keeps its own text URN until the
    printings are folded. A name ``=`` keeps a place below a renamed address as it is
    (a section of the service that printings name in their page breaks). A name written
    ``+prayer:…`` keeps the address's own division a place, which another edition's
    printing of the text shares, and moves its words into a division with the text URN
    inside it (:data:`WRAP`). A name written ``>prayer:…`` keeps the address a place
    and names only what is below it (:data:`BELOW`), for a division whose text is
    already named inside it.
    """
    names = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        old, new = line.split("\t")[:2]
        if old in names:
            raise ValueError(f"{old} is named twice")
        if new == KEEP:
            names[old] = "siddur:" + old
            continue
        if new.lstrip(WRAP + BELOW).startswith("siddur:") or ":" not in new:
            raise ValueError(f"{old} must be named by a text URN, not {new!r}")
        names[old] = new
    shared = [
        n
        for n, c in collections.Counter(names.values()).items()
        if c > 1 and not n.startswith("siddur:")
    ]
    if shared:
        raise ValueError("Two passages share a text URN: " + ", ".join(sorted(shared)))
    return names


def renamer(names):
    """A function rewriting every named address in a string, longest first.

    An address also renames the paths below it (``rosh_hashanah/musaf/avot/zokhrenu`` ->
    ``prayer:amidah/musaf_rosh_hashanah/avot/zokhrenu``), never a longer sibling
    (``rosh_hashanah/musaf/avot_close``).
    """
    wrapped = {old: new[1:] for old, new in names.items() if new.startswith(WRAP)}
    below = {
        **{old: new[1:] for old, new in names.items() if new.startswith(BELOW)},
        **wrapped,
    }

    def replace(match):
        old = match.group(1)
        if old in below:
            # The place itself stays; only what is below it is the text.
            return match.group(0) if match.group(2) != "/" else TEXT + below[old] + "/"
        return TEXT + names[old] + match.group(2)

    if not names:
        rewrite = lambda text: text  # noqa: E731
    else:
        pattern = re.compile(
            re.escape(SIDDUR)
            + "("
            + "|".join(re.escape(old) for old in sorted(names, key=len, reverse=True))
            + r")(?![a-z0-9_])(/?)"
        )
        rewrite = lambda text: pattern.sub(replace, text)  # noqa: E731
    rewrite.wrapped = {SIDDUR + old: TEXT + new for old, new in wrapped.items()}
    return rewrite


def _rename_value(value, rewrite, projects=PROJECTS):
    """One URN-holding attribute value, renamed.

    A transclusion pinned to a project outside these volumes (``…@hasiddur_hashalem-…``)
    names that project's own place, and keeps it. A range is renamed end by end: its end
    is written absolutely, below the start's namespace and work, so that it still
    resolves when only the start's prefix was renamed.
    """
    urn, at, project = value.partition("@")
    if at and project not in projects:
        return value
    if " " in urn or SIDDUR not in urn:
        return rewrite(urn) + at + project
    ends = split_range(urn)
    if ends is None:
        return rewrite(urn) + at + project
    start, end = (rewrite(u) for u in ends)
    work = start.split("/", 1)[0]
    if not end.startswith(work + "/"):
        raise ValueError(
            f"The renamed range {value} would cross works: {start} … {end}"
        )
    return start + "-/" + end[len(work) + 1 :] + at + project


def _wrap(root, wrapped):
    """Move the content of each division of a wrapped place into one with its text URN."""
    changed = False
    for div in list(root.iter(_TEI + "div")):
        text = wrapped.get(div.get("corresp"))
        if text is None or any(
            child.get("corresp") == text for child in div if isinstance(child.tag, str)
        ):
            continue
        inner = div.makeelement(_TEI + "div", {"corresp": text})
        inner.text, div.text = div.text, None
        for child in list(div):
            inner.append(child)
        div.append(inner)
        changed = True
    return changed


def rename(root, rewrite, projects=PROJECTS):
    """Rename URNs in a document's attributes and idno text. True when anything changed.

    ``projects`` are the projects the table's volumes write: a transclusion pinned to
    any other keeps its target."""
    changed = _wrap(root, getattr(rewrite, "wrapped", {}))
    for element in root.iter():
        if not isinstance(element.tag, str):
            continue
        for attribute in URN_ATTRIBUTES:
            value = element.get(attribute)
            if value and SIDDUR in value:
                new = _rename_value(value, rewrite, projects)
                if new != value:
                    element.set(attribute, new)
                    changed = True
        if element.tag == _TEI + "idno" and element.text and SIDDUR in element.text:
            new = rewrite(element.text)
            if new != element.text:
                element.text = new
                changed = True
    return changed


_rewrite = None


def _shared_rewrite():
    global _rewrite
    if _rewrite is None:
        _rewrite = renamer(load_names())
    return _rewrite


def text_urn(urn):
    """The URN that ``urn``, an address the recipes use, is written as."""
    return _shared_rewrite()(urn)


def renamed(documents, obsolete=None):
    """``documents`` ((path, root, ...) tuples) with every old address renamed in place,
    and the reprints among them folded (their paths added to ``obsolete``)."""
    documents = list(documents)
    for document in documents:
        root = document[1]
        rename(root.getroot() if hasattr(root, "getroot") else root, _shared_rewrite())
    from .rosh_hashanah_reprints import fold

    return fold(documents, obsolete)
