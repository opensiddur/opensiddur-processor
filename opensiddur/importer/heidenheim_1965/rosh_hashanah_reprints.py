"""Reprinted passages of the Rosh Hashanah volumes transclude one home.

The volumes print many passages more than once: the opening verse of each Amidah,
the Musaf verses of the silent prayer again in the reader's repetition, the Shabbat
Shuvah blessings at each service. Once every printing has its own text name
(:mod:`.text_urns`), :data:`REPRINTS_FILE` folds a printing with the words of
another into that one, its *home*, as the Yom Kippur volume's reprints were folded
(:mod:`.reprints`):

* The reprint's page breaks move into the home, before the same words, and every
  break of the home's text names its printing in ``@ed``: the edition, then the
  ``siddur:`` place that prints it (``ed="1965 rosh_hashanah/musaf/repetition"``).
* The reprint's file is removed, with every URN it named, and every call of the
  reprint, in any file of the volumes or of the expanded book, sets the home.
* Where the printings word the text otherwise (a word pointed otherwise, a colon
  for a sof pasuq, a comma in the English), each printing named in the table's
  wording column is a wording of the home (``tei:choice``/``j:option``,
  ``urn:x-opensiddur:condition:<home>/<wording>``), and each call of a reprint
  declares its printing's wording around it. The home's own wording is the registry
  default. A run of differing words is at most :data:`MAX_RUN` words long.

The two volumes are built in several stages, and a stage writes a passage without
the services that print it, so the table, not the calls, says where each text is
printed: the ``siddur:`` place of its printing in each volume.
"""

import collections
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

from lxml import etree

from . import reprints
from .reprints import CONDITION, SIDDUR, TEXT, XML_ID, J, T
from .text_urns import FIRST_DAY, PROJECTS, SECOND_DAY

REPRINTS_FILE = Path(__file__).with_name("rosh_hashanah_reprints.tsv")
#: In the table's reprint column, the home's own line.
HOME = "="
#: In a place cell, ``<Hebrew place>|<English place>``, where the translation prints
#: a text first elsewhere (the first day's English volume has no weekday Minchah).
TRANSLATION = "|"
TRANSLATED = "-en"
#: The longest run of words two printings of one text may word otherwise.
MAX_RUN = 3
VOLUMES = {
    **{project: 1 for project in FIRST_DAY.values()},
    **{project: 2 for project in SECOND_DAY.values()},
}


@dataclass
class Table:
    """The folded reprints: their homes, wording names and places.

    Printings in different volumes may share a wording name (each volume's home
    holds its own printings' words).
    """

    groups: dict = field(default_factory=dict)  # home -> [reprint, …]
    names: dict = field(default_factory=dict)  # text -> wording name ("" = none)
    places: dict = field(default_factory=dict)  # text -> {volume: siddur: place}

    def home_of(self):
        return {r: home for home, printed in self.groups.items() for r in printed}

    def conditions(self, home):
        """The wording conditions of a home's printings, the home's first."""
        texts = [home] + self.groups[home]
        names = dict.fromkeys(self.names[t] for t in texts if self.names[t])
        return [f"{CONDITION}{home}/{name}" for name in names]


def load_table(path=REPRINTS_FILE):
    """The table: home, reprint (``=`` on the home's own line), wording name, and
    the place of the printing in the first and the second day's volume."""
    table = Table()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        home, text, name, first, second = (line.split("\t") + [""] * 5)[:5]
        if text == HOME:
            if home in table.groups:
                raise ValueError(f"{home} has two home lines")
            table.groups[home] = []
            text = home
        elif home not in table.groups:
            raise ValueError(f"{text}: its home {home} has no line before it")
        else:
            if text in table.names:
                raise ValueError(f"{text} is folded twice")
            table.groups[home].append(text)
        table.names[text] = name
        table.places[text] = {
            volume: place for volume, place in ((1, first), (2, second)) if place
        }
    for home, printed in table.groups.items():
        if not printed:
            raise ValueError(f"{home} has no reprint")
        if home in table.home_of():
            raise ValueError(f"{home} is a home and a reprint")
        texts = [home] + printed
        if any(table.names[t] for t in printed) and not table.names[home]:
            raise ValueError(f"{home}: its printings have wordings, but it has none")
        for volume in (1, 2):
            worded = [
                table.names[t]
                for t in texts
                if table.names[t] and volume in table.places[t]
            ]
            if len(set(worded)) != len(worded):
                raise ValueError(f"{home}: two printings share a wording name")
            # a break names its printing by place: two printings in one place
            # could not be told apart
            places = [
                table.places[t][volume] for t in texts if volume in table.places[t]
            ]
            if len(set(places)) != len(places):
                raise ValueError(f"{home}: two printings share a place")
    return table


_table = None


def shared_table():
    global _table
    if _table is None:
        _table = load_table()
    return _table


def home_urn(urn, table=None):
    """The URN that stands for ``urn`` once reprints are folded: a folded reprint, or
    a part of one, is its home."""
    table = shared_table() if table is None else table
    if not urn.startswith(TEXT):
        return urn
    path = urn[len(TEXT) :]
    home_of = table.home_of()
    while path:
        if path in home_of:
            return TEXT + home_of[path]
        path = path.rpartition("/")[0]
    return urn


def _place(table, text, volume, project):
    place = table.places[text].get(volume)
    if not place:
        raise ValueError(f"{project}: the table has no place for {text}")
    original, _, translation = place.partition(TRANSLATION)
    return translation if translation and project.endswith(TRANSLATED) else original


def _pages(named):
    """Scan image -> the printed page number of the volume's breaks."""
    pages = {}
    for root in named.values():
        for brk in root.iter(f"{T}pb"):
            if brk.get("facs") and brk.get("n"):
                pages.setdefault(brk.get("facs"), brk.get("n"))
    return pages


def _opening(division, text, pages, project):
    """A break for the page a printing opens on, where none stands before its
    first word: so a book that sets the printing links its own page, not another
    printing's (see :mod:`opensiddur.exporter.scan_links`)."""
    if any(words == 0 for _, words in text.breaks):
        return None
    facs = division.get("facs")
    if not facs:
        # a passage set within the page of the text before it names no page
        return None
    if facs not in pages:
        raise ValueError(f"{project}: no page for {division.get('corresp')}")
    return etree.Element(f"{T}pb", ed=reprints.EDITION, facs=facs, n=pages[facs])


def fold_texts(named, providers, home, printed, project, table):
    """Fold the reprints ``printed`` into ``home`` among one project's documents.

    Returns the names of the reprints' files.
    """
    volume = VOLUMES[project]
    pages = _pages(named)
    home_root, home_rows, home_text = reprints._passage(named, providers, home)
    if home_rows:
        raise ValueError(f"{project}: {home} is printed in rows")
    opening = _opening(home_root, home_text, pages, project)
    if opening is not None:
        reprints._put(home_text.slot(home_text.offset(0)), opening)
        home_text = reprints._Text(home_root)
    printings = []
    for reprint in printed:
        division, rows, text = reprints._passage(named, providers, reprint)
        opening = _opening(division, text, pages, project)
        if opening is not None:
            text.breaks.insert(0, (opening, 0))
        if rows:
            raise ValueError(f"{project}: {reprint} is printed in rows")
        if text.notes != home_text.notes:
            raise ValueError(f"{project}: {reprint} has other notes than {home}")
        if len(text.words) != len(home_text.words):
            raise ValueError(f"{project}: {reprint} divides {home}'s words otherwise")
        if text.text() != home_text.text() and not table.names[reprint]:
            raise ValueError(
                f"{project}: {reprint} words {home} otherwise; name its wording"
            )
        printings.append(
            SimpleNamespace(
                name=reprint,
                file=providers[reprint],
                text=text,
                place=_place(table, reprint, volume, project),
            )
        )
    home_place = _place(table, home, volume, project)
    reprints._place_breaks(home_text, home_place, printings)
    worded = [p for p in printings if table.names[p.name]]
    if worded:
        own = f"{CONDITION}{home}/{table.names[home]}"
        conditions = [own] + [
            f"{CONDITION}{home}/{table.names[p.name]}" for p in worded
        ]
        home_text = reprints._Text(home_root)
        reprints._wordings(home_text, worded, conditions, f"{project}: {home}", MAX_RUN)
        wording_of = {reprints._ed(home_place): own}
        for printing in printings:
            name = table.names[printing.name]
            wording_of[reprints._ed(printing.place)] = (
                f"{CONDITION}{home}/{name}" if name else own
            )
        _break_wordings(home_root, wording_of, conditions)
    return [p.file for p in printings]


#: Elements a choice of breaks may stand in; a break between blocks goes into the next.
_PHRASE = {f"{T}{name}" for name in ("p", "l", "ab", "seg", "hi", "q", "quote")}


def _break_wordings(root, wording_of, conditions):
    """Each printing's page breaks in that printing's wording (``j:option``).

    A book that sets one printing's words then has only that printing's pages to
    link: scan links choose among the breaks left in the compiled book, so the place
    each printing names decides only between printings of the same words (see
    :mod:`opensiddur.exporter.scan_links`). The breaks before the same words stand in
    one choice, an option per wording, empty where that printing turns no page there.
    """
    option_tag = f"{J}option"
    clusters, seen = [], set()
    for brk in root.iter(f"{T}pb"):
        if brk in seen or brk.get("ed") not in wording_of:
            continue
        if any(a.tag == option_tag for a in brk.iterancestors()):
            continue
        cluster = [brk]
        while (
            (following := cluster[-1].getnext()) is not None
            and following.tag == f"{T}pb"
            and following.get("ed") in wording_of
            and not (cluster[-1].tail or "").strip()
        ):
            cluster.append(following)
        seen.update(cluster)
        clusters.append(cluster)
    for cluster in clusters:
        parent = cluster[0].getparent()
        tail = cluster[-1].tail
        choice = etree.Element(f"{T}choice")
        options = {
            condition: etree.SubElement(choice, option_tag, corresp=condition)
            for condition in conditions
        }
        if parent.tag in _PHRASE:
            parent.insert(parent.index(cluster[0]), choice)
            choice.tail = tail
        else:
            # between blocks: before the first words of the next block
            block = cluster[-1].getnext()
            while block is not None and block.tag not in _PHRASE:
                block = next(iter(block), None)
            if block is None:
                raise ValueError(f"no words follow the break {cluster[0].get('facs')}")
            previous = cluster[0].getprevious()
            if previous is not None:
                previous.tail = (previous.tail or "") + (tail or "") or None
            else:
                parent.text = (parent.text or "") + (tail or "") or None
            choice.tail, block.text = block.text, None
            block.insert(0, choice)
        for brk in cluster:
            brk.tail = None
            options[wording_of[brk.get("ed")]].append(brk)


def _declare(call, identifier, conditions, own):
    declare = etree.Element(f"{J}declare")
    declare.set(XML_ID, identifier)
    fs = etree.SubElement(declare, f"{T}fs", type="opensiddur:variant")
    for condition in conditions:
        f = etree.SubElement(fs, f"{T}f", name=condition)
        etree.SubElement(f, f"{T}binary", value="true" if condition == own else "false")
    end = etree.Element(f"{J}endDeclare", target="#" + identifier)
    parent = call.getparent()
    parent.insert(parent.index(call), declare)
    end.tail, call.tail = call.tail, None
    parent.insert(parent.index(call) + 1, end)


def set_homes(name, root, project, table):
    """Every call of a folded reprint in ``root`` sets its home, declaring the
    reprint's wording; a page reference to it refers to the place that prints it."""
    home_of = table.home_of()

    def folded(value):
        urn, at, edition = (value or "").partition("@")
        if not urn.startswith(TEXT) or urn[len(TEXT) :] not in home_of:
            return None
        if at and edition not in PROJECTS:
            return None
        return urn[len(TEXT) :], at + edition

    used = {element.get(XML_ID) for element in root.iter() if element.get(XML_ID)}
    stem = name.removesuffix(".xml")
    for call in list(root.iter(f"{J}transclude")):
        found = folded(call.get("target"))
        if found is None:
            continue
        reprint, edition = found
        home = home_of[reprint]
        end = folded(call.get("targetEnd"))
        if call.get("targetEnd") and (end is None or end[0] != reprint):
            raise ValueError(f"{name}: a range sets {reprint} in part")
        call.set("target", TEXT + home + edition)
        if end is not None:
            call.set("targetEnd", TEXT + home + end[1])
        if table.names[reprint]:
            number = 1
            while f"{stem}_wording_{number}" in used:
                number += 1
            identifier = f"{stem}_wording_{number}"
            used.add(identifier)
            own = f"{CONDITION}{home}/{table.names[reprint]}"
            _declare(call, identifier, table.conditions(home), own)
    for ref in root.iter(f"{T}ref"):
        found = folded(ref.get("target"))
        if ref.get("type") != "page" or found is None:
            continue
        if project not in VOLUMES:
            raise ValueError(f"{name}: a page reference to the reprint {found[0]}")
        place = _place(table, found[0], VOLUMES[project], project)
        ref.set("target", SIDDUR + place + found[1])


def fold(documents, obsolete=None, table=None):
    """Fold the table's reprints among ``documents`` ((path, root, ...) tuples).

    A group is folded in a volume whose documents hold its home, with those of its
    reprints that volume prints; their paths are added to ``obsolete``. Every call
    of a reprint sets its home. Returns the documents left.
    """
    table = shared_table() if table is None else table
    by_project = collections.defaultdict(dict)
    for document in documents:
        root = document[1]
        root = root.getroot() if hasattr(root, "getroot") else root
        by_project[Path(document[0]).parent.name][Path(document[0]).name] = root
    removed = set()
    for project, named in by_project.items():
        if project not in VOLUMES:
            continue
        providers = reprints._providers(named)
        for home, printed in table.groups.items():
            here = [reprint for reprint in printed if reprint in providers]
            if home not in providers:
                if here:
                    raise ValueError(f"{project}: {here[0]} is printed without {home}")
                continue
            if not here:
                continue
            for gone in fold_texts(named, providers, home, here, project, table):
                removed.add((project, gone))
                del named[gone]
    for project, named in by_project.items():
        for name, root in named.items():
            set_homes(name, root, project, table)
    if removed and obsolete is None:
        raise ValueError(f"Nowhere to remove folded reprints: {sorted(removed)[0]}")
    kept = []
    for document in documents:
        path = Path(document[0])
        if (path.parent.name, path.name) in removed:
            obsolete.append(path)
        else:
            kept.append(document)
    return kept
