"""The preparation rites of scans 5–9 (Kapparot and Hattarat Nedarim).

Their modules are units of readings.json, built by the ``modules`` stage; this
module only puts them in the index. Its batch's ``resolved.json`` is the
reading they were converted from (``history.preparation_s5_s9`` in
readings.json says how).
"""

from opensiddur.importer.scan.authoring import TEI, element

from . import PROJECTS

BATCH = "batches/preparation_s5_s9"
PREFIX = "urn:x-opensiddur:text:"
KAPPAROT = PREFIX + "siddur:yom_kippur/kapparot"
VOWS = PREFIX + "prayer:hattarat_nedarim"


def edition(urn):
    return urn + "@" + PROJECTS["he"]


def flatten(block):
    """Reflow a printed line only after safeguarding a source maqaf."""
    result = ""
    for line in block["lines"]:
        if result and not result.endswith("־"):
            result += " "
        result += line
    return result


def scope(parent, unit, urn=None):
    attributes = {} if urn is None else {"corresp": urn}
    element(parent, "milestone", unit=unit, **attributes)


def preparation_transclusions(root, data):
    """Transclude the preparation rites into the Hebrew index ``root``."""
    pages = data["pages"]
    if [page["scan_page"] for page in pages] != list(range(5, 10)):
        raise ValueError("Preparation rites require the complete five-scan batch")
    division = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    for urn in (KAPPAROT, VOWS):
        element(division, "j:transclude", type="external", target=edition(urn))
