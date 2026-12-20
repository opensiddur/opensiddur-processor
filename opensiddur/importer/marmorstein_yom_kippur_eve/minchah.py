"""What the other Yom Kippur eve builders share from the retired Minchah builder,
and the index's transclusions of Minchah and the reader's prayers.

Minchah (scans 10–31) is built from readings.json: its modules by the
``modules`` stage and its service by the ``assembly`` stage (#416).
"""

import re

from opensiddur.importer.scan.authoring import (
    TEI,
    XML,
    append_words,
    conditional,
    element,
    mixed_words,
    page_break,
    source_pointer,
    tei_document,
)

from . import IDENTIFIER, PROJECTS
from .preparation import PREFIX

BATCH_MINCHAH = "batches/minchah_s10_s31"
MINCHAH = "siddur:yom_kippur/eve/minchah"
PRELUDE = "siddur:yom_kippur/eve/reader_prayers"
EDITOR = "urn:x-opensiddur:contributor:opensiddur.org/codex"
AS_PRINTED = "urn:x-opensiddur:condition:siddur:yom_kippur/eve/minchah/as_printed"
CONDITIONS = {
    # The page as printed (its variant readings, navigation directions and the
    # Frankfurt band's place) against the order in which it is recited (#501).
    "documentary": ("variant", AS_PRINTED, True),
}
J = "{http://jewishliturgy.org/ns/jlptei/2}"
T = f"{{{TEI}}}"


def _module(index, lang, structural_id, heading, label):
    """A module of the volume's `lang` project (`index` is that project's index)."""
    root, source = tei_document(
        index.get(XML + "lang"),
        PROJECTS[lang],
        PREFIX + structural_id,
        heading,
        label,
        title_lang=lang,
    )
    source_pointer(source, f"/{PROJECTS[lang]}/index#eve_source_bibl")
    div = element(
        element(element(root, "text"), "body"), "div", corresp=PREFIX + structural_id
    )
    return root, div


def _hebrew(node, words):
    # Names are marked when the document is written, by the shared marker (#391).
    append_words(node, words)


def _words(node, words, lang):
    if lang == "he":
        _write_hebrew_choices(node, words)
    elif lang == "en" and "Wis compassion" in words:
        before, after = words.split("Wis compassion", 1)
        mixed_words(node, before)
        ch = element(node, "choice")
        element(ch, "sic", "Wis")
        element(ch, "corr", "His")
        mixed_words(node, " compassion" + after)
    else:
        mixed_words(node, words) if lang == "en" else append_words(node, words)


def _write_hebrew_choices(node, words, *, variants=True):
    # Printed variants are documentary annotations, not recited words.
    if variants:
        m = re.search(r" \(נ״א (וַעֲרִירוּת|מְנַשֶּׁה)\)", words)
        if m:
            _write_hebrew_choices(node, words[: m.start()], variants=False)
            gate = "eve_reading_" + ("arirut" if m[1] == "וַעֲרִירוּת" else "menasseh")
            _open_condition(node, "documentary", gate)
            element(node, "seg", m[0], type="variant")
            element(node, "j:endConditional", target="#" + gate)
            _write_hebrew_choices(node, words[m.end() :], variants=False)
            return
    abbreviations = {
        "שֶׁ״חַ": "שֶׁאָֽנוּ חַיָּבִים",
        "שֶׁ״חַ": "שֶׁאָֽנוּ חַיָּבִים",
        "עַ׳חֵ": "עַל חֵטְא",
    }
    pattern = "(" + "|".join(map(re.escape, abbreviations)) + ")"
    for i, part in enumerate(re.split(pattern, words)):
        if i % 2:
            choice = element(node, "choice")
            element(choice, "abbr", part)
            element(choice, "expan", abbreviations[part])
        else:
            _hebrew(node, part)


class _ScanStream:
    def __init__(self, pages, name):
        self.pages = pages
        self.name = name
        self.last = None

    def mark(self, parent, n):
        if self.last == n:
            return
        label = self.pages[str(n)]
        page_break(parent, IDENTIFIER, n, printed=label, xml_id=f"eve_{self.name}_s{n}")
        self.last = n


def _open_condition(div, cond, ident):
    structure, key, value = CONDITIONS[cond]
    conditional(
        div, ident, [{"type": "opensiddur:" + structure, "features": {key: value}}]
    )


def _cite(root, ref, anchor, label, lang):
    standoff = root.find(T + "standOff")
    if standoff is None:
        standoff = element(root, "standOff", type="notes")
        root.insert(1, standoff)
    note = element(standoff, "note", type="citation", target="#" + anchor)
    note.set(XML + "lang", lang)
    element(note, "ref", label, target=PREFIX + ref)


def _cross_reference(parent, urn, lang=None):
    target = PREFIX + urn + (("@" + PROJECTS[lang]) if lang else "")
    element(parent, "j:transclude", type="external", target=target)


def minchah_transclusions(index, lang):
    """The index's transclusions of the Minchah service and the reader's prayers."""
    body = index.find(T + "text/" + T + "body/" + T + "div")
    for urn in (MINCHAH, PRELUDE):
        _cross_reference(body, urn, lang)
