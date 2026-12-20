"""Render the reviewed first Shacharit repetition installment."""

import re

from opensiddur.importer.heidenheim_1965.units import (
    quotation_words,
    words,
)
from opensiddur.importer.scan.authoring import XML, element, feature_structures
from opensiddur.importer.util.internet_archive import page_image_url

from . import IDENTIFIER, ROOT_URN
from .continuation import SERVICE_URN as PREVIOUS_SERVICE
from .continuation import main as build_continuation
from .continuation import printing_conditions
from .continuation import source_witness as render_source
from .morning import T
from .roundtrip import stage_cli

BATCH = "batches/repetition_s102_s151"
SERVICE_URN = ROOT_URN + "/shacharit/repetition_opening"


def _page(node):
    """A page break's page, whether it begins the page or restates it."""
    return {name: value for name, value in node.attrib.items() if name != "type"}


def part_source_pages(root):
    """A new part's repeated opening page must not remain in the previous range."""
    for marker in root.iter(T + "milestone"):
        if marker.get("unit") != "prayer-part":
            continue
        before, after = marker.getprevious(), marker.getnext()
        if (
            before is not None
            and after is not None
            and before.tag == after.tag == T + "pb"
            and _page(before) == _page(after)
            and not (before.tail or "").strip()
            and not (marker.tail or "").strip()
        ):
            # The page begins with the new part (the restatement after the
            # marker becomes the page start, if the break before it was one).
            if before.get("type") is None:
                after.attrib.pop("type", None)
            before.getparent().remove(before)
    return root


def citation_punctuation(root):
    """Discard only annotation separator spaces before following punctuation."""
    for note in root.findall(T + "standOff/" + T + "note"):
        target = note.get("target", "")
        if not target.startswith("#"):
            continue
        anchors = root.xpath(
            "//tei:anchor[@xml:id=$identity]",
            namespaces={"tei": T[1:-1]},
            identity=target[1:],
        )
        if len(anchors) != 1:
            raise ValueError("Citation punctuation requires one actual note anchor")
        anchor = anchors[0]
        anchor.tail = re.sub(r"^[ \t]+(?=[.,:;])", "", anchor.tail or "")
    return root


def stanza_boundaries(root, groups):
    """Keep canonical stanzas around independently reusable performance ranges."""
    for group in groups:
        nodes = list(root.iter())
        members = []
        for identity in group["members"]:
            found = [
                node
                for node in nodes
                if node.tag == T + "milestone"
                and node.get("unit") == "prayer-part"
                and node.get("corresp") == identity
            ]
            if len(found) != 1:
                raise ValueError("Stanza member must resolve exactly once: " + identity)
            members.append(found[0])
        if not members or [nodes.index(n) for n in members] != sorted(
            nodes.index(n) for n in members
        ):
            raise ValueError("Stanza members must be nonempty and in source order")
        begin, last = nodes.index(members[0]), nodes.index(members[-1])
        internal = [
            n
            for n in nodes[begin : last + 1]
            if n.tag == T + "milestone" and n.get("unit") == "prayer-part"
        ]
        if internal != members:
            raise ValueError("Stanza members must be consecutive")
        if any(n.get("corresp") == group["corresp"] for n in nodes):
            raise ValueError("Stanza correspondence already provided")
        boundary = next(
            (
                n
                for n in nodes[last + 1 :]
                if n.tag == T + "milestone" and n.get("unit") == "prayer-part"
            ),
            None,
        )
        if boundary is None:
            raise ValueError("Stanza needs a following prayer-part boundary")
        opener = element(
            members[0].getparent(), "milestone", unit="stanza", corresp=group["corresp"]
        )
        members[0].addprevious(opener)
        closer = element(boundary.getparent(), "milestone", unit="stanza")
        boundary.addprevious(closer)
    return root


def apparatus_transclusions(root, entries, lang):
    """Keep alternate source modules in apparatus, with the printed siglum outside."""
    from . import PROJECTS

    notes = root.findall(T + "standOff/" + T + "note")
    for entry in entries:
        index = entry["note"]
        if type(index) is not int or not 0 <= index < len(notes):
            raise ValueError("Alternate source needs its actual apparatus note")
        paragraph = notes[index].find(T + "p")
        expected = entry["label"] + " " + entry["text"]
        if paragraph is None or "".join(paragraph.itertext()) != expected:
            raise ValueError("Alternate source must exactly reproduce its apparatus")
        paragraph.clear()
        element(paragraph, "seg", entry["label"], type="variant").tail = " "
        element(
            paragraph, "j:transclude", target=entry["target"] + "@" + PROJECTS[lang]
        )
    return root


def _verify_printing_fragment(fragment, occurrence, label):
    if set(fragment) - {
        "text",
        "scan",
        "printed_page",
        "page_start",
        "source_span",
        "quotations",
    }:
        raise ValueError("Printing choices cannot replace structured source fragments")
    if (
        not isinstance(fragment.get("text"), str)
        or not fragment["text"].strip()
        or not re.fullmatch(r"s[1-9][0-9]*", str(fragment.get("scan", "")))
    ):
        raise ValueError(label + " requires source text and a physical scan")
    if fragment["text"] != occurrence["text"]:
        raise ValueError(label + " differs from its source words")
    if any(fragment.get(k) != occurrence.get(k) for k in ("scan", "printed_page")):
        raise ValueError(label + " differs from its source page")
    if fragment.get("quotations", []) != occurrence.get("quotations", []):
        raise ValueError(label + " differs from its source quotations")


def printed_occurrences(root, unit, lang):
    """One canonical provider retains each evidenced printing and its page."""
    occurrences = unit.get("printed_occurrences", {}).get(lang, [])
    printing_conditions(unit)
    if not occurrences:
        return root
    if any(
        unit.get(key)
        for key in (
            "reference_groups",
            "responsive",
            "page_resumptions",
            "word_separators",
        )
    ):
        raise ValueError("Printing choices require a whole simple prayer")
    segments = unit["languages"][lang]
    if len(segments) != 1 or len(segments[0]["fragments"]) != 1:
        raise ValueError("Printing choices require one source segment on one page")
    segment = segments[0]
    if set(segment) - {"paragraph", "fragments", "reference_unit"}:
        raise ValueError("Printing choices cannot replace structured source segments")
    _verify_printing_fragment(
        segment["fragments"][0], occurrences[0], "Initial printing"
    )
    for part in occurrences:
        if set(part) - {
            "condition",
            "text",
            "scan",
            "printed_page",
            "quotations",
            "fragments",
        }:
            raise ValueError("Printing choices require a whole simple occurrence")
        if "fragments" in part:
            if len(part["fragments"]) != 1:
                raise ValueError("Printing choices require one fragment per occurrence")
            _verify_printing_fragment(part["fragments"][0], part, "Printed occurrence")
    divisions = root.xpath(
        "//tei:body//tei:div[@corresp=$identity]",
        namespaces={"tei": T[1:-1]},
        identity=unit["urn"],
    )
    if len(divisions) != 1:
        raise ValueError("Printing choices require one canonical source division")
    division = divisions[0]
    for child in list(division):
        division.remove(child)
    division.text = None
    paragraph = (
        element(element(division, "lg"), "l")
        if unit.get("poetry", {}).get(lang)
        else element(division, "p")
    )
    choice = element(paragraph, "choice") if len(occurrences) > 1 else None
    if choice is None:
        control = element(paragraph, "j:conditional")
        control.set(XML + "id", unit["stem"] + "_translated_printing")
        feature_structures(
            control,
            [
                {
                    "type": "opensiddur:variant",
                    "features": {occurrences[0]["condition"]: True},
                }
            ],
        )
    bibl = root.find(
        T + "teiHeader/" + T + "fileDesc/" + T + "sourceDesc/" + T + "bibl"
    )
    if bibl is None:
        raise ValueError("Printing choices require a source bibliography")
    for part in occurrences:
        option = (
            element(choice, "j:option", corresp=part["condition"])
            if choice is not None
            else paragraph
        )
        attributes = {
            "ed": "1965",
            "facs": page_image_url(IDENTIFIER, int(part["scan"][1:]) - 1, size=""),
        }
        if part.get("printed_page") is not None:
            attributes["n"] = part["printed_page"]
        element(option, "pb", **attributes)
        if part.get("quotations"):
            quotation_words(option, part["text"], part["quotations"], lang)
            # These edition quotations have no printed chapter/verse numerals.
            for marker in option.iter(T + "milestone"):
                if marker.get("unit") in {"chapter", "verse"}:
                    marker.attrib.pop("n", None)
        else:
            words(option, part["text"], lang)
        if part.get("printed_page") is not None:
            page = part["printed_page"]
            if not any(
                scope.get("from") == page and scope.get("to") == page
                for scope in bibl.findall(T + "biblScope")
            ):
                element(bibl, "biblScope", unit="pages", **{"from": page, "to": page})
    if choice is None:
        element(
            paragraph,
            "j:endConditional",
            target="#" + unit["stem"] + "_translated_printing",
        )
    return root


def source_witness(unit, lang):
    root = citation_punctuation(part_source_pages(render_source(unit, lang)))
    printed_occurrences(root, unit, lang)
    stanza_boundaries(root, unit.get("reference_groups", {}).get(lang, []))
    return apparatus_transclusions(
        root, unit.get("apparatus_transclusions", {}).get(lang, []), lang
    )


@stage_cli
def main(argv=None):
    return build_continuation(
        argv,
        batch_name=BATCH,
        service_urn=SERVICE_URN,
        service_stem="repetition_opening_service",
        after=PREVIOUS_SERVICE,
        source_renderer=source_witness,
    )


if __name__ == "__main__":
    raise SystemExit(main())
