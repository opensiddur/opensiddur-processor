"""Build the JLPTEI of one opensiddur.org post in one language.

Each post and language is a project, named by :mod:`naming`, of two files:

- ``index.xml``: the full header, with the source ``tei:bibl``; the post's introduction and
  notes as front matter, in the project whose language they are written in; and a body that
  transcludes the text.
- ``<urn>.xml``: the text, named from the post's URN, one ``tei:div`` whose ``corresp`` is
  that URN. Each table
  row opens a ``tei:milestone`` whose ``corresp`` is the same in every language of the post,
  which is what sets the languages side by side.

The output depends only on its input, never on the clock, so converting an unchanged post
again gives identical files.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from opensiddur.importer.opensiddur_org.contributors import (
    DIGITIZATION_KEYS,
    TRANSLATION_ROLES,
    TRANSLATOR_KEYS,
    Credit,
    Credits,
)
from opensiddur.importer.opensiddur_org.language_guess import candidates, guess_latin
from opensiddur.importer.opensiddur_org.languages import (
    DEFAULT_SCRIPT,
    ISO639_1,
    JEWISH_VARIETY_OF,
)
from opensiddur.importer.opensiddur_org.licences import LicenceDecision
from opensiddur.importer.opensiddur_org.parse_post import (
    Block,
    Cell,
    Column,
    FootnoteRef,
    Line,
    Node,
    Post,
    Span,
    Text,
    node_text,
    transcluded_urn,
)
from opensiddur.importer.opensiddur_org.scope import (
    column_mode,
    imported_columns,
    is_heading_row,
    table_views,
)
from opensiddur.importer.opensiddur_org.urns import PostUrns
from opensiddur.importer.util.tei_project import (
    PROJECT_SOURCE_BIBL_ID,
    tei_document,
    xml_id_ref,
)

SITE_URL = "https://opensiddur.org"
SITE_NAME = "Open Siddur Project"
UPSTREAM_REPOSITORY = "https://github.com/aharonium/opensiddur.org"

#: Inline span kinds -> (opening tag, closing tag).
SPAN_MARKUP: dict[str, tuple[str, str]] = {
    "divine": ("<j:divineName>", "</j:divineName>"),
    "instruction": ('<tei:note type="instruction">', "</tei:note>"),
    "acrostic": ('<tei:seg type="acrostic">', "</tei:seg>"),
    "citation": ("<tei:bibl>", "</tei:bibl>"),
    "italic": ('<tei:hi rend="italic">', "</tei:hi>"),
    "bold": ('<tei:hi rend="bold">', "</tei:hi>"),
    "superscript": ('<tei:hi rend="superscript">', "</tei:hi>"),
    "subscript": ('<tei:hi rend="subscript">', "</tei:hi>"),
    # From colours (see post_decisions.yaml).
    "quotation": ('<tei:seg type="quotation">', "</tei:seg>"),
    "choice": ("<tei:choice>", "</tei:choice>"),
    "written": ("<j:written>", "</j:written>"),
    "read": ("<j:read>", "</j:read>"),
}

#: Column roles whose cells are notes on the column beside them.
NOTE_ROLES = frozenset({"commentary", "description"})

#: Span kinds that may not nest inside themselves or a note, and are dropped there.
_NOTE_UNSAFE = frozenset({"instruction"})


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def attr(text: str) -> str:
    return html.escape(text, quote=True)


def text_file_stem(urn: str) -> str:
    """The text file's name: the path of the post's URN, its components joined by ``_``, so
    that the file and the URN spell the text's name the same way."""
    path = urn.split("#", 1)[0].split("@", 1)[0].split(":", 4)[-1]
    return "_".join(component for component in path.split("/") if component)


#: Scripts a title part may be written in, other than Latin, and the tag it is given. The
#: site sets titles "Hebrew | English"; a part in another script names no language we can
#: tell, only its script.
TITLE_SCRIPTS: tuple[tuple[str, str], ...] = (
    ("[\u0590-\u05ff]", "he"),
    ("[\u0600-\u06ff]", "und-Arab"),
    ("[\u0400-\u04ff]", "und-Cyrl"),
    ("[\u0370-\u03ff]", "und-Grek"),
)


def _script_language(text: str) -> str:
    """The script rule for title parts: "he" for a part with any Hebrew letter, "en" for one
    in Latin letters. It picks which part names a project (``naming.latin_title``) and, where
    no part is in a project's language, which part is its title (:func:`title_for`). The
    language a part is labelled with is :func:`title_language`'s."""
    for pattern, lang in TITLE_SCRIPTS:
        if re.search(pattern, text):
            return lang
    return "en"


_HEBREW_LETTER = re.compile("[\u05d0-\u05ea\u05f0-\u05f2\ufb1d-\ufb4f]")
_LATIN_LETTER = re.compile("[A-Za-z\u00c0-\u024f\u1e00-\u1eff]")


def _column_languages(post: Post) -> list[str]:
    return [c.lang for table in post.tables for c in table.columns] or [
        c.lang for c in post.columns
    ]


def post_candidates(post: Post) -> dict[str, str]:
    """The languages the post's Latin-letter text may be in (:func:`language_guess.candidates`):
    those ``languages_meta`` lists and those of its columns."""
    return candidates([*post.languages, *_column_languages(post)])


def _is_hebrew_script(lang: str) -> bool:
    primary, *subtags = lang.split("-")
    if subtags:
        return "Hebr" in subtags
    iso639_3 = next((k for k, v in ISO639_1.items() if v == primary), primary)
    return DEFAULT_SCRIPT.get(iso639_3, "Latn") == "Hebr"


def hebrew_script_languages(post: Post) -> frozenset[str]:
    """The post's column languages written in Hebrew letters."""
    return frozenset(
        lang for lang in _column_languages(post) if _is_hebrew_script(lang)
    )


#: The points Yiddish spelling uses: patah and qamats on alef (``אַ``, ``אָ``), hiriq on yod
#: (``יִ``), dagesh, rafe, and the shin and sin dots. Any other vowel point is Hebrew pointing.
_YIDDISH_POINTS = re.compile("(?<=א)[ַָ]|(?<=י)ִ|[ּֿׁׂ]")
_VOWEL_POINT = re.compile("[ְ-ׇֻ]")
_POINTED_ALEF = re.compile("א[ַָ]")


def _yiddish_spelling(text: str) -> bool:
    """Whether words in Hebrew letters are spelled the Yiddish way: with a Yiddish ligature
    (``װ ױ ײ``), or pointed only as Yiddish is (``יאָרצײַט``, ``נאָך``), not as Hebrew."""
    if re.search("[װ-ײ]", text):
        return True
    return bool(_POINTED_ALEF.search(text)) and not _VOWEL_POINT.search(
        _YIDDISH_POINTS.sub("", text)
    )


def hebrew_letters_language(text: str, languages: frozenset[str]) -> str:
    """The language of words in Hebrew letters in a post whose columns in Hebrew letters are
    in ``languages`` (:func:`hebrew_script_languages`): Yiddish when the post has Yiddish
    and they are spelled the Yiddish way; Ladino when it has Ladino and they use the varika
    (``קאבﬞריטיקו``); otherwise Hebrew, the language a title in Hebrew letters is taken to be
    in, even of an Aramaic or Ladino text (``חַד גַּדְיָא``, ``הָא לַחְמָא עַנְיָא``)."""
    for lang in sorted(languages):
        base = lang.split("-")[0]
        if base == "yi" and _yiddish_spelling(text):
            return lang
        if base == "lad" and "ﬞ" in text:
            return lang
    return "he"


_BRACKETED = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")


def title_language(
    title: str,
    languages: dict[str, str],
    *,
    hebrew_script: frozenset[str] = frozenset(),
    minimum: int = 1,
) -> str:
    """The language of a title part: as :func:`hebrew_letters_language` says, for the post's
    ``hebrew_script`` languages, where most of its letters are Hebrew; another script's tag where that script has more letters than
    Latin; otherwise the post language whose function words it uses, at least ``minimum`` of
    them, judged on the words outside brackets if there are any (``Am Fasttage des vierten Monats (שבעה
    עשר בתמוז)`` is German, ``Prayer for Non-Binary People's Day (Gebet zum …)`` English); else
    English."""
    hebrew_count = len(_HEBREW_LETTER.findall(title))
    latin = len(_LATIN_LETTER.findall(title))
    if hebrew_count and hebrew_count >= latin:
        return hebrew_letters_language(title, hebrew_script)
    for pattern, lang in TITLE_SCRIPTS[1:]:
        if len(re.findall(pattern, title)) > latin:
            return lang
    outside = _BRACKETED.sub(" ", title)
    if not _LATIN_LETTER.search(outside):
        outside = title
    return guess_latin(outside, languages, minimum=minimum) or "en"


def _is_latin(lang: str) -> bool:
    primary, *subtags = lang.split("-")
    if subtags:
        return "Latn" in subtags
    iso639_3 = next((k for k, v in ISO639_1.items() if v == primary), primary)
    return DEFAULT_SCRIPT.get(iso639_3, "Latn") == "Latn"


def titles_by_language(post: Post) -> list[tuple[str, str]]:
    """The title's parts with the language each is written in: as decided
    (``title_languages``), else as :func:`title_language` judges it."""
    titles = post.titles
    if len(post.title_languages) == len(titles):
        return list(zip(post.title_languages, titles))
    languages = post_candidates(post)
    hebrew_script = hebrew_script_languages(post)
    # A post with an English column often titles itself in transliteration ("Ein Keloheinu",
    # "Al Chet"), whose syllables look like function words: one is not enough there.
    minimum = 2 if "en" in _column_languages(post) else 1
    return [
        (
            title_language(
                title, languages, hebrew_script=hebrew_script, minimum=minimum
            ),
            title,
        )
        for title in titles
    ]


def title_index(post: Post, lang: str) -> int | None:
    """Which title part is the title of the project in ``lang``: the first in that language,
    else the first in its script by the script rule (:func:`_script_language`: a part with
    Hebrew letters for a Hebrew project, one in Latin letters for a project in a language
    written in Latin letters, not a transliteration), so that a project keeps the title it had before parts were labelled by
    their words."""
    titles = titles_by_language(post)
    for i, (title_lang, _) in enumerate(titles):
        if title_lang == lang:
            return i
    # Only a language whose own script is Latin, not a transliteration (``he-Latn``).
    script = (
        "en" if "-" not in lang and _is_latin(lang) else "he" if lang == "he" else None
    )
    for i, (_, title) in enumerate(titles):
        if _script_language(title) == script:
            return i
    return None


def title_for(post: Post, lang: str) -> str:
    """The title of the post's project in ``lang`` (:func:`title_index`), or ""."""
    i = title_index(post, lang)
    return post.titles[i] if i is not None else ""


#: A run of words in one script, with the spaces and punctuation inside it.
_SCRIPT_RUNS: tuple[tuple[str, str], ...] = (
    ("א-תװ-ײיִ-ﭏ", "֑-ׇ"),
    ("ء-يٱ-ۓ", "ً-ٰٟ"),
    ("Ѐ-ӿ", ""),
    ("Ͱ-Ͽἀ-῿", ""),
)
_LATIN = "A-Za-zÀ-ɏḀ-ỿ"
#: Words in Latin letters (with the combining marks of decomposed text, and numbers after the
#: first word: "Psalm 92").
_LATIN_RUN = re.compile(
    rf"[{_LATIN}][{_LATIN}\u0300-\u036f]*"
    rf"(?:[\s'’.,-]+[{_LATIN}0-9][{_LATIN}0-9\u0300-\u036f]*)*"
)


def _run(letters: str, marks: str) -> re.Pattern:
    """Words in one script; a closing geresh or gershayim stays with them (``ה׳``)."""
    mark = f"[{marks}]*" if marks else ""
    return re.compile(
        rf"[{letters}]{mark}(?:[\s־׳״'\"-]*[{letters}]{mark})*[\u05f3\u05f4']?"
    )


_OTHER_RUNS = tuple(
    (_run(letters, marks), lang)
    for (letters, marks), (_, lang) in zip(_SCRIPT_RUNS, TITLE_SCRIPTS)
)


def title_markup(
    title: str,
    lang: str,
    languages: dict[str, str],
    *,
    hebrew_script: frozenset[str] = frozenset(),
) -> str:
    """A title part as escaped text, its words in the other script, if any, in a
    ``tei:seg`` that names their language: the Hebrew-letter words (as
    :func:`hebrew_letters_language` says), Arabic, Cyrillic or Greek of a title in Latin
    letters, or the Latin gloss of one in Hebrew letters."""
    if _is_latin(lang):
        runs = [
            (
                m.start(),
                m.end(),
                hebrew_letters_language(m.group(), hebrew_script)
                if run_lang == "he"
                else run_lang,
            )
            for pattern, run_lang in _OTHER_RUNS
            for m in pattern.finditer(title)
        ]
    elif _is_hebrew_script(lang):
        runs = [
            (m.start(), m.end(), guess_latin(m.group(), languages) or "en")
            for m in _LATIN_RUN.finditer(title)
        ]
    else:
        return esc(title)
    out, end = [], 0
    for start, stop, run_lang in sorted(runs):
        if start < end:
            continue
        out.append(esc(title[end:start]))
        out.append(f'<tei:seg xml:lang="{run_lang}">{esc(title[start:stop])}</tei:seg>')
        end = stop
    out.append(esc(title[end:]))
    return "".join(out)


# --------------------------------------------------------------------------------------------
# Inline content
# --------------------------------------------------------------------------------------------


@dataclass
class _Notes:
    """What a document collects while its text is rendered: the footnotes it anchors, and the
    conditions it numbers. ``condition_base`` names the text's own variants:
    ``urn:x-opensiddur:condition:<the text URN's path>``."""

    entries: list[tuple[int, tuple[Node, ...]]]
    condition_base: str = ""
    conditions: int = 0

    def anchor(self, ref: FootnoteRef) -> str:
        self.entries.append((ref.number, ref.note))
        return f'<tei:anchor xml:id="note_{ref.number}"/>'

    def conditional(self, kind: str, inner: str) -> str:
        """``inner`` as the scope of a condition, set off as the source marks it (by colour).
        When no setting decides the condition, both readings stand, set off."""
        self.conditions += 1
        cond_id = f"cond_{self.conditions}"
        return (
            f'<j:conditional xml:id="{cond_id}" type="marked">{condition_fs(kind, self.condition_base)}'
            f'</j:conditional>{inner}<j:endConditional target="#{cond_id}"/>'
        )


def condition_base(text_urn: str) -> str:
    """The condition URNs of a text's variants: ``…:text:prayer:x`` -> ``…:condition:prayer:x``."""
    return (
        "urn:x-opensiddur:condition:" + text_urn.split("urn:x-opensiddur:text:", 1)[-1]
    )


def condition_fs(kind: str, base: str) -> str:
    """The feature structure a colour's condition tests: ``variant:amended`` -> the text's
    variant ``…/amended``, true (``:original`` makes it false); ``gender:female`` and
    ``rite:ashkenaz`` test the features JLPTEI has for them."""
    family, name, *rest = kind.split(":") + [""]
    if family == "gender":
        return (
            f'<tei:fs type="opensiddur:person"><tei:f name="gender">'
            f'<tei:symbol value="{attr(name)}"/></tei:f></tei:fs>'
        )
    if family == "rite":
        return f'<tei:fs type="opensiddur:rite"><tei:f name="{attr(name)}"><tei:binary value="true"/></tei:f></tei:fs>'
    value = "false" if "original" in rest else "true"
    return (
        f'<tei:fs type="opensiddur:variant"><tei:f name="{attr(base)}/{attr(name)}">'
        f'<tei:binary value="{value}"/></tei:f></tei:fs>'
    )


def _render_span(kind: str, inner: str, notes: _Notes | None) -> str:
    """A span whose kind has a particular after a colon (see ``parse_post.colour_kind``)."""
    family, _, particular = kind.partition(":")
    if family == "lang":
        return f'<tei:seg xml:lang="{attr(particular)}">{inner}</tei:seg>'
    if family in ("supplied", "cantillation"):
        # Who supplied the words ("scholars", "author"), or the melody to read in ("job").
        subtype = f' subtype="{attr(particular)}"' if particular else ""
        return f'<tei:seg type="{family}"{subtype}>{inner}</tei:seg>'
    if family in ("variant", "gender", "rite", "concealed") and notes is not None:
        return notes.conditional(
            kind if family != "concealed" else "variant:concealed", inner
        )
    if family in ("variant", "gender", "rite", "concealed"):
        return inner  # in a note: the condition belongs to the text
    raise ValueError(f"no encoding for a span of kind {kind!r}")


def render_inline(
    nodes: tuple[Node, ...] | Line, notes: _Notes | None, *, in_note: bool = False
) -> str:
    out: list[str] = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(esc(node.text))
        elif isinstance(node, FootnoteRef):
            if notes is not None and not in_note:
                out.append(notes.anchor(node))
        elif isinstance(node, Span):
            inner = render_inline(
                node.children, notes, in_note=in_note or node.kind == "instruction"
            )
            if in_note and node.kind in _NOTE_UNSAFE:
                out.append(inner)
                continue
            if node.kind not in SPAN_MARKUP:
                out.append(_render_span(node.kind, inner, None if in_note else notes))
                continue
            opening, closing = SPAN_MARKUP[node.kind]
            out.append(f"{opening}{inner}{closing}")
            if node.kind == "instruction" and notes is not None and not in_note:
                # A note cannot hold an anchor for another note; it follows the instruction.
                out.extend(notes.anchor(ref) for ref in _footnote_refs(node.children))
    return "".join(out)


def _footnote_refs(nodes: tuple[Node, ...]) -> list[FootnoteRef]:
    found: list[FootnoteRef] = []
    for node in nodes:
        if isinstance(node, FootnoteRef):
            found.append(node)
        elif isinstance(node, Span):
            found.extend(_footnote_refs(node.children))
    return found


def _lang_attr(cell_lang: str | None, document_lang: str, raw_lang: str = "") -> str:
    """A cell's own ``xml:lang``, where it is in another language than its column. A cell
    marked in the language its column's is a Jewish variety of (``ita`` in a Judeo-Italian
    column, ``deu`` in a romanized Yiddish one), in no other script, is in the column's
    language: the header that named the variety outweighs the markup, as it does for the
    column (``resolve_disagreement``). ``raw_lang`` is the markup as written."""
    if (
        cell_lang
        and JEWISH_VARIETY_OF.get(document_lang.split("-")[0])
        == cell_lang.split("-")[0]
        and _script_of(raw_lang) in ("", _script_of(document_lang, default=True))
    ):
        return ""
    if cell_lang and cell_lang != document_lang and cell_lang.split("-")[0] != "und":
        return f' xml:lang="{attr(cell_lang)}"'
    return ""


def _script_of(lang: str, *, default: bool = False) -> str:
    """The script subtag of ``lang``; with ``default``, its language's usual script when it
    names none."""
    primary, *subtags = lang.split("-")
    script = next((s.title() for s in subtags if len(s) == 4), "")
    if script or not default:
        return script
    iso639_3 = next((k for k, v in ISO639_1.items() if v == primary), primary)
    return DEFAULT_SCRIPT.get(iso639_3, "Latn")


def render_block(block: Block, notes: _Notes, lang_attr: str = "") -> str:
    if block.kind == "stanza":
        lines = "".join(
            f"<tei:l>{render_inline(line, notes)}</tei:l>" for line in block.lines
        )
        return f"<tei:lg{lang_attr}>{lines}</tei:lg>"
    if block.kind == "paragraph":
        body = "<tei:lb/>".join(render_inline(line, notes) for line in block.lines)
        return f"<tei:p{lang_attr}>{body}</tei:p>"
    raise ValueError(f"a {block.kind} block is not rendered as text")


# --------------------------------------------------------------------------------------------
# The text document
# --------------------------------------------------------------------------------------------


def row_numbers(post: Post) -> dict[int, int]:
    """Row index -> its number in the URNs: rows are numbered from 1, headings skipped."""
    numbers: dict[int, int] = {}
    n = 0
    for index in range(len(post.rows)):
        if is_heading_row(post, index):
            continue
        n += 1
        numbers[index] = n
    return numbers


def hosted_notes(post: Post, column_index: int) -> list[tuple[int, Column]]:
    """The commentary and description columns whose cells are notes on ``column_index``: each
    belongs to the nearest column with text to its left, or else to its right."""
    texts = [index for index, _ in imported_columns(post)]
    hosted = []
    for index, column in enumerate(post.columns):
        if column.role not in NOTE_ROLES or not texts:
            continue
        left = [i for i in texts if i < index]
        host = left[-1] if left else min(texts)
        if host == column_index:
            hosted.append((index, column))
    return hosted


def _note(kind: str, cell: Cell, notes: _Notes, lang: str) -> str:
    """A cell of a commentary or description column, as a note. A description is a rubric,
    set inline like the source's ("Reader:"); a commentary may run to paragraphs."""
    lines = [
        "<tei:lb/>".join(
            render_inline(line, notes, in_note=True) for line in block.lines
        )
        for block in cell.blocks
    ]
    body = (
        "<tei:lb/>".join(lines)
        if kind == "description"
        else "".join(f"<tei:p>{p}</tei:p>" for p in lines)
    )
    return f'<tei:note type="{kind}"{_lang_attr(cell.lang, lang, cell.raw_lang)}>{body}</tei:note>'


def text_body(
    post: Post, column_index: int, column: Column, urns: PostUrns
) -> tuple[str, str]:
    """The body ``tei:div`` of one column, and its ``tei:standOff`` (or "").

    A heading row opens a section in every language; a heading inside a cell opens one in its
    column's language only. Either way the row milestones are untouched, so the languages
    stay aligned.
    """
    notes = _Notes([], condition_base=condition_base(urns.urn))
    unit = "paragraph" if column_mode(post, column_index) == {"paragraph"} else "stanza"
    numbers = row_numbers(post)
    hosted = hosted_notes(post, column_index)
    parts: list[str] = [f'<tei:div corresp="{attr(urns.urn)}">']
    head_index = title_index(post, column.lang)
    if head_index is not None:
        head_lang, head = titles_by_language(post)[head_index]
        parts.append(_head(post, head, head_lang, column.lang))
    in_section = False
    #: The span of the original the departing rows being set stand in for (see below).
    departure: str | None = None

    def open_section(heading_lines: tuple[Line, ...], lang_attr: str) -> None:
        nonlocal in_section
        if in_section:
            parts.append("</tei:div>")
        parts.append("<tei:div>")
        in_section = True
        if heading_lines:
            heading = "<tei:lb/>".join(
                render_inline(line, notes) for line in heading_lines
            )
            parts.append(f"<tei:head{lang_attr}>{heading}</tei:head>")

    for index, row in enumerate(post.rows):
        cell = row.cells[column_index]
        lang_attr = _lang_attr(cell.lang, column.lang, cell.raw_lang)
        if index not in numbers:
            open_section(cell.blocks[0].lines if not cell.is_empty else (), lang_attr)
            continue
        if cell.is_empty:
            continue
        row_urn = urns.row_urn(numbers[index])
        span: str | None = None
        if row_urn:
            milestone = f'<tei:milestone unit="{unit}" corresp="{attr(row_urn)}"/>'
        elif urns.kind == "existing":
            # Where a version departs from the original, one milestone opens the run of rows,
            # corresponding to the span of the original they stand in for; added material
            # corresponds to nothing, and its milestone only ends the scope before it.
            span = urns.spans.get(numbers[index], "")
            milestone = (
                ""
                if span == departure
                else (
                    f'<tei:milestone unit="{unit}" corresp="{attr(span)}"/>'
                    if span
                    else f'<tei:milestone unit="{unit}"/>'
                )
            )
        else:
            milestone = ""
        blocks = list(cell.blocks)
        # Headings that open the cell open their section before the row begins.
        while blocks and blocks[0].kind == "heading":
            open_section(blocks.pop(0).lines, lang_attr)
        if not blocks:
            continue
        parts.append(milestone)
        # Only a milestone set down opens (or continues) a departing run.
        departure = span
        parts.extend(
            _note("description", row.cells[i], notes, column.lang)
            for i, c in hosted
            if c.role == "description" and not row.cells[i].is_empty
        )
        for block in blocks:
            if block.kind == "heading":
                open_section(block.lines, lang_attr)
            else:
                parts.append(render_block(block, notes, lang_attr))
        parts.extend(
            _note("commentary", row.cells[i], notes, column.lang)
            for i, c in hosted
            if c.role == "commentary" and not row.cells[i].is_empty
        )
    if in_section:
        parts.append("</tei:div>")
    parts.append("</tei:div>")
    return f"<tei:body>{''.join(parts)}</tei:body>", standoff(notes, column.lang)


def essay_body(post: Post, lang: str, urns: PostUrns) -> tuple[str, str]:
    """An essay's body: its paragraphs, transcluding each passage it quotes where it stands."""
    notes = _Notes([], condition_base=condition_base(urns.urn))
    quoted = urns.quoted()
    # Passage k is row k of the table, numbered as its milestones are (headings skipped).
    numbers = row_numbers(post)
    parts = [f'<tei:div corresp="{attr(urns.urn)}">']
    head_index = title_index(post, lang)
    if head_index is not None:
        head_lang, head = titles_by_language(post)[head_index]
        parts.append(_head(post, head, head_lang, lang))
    for item in post.essay:
        if isinstance(item, int):
            if item - 1 in numbers:
                parts.append(
                    f'<j:transclude type="external" target="{attr(quoted.row_urn(numbers[item - 1]))}"/>'
                )
        else:
            parts.append(f"<tei:p>{render_inline(item, notes)}</tei:p>")
    parts.append("</tei:div>")
    return f"<tei:body>{''.join(parts)}</tei:body>", standoff(notes, lang)


def _head(post: Post, title: str, title_lang: str, lang: str) -> str:
    """A title part as the ``tei:head`` of a text in ``lang``: labelled with its own language
    when that is another."""
    lang_attr = f' xml:lang="{title_lang}"' if title_lang != lang else ""
    return (
        f"<tei:head{lang_attr}>"
        f"{title_markup(title, title_lang, post_candidates(post), hebrew_script=hebrew_script_languages(post))}"
        "</tei:head>"
    )


def essay_language(post: Post, languages: list[str]) -> str | None:
    """The project an essay is written in: the language of its paragraphs (as
    :func:`front_language` judges it), else English, else the first."""
    lines = [item for item in post.essay if not isinstance(item, int)]
    return _written_language(lines, languages)


def standoff(notes: _Notes, lang: str) -> str:
    if not notes.entries:
        return ""
    entries = "".join(
        f'<tei:note type="commentary" n="{number}" target="#note_{number}">'
        f"<tei:p>{render_inline(note, None, in_note=True)}</tei:p></tei:note>"
        for number, note in notes.entries
    )
    return f'<tei:standOff type="notes">{entries}</tei:standOff>'


# --------------------------------------------------------------------------------------------
# Headers
# --------------------------------------------------------------------------------------------


def _titles(post: Post, lang: str) -> str:
    titles = titles_by_language(post)
    languages = post_candidates(post)
    hebrew_script = hebrew_script_languages(post)
    main_index = title_index(post, lang) or 0
    out = []
    for index, (title_lang, title) in enumerate(titles):
        kind = "main" if index == main_index else "alt"
        out.append(
            f'<tei:title type="{kind}" xml:lang="{title_lang}">'
            f"{title_markup(title, title_lang, languages, hebrew_script=hebrew_script)}</tei:title>"
        )
    return "".join(out)


def _resp_statements(credits: tuple[Credit, ...]) -> str:
    return "".join(
        "<tei:respStmt>"
        f'<tei:resp key="{credit.key}">{esc(credit.resp)}</tei:resp>'
        f'<tei:name ref="{attr(credit.urn)}">{esc(credit.name)}</tei:name>'
        "</tei:respStmt>"
        for credit in credits
    )


def _publication(licence: LicenceDecision) -> str:
    assert licence.licence is not None, "only an allowed licence is written"
    basis = f"<tei:p>{esc(licence.basis)}</tei:p>" if licence.basis else ""
    return (
        "<tei:publicationStmt>"
        f'<tei:distributor><tei:ref target="{SITE_URL}">{SITE_NAME}</tei:ref></tei:distributor>'
        '<tei:availability status="free">'
        f'<tei:licence target="{attr(licence.licence.url)}">{esc(licence.licence.name)}</tei:licence>'
        f"{basis}</tei:availability>"
        "</tei:publicationStmt>"
    )


def iso_date(value: str) -> str:
    """The site's partial dates as ISO: ``1440-00-00`` is the year 1440, ``1834-05-00`` May 1834."""
    match = re.match(r"^(-?\d{4})(?:-(\d{2}))?(?:-(\d{2}))?", value.strip())
    if not match:
        return ""
    year, month, day = match.groups()
    if not month or month == "00":
        return year
    if not day or day == "00":
        return f"{year}-{month}"
    return f"{year}-{month}-{day}"


def _date_element(start: str, end: str) -> str:
    if not start and not end:
        return ""
    if start and end and start != end:
        return f'<tei:date from="{attr(start)}" to="{attr(end)}">{esc(start)} – {esc(end)}</tei:date>'
    when = start or end
    return f'<tei:date when="{attr(when)}">{esc(when)}</tei:date>'


def _date_of_original(post: Post) -> str:
    return _date_element(iso_date(post.date_src_start), iso_date(post.date_src_end))


def _decided_date(value: str) -> str:
    """A ``column_dates`` decision: an ISO date, or ``start/end``."""
    start, _, end = value.partition("/")
    return _date_element(iso_date(start), iso_date(end or start))


def _year_of(value: str) -> int | None:
    match = re.match(r"^(-?\d{4})", (value or "").strip())
    return int(match.group(1)) if match else None


def post_url(post: Post) -> str:
    """The post's address by ID, which WordPress redirects to wherever the post is filed."""
    return f"{SITE_URL}/?p={post.post_id}"


#: The ``xml:id`` of the bibl of the opensiddur.org post a project was converted from, when the
#: post is not itself the work the project cites (``project_source_bibl``).
POST_BIBL_ID = "opensiddur_org_post"


def _bibl_titles(post: Post) -> str:
    languages = post_candidates(post)
    hebrew_script = hebrew_script_languages(post)
    return "".join(
        f'<tei:title xml:lang="{lang}">'
        f"{title_markup(title, lang, languages, hebrew_script=hebrew_script)}</tei:title>"
        for lang, title in titles_by_language(post)
    )


def _bibl_credits(credits: Credits, *, translators: bool = True) -> str:
    """Who made the document a bibl cites: its authors and, for a translation, its
    translators, under their profile URNs, which claim nothing more than a profile on the
    site."""
    out = "".join(
        f'<tei:author ref="{attr(credit.urn)}">{esc(credit.name)}</tei:author>'
        for credit in credits.authors
    )
    out += "".join(
        f'<tei:respStmt><tei:resp key="{credit.key}">{esc(credit.resp)}</tei:resp>'
        f'<tei:name ref="{attr(credit.urn)}">{esc(credit.name)}</tei:name></tei:respStmt>'
        for credit in credits.source_responsibilities
        if translators or credit.key not in TRANSLATOR_KEYS
    )
    return out


def _source_notes(post: Post) -> str:
    return "".join(
        f"<tei:note>Source: {esc(source.caption) + ' ' if source.caption else ''}"
        f'<tei:ref target="{attr(source.url)}">{esc(source.url)}</tei:ref></tei:note>'
        for source in post.sources
    )


def _post_parts(
    post: Post, date: str, *, upstream_commit: str, upstream_commit_date: str
) -> str:
    """What cites the post on the site: its publisher, ``date`` (a ``tei:date``, or empty),
    its address and the export it was converted from."""
    return (
        f'<tei:distributor><tei:ref target="{SITE_URL}">{SITE_NAME}</tei:ref></tei:distributor>'
        f"{date}"
        f'<tei:date type="accessed" when="{attr(upstream_commit_date)}">{esc(upstream_commit_date)}</tei:date>'
        # The post is cited by its ID: the exporter's bibliography links an entry to its URL,
        # and this one reaches the post wherever it is filed. The permalink is not kept: it
        # changes whenever the post moves category.
        f'<tei:idno type="url">{esc(post_url(post))}</tei:idno>'
        f'<tei:idno type="opensiddur.org">{post.post_id}</tei:idno>'
    )


def _encoding_note(upstream_commit: str) -> str:
    return (
        '<tei:note type="encoding">Converted from the export of opensiddur.org at '
        f'<tei:ref target="{UPSTREAM_REPOSITORY}/tree/{attr(upstream_commit)}">{esc(upstream_commit[:10])}</tei:ref>.'
        "</tei:note>"
    )


def source_kind(post: Post, column: Column, credits: Credits) -> str:
    """What the post is to the text of a column (see :func:`source_desc`):

    - ``born-digital``: the post is the work. Nothing was digitised from another document,
      and the work dates from the year of the post or later.
    - ``digitized``: the post digitised a work from another document: its column credits a
      transcriber, or the work is older than the post.
    - ``translation``: a translation made for the site, by a living translator (or one the
      post does not name). The post is the translation; it cites the original it translates.
    - ``printed-translation``: a translation printed before the site: by a translator the
      site lists as deceased, or dated by a decision (``column_dates``).
    """
    if post.source_book is not None:
        # Every column was digitised from the book the post names.
        return "digitized"
    if column.role in TRANSLATION_ROLES:
        cited = credits.source_for_column(post, column).source_responsibilities
        made_by = {c.slug for c in cited if c.key in TRANSLATOR_KEYS}
        # A decided date (``column_dates``) is a printed translation's: the export gives none.
        if column.key in post.column_dates or (made_by and made_by <= credits.deceased):
            return "printed-translation"
        return "translation"
    if any(
        credit.key in DIGITIZATION_KEYS
        for credit in credits.for_column_role(column.role)
    ):
        return "digitized"
    work = _year_of(post.date_src_start) or _year_of(post.date_src_end)
    posted = _year_of(post.date)
    if work is not None and posted is not None and work < posted:
        return "digitized"
    return "born-digital"


def source_desc(
    post: Post,
    column: Column,
    credits: Credits,
    *,
    upstream_commit: str,
    upstream_commit_date: str,
) -> str:
    """The ``tei:sourceDesc`` content of a column's project: the work it cites
    (``project_source_bibl``) and, when the post is not that work, the post it was converted
    from (``opensiddur_org_post``), as the JPS 1917 project cites both the printing and
    Wikisource. A translation made for the site is the post itself, and cites the original
    it translates in a bibl of its own."""
    kind = source_kind(post, column, credits)
    cited = credits.source_for_column(post, column)
    titles = _bibl_titles(post)
    decided = post.column_dates.get(column.key)
    decided_date = _decided_date(decided) if decided else ""
    posted = _date_element(iso_date(post.date), "")
    note = _encoding_note(upstream_commit)

    def post_parts(date: str) -> str:
        return _post_parts(
            post,
            date,
            upstream_commit=upstream_commit,
            upstream_commit_date=upstream_commit_date,
        )

    if kind == "born-digital":
        # The post is the work: dated as the work, else as the post.
        date = decided_date or _date_of_original(post) or posted
        return (
            f'<tei:bibl xml:id="{PROJECT_SOURCE_BIBL_ID}">{titles}{_bibl_credits(cited)}'
            f"{post_parts(date)}{_source_notes(post)}{note}</tei:bibl>"
        )
    if kind == "translation":
        # The post is the translation, made when it was posted; the original is cited apart.
        return (
            f'<tei:bibl xml:id="{PROJECT_SOURCE_BIBL_ID}">{titles}{_bibl_credits(cited)}'
            f"{post_parts(decided_date or posted)}{note}</tei:bibl>"
            f"<tei:bibl>{titles}{_bibl_credits(cited, translators=False)}"
            f"{_date_of_original(post)}{_source_notes(post)}</tei:bibl>"
        )
    # The post digitised the work from another document: a printed original, or a printed
    # translation, whose date is not the original's and so is given only when decided.
    work_date = (
        decided_date
        if kind == "printed-translation"
        else decided_date or _date_of_original(post)
    )
    book = post.source_book
    if book is not None:
        # The book the text was digitised from (``source_books``): cited as a book.
        return (
            f'<tei:bibl xml:id="{PROJECT_SOURCE_BIBL_ID}">'
            f"<tei:title>{esc(book.title)}</tei:title>{_bibl_credits(cited)}"
            + (
                f"<tei:publisher>{esc(book.publisher)}</tei:publisher>"
                if book.publisher
                else ""
            )
            + (
                f"<tei:pubPlace>{esc(book.pub_place)}</tei:pubPlace>"
                if book.pub_place
                else ""
            )
            + (decided_date or (_decided_date(book.date) if book.date else ""))
            + (f'<tei:idno type="url">{esc(book.url)}</tei:idno>' if book.url else "")
            + f"{_source_notes(post)}</tei:bibl>"
            f'<tei:bibl xml:id="{POST_BIBL_ID}">{titles}{post_parts(posted)}{note}</tei:bibl>'
        )
    return (
        f'<tei:bibl xml:id="{PROJECT_SOURCE_BIBL_ID}">{titles}{_bibl_credits(cited)}'
        f"{work_date}{_source_notes(post)}</tei:bibl>"
        f'<tei:bibl xml:id="{POST_BIBL_ID}">{titles}{post_parts(posted)}{note}</tei:bibl>'
    )


def header(
    post: Post,
    *,
    lang: str,
    credits: tuple[Credit, ...],
    licence: LicenceDecision,
    source_desc: str,
) -> str:
    return (
        "<tei:teiHeader><tei:fileDesc>"
        f"<tei:titleStmt>{_titles(post, lang)}{_resp_statements(credits)}</tei:titleStmt>"
        f"{_publication(licence)}"
        f"<tei:sourceDesc>{source_desc}</tei:sourceDesc>"
        "</tei:fileDesc></tei:teiHeader>"
    )


# --------------------------------------------------------------------------------------------
# Front matter
# --------------------------------------------------------------------------------------------


def front(
    post: Post,
    lang: str,
    id_prefix: str,
    *,
    shared: bool = True,
    own_introduction: bool = False,
) -> tuple[str, str]:
    """The post's own words, the paragraphs before and after its table, as colophon divisions
    gated on paratext, and the standOff of their footnotes. They are about the digital edition,
    not part of the source, so ``type="colophon"`` keeps them apart from front matter a source
    printed; the exporter sets them after its own colophon. They go in the project whose
    language they are written in (see :func:`front_language`): ``shared``. An introduction the
    post gives in several languages goes, each language's, in the project of that language:
    ``own_introduction``."""
    notes = _Notes([])
    sections = []
    intro = (post.intro if shared else []) + (
        post.intros_by_language.get(lang, []) if own_introduction else []
    )
    for name, lines in (
        ("introduction", intro),
        ("notes", post.notes if shared else []),
    ):
        if not lines:
            continue
        paragraphs = "".join(
            f'<j:transclude type="external" target="{attr(urn)}"/>'
            if (urn := transcluded_urn(line))
            else f"<tei:p>{render_inline(line, notes)}</tei:p>"
            for line in lines
        )
        cond_id = f"{id_prefix}_{name}"
        written = _words_language(lines, lang, post_candidates(post))
        lang_attr = f' xml:lang="{written}"' if written != lang else ""
        sections.append(
            f'<j:conditional xml:id="{cond_id}"><tei:fs type="opensiddur:paratext">'
            '<tei:f name="include"><tei:binary value="true"/></tei:f></tei:fs></j:conditional>'
            f'<tei:div type="colophon" subtype="{name}"{lang_attr}>{paragraphs}</tei:div>'
            f'<j:endConditional target="#{cond_id}"/>'
        )
    if not sections:
        return "", ""
    return f"<tei:front>{''.join(sections)}</tei:front>", standoff(notes, lang)


def _words_language(lines: list[Line], lang: str, languages: dict[str, str]) -> str:
    """The language the post's own words are written in, when their words clearly say it is
    another than ``lang``, the project's: an English introduction in the German project of a
    post with no English one. Else ``lang``."""
    text = " ".join(node_text(line) for line in lines)
    if not _is_latin(lang):
        # Words in Latin letters in a project in another script: their language, else English.
        if (
            len(_LATIN_LETTER.findall(text))
            <= 2 * len(_HEBREW_LETTER.findall(text)) + 20
        ):
            return lang
        return guess_latin(text, languages, minimum=5, ratio=3) or "en"
    guess = guess_latin(
        text, {**languages, lang.split("-")[0]: lang}, minimum=5, ratio=3
    )
    return guess or lang


def front_language(post: Post, languages: list[str]) -> str | None:
    """The project the front matter goes in: the one whose language it is written in, else
    English, else the first. Front matter with no words of its own, only a transclusion, goes
    in the first."""
    lines = post.intro + post.notes
    found = _written_language(lines, languages)
    if found is None and any(transcluded_urn(line) for line in lines) and languages:
        return languages[0]
    return found


def _written_language(lines: list[Line], languages: list[str]) -> str | None:
    text = " ".join(node_text(line) for line in lines)
    if not text.strip():
        return None
    if re.search(r"[A-Za-z]", text):
        latin = [
            lang for lang in languages if _is_latin(lang) and not lang.endswith("-Latn")
        ]
        candidates = (["en"] if "en" in latin else []) + latin
    else:
        candidates = [_script_language(text)]
    for candidate in candidates:
        if candidate in languages:
            return candidate
    return languages[0] if languages else None


# --------------------------------------------------------------------------------------------
# Documents
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ProjectFiles:
    project_id: str
    lang: str
    files: dict[str, str]


def build_project(
    post: Post,
    column: Column,
    *,
    urns: PostUrns,
    credits: Credits,
    licence: LicenceDecision,
    upstream_commit: str,
    upstream_commit_date: str,
    with_front: bool,
    project_id: str,
    with_essay: bool = False,
    with_own_introduction: bool = False,
) -> ProjectFiles:
    """One project of the post: the column ``column.key`` of each of its tables. A post with
    more than one table holds that many texts, each in a file of its own, which the index
    transcludes in order.

    An essay's table is the passages it quotes (``<urn>/quoted``). The project of the essay's
    language (``with_essay``) also holds the essay, ``<urn>``, which transcludes each passage
    where it stands; its index transcludes the essay, and the other projects' the passages."""
    lang = column.lang
    pid = project_id
    column_credits = credits.for_column_role(column.role)
    text_header = header(
        post,
        lang=lang,
        credits=column_credits,
        licence=licence,
        source_desc=f'<tei:bibl><tei:ptr target="{xml_id_ref(pid, "index", PROJECT_SOURCE_BIBL_ID)}"/></tei:bibl>',
    )
    views = table_views(post)
    files: dict[str, str] = {}
    transclusions: list[str] = []
    for number, view in enumerate(views, 1):
        index = next(
            (i for i, c in imported_columns(view) if c.key == column.key), None
        )
        if index is None:
            continue
        text_urns = urns.quoted() if post.essay else urns.table(number, len(views))
        body, notes = text_body(view, index, view.columns[index], text_urns)
        files[text_file_stem(text_urns.urn)] = tei_document(
            text_header, body, lang=lang, standoff_xml=notes
        )
        transclusions.append(
            f'<j:transclude type="external" target="{attr(text_urns.urn)}"/>'
        )
    if post.essay and with_essay:
        body, notes = essay_body(post, lang, urns)
        files[text_file_stem(urns.urn)] = tei_document(
            text_header, body, lang=lang, standoff_xml=notes
        )
        transclusions = [f'<j:transclude type="external" target="{attr(urns.urn)}"/>']

    index_header = header(
        post,
        lang=lang,
        credits=column_credits,
        licence=licence,
        source_desc=source_desc(
            post,
            column,
            credits,
            upstream_commit=upstream_commit,
            upstream_commit_date=upstream_commit_date,
        ),
    )
    index_body = f"<tei:body><tei:div>{''.join(transclusions)}</tei:div></tei:body>"
    front_xml, front_notes = (
        front(
            post,
            lang,
            f"osp_{post.post_id}",
            shared=with_front,
            own_introduction=with_own_introduction,
        )
        if with_front or with_own_introduction
        else ("", "")
    )
    index_document = tei_document(
        index_header,
        index_body,
        lang=lang,
        front_xml=front_xml,
        standoff_xml=front_notes,
    )
    return ProjectFiles(pid, lang, {"index": index_document, **files})
