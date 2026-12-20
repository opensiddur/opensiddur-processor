"""First-day modules this volume reprints, moved onto this volume's scans.

Day two reprints first-day texts from the same typesetting: the first-day
Minchah's Ashrei, Uva Letziyyon and Kaddish, and the appendices of scans
357–385, which reprint the first day's scans 327–355. Each is the first-day
module as the first-day importer builds it now, with this volume's pages
(``reprinted_modules`` in ``readings.json``; see :func:`remapped`). The
``modules`` stage writes them; a reprint printed in place (``in_place``) is no
file, and the ``assembly`` stage places its content in the spine (#451).
"""

import re
import unicodedata

from lxml import etree

from opensiddur.importer.scan.authoring import TEI, J, normalized_xml
from opensiddur.importer.util.internet_archive import page_image_url

from . import IDENTIFIER, PROJECTS

DAY_ONE_PROJECT = "prayerbook_for_the_new_year-heidenheim-1965-he"


def remapped(donor, spec, folios, reprinted=frozenset()):
    """A first-day module reprinted in this volume, on this volume's pages.

    ``donor`` is the first-day module as its importer writes it. ``scans`` maps
    each first-day scan to the scan of this volume that reprints it.
    Optionally the reprint gets its own ``urn`` (replacing the donor's
    throughout), one printed ``folio`` for every page break, a div ``source``,
    and ``pages_in_paragraph`` puts the div's page breaks at the start of its
    first paragraph. ``readings`` are where this printing differs from the
    first day's: each ``first_day`` text (NFKD) is replaced by the ``printed``
    one, and must occur once. A transclusion pinned to a URN that a module this
    volume also reprints defines (``reprinted``) points at the reprint.
    """
    root = etree.fromstring(normalized_xml(donor).encode("utf-8"))
    project = PROJECTS["he"]
    scans = {int(first): int(second) for first, second in spec["scans"].items()}
    header = root.find(f"{{{TEI}}}teiHeader")
    for edition in header.iter(f"{{{TEI}}}edition"):
        edition.text = edition.text.replace(
            "sources/marmorstein_rosh_hashanah_1/",
            "sources/marmorstein_rosh_hashanah_2/",
        )
    for pointer in header.iter(f"{{{TEI}}}ptr"):
        pointer.set(
            "target",
            pointer.get("target")
            .replace(f"/{DAY_ONE_PROJECT}/", f"/{project}/")
            .replace("#project_source_bibl", "#day_two_source_bibl"),
        )
    for idno in header.iter(f"{{{TEI}}}idno"):
        if idno.get("type") == "urn":
            idno.text = idno.text.replace("@" + DAY_ONE_PROJECT, "@" + project)
    for scope in header.iter(f"{{{TEI}}}biblScope"):
        if scope.get("unit") == "pages":
            scope.set("from", folios[min(scans.values())])
            scope.set("to", folios[max(scans.values())])
    for node in root.iter():
        facs = node.get("facs") or ""
        match = re.search(r"day-one.*/n(\d+)\.jpg", facs)
        if match:
            scan = scans[int(match[1]) + 1]
            node.set("facs", page_image_url(IDENTIFIER, scan - 1, size=""))
            if node.get("n") and folios.get(scan):
                node.set("n", folios[scan])
            elif node.get("n"):
                # An unnumbered page of this volume.
                del node.attrib["n"]
    div = root.find(f"{{{TEI}}}text/{{{TEI}}}body/{{{TEI}}}div")
    if spec.get("opening_page", True) and not any(
        child.tag == f"{{{TEI}}}pb" for child in div
    ):
        first = min(scans.values())
        pb = etree.Element(
            f"{{{TEI}}}pb",
            ed="1965",
            **({"n": folios[first]} if folios.get(first) else {}),
            facs=page_image_url(IDENTIFIER, first - 1, size=""),
        )
        div.insert(0, pb)
    if spec.get("folio"):
        for pb in root.iter(f"{{{TEI}}}pb"):
            if pb.get("n"):
                pb.set("n", spec["folio"])
        for scope in header.iter(f"{{{TEI}}}biblScope"):
            if scope.get("unit") == "pages":
                scope.set("from", spec["folio"])
                scope.set("to", spec["folio"])
    for node in root.iter(f"{{{J}}}transclude"):
        for key in ("target", "targetEnd"):
            urn, at, pinned = (node.get(key) or "").partition("@")
            # Exactly a URN a reprint defines: a chapter's URN does not stand
            # for its verses, whose homes may be modules this volume does not
            # reprint.
            if pinned == DAY_ONE_PROJECT and urn in reprinted:
                node.set(key, urn + at + project)
    if spec.get("urn"):
        old = div.get("corresp")

        def renamed(value):
            for prefix in ("", "#"):
                if value == prefix + old or value.startswith(prefix + old + "/"):
                    return prefix + spec["urn"] + value[len(prefix + old) :]
            return value

        for node in root.iter():
            for key, value in node.items():
                node.set(key, renamed(value))
        for idno in header.iter(f"{{{TEI}}}idno"):
            if idno.get("type") == "urn" and idno.text.startswith(old + "@"):
                idno.text = spec["urn"] + idno.text[len(old) :]
    if spec.get("source"):
        div.set("source", spec["source"])
    if spec.get("pages_in_paragraph"):
        paragraph = div.find(f".//{{{TEI}}}p")
        breaks = [child for child in div if child.tag == f"{{{TEI}}}pb"]
        for pb in breaks:
            if pb.tail and pb.tail.strip():
                raise ValueError(f"{spec['stem']}: text after a div page break")
            div.remove(pb)
            pb.tail = None
        if breaks:
            breaks[-1].tail, paragraph.text = paragraph.text, None
            for index, pb in enumerate(breaks):
                paragraph.insert(index, pb)
    for reading in spec.get("readings", []):
        before, after = (
            unicodedata.normalize("NFKD", reading[key])
            for key in ("first_day", "printed")
        )
        places = [
            (node, attribute)
            for node in root.find(f"{{{TEI}}}text").iter()
            for attribute in ("text", "tail")
            if before in (getattr(node, attribute) or "")
        ]
        if len(places) != 1 or getattr(*places[0]).count(before) != 1:
            raise ValueError(f"{spec['stem']}: reading {before!r} must occur once")
        node, attribute = places[0]
        setattr(node, attribute, getattr(node, attribute).replace(before, after))
    return root


def first_day_modules(source, project_directory, standalone=None):
    """The first-day Hebrew modules, as the first-day importer builds them.

    ``standalone`` maps a donor the first day prints in place (no module of its
    own) to the URN its reprint's module keeps here.
    """
    from opensiddur.importer.marmorstein_rosh_hashanah_1 import BOOK as DAY_ONE
    from opensiddur.importer.marmorstein_rosh_hashanah_1.build import build_documents

    first_day, _, _ = build_documents(
        source.parent / DAY_ONE, project_directory, standalone
    )
    return {
        path.stem: root
        for path, root in first_day
        if path.parent.name == DAY_ONE_PROJECT
    }


def reprinted_documents(source, project_directory, specs, folios, placed=False):
    """(path, root) for each reprint of ``specs`` (readings.json's
    ``reprinted_modules``), as its file, or with ``placed`` each reprint printed in
    place, at the path it would have had."""
    if not specs:
        return []
    donors = first_day_modules(
        source,
        project_directory,
        {s["donor"]: s["donor_urn"] for s in specs if s.get("donor_urn")},
    )
    # Every URN a reprinted module defines, on its divs or its milestones.
    reprinted = frozenset(
        node.get("corresp")
        for spec in specs
        for node in donors[spec["donor"]].find(f"{{{TEI}}}text").iter()
        if isinstance(node.tag, str) and node.get("corresp", "").startswith("urn:")
    )
    built = {}
    for spec in specs:
        if bool(spec.get("in_place")) != placed:
            continue
        key = f"{PROJECTS['he']}/{spec['stem']}.xml"
        if key in built:
            raise ValueError(f"Two reprints write {key}")
        built[key] = (
            project_directory / key,
            remapped(donors[spec["donor"]], spec, folios, reprinted),
        )
    return list(built.values())
