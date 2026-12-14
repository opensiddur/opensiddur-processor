"""Compiled JLPTEI to Typst markup, for the Typst PDF engine (opensiddur-processor#86).

Turns compiled linear XML (``python -m opensiddur.exporter.compiler``) into a sequence of
Typst *units*: a heading, a full-width block or an aligned pair. ``build.py`` writes the units
into one document or into windows, and ``osd.typ`` lays them out. It covers what the humash,
the siddurs and the haggadot use, under every typography setting.
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field

from lxml import etree

from opensiddur.exporter.cli_common import prepare_compiled_tree

TEI = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
P = "http://jewishliturgy.org/ns/processing"
XML = "http://www.w3.org/XML/1998/namespace"


def q(ns: str, name: str) -> str:
    return f"{{{ns}}}{name}"


_SPECIAL = re.compile(r"([\\#\[\]*_`$<>@~=/+])")


def esc(text: str) -> str:
    """Escape text for Typst markup, on one line."""
    text = re.sub(r"\s+", " ", text)
    return _SPECIAL.sub(r"\\\1", text)


def lit(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


RTL = ("he", "arc", "yi")


def is_rtl(lang: str) -> bool:
    return lang.split("-")[0] in RTL and not lang.endswith("-latn")


@dataclass
class Unit:
    kind: str  # "head" | "full" | "pair"
    src: str
    heads: dict = field(
        default_factory=dict
    )  # headings this unit sets: level or section key
    notes: int = 0  # footnotes it holds
    parts: tuple[str, str] | None = None  # (first, second) of a pair, for facing pages
    sticky: bool = False  # kept with the next block
    hl: list = field(
        default_factory=list
    )  # (side, level, text) of the headings it sets


SHOWN_MILESTONES = ("aliyah", "maftir")

#: tei:hi rend tokens and the typography.styles role each is set in, as the stylesheet
#: maps them; a hi with several tokens nests them in order.
HI_ROLES = {
    "small-caps": "highlight_small_caps",
    "smallcaps": "highlight_small_caps",
    "italic": "highlight_italic",
    "bold": "highlight_bold",
    "large": "highlight_large",
    "small": "highlight_small",
}
RAISED = ("sup", "superscript", "suspended", "raised")


RUN_INLINE = {
    "hi",
    "seg",
    "choice",
    "foreign",
    "q",
    "quote",
    "emph",
    "w",
    "pc",
    "lb",
    "ref",
    "rs",
    "divineName",
    "read",
    "written",
}

INLINE_PARENTS = {
    "conditional",
    "p",
    "ab",
    "l",
    "seg",
    "hi",
    "choice",
    "option",
    "read",
    "written",
    "q",
    "quote",
    "foreign",
    "emph",
    "title",
    "name",
}


class Emitter:
    def __init__(self) -> None:
        self.units: list[Unit] = []
        self.notes = 0
        self.side = "L"
        self.item_heads: dict[str, str] = {}
        self.head_list: list = []
        self.front: list[str] = []
        self.in_pair = False
        self.pending = ""
        self.interleaved = False
        # notes.placement: footnote, endnote (marks numbered here, the notes collected in
        # `endnotes` as (serial, right-to-left, source) and set after the text) or none.
        self.note_placement = "footnote"
        # headings.from, bookmarks.from, instructions.from: which of a pair's two titles and
        # rubrics are set (combined, primary, alt; both for headings and rubrics).
        self.headings_from = "combined"
        self.facing = False
        self.bookmarks_from = "combined"
        self.instructions_from = "both"
        # The second text's headings, in order, and how many of the first text's have been
        # set: a first-text heading's bookmark is named from its partner.
        self.bm_partners: list[str] = []
        self.bm_k = 0
        self.endnotes: list[tuple[int, bool, str]] = []

    # ---- inline content -------------------------------------------------------------
    def inline(self, el, lang: str) -> str:
        out = [esc(el.text or "")] if el.text else []
        for child in el:
            out.append(self.node(child, lang))
            if child.tail:
                out.append(esc(child.tail))
        # A closing bracket follows the bracketed word, not the space after it.
        # So does one that would otherwise open the next paragraph.
        return re.sub(
            r"((?:\s|#parbreak\(\);)+)(#condclose\(\);)", r"\2\1", "".join(out)
        )

    def node(self, el, lang: str) -> str:
        if not isinstance(el.tag, str):
            return ""
        lang = el.get(q(XML, "lang"), lang)
        tag = etree.QName(el)
        name = tag.localname
        if tag.namespace == TEI:
            if name == "milestone":
                unit = el.get("unit", "")
                n = el.get("n", "")
                if unit == "verse":
                    return f"#vno({lit(n)});"
                if unit == "chapter":
                    # As the stylesheet does: a chapter number is printed inside a Bible
                    # book; elsewhere a heading names the section, and only the running
                    # heads' mark is kept.
                    if any(
                        a.get("type") == "book" for a in el.iterancestors(q(TEI, "div"))
                    ):
                        return f"#chno({lit(n)});"
                    return f"#chmark({lit(n)});"
                if unit.split(".")[0] in SHOWN_MILESTONES and n:
                    return f"#aliyah[{esc(n)}];"
                if unit == "parsha" and n:
                    return f"#parsha[{esc(n)}];"
                if unit == "citation" and n:
                    # A reading's source, on a line of its own (styles.citation).
                    return f" #parbreak(); #citation[{esc(n)}]; "
                if el.get("rend") == "****":
                    return " #parbreak(); #sectionsep(); "
                return ""
            if name == "hi":
                body = self.inline(el, lang)
                rend = el.get("rend", "")
                for token in rend.split():
                    if token in RAISED:
                        body = f"#raised[{body}];"
                    elif token in HI_ROLES:
                        body = f"#styled({lit(HI_ROLES[token])})[{body}];"
                return body
            if name == "foreign":
                return f'#styled("foreign")[{self.inline(el, lang)}];'
            if name == "note":
                if el.get("type") in ("instruction", "description"):
                    if self.drops_rubric():
                        return ""
                    parent = el.getparent()
                    pname = etree.QName(parent).localname if parent is not None else ""
                    body = self.inline(el, lang)
                    if el.get(SKIP):
                        # The link past the scope it announces, on the rubric's own line.
                        body += f"#skiplink({sstr(el.get(SKIP))});"
                    # A rubric announcing a passage of whole blocks (its scope opener
                    # stands between blocks) is set on lines of its own, as reledmac.xslt
                    # sets it (OSInstructionBlock).
                    between_blocks = pname == "conditional" and not parent.xpath(
                        "ancestor::tei:p or ancestor::tei:l or ancestor::tei:ab",
                        namespaces={"tei": TEI},
                    )
                    if pname not in INLINE_PARENTS or between_blocks:
                        # A rubric on lines of its own stays with what it introduces, and is
                        # set in its own direction (the block's direction is set outside it).
                        d = "rtl" if is_rtl(lang) else "ltr"
                        return (
                            f" #parbreak(); #{{set text(dir: {d}); set align(start); "
                            f"block(sticky: true, rubric[{body}])}}; "
                        )
                    if not is_rtl(lang):
                        body = f"#en-i[{body}]"
                        around = next(
                            (
                                a.get(q(XML, "lang"))
                                for a in el.iterancestors()
                                if a.get(q(XML, "lang"))
                            ),
                            "he",
                        )
                        if is_rtl(around) and len("".join(el.itertext())) < 70:
                            # A short English rubric in a Hebrew line is kept on one
                            # line, so it reads as one phrase beside what it governs.
                            body = f"#box[{body}]"
                    return f" #rubric[{body}]; "
                if self.note_placement == "none":
                    # Dropped, anchor and all.
                    return ""
                if self.note_placement == "endnote" and not any(
                    etree.QName(a).localname == "titlePage" for a in el.iterancestors()
                ):
                    serial = len(self.endnotes) + 1
                    self.endnotes.append((serial, is_rtl(lang), self.inline(el, lang)))
                    return f"#endmark({serial});"
                self.notes += 1
                body = self.inline(el, lang)
                if is_rtl(lang):
                    return f"#footnote[{body}];"
                return f"#footnote[{body}]<en-note>"
            if name == "lb":
                return " #linebreak(); "
            if name == "choice":
                opts = el.findall(q(J, "option"))
                if opts:
                    first = self.inline(opts[0], lang)
                    rest = " ".join(
                        f'(#styled("alternative_reading")[{self.inline(o, lang)}];)'
                        for o in opts[1:]
                    )
                    return f"{first} {rest}"

                def form(f, role):
                    return f"#styled({lit(role)})[{self.inline(f, lang)}];"

                # As the stylesheet: one form of an abbreviation or an edition error
                # (the compiled choice holds the one the book reads), each in its role.
                for first, second in (("abbr", "expan"), ("corr", "sic")):
                    roles = {
                        "abbr": "abbreviation",
                        "expan": "expansion",
                        "corr": "correction",
                        "sic": "printed_error",
                    }
                    f = el.find(q(TEI, first))
                    if f is None:
                        f = el.find(q(TEI, second))
                    if f is not None:
                        return form(f, roles[etree.QName(f).localname])
                read = el.find(q(J, "read"))
                written = el.find(q(J, "written"))
                if read is not None and written is not None:
                    return f"{form(read, 'qere')} ({form(written, 'ketiv')})"
                if read is not None:
                    return form(read, "qere")
                if written is not None:
                    return form(written, "ketiv")
                return self.inline(el, lang)
            if name == "anchor" and el.get("type") == "page-label":
                # A page reference's destination; the build maps labels to pages.
                return f"#anchor-label({sstr(el.get('n', ''))});" + self.inline(
                    el, lang
                )
            if name == "ref" and el.get("type") == "page":
                return f"#page-ref({sstr(el.get('target', ''))});"
            if name == "ref" and el.get(q(P, "local-target")):
                return f'#ref-link({sstr(el.get(q(P, "local-target")))})[#styled("reference")[{self.inline(el, lang)}]];'
            if name == "anchor":
                return self.inline(el, lang)  # a note may hang on it
            if name == "pb" and el.get(q(P, "scan-link")) == "true" and el.get("facs"):
                # A link to the scan of the page; osd.typ sets it inline or in the margin.
                side = self.side if self.in_pair else ""
                return f"#scan-link({sstr(el.get('facs'))}, {lit(side)});"
            if name in ("pb", "fs"):
                return ""
            if name == "l" and etree.QName(el.getparent()).localname == "lg":
                # The lines of a stanza are lines of one paragraph; stanzas are paragraphs.
                return (
                    f'#styled("poetry_line")[{self.inline(el, lang)}]; #linebreak(); '
                )
            if name == "lg":
                body = re.sub(
                    r"\s*#linebreak\(\);\s*$", "", self.inline(el, lang).strip()
                )
                return body + " #parbreak(); "
            if name == "l":
                return f'#styled("poetry_line")[{self.inline(el, lang)}]; #parbreak(); '
            if name == "item":
                return f'#styled("list_item")[{self.inline(el, lang)}]; #parbreak(); '
            if name in ("p", "ab"):
                return self.inline(el, lang) + " #parbreak(); "
            if name == "head":
                level = head_level(el)
                text = "".join(el.itertext()).strip()
                key = "section-alt" if self.side == "R" else "section"
                self.item_heads[key] = text
                self.head_list.append((self.side, min(level, 6), text))
                bm = ""
                if self.side == "L":
                    partner = (
                        self.bm_partners[self.bm_k]
                        if self.in_pair and self.bm_k < len(self.bm_partners)
                        else ""
                    )
                    self.bm_k += 1
                    bm = f"#bm({min(level, 6)}, {sstr(self.bookmark(text, partner))});"
                return f"{bm}#sidehead({lit(self.side)}, {min(level, 6)}, [{self.inline(el, lang)}]); "
            return self.inline(el, lang)
        if tag.namespace == J:
            if name in ("conditional",):
                if not el.get(q(XML, "id")):
                    return ""
                # The stylesheet's markers (classify_conditionals): none for a silent
                # scope, the rubric alone for one it announces, brackets in running text,
                # a rule around blocks. A rubric inside says when it is said; the marker
                # follows it.
                kind = el.get(OPEN, "bracket")
                if kind == "none":
                    return ""
                lead = self.inline(el, lang).strip()
                if kind == "rule":
                    return "#condrule();" + lead
                if kind == "note":
                    return lead
                return (lead + " " if lead else "") + "#condopen();"
            if name == "endConditional":
                kind = el.get(CLOSE, "bracket")
                src = {"none": "", "rule": "#condrule();"}.get(kind, "#condclose();")
                if el.get(SKIP_TARGET):
                    src += f"#anchor-label({sstr(el.get(SKIP_TARGET))});"
                return src
            if name in ("any", "all", "none", "one"):
                return ""
            return self.inline(el, lang)
        return self.inline(el, lang)

    def drops_rubric(self) -> bool:
        """instructions.from: whether this side's rubrics are left out of a pair."""
        if not self.in_pair:
            return False
        return (self.instructions_from == "primary" and self.side == "R") or (
            self.instructions_from == "alt" and self.side == "L"
        )

    def bookmark(self, first: str, second: str) -> str:
        """bookmarks.from: the outline title of a section titled ``first`` and ``second``."""
        if not second:
            return first
        if self.bookmarks_from == "alt":
            return second
        if self.bookmarks_from == "combined" and second != first:
            return f"{first} \u00b7 {second}"
        return first

    def item(self, item) -> str:
        lang = item.get(q(XML, "lang"), "he")
        body = self.inline(item, lang).strip()
        body = strip_trailing_parbreaks(body)
        wrap = "he" if is_rtl(lang) else "en"
        return f"#{wrap}[{body}]"

    # ---- block structure ------------------------------------------------------------
    def walk(self, el, lang: str = "he") -> None:
        """Blocks become units. Text and inline elements standing between blocks (a
        transclusion that starts or ends mid-paragraph) are gathered into a paragraph."""
        run: list[str] = []
        texty = False
        if el.text and el.text.strip():
            run.append(esc(el.text))
            texty = True
        for child in el:
            if isinstance(child.tag, str):
                name = etree.QName(child).localname
                clang = child.get(q(XML, "lang"), lang)
                if name == "note" and not texty and child.get("type") != "instruction":
                    # A note anchored before the run's first word opens it.
                    self.pending += self.node(child, clang)
                elif name in RUN_INLINE or (
                    texty
                    and name
                    in (
                        "milestone",
                        "note",
                        "anchor",
                        "pb",
                        "conditional",
                        "endConditional",
                    )
                ):
                    run.append(self.node(child, clang))
                    texty = True
                else:
                    self.flush_run(run, lang)
                    texty = False
                    self.block(child, lang)
            if child.tail and child.tail.strip():
                run.append(esc(child.tail))
                texty = True
        self.flush_run(run, lang)

    def flush_run(self, run: list[str], lang: str) -> None:
        body = "".join(run).strip()
        run.clear()
        if not body.replace("#parbreak();", "").strip():
            return
        body = self.pending + body
        self.pending = ""
        wrap = "he" if is_rtl(lang) else "en"
        self.notes += body.count("#footnote[")
        self.units.append(
            Unit("full", f"#{wrap}[{body}]\n", notes=body.count("#footnote["))
        )

    def block(self, child, lang: str) -> None:
        tag = etree.QName(child)
        name = tag.localname
        clang = child.get(q(XML, "lang"), lang)
        if tag.namespace == P and name == "parallel":
            self.pair(child)
        elif tag.namespace == TEI and name == "head":
            parent = child.getparent()
            heads = (
                parent.findall(q(TEI, "head"))
                if parent is not None and etree.QName(parent).localname == "div"
                else [child]
            )
            if child is not heads[0]:
                # A division's second head is set with its first (below), as reledmac.xslt
                # sets it; it reads only the first two.
                return
            level = head_level(child)
            text = "".join(child.itertext()).strip()
            src = "".join(
                f"#anchor-label({sstr(a.get('n', ''))});"
                for a in child.iter(q(TEI, "anchor"))
                if a.get("type") == "page-label"
            )
            alt = heads[1] if len(heads) > 1 else None
            alt_text = "".join(alt.itertext()).strip() if alt is not None else ""
            src += f"#bm({min(level, 6)}, {sstr(self.bookmark(text, alt_text))});"
            # In its own script's font and direction, as a heading in a pair is.
            src += f"#{'he' if is_rtl(clang) else 'en'}[#heading(level: {min(level, 6)})[{esc(text)}]]"
            if alt is not None:
                # The same division titled again, in the other language: the translated
                # title, set under the first (styles.heading_translation).
                alang = alt.get(q(XML, "lang"), clang)
                src += (
                    f"#{'he' if is_rtl(alang) else 'en'}"
                    f'[#sidehead("T", {min(level, 6)}, [{esc(alt_text)}])]'
                )
            heads_meta = {level: text}
            if alt is not None:
                heads_meta["section-alt"] = alt_text
            self.units.append(Unit("head", src + "\n", heads_meta))
        elif tag.namespace == TEI and name == "front":
            self.walk_front(child, clang)
        elif tag.namespace == TEI and name in ("teiHeader", "standOff"):
            return
        elif tag.namespace == TEI and name in ("p", "ab", "lg"):
            self.full(child, clang)
        elif (
            tag.namespace == TEI
            and name == "label"
            and etree.QName(child.getparent()).localname == "list"
        ):
            # A list item's label, on a line of its own above the item (styles.list_label).
            # Its notes are not set from where it stands, as the stylesheet has it.
            label = copy.deepcopy(child)
            for n in label.findall(q(TEI, "note")):
                n.getparent().remove(n)
            body = self.inline(label, clang).strip()
            if body:
                wrap = "he" if is_rtl(clang) else "en"
                self.units.append(Unit("full", f"#{wrap}[#listlabel[{body}]]\n"))
        elif tag.namespace == TEI and name == "item":
            # Its paragraphs indented on both sides by lists.item_indent, in styles.list_item.
            n = len(self.units)
            self.walk(child, clang)
            for u in self.units[n:]:
                if u.kind == "full":
                    u.src = f"#listitem[{u.src.rstrip(chr(10))}]\n"
        elif tag.namespace == TEI and name == "milestone":
            src = self.node(child, clang)
            if src and child.get("unit") in ("verse", "chapter"):
                # A verse or chapter number outside its block (a block that is exactly
                # one unit keeps its milestones outside it) opens the block that follows.
                self.pending += src
            elif src:
                wrap = "he" if is_rtl(clang) else "en"
                prev = self.units[-1] if self.units else None
                if (
                    prev is not None
                    and prev.kind == "marker"
                    and prev.src.startswith(f"#{wrap}[")
                ):
                    # Consecutive markers (parashah, aliyah, reading) share one line.
                    prev.src = prev.src.rstrip()[:-1] + f" {src}]\n"
                else:
                    self.units.append(Unit("marker", f"#{wrap}[{src}]\n"))
        elif tag.namespace == TEI and name == "note":
            src = self.node(child, clang)
            self.units.append(Unit("full", f"#he[{src}]\n"))
        elif tag.namespace == TEI and name == "fs":
            # A condition's feature values are data, never text.
            return
        elif tag.namespace == J and name in ("any", "all", "none", "one"):
            return
        elif tag.namespace == J and name == "conditional":
            # Between blocks: its marker (none for a silent scope) opens the next block.
            self.pending += self.node(child, clang)
        elif tag.namespace == J and name == "endConditional":
            src = self.node(child, clang)
            prev = self.units[-1] if self.units else None
            if src and prev is not None and prev.src.endswith("]\n"):
                prev.src = prev.src[:-2] + src + "]\n"
            elif src:
                self.pending += src
        else:
            self.walk(child, clang)

    def walk_front(self, front, lang: str) -> None:
        """Front matter is set as a document of its own before the book (and its contents):
        title pages each on a page with no running head or folio, which restart the front
        matter's roman count as the book class's titlepage does; other prose as the body's."""
        main = self.units
        for child in front:
            if not isinstance(child.tag, str):
                continue
            clang = child.get(q(XML, "lang"), lang)
            if etree.QName(child).localname == "titlePage":
                parts = [
                    (title_role(b), self.inline(b, clang).strip())
                    for b in title_blocks(child)
                ]
                body = "".join(f"#tp({lit(r)})[{x}]" for r, x in parts if x)
                self.front.append(f"#titlepage({lit(clang)})[{body}]\n")
            else:
                self.units = []
                self.walk_one(child, clang)
                self.front += [u.src for u in self.units if u.kind != "pair"]
        self.units = main

    def walk_one(self, el, lang: str) -> None:
        wrapper = etree.Element("wrapper")
        wrapper.append(copy.deepcopy(el))
        self.walk(wrapper, lang)

    def full(self, el, lang: str) -> None:
        before = self.notes
        body = self.pending + self.inline(el, lang).strip()
        body = re.sub(r"\s*#linebreak\(\);\s*$", "", body)
        self.pending = ""
        if not body.replace("#parbreak();", "").strip():
            return
        wrap = "he" if is_rtl(lang) else "en"
        self.units.append(Unit("full", f"#{wrap}[{body}]\n", notes=self.notes - before))

    @staticmethod
    def trailing_rubric(item):
        """The instruction note that ends ``item`` on lines of its own, if one does."""
        el = item
        while True:
            kids = [c for c in el if isinstance(c.tag, str)]
            if not kids or (kids[-1].tail or "").strip():
                return None
            last = kids[-1]
            if (
                etree.QName(last).localname == "note"
                and last.get("type") == "instruction"
            ):
                return last if etree.QName(el).localname not in INLINE_PARENTS else None
            el = last

    def pair(self, par) -> None:
        if self.pending:  # numbers outside a pair stay on a line of their own
            self.units.append(Unit("marker", f"#he[{self.pending}]\n"))
            self.pending = ""
        # A rubric ending either column introduces what follows the pair, so it is set in a
        # row of its own that is kept with the next block.
        items = par.findall(q(P, "parallelItem"))
        tails = [self.trailing_rubric(i) for i in items]
        if any(t is not None for t in tails):
            main, rub = copy.deepcopy(par), copy.deepcopy(par)
            for mi, ri, t in zip(
                main.findall(q(P, "parallelItem")),
                rub.findall(q(P, "parallelItem")),
                tails,
            ):
                for c in list(ri):
                    ri.remove(c)
                ri.text = None
                if t is not None:
                    mt = self.trailing_rubric(mi)
                    mt.getparent().remove(mt)
                    note = copy.deepcopy(t)
                    note.tail = None
                    ri.append(note)
            self.pair_one(main)
            n = len(self.units)
            self.pair_one(rub)
            for u in self.units[n:]:
                if u.kind == "pair":
                    u.src = u.src.replace("#pair[", "#pair-sticky[", 1)
                    u.sticky = True
                elif u.kind == "full":
                    u.src = "#block(sticky: true)[" + u.src.rstrip("\n") + "]\n"
            return
        self.pair_one(par)

    def segments(self, item) -> list[Seg]:
        """An item's blocks in order. What stands between them (milestones, anchors, an
        opening condition) opens the next; a closing condition ends the last."""
        lang = item.get(q(XML, "lang"), "he")
        segs: list[Seg] = []
        lead = []

        def add(kind, src, text=""):
            src = strip_trailing_parbreaks(src)
            segs.append(Seg(kind, "".join(lead) + src, text))
            lead.clear()

        def visit(el, lang):
            for child in el:
                if not isinstance(child.tag, str):
                    continue
                name = etree.QName(child).localname
                clang = child.get(q(XML, "lang"), lang)
                if name in ("p", "ab", "lg", "l"):
                    add("text", self.node(child, clang))
                elif name == "head":
                    add(
                        "head",
                        self.node(child, clang),
                        "".join(child.itertext()).strip(),
                    )
                elif name == "note" and child.get("type") in RUBRIC_TYPES:
                    if self.drops_rubric():
                        continue
                    body = self.inline(child, clang)
                    wrap = "#en-i" if not is_rtl(clang) else ""
                    add(
                        "rubric",
                        f"#rubric[{wrap}[{body}]]",
                        "".join(child.itertext()).strip(),
                    )
                elif name == "conditional" and any(
                    n.get("type") in RUBRIC_TYPES for n in child.findall(q(TEI, "note"))
                ):
                    # A condition's rubric is a block of its own, set once as any rubric.
                    add("rubric", self.node(child, clang))
                elif name in ("div", "transclude"):
                    visit(child, clang)
                elif name == "endConditional":
                    src = self.node(child, clang)
                    if segs and not lead:
                        segs[-1].src += src
                    else:
                        lead.append(src)
                else:
                    lead.append(self.node(child, clang))
            return lang

        visit(item, lang)
        if lead:
            if segs:
                segs[-1].src += "".join(lead)
            else:
                add("text", "")
        wrap = "he" if is_rtl(lang) else "en"
        for sg in segs:
            sg.src = f"#{wrap}[{sg.src}]"
        return [sg for sg in segs if sg.src.strip() not in (f"#{wrap}[]",)]

    def interleave_one(self, primary, other, before) -> None:
        """The interleaved layout, block by block as the stylesheet sets it: each block of
        the primary text, then its counterpart in the translation. A rubric both texts
        carry is set once, the translation's; a heading both carry with the same title,
        once (headings.from: combined)."""
        self.item_heads, self.head_list = {}, []
        self.in_pair = True
        self.bm_partners = [
            "".join(h.itertext()).strip() for h in other.iter(q(TEI, "head"))
        ]
        self.bm_k = 0
        self.side = "L"
        L = self.segments(primary)
        self.side = "R"
        R = self.segments(other)
        self.side = "L"
        self.in_pair = False
        out = []
        deferred = (
            ""  # headings.from: both — the translation's heading, set over its text
        )
        i = j = 0
        while i < len(L) or j < len(R):
            a = L[i] if i < len(L) else None
            b = R[j] if j < len(R) else None
            if a and b and a.kind == b.kind:
                i, j = i + 1, j + 1
            elif b and b.kind in ("rubric", "head") and not (a and a.kind == b.kind):
                a, j = None, j + 1
            elif a and a.kind in ("rubric", "head"):
                b, i = None, i + 1
            else:
                i, j = i + (a is not None), j + (b is not None)
            if a and b and a.kind == "rubric" and a.text == b.text:
                # instructions.from: combined sets a rubric both texts give alike once.
                if self.instructions_from == "combined":
                    b = None
            if a and a.kind == "head" or b and b.kind == "head":
                a, b, deferred = self.interleaved_heads(a, b, deferred)
            if a:
                out.append(f"#ilp[{a.src}]" if a.kind == "text" else a.src)
            if b and b.kind == "text" and deferred:
                out.append(deferred)
                deferred = ""
            if b:
                out.append(f"#ilt[{b.src}]" if b.kind == "text" else b.src)
        out.append(deferred)
        if not out:
            return
        self.units.append(
            Unit(
                "full",
                "".join(out) + "\n",
                dict(self.item_heads),
                notes=self.notes - before,
            )
        )

    def interleaved_heads(self, a, b, deferred):
        """headings.from, in the interleaved layout: which of a pair of headings is set,
        and where. combined: one where they agree, else the translation's under the
        first's; primary, alt: that one only; both: each over its own text."""
        mode = self.headings_from
        if mode == "both":
            if b and b.kind == "head":
                deferred += b.src
                b = None
            return a, b, deferred
        if a and b and a.kind == "head" and b.kind == "head":
            if mode == "primary" or (mode == "combined" and a.text == b.text):
                b = None
            elif mode == "alt":
                b.src = bookmarks_of(a.src) + b.src
                a = None
            else:
                b.src = b.src.replace('#sidehead("R",', '#sidehead("T",')
        elif mode == "primary" and b and b.kind == "head":
            b = None
        elif mode == "alt" and a and a.kind == "head":
            if b is not None:
                b.src = bookmarks_of(a.src) + b.src
            a = None
        return a, b, deferred

    def leading_heads(self, item) -> list:
        """The headings an item opens with, before any of its text."""
        heads: list = []
        for el in item.iter():
            if not isinstance(el.tag, str) or el is item:
                continue
            if any(a in heads for a in el.iterancestors()):
                continue
            name = etree.QName(el).localname
            if name == "head":
                heads.append(el)
                if el.tail and el.tail.strip():
                    break
                continue
            if name in ("p", "ab", "lg", "l", "note", "item", "label", "list"):
                break
            if (el.text and el.text.strip()) or (el.tail and el.tail.strip()):
                break
        return heads

    def hoist_heads(self, primary, other):
        """headings.from in the pairs layout. Unless both, the headings the two texts open
        with are lifted out of the columns and set across the page: combined, one where
        they agree, else the translation's under the first's; primary, alt: that one.
        Returns the items without them."""
        lh = self.leading_heads(primary) if primary is not None else []
        rh = self.leading_heads(other) if other is not None else []
        if not (lh or rh):
            return primary, other
        mode = self.headings_from
        ltext = ["".join(h.itertext()).strip() for h in lh]
        rtext = ["".join(h.itertext()).strip() for h in rh]
        keep_l = mode in ("combined", "primary")
        keep_r = mode == "alt" or (mode == "combined" and ltext != rtext)
        for k in range(max(len(lh), len(rh))):
            lt = ltext[k] if k < len(ltext) else ""
            rt = rtext[k] if k < len(rtext) else ""
            h = lh[k] if k < len(lh) else rh[k]
            level = min(int(h.get(q(P, "heading-level"), "1")), 6)
            src = f"#bm({level}, {sstr(self.bookmark(lt or rt, rt if lt else ''))});"
            heads = {}
            for side, hs, keep in (("L", lh, keep_l), ("R", rh, keep_r)):
                if not keep or k >= len(hs):
                    continue
                el = hs[k]
                lang = next(
                    (
                        a.get(q(XML, "lang"))
                        for a in el.iterancestors()
                        if a.get(q(XML, "lang"))
                    ),
                    "he",
                )
                lang = el.get(q(XML, "lang"), lang)
                # The translation's title under the first's is set as heading_translation.
                label = "T" if side == "R" and keep_l and k < len(lh) else side
                wrap = "he" if is_rtl(lang) else "en"
                src += (
                    f"#{wrap}[#sidehead({lit(label)}, {level}, "
                    f"[{self.inline(el, lang)}])]"
                )
                text = "".join(el.itertext()).strip()
                if side == "L":
                    heads[level] = text
                else:
                    heads["section-alt"] = text
            self.units.append(Unit("head", src + "\n", heads))

        return self.without(primary, lh), self.without(other, rh)

    @staticmethod
    def without(item, hs):
        """A copy of ``item`` without the headings ``hs``."""
        if item is None or not hs:
            return item
        for h in hs:
            h.set(HOISTED, "1")
        copy_ = copy.deepcopy(item)
        for h in hs:
            del h.attrib[HOISTED]
        for h in copy_.iter(q(TEI, "head")):
            if h.get(HOISTED):
                h.getparent().remove(h)
        return copy_

    def pair_one(self, par) -> None:
        before = self.notes
        items = par.findall(q(P, "parallelItem"))
        primary = [i for i in items if i.get("role") == "primary"]
        other = [i for i in items if i.get("role") != "primary"]
        self.item_heads = {}
        self.head_list = []
        if self.interleaved and primary and other:
            self.interleave_one(primary[0], other[0], before)
            return
        if self.facing:
            # On facing pages each page keeps its own headings (combined is both, as
            # in LuaLaTeX); primary and alt drop the other page's.
            p = primary[0] if primary else None
            o = other[0] if other else None
            if self.headings_from == "primary" and o is not None:
                o = self.without(o, self.leading_heads(o))
            elif self.headings_from == "alt" and p is not None:
                p = self.without(p, self.leading_heads(p))
            primary, other = (
                ([p] if p is not None else []),
                ([o] if o is not None else []),
            )
        elif self.headings_from != "both":
            p, o = self.hoist_heads(
                primary[0] if primary else None, other[0] if other else None
            )
            primary, other = (
                ([p] if p is not None else []),
                ([o] if o is not None else []),
            )
            before = self.notes
        self.bm_partners = (
            ["".join(h.itertext()).strip() for h in other[0].iter(q(TEI, "head"))]
            if other
            else []
        )
        self.bm_k = 0
        self.in_pair = True
        self.side = "L"
        left = self.item(primary[0]) if primary else ""
        self.side = "R"
        right = self.item(other[0]) if other else ""
        self.side = "L"
        self.in_pair = False
        heads = dict(self.item_heads)
        # A side with only notes (on an anchor) sets no text: it has nothing to face.
        empty = lambda s: (
            not re.sub(r"#(he|en)\[\]", "", strip_calls(s, "#footnote[")).strip()
        )  # noqa: E731
        if empty(left) and empty(right):
            return
        if empty(left) or empty(right):
            # A passage with no counterpart is set across the page (#194).
            text, other = (left, right) if not empty(left) else (right, left)
            if self.interleaved and empty(left):
                # In the interleaved layout a translation with no original is still the
                # translation: smaller and indented, as the stylesheet sets it.
                text = f"#ilt[{text}]"
            # Its notes are set once, with the passage.
            notes = "".join(calls(other, "#footnote["))
            if notes:
                text = text[: text.rindex("]")] + notes + "]"
            self.units.append(
                Unit(
                    "full",
                    text + "\n",
                    heads,
                    notes=self.notes - before,
                )
            )
            return
        self.units.append(
            Unit(
                "pair",
                f"#pair[{left}][{right}]\n",
                heads,
                notes=self.notes - before,
                parts=(left, right),
                hl=list(self.head_list),
            )
        )


class Seg:
    """One block of an interleaved text: a paragraph, a heading or a rubric."""

    def __init__(self, kind: str, src: str, text: str = ""):
        self.kind, self.src, self.text = kind, src, text


TITLE_BLOCKS = {
    "titlePart",
    "docImprint",
    "docAuthor",
    "byline",
    "docDate",
    "docEdition",
    "p",
    "imprimatur",
    "epigraph",
}


HOISTED = f"{{{P}}}osd-hoisted"
OPEN = f"{{{P}}}osd-open"
CLOSE = f"{{{P}}}osd-close"
SKIP = f"{{{P}}}osd-skip"  # on a rubric: the label past the scope it announces
SKIP_TARGET = f"{{{P}}}osd-skip-target"  # on an endConditional: that label
BLOCKS = {"p", "ab", "l", "lg", "div", "head"}
RUBRIC_TYPES = ("instruction", "description")


def head_level(head) -> int:
    """A heading's level: the compiler's p:heading-level, or else, as reledmac.xslt counts
    it, one more than the headed divisions around its own (at most 4)."""
    given = head.get(q(P, "heading-level"))
    if given:
        return int(given)
    div = head.getparent()
    outer = [
        a
        for a in (div.iterancestors() if div is not None else [])
        if etree.QName(a).localname == "div" and a.find(q(TEI, "head")) is not None
    ]
    return min(len(outer) + 1, 4)


def bookmarks_of(src: str) -> str:
    """The bookmark call in a heading's source, if it has one."""
    m = re.search(r'#bm\(\d+, "(?:[^"\\]|\\.)*"\);', src)
    return m.group(0) if m else ""


def classify_conditionals(
    root, block_style: str = "rule", skip_link: bool = False
) -> None:
    """Decide each undecided scope's markers as reledmac.xslt does (j:conditional and
    end-conditional-marker): a silent scope (no rubric, not marked) none; a scope inside
    running text, or governing no block, brackets, unless it is announced by its rubric
    outside a paragraph; around blocks a rule (typography.markers.conditional.block), with
    no opening rule where a rubric announces it.

    With ``skip_link`` (typography.markers.skip_link), the rubric that announces a scope
    whose markers are set (its own last rubric, or the rubric it opens with) links past
    the scope, as reledmac.xslt's f:skips and f:skipped-scope decide."""
    order = {}
    blocks = []
    for i, el in enumerate(root.iter()):
        if not isinstance(el.tag, str):
            continue
        order[el] = i
        qn = etree.QName(el)
        if qn.namespace == TEI and qn.localname in BLOCKS:
            blocks.append(i)
    import bisect

    ends = {}
    for end in root.iter(q(J, "endConditional")):
        ends[end.get("target", "").lstrip("#")] = end
    in_text = "ancestor::tei:p or ancestor::tei:l"
    ns = {"tei": TEI}
    for start in root.iter(q(J, "conditional")):
        cid = start.get(q(XML, "id"))
        if not cid:
            continue
        end = ends.get(cid)
        marked = start.get("type") == "marked"
        notes = [
            n for n in start.findall(q(TEI, "note")) if n.get("type") in RUBRIC_TYPES
        ]
        first = next(
            (
                n
                for n in start.itersiblings()
                if not (
                    etree.QName(n).localname in ("milestone", "pb")
                    or (
                        etree.QName(n).localname == "note"
                        and n.get("type") not in RUBRIC_TYPES
                    )
                )
            ),
            None,
        )
        opens_rubric = first is not None and etree.QName(first).localname == "note"
        announced = (bool(notes) or opens_rubric) and not marked
        silent = (
            not marked
            and start.find(q(TEI, "note")) is None
            and not opens_rubric
            and end is not None
        )
        inside = bool(start.xpath(in_text, namespaces=ns))
        if inside:
            inline = True
        elif end is not None:
            a, b = order.get(start, 0), order.get(end, 0)
            k = bisect.bisect_right(blocks, a)
            inline = not (k < len(blocks) and blocks[k] < b)
        else:
            inline = False
        if silent:
            o = c = "none"
        elif inline and announced and not inside:
            o, c = "note", "none"
        elif inline:
            o = c = "bracket"
        else:
            o = "note" if announced else block_style
            c = block_style
        if block_style == "brackets" and not inline:
            o, c = ("note" if announced else "bracket"), "bracket"
        if block_style == "none" and not inline:
            o, c = "note", "none"
        start.set(OPEN, o)
        if end is not None:
            end.set(CLOSE, c)
        if (
            skip_link
            and (notes or opens_rubric)
            and not silent
            and end is not None
            and start.get(q(P, "separator")) != "true"
        ):
            label = f"oscskip-{cid}"
            (notes[-1] if notes else first).set(SKIP, label)
            end.set(SKIP_TARGET, label)


def instructions(el) -> list:
    return el.xpath(
        ".//tei:note[@type='instruction' or @type='description']",
        namespaces={"tei": TEI},
    )


def without_instructions(el):
    el = copy.deepcopy(el)
    for note in instructions(el):
        parent, prev = note.getparent(), note.getprevious()
        if note.tail:
            if prev is not None:
                prev.tail = (prev.tail or "") + note.tail
            else:
                parent.text = (parent.text or "") + note.tail
        parent.remove(note)
    return el


def title_role(el) -> str:
    """The title-page style (typography.styles) an element is set in, as the stylesheet."""
    name = etree.QName(el).localname
    kind = el.get("type", "")
    if name == "titlePart":
        return {"sub": "title_sub", "desc": "title_sub", "alt": "title_alt"}.get(
            kind, "title_alt" if kind == "short" else "title_main"
        )
    return {
        "byline": "byline",
        "docAuthor": "byline",
        "docEdition": "edition",
        "docImprint": "imprint",
        "epigraph": "epigraph",
        "imprimatur": "imprimatur",
    }.get(name, "title_page_block")


def title_blocks(el):
    """A title page's lines: each title part, imprint, byline and so on, in order."""
    for child in el:
        if not isinstance(child.tag, str):
            continue
        if etree.QName(child).localname in TITLE_BLOCKS:
            yield child
        else:
            yield from title_blocks(child)


def calls(src: str, head: str) -> list[str]:
    """Every ``head...]`` call in ``src`` (with its label, if one follows), brackets matched."""
    out, i = [], src.find(head)
    while i >= 0:
        depth, j = 0, i + len(head) - 1
        while j < len(src):
            if src[j] == "\\":
                j += 2
                continue
            depth += {"[": 1, "]": -1}.get(src[j], 0)
            if depth == 0:
                break
            j += 1
        end = j + 1
        m = re.match(r"<[\w-]+>|;", src[end:])
        if m:
            end += m.end()
        out.append(src[i:end])
        i = src.find(head, end)
    return out


def strip_calls(src: str, head: str) -> str:
    for c in calls(src, head):
        src = src.replace(c, "", 1)
    return src


def strip_trailing_parbreaks(src: str) -> str:
    """``src`` without the paragraph breaks (and spaces) it ends with."""
    src = src.strip()
    while src.endswith("#parbreak();"):
        src = src[: -len("#parbreak();")].rstrip()
    return src


def sstr(v: str) -> str:
    """A Typst string literal."""
    return json.dumps(v, ensure_ascii=False)


def convert(
    path: str,
    layout: str = "pairs",
    conditional_block: str = "rule",
    note_placement: str = "footnote",
    sources: dict | None = None,
    skip_link: bool = False,
    scan_links: bool = False,
) -> tuple[list[Unit], dict]:
    root = etree.parse(path).getroot()
    # As every output stage does first: page references become labels, and so on. A tree
    # whose references are labels already (the stylesheet tests write them) is left as it is.
    if not root.xpath("//tei:anchor[@type='page-label']", namespaces={"tei": TEI}):
        prepare_compiled_tree(root, scan_links=scan_links)
    classify_conditionals(root, conditional_block, skip_link)
    em = Emitter()
    em.interleaved = layout == "interleaved"
    em.facing = layout == "pages"
    em.note_placement = note_placement
    for key, value in (sources or {}).items():
        setattr(em, f"{key}_from", value)
    title = root.find(f".//{{{TEI}}}titleStmt/{{{TEI}}}title")
    body = root.find(f".//{{{TEI}}}text")
    em.walk(body, root.get(q(XML, "lang"), "he"))
    return em.units, {
        "title": "".join(title.itertext()).strip() if title is not None else "",
        "front": em.front,
        "endnotes": em.endnotes,
    }
