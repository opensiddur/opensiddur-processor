"""The second-day morning sequence of scans 25–45, retired as a stage.

Everything it built (the documentary ``morning_prayers_service.xml`` spines, the
expanded ``second_day_morning.xml``, both ``index.xml`` and the book settings) is
the ``assembly`` stage's; the morning modules are built by ``modules``. Its order
recipe (``batches/morning_s25_s45/morning_order.json``) is history.
``conditional`` stays importable for code that still imports it (#366).
"""

from opensiddur.importer.scan.authoring import XML, element
from opensiddur.importer.scan.authoring import (
    conditional as shared_conditional,
)


def conditional(parent, identifier, condition, *, label=None):
    """A ``j:conditional`` on one of the morning's conditions, optionally labelled
    with a bilingual instruction."""
    node = shared_conditional(parent, identifier)
    if label:
        note = element(
            node,
            "note",
            type="instruction",
            resp="urn:x-opensiddur:contributor:opensiddur.org/codex",
        )
        for lang, text in label.items():
            phrase = element(note, "foreign", text)
            phrase.set(XML + "lang", lang)
    operator = element(node, "j:none" if condition == "not_german" else "j:all")
    types = {
        "german": ("opensiddur:rite", "german", True),
        "not_german": ("opensiddur:rite", "german", True),
        "male": ("opensiddur:person", "gender", "male"),
        "female": ("opensiddur:person", "gender", "female"),
        "shabbat": ("opensiddur:holiday-aggregate", "shabbat", True),
    }
    kind, name, value = types[condition]
    fs = element(operator, "fs", type=kind)
    field = element(fs, "f")
    field.set("name", name)
    if isinstance(value, bool):
        element(field, "binary", value="true")
    else:
        element(field, "symbol", value=value)
    return node
