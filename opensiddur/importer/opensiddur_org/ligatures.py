"""Yiddish ligatures in an opensiddur.org post (#391).

The ligatures ``װ ױ ײ ײַ`` belong to Yiddish spelling, and to the other languages that borrow it
in Hebrew letters (Esperanto, Gothic, Judeo-Italian). Hebrew and Aramaic spell them as two
letters (schema/JLPTEI-3.md, "Text"), and text in a language written in another script holds no
Hebrew letters at all. So a ligature anywhere else says that the post labels the text's language
wrongly — most often Yiddish that WordPress's default left marked ``heb-Hebr`` — or that a
Hebrew text spells a foreign name the Yiddish way (``װאשינגטון``).

A person decides which, in ``ligatures`` in ``post_decisions.yaml``; the converter refuses a
post with a ligature no decision accounts for (:func:`check`):

- ``lang``: the text is in that language. With ``scope``, the nearest element of that name
  around the text (a stanza, ``lg``) is; without, the element the text is all of, or else the
  text alone, as a ``tei:seg``;
- ``spell``: the text is Hebrew or Aramaic, its ligatures spelled as two letters (with
  ``lang`` too, where it sits in text of another language).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from lxml import etree

from opensiddur.importer.opensiddur_org.languages import DEFAULT_SCRIPT, site_lang
from opensiddur.importer.util.divine_names import (
    LIGATURE_FREE_LANGUAGES,
    LIGATURES,
    TEI_NS,
    _language,
)

XML_LANG = "{http://www.w3.org/XML/1998/namespace}lang"

#: Two letters for each ligature.
SPELLINGS = {
    "\u05f0": "\u05d5\u05d5",  # װ
    "\u05f1": "\u05d5\u05d9",  # ױ
    "\u05f2": "\u05d9\u05d9",  # ײ
    "\ufb1f": "\u05d9\u05d9\u05b7",  # ײַ, one code point
}
_LIGATURE = re.compile(f"[{LIGATURES}]")


@dataclass(frozen=True)
class LigatureDecision:
    """Text of a post that holds a ligature (or is in the element that does, with
    ``scope``), and what it is: in ``lang``, or Hebrew to be ``spell``-ed out, or both."""

    text: str
    lang: str = ""
    scope: str = ""
    spell: bool = False


class LigatureError(ValueError):
    pass


def ligatures_belong(lang: str) -> bool:
    """Whether text in ``lang`` (BCP 47) may be spelled with the Yiddish ligatures."""
    primary, *subtags = lang.split("-")
    primary = primary.lower()
    if primary == "yi":
        return True
    if primary in LIGATURE_FREE_LANGUAGES:
        return False
    script = next((s.title() for s in subtags if len(s) == 4), "")
    if not script:
        script = DEFAULT_SCRIPT.get(site_lang(primary).split("-")[0], "Latn")
    return script == "Hebr"


def spell(text: str) -> str:
    """``text`` with each ligature as two letters."""
    return _LIGATURE.sub(lambda m: SPELLINGS[m.group()], text)


def _slots(root):
    """Every (node, attribute, holder) whose text or tail is text of ``holder``."""
    for node in root.iter():
        if isinstance(node.tag, str):
            yield node, "text", node
        if node is not root and node.getparent() is not None:
            yield node, "tail", node.getparent()


def _set_lang(element, lang: str) -> None:
    parent = element.getparent()
    if parent is not None and _language(parent) == lang:
        element.attrib.pop(XML_LANG, None)
    else:
        element.set(XML_LANG, lang)


def _local(element) -> str:
    return etree.QName(element).localname if isinstance(element.tag, str) else ""


def _wrap(node, attribute: str, start: int, end: int, lang: str):
    """Make ``[start, end)`` of the node's text or tail a ``tei:seg`` in ``lang``; the seg."""
    value = getattr(node, attribute)
    seg = etree.Element(f"{{{TEI_NS}}}seg")
    seg.set(XML_LANG, lang)
    seg.text = value[start:end]
    seg.tail = value[end:]
    setattr(node, attribute, value[:start])
    if attribute == "text":
        node.insert(0, seg)
    else:
        node.addnext(seg)
    return seg


def _set_language(node, attribute: str, holder, text: str, decision) -> None:
    """Put ``text``, in the node's text or tail, in the decision's language."""
    scope = next(
        (
            e
            for e in [holder, *holder.iterancestors()]
            if decision.scope and _local(e) == decision.scope
        ),
        None,
    )
    if scope is not None:
        _set_lang(scope, decision.lang)
        return
    # Without a scope, or where the text has none (the stanza's first line is the title too).
    if " ".join("".join(holder.itertext()).split()) == " ".join(text.split()):
        _set_lang(holder, decision.lang)
        return
    if _language(holder) == decision.lang:
        return
    # Every time the text is in this string: what follows a wrapped one is the seg's tail.
    while text in (getattr(node, attribute) or ""):
        start = getattr(node, attribute).find(text)
        node = _wrap(node, attribute, start, start + len(text), decision.lang)
        attribute = "tail"


def apply_decisions(root, decisions: tuple[LigatureDecision, ...]) -> set[int]:
    """Apply ``decisions`` to the document; the indexes of those that found their text.

    A decision with a scope (a stanza) goes first, so that a narrower one inside it (a
    Hebrew line of a Yiddish stanza) is decided against the stanza's language as decided,
    whatever order the decisions are listed in."""
    used: set[int] = set()
    order = sorted(range(len(decisions)), key=lambda i: not decisions[i].scope)
    for index in order:
        decision = decisions[index]
        # Collected first: wrapping changes the tree being walked.
        found = [
            (node, attribute, holder)
            for node, attribute, holder in _slots(root)
            if decision.text in (getattr(node, attribute) or "")
        ]
        for node, attribute, holder in found:
            used.add(index)
            text = decision.text
            if decision.spell and not ligatures_belong(_language(holder)):
                # Spelled where the text is not Yiddish: a name the post spells either way.
                text = spell(text)
                value = getattr(node, attribute)
                setattr(node, attribute, value.replace(decision.text, text))
            if decision.lang:
                _set_language(node, attribute, holder, text, decision)
    return used


def check(root) -> list[str]:
    """The text of ``root`` with a ligature in a language that does not spell with them."""
    found = []
    for node, attribute, holder in _slots(root):
        value = getattr(node, attribute)
        if not value or not _LIGATURE.search(value):
            continue
        lang = _language(holder)
        if not ligatures_belong(lang):
            for match in _LIGATURE.finditer(value):
                start = value.rfind(" ", 0, max(0, match.start() - 15)) + 1
                end = value.find(" ", match.end() + 15)
                context = " ".join(value[start : end if end != -1 else None].split())
                found.append(f"{lang}: {context}")
    return list(dict.fromkeys(found))
