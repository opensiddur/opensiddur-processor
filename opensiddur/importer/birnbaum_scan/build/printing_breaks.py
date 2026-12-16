"""Give every printing of a shared text its own page breaks, in the text's home.

Birnbaum prints many texts more than once, and keeps one copy of each (its *home*), which
every printing transcludes. A page break says which printing it belongs to in its second
``@ed`` token, the ``siddur:`` path of the section printing it (``ed="1949 chol/arvit/amidah"``;
see ``specs/SIDDUR_URN_SCHEME.md``), and ``scan_links`` links the break whose printing is
the section the compiled book uses the text in.

Three things the prayer modules write do not say that yet, and this pass, run over the whole
project once every file is written, settles them:

1. **Printings named in words.** A module whose pages span several sections names them all
   with one word sigil (``"1949 festival musaf"``), which ``scan_links`` cannot compare with
   a section, so a home printed both there and elsewhere linked only the other printing. Each
   such break is renamed by the section that prints it: the section around it in a spine, or,
   in a home, the section of the spine printing whose page it falls on (the printing whose
   last page before the text is the nearest at or before the break's).
2. **Opening pages in the spine.** When a page begins with a shared text, its break stood in
   the spine, before the transclusion, so a book that transcludes the text in its own spine
   (the expanded siddur) had to copy Birnbaum's spine breaks to link it. The break moves into
   the home, at its start, where every book that sets the text finds it.
3. **Two printings in one section.** A home printed twice in a section whose name the module
   gives every break (``"1949 shabbat/musaf"``) cannot tell its printings apart. Their
   breaks, opening and page turns, are renamed by the narrower section each is printed in.

A break before a milestone that opens a home, and inside no other, is outside every range
that transcludes it; it moves inside the range, after the milestone.
"""

import re
from collections import defaultdict
from dataclasses import dataclass, field, replace

from lxml import etree

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
SIDDUR = "urn:x-opensiddur:text:siddur:"
_PB = f"{{{TEI}}}pb"
_DIV = f"{{{TEI}}}div"
_MILESTONE = f"{{{TEI}}}milestone"
_TRANSCLUDE = f"{{{J}}}transclude"
_PB_RE = re.compile(r"<tei:pb\b[^>]*/>")


class PrintingError(ValueError):
    """The project's printings cannot be told apart by section."""


def _unpinned(urn: str) -> str:
    return urn.split("@", 1)[0]


def _page(pb) -> int | None:
    n = pb.get("n") or ""
    return int(n) if n.isdigit() else None


def _edition_and_printing(pb) -> tuple[str, str]:
    tokens = (pb.get("ed") or "").split()
    return (tokens[0] if tokens else ""), " ".join(tokens[1:])


def _is_path(printing: str) -> bool:
    return "/" in printing


def _matches(printing: str, section: str) -> bool:
    """Whether a printing names the section, a unit inside it or one enclosing it."""
    return _within(printing, section) or _within(section, printing)


def _within(path: str, section: str) -> bool:
    """Whether `section` is the unit `path` or a unit inside it."""
    return section == path or section.startswith(path + "/")


def _whitespace(text: str | None) -> bool:
    return not (text or "").strip()


def _next_element(element):
    if not _whitespace(element.tail):
        return None
    sibling = element.getnext()
    while sibling is not None and not isinstance(sibling.tag, str):
        if not _whitespace(sibling.tail):
            return None
        sibling = sibling.getnext()
    return sibling


@dataclass
class _File:
    name: str
    text: str
    root: etree._Element
    breaks: list = field(default_factory=list)
    #: Edits on the original text: (start, end, replacement).
    edits: list = field(default_factory=list)

    def span(self, pb) -> tuple[int, int]:
        match = self.pb_spans[self.breaks.index(pb)]
        return match.start(), match.end()


@dataclass
class _Caller:
    """A spine transclusion of a home."""

    file: _File
    element: etree._Element
    section: str
    page: int | None
    opening: etree._Element | None = None
    #: The structural divisions it is printed through, which several sections print.
    via: tuple = ()


class _Project:
    def __init__(self, texts: dict[str, str]):
        self.files = {}
        for name, text in texts.items():
            root = etree.fromstring(text.encode("utf-8"))
            f = _File(name, text, root)
            f.breaks = list(root.iter(_PB))
            f.pb_spans = list(_PB_RE.finditer(text))
            scope = root.find(f".//{{{TEI}}}biblScope[@unit='pages']")
            f.pages = (
                (int(scope.get("from")), int(scope.get("to")))
                if scope is not None and scope.get("from", "").isdigit()
                else None
            )
            if len(f.pb_spans) != len(f.breaks):
                raise PrintingError(f"{name}: page breaks not written by pb()")
            self.files[name] = f
        self.owner = {}
        self.homes = defaultdict(list)
        for f in self.files.values():
            for element in f.root.iter(_DIV, _MILESTONE):
                self.owner[element] = f
                if element.get("corresp"):
                    self.homes[element.get("corresp")].append(element)
            for element in f.root.iter(_TRANSCLUDE, _PB):
                self.owner[element] = f
        self._callers = {}
        self.transclusions = defaultdict(list)
        for f in self.files.values():
            for t in f.root.iter(_TRANSCLUDE):
                self.transclusions[_unpinned(t.get("target") or "")].append(t)

    def home(self, urn: str):
        found = self.homes.get(urn, [])
        return found[0] if len(found) == 1 else None

    def first_text(self, home):
        """The home whose words a home begins with: itself, or, when it opens with a
        transclusion, the text that transclusion sets, and so on down."""
        seen = set()
        while home is not None and home.tag == _DIV and id(home) not in seen:
            seen.add(id(home))
            if not _whitespace(home.text):
                break
            first = next(
                (c for c in home if isinstance(c.tag, str) and c.tag != _PB), None
            )
            if first is None or first.tag != _TRANSCLUDE or first.get("targetEnd"):
                break
            inner = self.home(_unpinned(first.get("target") or ""))
            if inner is None:
                break
            home = inner
        return home

    def section(self, element) -> str | None:
        """The section a spine element is in, or None inside a home.

        A structural division several sections transclude (Hodu, at weekday and Sabbath
        Pesukei de-Zimra) is printed in each of them: it is a home here, not a section.
        """
        for ancestor in element.iterancestors(_DIV):
            urn = ancestor.get("corresp")
            if urn:
                if not urn.startswith(SIDDUR) or self.shared(urn):
                    return None
                return urn[len(SIDDUR) :]
        return None

    def in_shared_division(self, element) -> bool:
        """Whether `element` is in a structural division several places transclude, and in
        no text inside it."""
        for ancestor in element.iterancestors(_DIV):
            urn = ancestor.get("corresp")
            if urn:
                return urn.startswith(SIDDUR) and self.shared(urn)
        return False

    def shared(self, urn: str) -> bool:
        """Whether a structural division is transcluded more than once."""
        return len(self.transclusions.get(urn, ())) > 1

    @staticmethod
    def enclosing_homes(element) -> list[str]:
        """The URNs of the homes an element of a text may be printed by, nearest first.

        A break just before the milestone opening a range belongs to that range; then the
        ranges opened before it, inside its division, and the divisions around it.
        """
        found = []
        following = _next_element(element)
        if following is not None and following.tag == _MILESTONE:
            found.append(following.get("corresp"))
        division = next(
            (a for a in element.iterancestors(_DIV) if a.get("corresp")), None
        )
        for milestone in element.xpath(
            "preceding::tei:milestone[@corresp]", namespaces={"tei": TEI}
        )[::-1]:
            if division is not None and division not in milestone.iterancestors(_DIV):
                break
            found.append(milestone.get("corresp"))
        for ancestor in element.iterancestors(_DIV):
            if ancestor.get("corresp"):
                found.append(ancestor.get("corresp"))
                # A division printed as ranges of its verses (a psalm in Hallel).
                first = next(iter(ancestor.iter(_MILESTONE)), None)
                if first is not None:
                    found.append(first.get("corresp"))
        return [urn for urn in found if urn]

    def printers(self, element, seen=frozenset()) -> list["_Caller"]:
        """The spine printings of the homes around `element`.

        Every home around it is printed wherever it is: a verse's own quotation, and the
        prayer it is a verse of.
        """
        section = self.section(element)
        if section is not None:
            return [
                _Caller(
                    self.owner[element], element, section, self.page_before(element)
                )
            ]
        found = []
        for urn in self.enclosing_homes(element):
            if urn.startswith(SIDDUR) and not self.shared(urn):
                found.append(
                    _Caller(
                        self.owner[element],
                        element,
                        urn[len(SIDDUR) :],
                        self.page_before(element),
                    )
                )
                break
            callers = self.callers(urn, seen)
            if urn.startswith(SIDDUR):
                path = urn[len(SIDDUR) :]
                callers = [replace(c, via=(path, *c.via)) for c in callers]
            found.extend(
                c for c in callers if all(c.element is not f.element for f in found)
            )
        return found

    def break_printers(self, pb) -> list["_Caller"]:
        """Where the texts around a page break are printed.

        A break is read against the places above the text it is in, never the divisions
        of its own file: those name the text, not where it is used. So even a break in a
        spine is printed wherever the spine is transcluded.
        """
        found = []
        for urn in self.enclosing_homes(pb):
            for c in self.callers(urn):
                if all(c.element is not f.element for f in found):
                    found.append(c)
        return found

    def outer_sections(self, section: str, seen=frozenset()) -> set[str]:
        """The sections that print the section `section`, through every level above it."""
        urn = SIDDUR + section
        if urn in seen:
            return set()
        found = set()
        for c in self.callers(urn):
            found |= {c.section, *c.via} | self.outer_sections(c.section, seen | {urn})
        return found

    @staticmethod
    def page_before(element) -> int | None:
        pages = [
            _page(pb)
            for pb in element.xpath("preceding::tei:pb", namespaces={"tei": TEI})
        ]
        pages = [p for p in pages if p is not None]
        return pages[-1] if pages else None

    def callers(self, urn: str, seen=frozenset()) -> list[_Caller]:
        """Every spine transclusion that prints the home `urn`, through other homes."""
        if urn in seen:
            return []
        if urn in self._callers:
            return self._callers[urn]
        found = []
        for t in self.transclusions.get(urn, []):
            printers = self.printers(t, seen | {urn})
            if not printers and urn.startswith(SIDDUR):
                # Printed in no section: the book's own outline prints the unit as itself.
                printers = [
                    _Caller(self.owner[t], t, urn[len(SIDDUR) :], self.page_before(t))
                ]
            found.extend(printers)
        if not seen:
            self._callers[urn] = found
        return found


def _printing_of(callers: list[_Caller], page: int | None) -> _Caller | None:
    """The printing a page falls in.

    The spine printing it whose pages include it; among several, the one whose last page
    before the text is nearest. A text printed only in one section is printed there.
    """
    if len({c.section for c in callers}) == 1:
        return callers[0]
    if page is None:
        return None
    covering = [
        c
        for c in callers
        if c.file.pages and c.file.pages[0] <= page <= c.file.pages[1]
    ]
    if len({c.section for c in covering}) == 1:
        return covering[0]
    before = [c for c in covering or callers if c.page is not None and c.page <= page]
    if before:
        return max(before, key=lambda c: c.page)
    # Printed across nested sections (a wedding and its meal): the section holding both.
    shared = _common_section([c.section for c in covering])
    if shared:
        return _Caller(covering[0].file, covering[0].element, shared, None)
    return None


def _common_section(sections: list[str]) -> str:
    common = []
    for parts in zip(*(s.split("/") for s in sections)):
        if len(set(parts)) != 1:
            break
        common.append(parts[0])
    return "/".join(common) if sections else ""


def place(texts: dict[str, str]) -> dict[str, str]:
    """`texts` (file name -> TEI) with each printing's breaks named and in its home."""
    project = _Project(texts)
    renamed = {}  # pb element -> new printing
    report = []

    def printing(pb) -> str:
        return renamed.get(pb, _edition_and_printing(pb)[1])

    # 1. Each printing named by a section printing it. A module names its breaks by the
    # section it writes; a break whose name is no section printing its text, or is in
    # words, is renamed by the section of the printing its page falls in.
    for f in project.files.values():
        for pb in f.breaks:
            edition, name = _edition_and_printing(pb)
            if not name:
                continue
            printers = project.break_printers(pb)
            # The sections printing it, and a structural division several print as one.
            places = [p for c in printers for p in (c.section, *c.via)]
            outer = {o for c in printers for o in project.outer_sections(c.section)}
            if _is_path(name) and (
                any(_matches(name, place) for place in places)
                or any(_within(name, place) for place in outer)
            ):
                continue
            chosen = _printing_of(printers, _page(pb))
            if chosen is None:
                if not _is_path(name):
                    report.append(
                        f"{f.name}: page {pb.get('n')} ({name}) is in no section"
                    )
                continue
            if chosen.section != name:
                renamed[pb] = chosen.section

    # 2. Opening pages in the spine.
    moves = defaultdict(list)  # home urn -> callers with an opening break
    for urn in project.transclusions:
        home = project.home(urn)
        if home is None:
            continue
        for t in project.transclusions[urn]:
            section = project.section(t)
            in_container = section is None and project.in_shared_division(t)
            if section is None and not in_container:
                continue
            previous = t.getprevious()
            while previous is not None and not isinstance(previous.tag, str):
                previous = previous.getprevious()
            if (
                previous is None
                or previous.tag != _PB
                or not _whitespace(previous.tail)
                or not printing(previous)
                or not _is_path(printing(previous))
            ):
                continue
            if in_container:
                # A structural division several sections print: its break, named in step
                # 1 by the printing its page is in, says which.
                section = printing(previous)
            caller = _Caller(
                project.owner[t], t, section, project.page_before(t), previous
            )
            moves[urn].append(caller)
            name = printing(previous)
            if not _matches(name, section):
                # Named for the module's section, not the one transcluding the text: in
                # the home it is read against the latter.
                renamed[previous] = section
                for pb in home.iter(_PB):
                    if printing(pb) == name:
                        renamed[pb] = section

    # 3. Two printings in one section.
    for urn, openings in moves.items():
        home = project.home(urn)
        callers = project.callers(urn)
        for name in {printing(c.opening) for c in openings}:
            sharing = [c for c in callers if _within(name, c.section)]
            if len(sharing) < 2:
                continue
            sections = [c.section for c in sharing]
            if len(set(sections)) != len(sections) or name in sections:
                report.append(
                    f"{urn}: printed {len(sharing)} times in {name}, in sections "
                    f"{sorted(sections)}; its opening breaks stay in the spine"
                )
                for c in openings:
                    if printing(c.opening) == name:
                        c.opening = None
                continue
            for c in openings:
                if printing(c.opening) == name:
                    renamed[c.opening] = c.section
            # The home's own page turns of this printing belong to one of its printings.
            for pb in home.iter(_PB):
                if printing(pb) == name:
                    chosen = _printing_of(sharing, _page(pb))
                    if chosen is None:
                        raise PrintingError(
                            f"{urn}: page {pb.get('n')} of {name} is in no printing"
                        )
                    renamed[pb] = chosen.section

    # Apply.
    edits = defaultdict(list)
    inserts = defaultdict(list)  # (file, position) -> [(page, break)]
    for f in project.files.values():
        for pb in f.breaks:
            if pb in renamed:
                start, end = f.span(pb)
                edits[f.name].append(
                    (start, end, _with_printing(f.text[start:end], renamed[pb]))
                )
    for urn, openings in moves.items():
        home = project.first_text(project.home(urn))
        hf = project.owner[home]
        for c in openings:
            if c.opening is None:
                continue
            start, end = c.file.span(c.opening)
            moved = _with_printing(c.file.text[start:end], printing(c.opening))
            edits[c.file.name] = [e for e in edits[c.file.name] if e[0] != start]
            edits[c.file.name].append((start, end, ""))
            already = [
                pb
                for pb in _opening_breaks(home)
                if pb.get("n") == c.opening.get("n")
                and printing(pb) == printing(c.opening)
            ]
            if not already:
                inserts[(hf.name, _insertion(hf, home))].append(
                    ((_page(c.opening) or 0, c.file.name, start), moved)
                )

    # A break before the milestone opening a home, inside no other home.
    for f in project.files.values():
        for pb in f.breaks:
            following = _next_element(pb)
            if (
                following is None
                or following.tag != _MILESTONE
                or not following.get("corresp")
            ):
                continue
            if any(a.get("corresp") for a in pb.iterancestors(_DIV)):
                continue
            previous = pb.xpath("preceding::tei:milestone[1]", namespaces={"tei": TEI})
            if previous and previous[0].get("corresp"):
                continue
            start, end = f.span(pb)
            text = f.text[start:end]
            if pb in renamed:
                text = _with_printing(text, renamed[pb])
            edits[f.name] = [e for e in edits[f.name] if e[0] != start]
            edits[f.name].append((start, end, ""))
            inserts[(f.name, _insertion(f, following))].append(
                ((-1, f.name, start), text)
            )

    for (name, position), breaks in inserts.items():
        joined = "".join(text for _, text in sorted(breaks, key=lambda b: b[0]))
        edits[name].append((position, position, joined))
    out = dict(texts)
    for name, changes in edits.items():
        text = texts[name]
        for start, end, replacement in sorted(
            changes, key=lambda e: (e[0], e[1]), reverse=True
        ):
            text = text[:start] + replacement + text[end:]
        out[name] = text
    place.report = report
    return out


def _with_printing(pb_text: str, printing: str) -> str:
    return re.sub(
        r'ed="([^" ]*)[^"]*"',
        lambda m: f'ed="{m.group(1)} {printing}"',
        pb_text,
        count=1,
    )


def _opening_breaks(home):
    """The breaks at the very start of a home, before any of its words."""
    found = []
    if home.tag == _MILESTONE:
        node = _next_element(home)
        while node is not None and node.tag == _PB:
            found.append(node)
            node = _next_element(node)
        return found
    if not _whitespace(home.text):
        return found
    for child in home:
        if not isinstance(child.tag, str):
            continue
        if child.tag != _PB:
            break
        found.append(child)
    return found


def _insertion(f: _File, home) -> int:
    """Where a break at the start of a home goes in its file's text."""
    urn = re.escape(home.get("corresp"))
    tag = "milestone" if home.tag == _MILESTONE else "div"
    matches = list(re.finditer(rf'<tei:{tag}\b[^>]*\bcorresp="{urn}"[^>]*>', f.text))
    if len(matches) != 1:
        raise PrintingError(
            f"{f.name}: {home.get('corresp')} opens {len(matches)} times"
        )
    return matches[0].end()


def follow(
    texts: dict[str, str], leading: dict[str, str], offset: int
) -> dict[str, str]:
    """`texts` with each break named as `leading` names the facing page's break.

    A translation's page faces its original's (Birnbaum's English page `n` faces Hebrew
    page `n - 1`), and the compiled book reads both columns' breaks of a text as one group,
    so the two must name their printings alike. A break takes the name of the facing
    page's break in the same file, in order.
    """
    names = {}
    for name, text in leading.items():
        pages = defaultdict(list)
        for match in _PB_RE.finditer(text):
            n = re.search(r'\bn="(\d+)"', match.group())
            ed = re.search(r'\bed="([^"]*)"', match.group())
            if n and ed:
                pages[int(n.group(1))].append(ed.group(1))
        names[name] = pages
    out = {}
    for name, text in texts.items():
        seen = defaultdict(int)

        def rename(match, name=name, seen=seen):
            n = re.search(r'\bn="(\d+)"', match.group())
            if not n or name not in names:
                return match.group()
            page = int(n.group(1))
            facing = names[name].get(page - offset)
            if not facing:
                return match.group()
            ed = facing[min(seen[page], len(facing) - 1)]
            seen[page] += 1
            return re.sub(r'\bed="[^"]*"', f'ed="{ed}"', match.group(), count=1)

        out[name] = _PB_RE.sub(rename, text)
    return out


def place_files(paths, leading=None, offset=1) -> list[str]:
    """Run :func:`place` over the project files at `paths`, in place.

    With `leading`, the directory of the project this one translates, each break then
    takes the name of the facing page's break there (:func:`follow`). Returns the report.
    """
    from pathlib import Path

    paths = {Path(p).stem: Path(p) for p in paths}
    texts = {name: p.read_text(encoding="utf-8") for name, p in paths.items()}
    out = place(texts)
    report = list(place.report)
    if leading is not None:
        original = {
            p.stem: p.read_text(encoding="utf-8")
            for p in sorted(Path(leading).glob("*.xml"))
        }
        out = follow(out, original, offset)
    for name, text in out.items():
        if text != texts[name]:
            paths[name].write_text(text, encoding="utf-8")
    return report
