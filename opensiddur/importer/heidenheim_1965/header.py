"""The source record of a Heidenheim–Marmorstein volume."""

from opensiddur.importer.scan.authoring import XML, element


def source_bibl(source, *, xml_id, title, identifier, accessed, record, notes):
    """The volume's ``tei:bibl`` in `source`, as its index records it.

    `identifier` is the volume's Internet Archive item, `accessed` the ISO date it was
    read, `record` the Open Siddur source record and `notes` a list of
    ``(text, type)`` pairs, `type` None for an untyped note.
    """
    bibl = element(source, "bibl")
    bibl.set(XML + "id", xml_id)
    element(bibl, "title", title)
    element(bibl, "editor", "Wolf Heidenheim", role="arranger")
    element(bibl, "editor", "Jenny Marmorstein", role="translator")
    element(bibl, "publisher", "Victor Goldschmidt Publishers")
    element(bibl, "pubPlace", "Basle")
    element(bibl, "date", "1965", when="1965")
    element(bibl, "idno", f"https://archive.org/details/{identifier}", type="url")
    element(bibl, "idno", identifier, type="internet_archive")
    element(bibl, "date", accessed, type="accessed", when=accessed)
    element(bibl, "ref", "Open Siddur source record", target=record)
    for text, kind in notes:
        element(bibl, "note", text, **({} if kind is None else {"type": kind}))
    return bibl
