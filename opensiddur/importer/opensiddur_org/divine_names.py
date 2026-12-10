"""Names of God in an opensiddur.org post (#391).

The site's authors mark names themselves (``span.divine-referent``, which the converter writes
as ``j:divineName``), in their own judgement: an author who marks "the Cause" or "the Presence"
decides that it stands for God, as a translator does. The import keeps those marks, brings them
to the guide's form, and adds the names the author left unmarked, as every importer does:

1. a mark a person corrected in ``post_decisions.yaml`` (``divine_name_marks``: one that runs
   past the name into the words around it, or holds an adjective) is narrowed to the names
   listed, or removed;
2. a mark that holds only a pronoun is removed: pronouns are never ``j:divineName``;
3. a Yiddish ligature that hides a name in Hebrew or Aramaic text (``לַײָ``) is spelled as two
   letters. Other ligatures are left as written: the posts label Yiddish passages ``he`` often
   enough that the language attribute cannot tell Hebrew from Yiddish spelling;
4. the shared marker adds every other name, in every language, and puts each mark in the guide's
   form (a prefix outside, a substitute spelling typed ``circumlocution``).
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass

from opensiddur.importer.opensiddur_org.ligatures import (
    LigatureDecision,
    LigatureError,
    apply_decisions,
)
from opensiddur.importer.opensiddur_org.ligatures import check as check_ligatures
from opensiddur.importer.util.block_milestones import transform_text
from opensiddur.importer.util.divine_names import (
    LETTER,
    LIGATURE_FREE_LANGUAGES,
    MARK,
    TEI_NS,
    _language,
    hebrew_spans,
    mark_divine_names,
    unwrap_pronouns,
)


@dataclass(frozen=True)
class MarkFix:
    """A mark as the post writes it (its text, spaces collapsed) and the names in it that are
    to be marked instead, in order; none removes the mark. ``before`` and ``after``, when
    given, are text the mark must follow or precede (``is `` for the "One" of "is One", not the
    "One" of "One is"); without them the fix holds for every mark of that text in the post."""

    marked: str
    names: tuple[str, ...] = ()
    before: str = ""
    after: str = ""


class MarkFixError(ValueError):
    pass


#: Hebrew text spells the Yiddish ligatures as two letters (schema/JLPTEI-3.md, "Text").
LIGATURE_SPELLINGS = {
    "װ": "וו",  # װ
    "ױ": "וי",  # ױ
    "ײ": "יי",  # ײ
    "ײַ": "ייַ",  # ײַ, as U+05F2 U+05B7 spells
}
_LIGATURE = re.compile("[" + "".join(LIGATURE_SPELLINGS) + "]")
_LIGATURE_WORD = re.compile(
    rf"[{LETTER}{MARK}{''.join(LIGATURE_SPELLINGS)}]*[{''.join(LIGATURE_SPELLINGS)}]"
    rf"[{LETTER}{MARK}{''.join(LIGATURE_SPELLINGS)}]*"
)

#: An opening, closing or empty mark.
_MARK_TAG = re.compile(r"<j:divineName\b[^>]*?(/?)>|</j:divineName>")
_TAG = re.compile(r"<[^>]+>")


def _plain(xml: str) -> str:
    return " ".join(html.unescape(_TAG.sub("", xml)).split())


@dataclass(frozen=True)
class _Mark:
    start: int
    inner_start: int
    inner_end: int
    end: int


def _marks(document: str) -> list[_Mark]:
    """Every mark of ``document`` that holds text, in document order, outer before inner: an
    author's mark may hold marks of its own (``"…your <Parent> … <Them>!"``)."""
    marks, stack = [], []
    for tag in _MARK_TAG.finditer(document):
        if tag.group().startswith("</"):
            if stack:
                start, inner = stack.pop()
                marks.append(_Mark(start, inner, tag.start(), tag.end()))
        elif not tag.group(1):  # an empty mark holds nothing to fix
            stack.append((tag.start(), tag.end()))
    return sorted(marks, key=lambda m: m.start)


def _matches(document: str, mark: _Mark, fix: MarkFix) -> bool:
    if _plain(document[mark.inner_start : mark.inner_end]) != fix.marked:
        return False
    # Spaces collapsed on both sides, so formatting cannot make a fix miss its mark.
    before = _spaced(html.unescape(_TAG.sub("", document[: mark.start])))
    after = _spaced(html.unescape(_TAG.sub("", document[mark.end :])))
    return before.endswith(_spaced(fix.before)) and after.startswith(_spaced(fix.after))


def _spaced(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def fix_marks(document: str, fixes: tuple[MarkFix, ...]) -> str:
    """Narrow or remove the marks ``fixes`` name, with any marks inside them."""
    if not fixes:
        return document
    out, at = [], 0
    for mark in _marks(document):
        if mark.start < at:
            continue  # inside a mark already fixed
        fix = next((f for f in fixes if _matches(document, mark, f)), None)
        if fix is None:
            continue
        inner = _MARK_TAG.sub("", document[mark.inner_start : mark.inner_end])
        pieces, pos = [], 0
        for name in fix.names:
            found = _find_word(inner, html.escape(name, quote=False), pos)
            if found is None:
                raise MarkFixError(f"{name!r} is not a word of the mark {fix.marked!r}")
            escaped = html.escape(name, quote=False)
            pieces += [inner[pos:found], "<j:divineName>", escaped, "</j:divineName>"]
            pos = found + len(escaped)
        pieces.append(inner[pos:])
        out += [document[at : mark.start], "".join(pieces)]
        at = mark.end
    out.append(document[at:])
    return "".join(out)


def _find_word(inner: str, name: str, start: int) -> int | None:
    """Where ``name`` is in ``inner`` from ``start``: outside any tag, and not inside a word."""
    at = inner.find(name, start)
    while at != -1:
        end = at + len(name)
        outside_tag = inner.rfind("<", 0, at) <= inner.rfind(">", 0, at)
        whole = not (at and inner[at - 1].isalnum()) and not (
            end < len(inner) and inner[end].isalnum()
        )
        if outside_tag and whole:
            return at
        at = inner.find(name, at + 1)
    return None


def unused_fixes(document: str, fixes: tuple[MarkFix, ...]) -> list[MarkFix]:
    """The fixes that match no mark of ``document``."""
    marks = _marks(document)
    return [f for f in fixes if not any(_matches(document, m, f) for m in marks)]


def _spell_hidden_names(value: str) -> str:
    def spell(match: re.Match) -> str:
        word = match.group()
        spelled = _LIGATURE.sub(lambda m: LIGATURE_SPELLINGS[m.group()], word)
        return spelled if hebrew_spans(spelled) else word

    return _LIGATURE_WORD.sub(spell, value)


def _spell_ligatures(root) -> None:
    """Spell as two letters a ligature that hides a name in Hebrew or Aramaic text."""
    for scope in root.iter(f"{{{TEI_NS}}}text", f"{{{TEI_NS}}}standOff"):
        for node in scope.iter():
            slots = [("tail", node.getparent())]
            if isinstance(node.tag, str):
                slots.insert(0, ("text", node))
            for attribute, holder in slots:
                value = getattr(node, attribute)
                if not value or holder is None or not _LIGATURE.search(value):
                    continue
                if _language(holder).lower().split("-")[0] in LIGATURE_FREE_LANGUAGES:
                    setattr(node, attribute, _spell_hidden_names(value))


def mark_post_document(
    document: str,
    fixes: tuple[MarkFix, ...] = (),
    ligature_decisions: tuple[LigatureDecision, ...] = (),
) -> str:
    """A post's document with its names in the guide's form (see the module's docstring),
    and the languages of its ligatures as decided (:mod:`.ligatures`).

    Raises :class:`LigatureError` when a ligature is left in text that does not spell with
    them: a decision is missing."""
    document = fix_marks(document, fixes)

    def transform(root) -> bool:
        apply_decisions(root, ligature_decisions)
        unwrap_pronouns(root)
        _spell_ligatures(root)
        mark_divine_names(root)
        undecided = check_ligatures(root)
        if undecided:
            raise LigatureError(
                "Yiddish ligatures in text not in Yiddish (decide them in ligatures in "
                "post_decisions.yaml): " + " | ".join(undecided)
            )
        return True

    return transform_text(document, transform)
