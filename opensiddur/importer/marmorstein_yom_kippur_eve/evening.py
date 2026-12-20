"""The evening service's spine, and helpers the later evening sections share."""

import re

from opensiddur.importer.scan.authoring import (
    conditional,
    element,
)

from .minchah import (
    T,
    _cross_reference,
    _module,
    _words,
)

BATCH_EVENING = "batches/kol_nidrei_s32_s43"
MAARIV = "siddur:yom_kippur/eve/arvit"
KOL_NIDREI = MAARIV + "/kol_nidrei"
BEFORE_AMIDAH = MAARIV + "/before_amidah"
SECTION_LABELS = {
    "he": {"maariv": "מַעֲרִיב לְיוֹם כִּפּוּר."},
    "en": {"maariv": "Service for the Eve of Atonement"},
}


def _condition(node, identifier, feature):
    parent, name = feature.split("/", 1)
    negate = name.startswith("!")
    name = name.removeprefix("!")
    return conditional(
        node,
        identifier,
        [{"type": "opensiddur:" + parent, "features": {name: not negate}}],
    )


# Points and accents on a letter (for the large letters).
NAME_POINTS = "[\u0591-\u05bd\u05bf\u05c1-\u05c7]*"


def _evening_words(dst, words, lang, *, large_letters=False):
    if lang != "he":
        _words(dst, words, lang)
        return

    def plain(text):
        if not large_letters:
            _words(dst, text, lang)
            return
        pattern = "([עד]" + NAME_POINTS + r")(?=\s|׃|:)"
        parts = re.split(pattern, text)
        for i, item in enumerate(parts):
            if i % 2:
                element(dst, "hi", item, rend="large")
            else:
                _words(dst, item, lang)

    # Names are marked when the document is written, by the shared marker (#391).
    plain(words)


def evening_documents(index, lang, data):
    """The evening service's spine (``maariv.xml``) and the index's transclusion of it.

    Kol Nidrei and the blessings through Half Kaddish (scans 32–43) are modules of
    readings.json, built by the ``modules`` stage; the later sections still add their
    own transclusions to this spine.
    """
    module, body = _module(
        index,
        lang,
        MAARIV,
        SECTION_LABELS[lang]["maariv"],
        "Opening of the Eve of Atonement service, through Half Kaddish before the Amidah.",
    )
    element(body, "head", data["headings"][lang])
    for urn in (KOL_NIDREI, BEFORE_AMIDAH):
        _cross_reference(body, urn, lang)
    document_body = index.find(T + "text/" + T + "body/" + T + "div")
    _cross_reference(document_body, MAARIV, lang)
    return {"maariv.xml": module}
