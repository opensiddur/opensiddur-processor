"""Derive paired documentary occurrences without duplicating canonical providers.

The pure works remain the reusable sources. These structural renditions retain
verified words and source semantics, adding only local roles and navigation.
"""

import re
from copy import deepcopy

from lxml import etree

from opensiddur.importer.scan.authoring import XML

from . import PROJECTS
from .continuation import source_instruction
from .shacharit_close import NS, T


def _explicit_part_selections(recipe):
    """Validate opt-in bounded subsets against the complete service call list."""
    selections = {}
    units = {unit["stem"]: unit for unit in recipe["units"]}
    for stem, unit in units.items():
        if "documentary_part_selection" not in unit:
            continue
        selection = unit["documentary_part_selection"]
        if not isinstance(selection, dict) or set(selection) != set(unit["languages"]):
            raise ValueError(
                "Documentary part selection must name every source language"
            )
        for lang, segments in unit["languages"].items():
            expected = [segment["corresp"] for segment in segments]
            chosen = selection[lang]
            if (
                not isinstance(chosen, list)
                or not chosen
                or any(not isinstance(value, str) for value in chosen)
                or len(chosen) != len(set(chosen))
                or any(value not in expected for value in chosen)
                or chosen != [value for value in expected if value in chosen]
            ):
                raise ValueError(
                    "Documentary part selection must be unique source parts in source order"
                )
            requested = []
            for item in recipe["order"]:
                if item["key"] != stem:
                    continue
                if "ranges" not in item:
                    raise ValueError(
                        "Explicit documentary selections require bounded part ranges"
                    )
                for span in item["ranges"]:
                    if lang in span["witnesses"]:
                        requested.extend(
                            part["target"]
                            for part in span["parts"]
                            if lang in part.get("witnesses", span["witnesses"])
                        )
            if requested != chosen:
                raise ValueError(
                    "Documentary part selection must exactly match service calls"
                )
            selections[(lang, stem)] = set(chosen)
    return selections


def _page_precedes_words(page, container):
    if any(
        ancestor.tag in {T + "choice", T + "note"} for ancestor in page.iterancestors()
    ):
        return False
    current = page
    while current is not container:
        parent = current.getparent()
        if (parent.text or "").strip() or any(
            "".join(sibling.itertext()).strip() or (sibling.tail or "").strip()
            for sibling in list(parent)[: parent.index(current)]
        ):
            return False
        current = parent
    # A page hidden by a narrower condition cannot establish the provenance
    # of later unconditional words, even if it precedes them lexically.
    active, page_conditions = set(), None
    options = {
        ancestor
        for ancestor in page.iterancestors()
        if ancestor.tag == "{http://jewishliturgy.org/ns/jlptei/2}option"
    }
    for event, node in etree.iterwalk(container, events=("start", "end")):
        if event == "start":
            if node.tag == "{http://jewishliturgy.org/ns/jlptei/2}conditional":
                active.add(node.get(XML + "id"))
            elif node.tag == "{http://jewishliturgy.org/ns/jlptei/2}endConditional":
                active.discard(node.get("target", "").removeprefix("#"))
            if node is page:
                page_conditions = set(active)
            text = node.text
            ancestors = set(node.iterancestors()) | {node}
        else:
            text = node.tail
            ancestors = set(node.iterancestors())
        if page_conditions is not None and (text or "").strip():
            if not page_conditions.issubset(active) or not options.issubset(ancestors):
                return False
    return True


def _require_caption_page(row, prefix, content):
    """Use the literal producer's direct page context; never invent a page turn."""
    pages = [node for node in prefix if node.tag == T + "pb"]
    if not pages or not pages[-1].get("facs"):
        raise ValueError("A scanned caption requires a direct opening source page")
    page = pages[-1]
    active, page_conditions = set(), None
    for event, node in etree.iterwalk(row, events=("start", "end")):
        if event != "start":
            continue
        if node.tag == "{http://jewishliturgy.org/ns/jlptei/2}conditional":
            active.add(node.get(XML + "id"))
        elif node.tag == "{http://jewishliturgy.org/ns/jlptei/2}endConditional":
            active.discard(node.get("target", "").removeprefix("#"))
        if node is page:
            page_conditions = set(active)
        if node is content:
            if page_conditions is None or not page_conditions.issubset(active):
                raise ValueError(
                    "A documentary caption cannot precede a conditional opening page"
                )
            return
    raise ValueError("A scanned caption requires a direct opening source page")


def _page(node):
    """A page break's page, whether it begins the page or restates it."""
    return {name: value for name, value in node.attrib.items() if name != "type"}


def validate_partial_source_shape(unit, root, lang, *, repacking=False):
    """Reject outside content before explicit row selection or repacking loses it."""
    if "documentary_part_selection" not in unit and not repacking:
        return
    section = root.find(T + "text/" + T + "body/" + T + "div")
    if section is None:
        raise ValueError("Partial documentary selection requires one source division")
    body = root.find(T + "text/" + T + "body")
    if list(body) != [section]:
        raise ValueError(
            "Partial documentary selection cannot discard outside source content: require one division without body siblings"
        )
    containers = [node for node in section.iter() if node.tag in {T + "p", T + "l"}]
    first_page = next(containers[0].iter(T + "pb"), None) if containers else None
    first_leaf = next(
        (node for node in section.iter() if node.tag not in {T + "div", T + "lg"}), None
    )
    body = root.find(T + "text/" + T + "body")
    mapped = set()
    for segment in unit["languages"][lang]:
        markers = root.xpath(
            "//tei:milestone[@corresp=$identity]",
            namespaces=NS,
            identity=segment["corresp"],
        )
        if len(markers) != 1 or markers[0].getparent().tag not in {T + "p", T + "l"}:
            raise ValueError(
                "Partial documentary selection needs directly bounded source parts"
            )
        mapped.add(markers[0].getparent())
    for container in containers:
        if container not in mapped and not any(
            parent in mapped for parent in container.iterancestors()
        ):
            if len(container) or "".join(container.itertext()).strip():
                raise ValueError(
                    "Partial documentary selection cannot leave an unmarked source row outside calls"
                )
    for node in body.iter():
        if node is body:
            if (node.text or "").strip():
                raise ValueError(
                    "Partial documentary selection cannot discard outside source words"
                )
            continue
        inside = node.tag in {T + "p", T + "l"} or any(
            ancestor.tag in {T + "p", T + "l"} for ancestor in node.iterancestors()
        )
        if not inside:
            duplicate_opening_page = (
                node is first_leaf
                and node.tag == T + "pb"
                and first_page is not None
                and _page(node) == _page(first_page)
                and _page_precedes_words(first_page, containers[0])
                and not len(node)
                and not (node.text or "").strip()
                and not (node.tail or "").strip()
            )
            # A page indicator restates a page; it is no source content.
            indicator = node.tag == T + "pb" and node.get("type") == "context"
            if (
                node.tag not in {T + "div", T + "lg"}
                and not duplicate_opening_page
                and not indicator
            ):
                raise ValueError(
                    "Partial documentary selection cannot discard outside source content: "
                    + f"{etree.QName(node).localname} {dict(node.attrib)} in {unit['stem']}"
                )
            if (node.text or "").strip():
                raise ValueError(
                    "Partial documentary selection cannot discard outside source words"
                )
        if (node.tail or "").strip() and not any(
            ancestor.tag in {T + "p", T + "l"} for ancestor in node.iterancestors()
        ):
            raise ValueError(
                "Partial documentary selection cannot discard unbounded source words"
            )


def _milestone_word_contexts(root):
    """Bind actual text events to their original same-unit reference scopes."""
    active, contexts = {}, {}
    for event, node in etree.iterwalk(root, events=("start", "end")):
        if event == "start" and node.tag == T + "milestone":
            unit = node.get("unit")
            if node.get("corresp"):
                active[unit] = node.get("corresp")
            else:
                active.pop(unit, None)
        text = node.text if event == "start" else node.tail
        if (text or "").strip():
            contexts[(event, node)] = dict(active)
    return contexts


def _remove_unselected_rows(root, unit, lang, chosen):
    """Remove only entire unused source containers in the copied rendition."""
    original_contexts = _milestone_word_contexts(root)
    discarded = {}
    selected_containers = set()
    for segment in unit["languages"][lang]:
        identity = segment["corresp"]
        markers = root.xpath(
            "//tei:milestone[@corresp=$identity]", namespaces=NS, identity=identity
        )
        if len(markers) != 1:
            raise ValueError("A documentary part needs one exact source marker")
        marker = markers[0]
        container = marker.getparent()
        if container.tag not in {T + "p", T + "l"}:
            raise ValueError("A documentary part must start directly in its source row")
        if unit.get("documentary_mixed_rows"):
            holders = [
                node
                for node in container.iterancestors()
                if node.tag == T + "div" and node.get("type") == "documentary-row"
            ]
            if len(holders) != 1:
                raise ValueError(
                    "Mixed documentary parts require one bounded row holder"
                )
            container = holders[0]
        if identity in chosen:
            selected_containers.add(container)
        else:
            discarded[container] = True
    if selected_containers.intersection(discarded):
        raise ValueError("A partial documentary selection cannot cut a source row")
    nodes = list(root.iter())
    scope_namespace = "{http://jewishliturgy.org/ns/jlptei/2}"
    for closer in nodes:
        if closer.tag not in {
            scope_namespace + "endConditional",
            scope_namespace + "endDeclare",
        }:
            continue
        opener_tag = scope_namespace + (
            "conditional" if closer.tag.endswith("endConditional") else "declare"
        )
        openers = [
            node
            for node in nodes
            if node.tag == opener_tag
            and "#" + (node.get(XML + "id") or "") == closer.get("target")
        ]
        if len(openers) != 1 or nodes.index(openers[0]) >= nodes.index(closer):
            raise ValueError(
                "Partial documentary selection requires bounded source settings"
            )
    for node in nodes:
        if node.tag not in {
            "{http://jewishliturgy.org/ns/jlptei/2}conditional",
            "{http://jewishliturgy.org/ns/jlptei/2}declare",
        }:
            continue
        identity = node.get(XML + "id")
        if not identity:
            raise ValueError(
                "Partial documentary selection requires bounded source settings"
            )
        closers = [
            (end, closer)
            for end, closer in enumerate(nodes)
            if closer.tag
            == scope_namespace
            + ("endConditional" if node.tag.endswith("conditional") else "endDeclare")
            and closer.get("target") == "#" + identity
        ]
        if len(closers) != 1:
            raise ValueError(
                "Partial documentary selection requires bounded source settings"
            )
        end, closer = closers[0]
        holders = []
        for endpoint in (node, closer):
            holder = next(
                (
                    ancestor
                    for ancestor in endpoint.iterancestors()
                    if ancestor in selected_containers or ancestor in discarded
                ),
                None,
            )
            holders.append(holder)
        if holders[0] is None or holders[0] is not holders[1]:
            raise ValueError(
                "Partial documentary selection cannot remove an active source setting or split it across callable rows"
            )
    for container in selected_containers:
        page = next(container.iter(T + "pb"), None)
        if page is None or not page.get("facs"):
            raise ValueError(
                "A selected documentary row requires its opening source page"
            )
        if not _page_precedes_words(page, container):
            raise ValueError(
                "A selected documentary row requires its source page before source words"
            )
    removed_ids = {
        node.get(XML + "id")
        for container in discarded
        for node in container.iter()
        if node.get(XML + "id")
    }
    known_ids = {node.get(XML + "id") for node in root.iter() if node.get(XML + "id")}
    for node in root.iter():
        inside = any(
            container is node or container in node.iterancestors()
            for container in discarded
        )
        for attribute in ("target", "targetEnd"):
            for token in node.get(attribute, "").split():
                if (
                    token.startswith("#")
                    and token[1:] in known_ids
                    and inside != (token[1:] in removed_ids)
                ):
                    raise ValueError(
                        "A partial documentary selection would leave an unbounded reference"
                    )
    # Local range endpoints can both survive while their source interior is
    # discarded. Resolving each endpoint alone does not preserve that note.
    ids = {node.get(XML + "id"): node for node in nodes if node.get(XML + "id")}

    events = list(etree.iterwalk(root, events=("start", "end")))
    positions = {(event, node): i for i, (event, node) in enumerate(events)}

    def reference_extent(token):
        if token.startswith("#"):
            target = ids.get(token[1:])
            if target is None:
                raise ValueError(
                    "Partial documentary note requires existing range endpoints"
                )
            index = positions[("start", target)]
            return index, index
        matches = [node for node in nodes if token in node.get("corresp", "").split()]
        if len(matches) != 1:
            raise ValueError(
                "Partial documentary note requires unambiguous existing range endpoints"
            )
        target = matches[0]
        if target in discarded or any(
            parent in discarded for parent in target.iterancestors()
        ):
            raise ValueError("Partial documentary note crosses an omitted source part")
        first = positions[("start", target)]
        if target.tag == T + "milestone":
            later = [
                node
                for node in nodes[nodes.index(target) + 1 :]
                if node.tag == T + "milestone"
                and node.get("unit") == target.get("unit")
            ]
            last = positions[("start", later[0])] - 1 if later else len(events) - 1
        else:
            last = positions[("end", target)]
        return first, last

    def loses_source_extent(first, last):
        # XML container entry is not itself a word. The next verse's structural
        # prefix can precede its milestone without extending this note's words.
        for event, node in events[first : last + 1]:
            owner = node if event == "start" else node.getparent()
            text = node.text if event == "start" else node.tail
            if (
                (text or "").strip()
                and owner is not None
                and (
                    owner in discarded
                    or any(parent in discarded for parent in owner.iterancestors())
                )
            ):
                return True
        return False

    for note in root.findall(T + "standOff/" + T + "note"):
        start, end = note.get("target", ""), note.get("targetEnd", "")
        if not end:
            source_parts = {part["corresp"] for part in unit["languages"][lang]}
            for token in start.split():
                if (
                    token.startswith("#")
                    or token in source_parts
                    or token == unit["urn"]
                ):
                    continue
                first, last = reference_extent(token)
                if loses_source_extent(first, last):
                    raise ValueError(
                        "Partial documentary note crosses an omitted source part"
                    )
            continue
        source_parts = {part["corresp"] for part in unit["languages"][lang]}
        if start in source_parts and end in source_parts:
            # The source-part anchoring pass preserves retained ranges and drops
            # commentary wholly belonging to omitted parts.
            continue
        first, _ = reference_extent(start)
        _, last = reference_extent(end)
        if first > last:
            raise ValueError(
                "Partial documentary note endpoints must follow source order"
            )
        if loses_source_extent(first, last):
            raise ValueError("Partial documentary note crosses an omitted source part")
    for note in root.findall(T + "standOff/" + T + "note"):
        if note.get("targetEnd"):
            continue
        for token in note.get("target", "").split():
            if token.startswith("#") and token[1:] in ids:
                target = ids[token[1:]]
                if any(
                    container is target or target in container.iterancestors()
                    for container in discarded
                ):
                    raise ValueError(
                        "A whole-element note cannot narrow to a partial source extent"
                    )
    for container in discarded:
        if (container.tail or "").strip():
            raise ValueError(
                "A partial documentary selection cannot discard unbounded source words"
            )
        container.getparent().remove(container)
    for event, context in _milestone_word_contexts(root).items():
        if original_contexts.get(event) != context:
            raise ValueError(
                "Partial documentary selection cannot change retained reference scopes"
            )


def _anchor_selected_part_notes(root, unit, lang, contents, chosen):
    """Keep whole-part and ranged commentary attached to exact retained words."""
    identities = [segment["corresp"] for segment in unit["languages"][lang]]
    if chosen is None:
        chosen = set(identities)
    anchors = {}
    for note in root.findall(T + "standOff/" + T + "note"):
        target = note.get("target", "")
        endpoint = note.get("targetEnd")
        tokens = target.split()
        if unit["urn"] in tokens or endpoint == unit["urn"]:
            if target != unit["urn"] or endpoint is not None:
                raise ValueError(
                    "A source division note requires its complete bounded extent"
                )
            if chosen != set(identities):
                raise ValueError(
                    "A source division note cannot narrow to a partial source extent"
                )
            section = root.find(T + "text/" + T + "body/" + T + "div")
            identity = section.get(XML + "id")
            if identity is None:
                identity = unit["stem"] + "_whole_source_note"
                if root.xpath("//*[@xml:id=$identity]", identity=identity):
                    raise ValueError("Duplicate documentary source-note anchor")
                section.set(XML + "id", identity)
            note.set("target", "#" + identity)
            continue
        named = [
            token
            for token in tokens + ([endpoint] if endpoint else [])
            if token in identities
        ]
        if not named:
            continue
        if len(tokens) != 1 or (endpoint is not None and endpoint not in identities):
            raise ValueError(
                "Partial documentary notes require bounded source-part endpoints"
            )
        start, end = target, endpoint or target
        if (
            start not in identities
            or end not in identities
            or identities.index(start) > identities.index(end)
        ):
            raise ValueError(
                "Partial documentary note endpoints must follow source order"
            )
        scope = identities[identities.index(start) : identities.index(end) + 1]
        if not any(identity in chosen for identity in scope):
            note.getparent().remove(note)
            continue
        if any(identity not in chosen for identity in scope):
            raise ValueError("Partial documentary note crosses an omitted source part")
        for identity in (start, end):
            if identity in anchors:
                continue
            first_content, last_content, outside_words = contents[identity]
            if outside_words:
                raise ValueError(
                    "Partial documentary note requires its complete bounded content extent"
                )
            prefix = unit["stem"] + "_part_note_" + str(identities.index(identity) + 1)
            before = etree.Element(T + "anchor")
            before.set(XML + "id", prefix + "_start")
            after = etree.Element(T + "anchor")
            after.set(XML + "id", prefix + "_end")
            if root.xpath(
                "//*[@xml:id=$identity]", identity=prefix + "_start"
            ) or root.xpath("//*[@xml:id=$identity]", identity=prefix + "_end"):
                raise ValueError("Duplicate documentary part-note anchor")
            before.tail, first_content.text = first_content.text, None
            first_content.insert(0, before)
            last_content.addnext(after)
            anchors[identity] = (prefix + "_start", prefix + "_end")
        note.set("target", "#" + anchors[start][0])
        note.set("targetEnd", "#" + anchors[end][1])


def documentary_rows(recipe, sources, project_directory, *, service_urn):
    """Return structural row documents, their service recipe and audit members.

    An external parallel call must use the same target in both witnesses. A
    physical paragraph may contain several independently referenced prayer parts
    and speaker changes; joining their target names by position loses that
    contract. Here the row is the occurrence, and its words remain traceable to
    the unchanged pure work and its source-span recipe.
    """
    recipe = deepcopy(recipe)
    explicit_selections = _explicit_part_selections(recipe)
    selected = deepcopy(recipe)
    units = {unit["stem"]: unit for unit in recipe["units"]}
    targets = {}
    membership = {}
    part_specs = {}
    for item in recipe["order"]:
        unit = units[item["key"]]
        for lang, segments in unit["languages"].items():
            for segment in segments:
                targets[(lang, segment["corresp"])] = (
                    service_urn
                    + "/rows/"
                    + unit["stem"]
                    + "/row_"
                    + str(segment["paragraph"])
                )
        for span in item["ranges"]:
            for lang in span["witnesses"]:
                parts = [
                    part
                    for part in span["parts"]
                    if lang in part.get("witnesses", span["witnesses"])
                ]
                if not parts:
                    continue
                rows = {targets[(lang, part["target"])] for part in parts}
                if len(rows) != 1:
                    raise ValueError(
                        "A documentary occurrence must be one complete source row"
                    )
                row = rows.pop()
                identities = [part["target"] for part in parts]
                expected = [
                    segment["corresp"]
                    for segment in unit["languages"][lang]
                    if targets[(lang, segment["corresp"])] == row
                ]
                if identities != expected:
                    raise ValueError(
                        "A documentary row must preserve every source part in order"
                    )
                previous = membership.setdefault((lang, item["key"], row), identities)
                if previous != identities:
                    raise ValueError(
                        "Repeated documentary rows must preserve exact membership"
                    )
                for part in parts:
                    key = (lang, part["target"])
                    previous = part_specs.setdefault(key, part)
                    if previous != part:
                        raise ValueError(
                            "Different local directions require separate occurrences"
                        )
    retained_targets = set(part_specs)
    documents, derived, records = [], {}, []
    for stem in dict.fromkeys(item["key"] for item in recipe["order"]):
        unit = units[stem]
        row_stem = stem + "_service_rows"
        context = service_urn + "/rows/" + stem
        descriptor = {"stem": row_stem, "urn": context, "languages": {}}
        for lang in unit["languages"]:
            validate_partial_source_shape(unit, sources[(lang, stem)], lang)
            root = deepcopy(sources[(lang, stem)])
            from .encoding import omit_spoken_roles

            omit_spoken_roles(root)
            root.find(
                T + "teiHeader/" + T + "fileDesc/" + T + "publicationStmt/" + T + "idno"
            ).text = context + "@" + PROJECTS[lang]
            section = root.find(T + "text/" + T + "body/" + T + "div")
            row_nodes = {}
            caption_rows = set()
            checked_caption_rows = set()
            scanned = next(root.iter(T + "pb"), None) is not None or any(
                fragment.get("scan")
                for segment in unit["languages"][lang]
                for fragment in segment.get("fragments", [])
            )
            part_contents = {}
            chosen = explicit_selections.get((lang, stem))
            if chosen is not None:
                _remove_unselected_rows(root, unit, lang, chosen)
            for segment in unit["languages"][lang]:
                identity = segment["corresp"]
                if chosen is not None and identity not in chosen:
                    continue
                markers = root.xpath(
                    "//tei:milestone[@corresp=$identity]",
                    namespaces=NS,
                    identity=identity,
                )
                if len(markers) != 1:
                    raise ValueError("A documentary part needs one exact source marker")
                marker = markers[0]
                container = next(
                    (
                        node
                        for node in marker.iterancestors()
                        if node.tag in {T + "p", T + "l"}
                    ),
                    None,
                )
                if container is None or marker.getparent() is not container:
                    raise ValueError(
                        "A documentary part must start directly in its source row"
                    )
                row = targets[(lang, identity)]
                row_container = container
                if unit.get("documentary_mixed_rows"):
                    holders = [
                        node
                        for node in container.iterancestors()
                        if node.tag == T + "div"
                        and node.get("type") == "documentary-row"
                    ]
                    if len(holders) != 1:
                        raise ValueError(
                            "Mixed documentary parts require one bounded row holder"
                        )
                    row_container = holders[0]
                if row in row_nodes and row_nodes[row] is not row_container:
                    raise ValueError(
                        "A source row cannot span distinct printed containers"
                    )
                row_nodes[row] = row_container
                part = part_specs.get((lang, identity))
                if part is None:
                    raise ValueError(
                        "A service rendition must not include uncalled source parts"
                    )
                following = list(container)[container.index(marker) + 1 :]
                content = next(
                    (node for node in following if node.tag == T + "seg"), None
                )
                if content is None or any(
                    node.tag == T + "milestone" and node.get("unit") == "prayer-part"
                    for node in following[: following.index(content)]
                ):
                    raise ValueError(
                        "A documentary part needs its exact source content span"
                    )
                boundary = next(
                    (
                        i
                        for i, node in enumerate(following)
                        if node.tag == T + "milestone"
                        and node.get("unit") == "prayer-part"
                    ),
                    len(following),
                )
                complete_contents = [
                    node for node in following[:boundary] if node.tag == T + "seg"
                ]
                last_content = complete_contents[-1]
                prefix = following[: following.index(content)]
                suffix = following[following.index(last_content) + 1 : boundary]
                prefix_words = bool((marker.tail or "").strip()) or any(
                    "".join(node.itertext()).strip() or (node.tail or "").strip()
                    for node in prefix
                )
                suffix_words = any(
                    "".join(node.itertext()).strip() or (node.tail or "").strip()
                    for node in suffix
                )
                opening_caption = any(
                    lang in instruction["witnesses"]
                    for instruction in part.get("instructions", [])
                )
                closing_caption = any(
                    lang in instruction["witnesses"]
                    for instruction in part.get("instructions_after", [])
                )
                if prefix_words and opening_caption or suffix_words and closing_caption:
                    raise ValueError(
                        "A literal caption requires the complete bounded prayer-word extent"
                    )
                if opening_caption:
                    if scanned and row not in checked_caption_rows:
                        original_page = next(row_container.iter(T + "pb"), None)
                        if original_page is None or not _page_precedes_words(
                            original_page, row_container
                        ):
                            raise ValueError(
                                "An opening caption requires an established source page before the original words"
                            )
                        checked_caption_rows.add(row)
                    if scanned:
                        _require_caption_page(row_container, prefix, content)
                    caption_rows.add(row)
                part_contents[identity] = (
                    content,
                    last_content,
                    prefix_words or suffix_words,
                )
                # Speaker captions describe the performance; user instructions
                # explicitly exclude spoken-role analysis on the prayer words.
                holder = etree.Element(T + "div")
                for instruction in part.get("instructions", []):
                    instruction = deepcopy(instruction)
                    # A printed role caption is local documentary wording, not
                    # a project-wide replacement definition for every speaker.
                    if instruction.get("corresp", "").startswith(
                        "urn:x-opensiddur:instruction:role/"
                    ):
                        instruction.pop("corresp")
                    if instruction.get("reference") and (
                        (lang, instruction["reference"]) in retained_targets
                    ):
                        instruction["reference_occurrence"] = targets[
                            (lang, instruction["reference"])
                        ]
                    source_instruction(holder, instruction, lang)
                for note in list(holder):
                    content.addprevious(note)
                for instruction in reversed(part.get("instructions_after", [])):
                    instruction = deepcopy(instruction)
                    # A printed role caption is local documentary wording, not
                    # a project-wide replacement definition for every speaker.
                    if instruction.get("corresp", "").startswith(
                        "urn:x-opensiddur:instruction:role/"
                    ):
                        instruction.pop("corresp")
                    if instruction.get("reference") and (
                        (lang, instruction["reference"]) in retained_targets
                    ):
                        instruction["reference_occurrence"] = targets[
                            (lang, instruction["reference"])
                        ]
                    holder = etree.Element(T + "div")
                    source_instruction(holder, instruction, lang)
                    for note in reversed(list(holder)):
                        last_content.addnext(note)
            for row, container in row_nodes.items():
                if chosen is not None or row in caption_rows and scanned:
                    page = next(container.iter(T + "pb"), None)
                    if page is None or not _page_precedes_words(page, container):
                        raise ValueError(
                            "A completed documentary row requires its opening source page before words"
                        )
            _anchor_selected_part_notes(root, unit, lang, part_contents, chosen)
            # No canonical or pure-source occurrence in a structural view is a
            # second provider. Biblical reference contexts stay language-local.
            verse_contexts = {}
            verse_sources = {}
            reference_contexts = {}
            for number, node in enumerate(root.xpath("//*[@corresp]")):
                if node.tag == T + "milestone" and node.get("unit") in {
                    "chapter",
                    "verse",
                    "half-verse",
                    "verse-part",
                }:
                    original = node.get("corresp")
                    replacement = context + "/" + lang + "/quotation_" + str(number)
                    if node.get("unit") == "verse":
                        verse_contexts[original] = replacement
                        verse_sources[replacement] = node.get("source")
                    elif node.get("unit") == "half-verse":
                        parent = original.rsplit("/", 1)[0]
                        half_label = (
                            node.get("n")
                            if node.get("n") is not None
                            else original.rsplit("/", 1)[-1]
                        )
                        # An exact half has no canonical whole-verse provider.
                        # Its sourced local verse opener (or a legacy anonymous
                        # numbered opener) supplies only a documentary parent.
                        quotes = [
                            ancestor
                            for ancestor in node.iterancestors()
                            if ancestor.tag == T + "seg"
                            and ancestor.get("type") == "quotation"
                            and ancestor.get("source") == original
                        ]
                        local_parent = None
                        if quotes and re.fullmatch(
                            r"urn:x-opensiddur:text:bible:[a-z0-9_]+/[1-9][0-9]*/[1-9][0-9]*/[ab]",
                            original,
                        ):
                            if len(quotes) != 1 or half_label != original[-1]:
                                raise ValueError(
                                    "An exact documentary half requires one matching quotation"
                                )
                            quote = quotes[0]
                            preceding = list(quote.iter())
                            preceding = preceding[: preceding.index(node)]
                            verse_events = [
                                marker
                                for marker in preceding
                                if marker.tag == T + "milestone"
                                and marker.get("unit") == "verse"
                                and marker.getparent() is quote
                            ]
                            # A historical mapping from an earlier, closed
                            # quotation is not this half's enclosing context.
                            if not verse_events:
                                raise ValueError(
                                    "An exact documentary half requires its active verse opener"
                                )
                            active = verse_events[-1]
                            openers = [
                                event
                                for event in verse_events
                                if event.get("corresp") is not None
                                or event.get("n") is not None
                            ]
                            if len(openers) != 1 or active is not openers[0]:
                                raise ValueError(
                                    "An exact documentary half requires one active verse opener"
                                )
                            anonymous = [
                                marker
                                for marker in verse_events
                                if marker.get("n") is not None
                                and marker.get("corresp") is None
                            ]
                            if active.get("corresp") is None:
                                if (
                                    len(anonymous) != 1
                                    or active is not anonymous[0]
                                    or active.get("n") != parent.rsplit("/", 1)[-1]
                                ):
                                    raise ValueError(
                                        "An exact documentary half requires one active anonymous verse opener"
                                    )
                                local_parent = replacement + "/verse"
                                active.set("corresp", local_parent)
                            else:
                                local_parent = active.get("corresp")
                                if (
                                    anonymous
                                    or local_parent not in verse_sources
                                    or (
                                        local_parent != verse_contexts.get(parent)
                                        and verse_sources[local_parent] != parent
                                    )
                                    or (
                                        active.get("n") is not None
                                        and active.get("n") != parent.rsplit("/", 1)[-1]
                                    )
                                ):
                                    raise ValueError(
                                        "An exact documentary half requires its active qualified verse opener"
                                    )
                        if (
                            local_parent is None and parent not in verse_contexts
                        ) or half_label not in {"a", "b"}:
                            raise ValueError(
                                "A documentary half-verse requires its enclosing verse context"
                            )
                        replacement = (
                            (local_parent or verse_contexts[parent]) + "/" + half_label
                        )
                    reference_contexts.setdefault(original, []).append(replacement)
                    node.set("corresp", replacement)
                elif node.get("corresp", "").startswith("urn:x-opensiddur:text:"):
                    node.attrib.pop("corresp")
            for note in root.findall(T + "standOff/" + T + "note"):
                for attribute in ("target", "targetEnd"):
                    rewritten = []
                    for token in note.get(attribute, "").split():
                        matches = reference_contexts.get(token)
                        if matches is not None:
                            if len(matches) != 1:
                                raise ValueError(
                                    "A documentary note requires one unambiguous retained reference context"
                                )
                            token = matches[0]
                        rewritten.append(token)
                    if rewritten:
                        note.set(attribute, " ".join(rewritten))
            section.set("corresp", context)
            # Literal repeat cues can already contain a qualified link in the
            # source witness. Its source-part marker is deliberately removed
            # above; link to the retained documentary row in this rendition.
            # Keep the pure witness and foreign-edition destinations intact.
            for reference in root.xpath("//tei:ref[@target]", namespaces=NS):
                destination, separator, project = reference.get("target").partition("@")
                key = (lang, destination)
                if (
                    separator
                    and project == PROJECTS[lang]
                    and key in targets
                    and key in retained_targets
                ):
                    reference.set("target", targets[key] + "@" + project)
            ids = {
                node.get(XML + "id"): "documentary_row_" + node.get(XML + "id")
                for node in root.xpath("//*[@xml:id]")
            }
            for node in root.iter():
                if node.get(XML + "id"):
                    node.set(XML + "id", ids[node.get(XML + "id")])
                for attribute in ("target", "targetEnd"):
                    if node.get(attribute):
                        node.set(
                            attribute,
                            " ".join(
                                "#" + ids[token[1:]]
                                if token.startswith("#") and token[1:] in ids
                                else token
                                for token in node.get(attribute).split()
                            ),
                        )
            used = set()
            for row, container in row_nodes.items():
                if id(container) in used:
                    raise ValueError(
                        "Two row identities cannot claim the same source container"
                    )
                used.add(id(container))
                wrapper = etree.Element(
                    T + ("lg" if container.tag == T + "l" else "div"), corresp=row
                )
                container.addprevious(wrapper)
                wrapper.append(container)
                descriptor["languages"].setdefault(lang, []).append(
                    {
                        "corresp": row,
                        "paragraph": len(descriptor["languages"].get(lang, [])) + 1,
                    }
                )
                records.append(
                    {
                        "language": lang,
                        "pure_source": stem,
                        "row": row,
                        "members": membership[(lang, stem, row)],
                    }
                )
            derived[(lang, row_stem)] = root
            documents.append(
                (project_directory / PROJECTS[lang] / (row_stem + ".xml"), root)
            )
        selected["units"].append(descriptor)
    for item in selected["order"]:
        old_key = item["key"]
        item["key"] = old_key + "_service_rows"
        item["prose_range"] = False
        item["poetry_wrapper"] = []
        item.pop("align_parts", None)
        for span in item["ranges"]:
            row_targets = {
                targets[(lang, part["target"])]
                for part in span["parts"]
                for lang in part.get("witnesses", span["witnesses"])
                if lang in span["witnesses"]
            }
            if len(row_targets) != 1:
                raise ValueError(
                    "Parallel witnesses must select the same documentary row"
                )
            span["target"] = row_targets.pop()
            contributing = [
                lang
                for lang in span["witnesses"]
                if any(
                    lang in part.get("witnesses", span["witnesses"])
                    for part in span["parts"]
                )
            ]
            replacement = {"target": span["target"], "witnesses": contributing}
            omissions = {}
            for lang in span["witnesses"]:
                if lang in contributing:
                    continue
                evidence = [
                    part.get("omission_by_language", {}).get(lang)
                    for part in span["parts"]
                ]
                evidence.append(span.get("omission_by_language", {}).get(lang))
                evidence = list(dict.fromkeys(value for value in evidence if value))
                if not evidence:
                    available = {
                        segment["corresp"]
                        for segment in units[old_key]["languages"].get(lang, [])
                    }
                    originals = [part["target"] for part in span["parts"]]
                    if all(identity not in available for identity in originals):
                        evidence = [
                            "No printed source counterpart for original parts: "
                            + ", ".join(originals)
                        ]
                if evidence:
                    omissions[lang] = "\n".join(evidence)
            if omissions:
                replacement["omission_by_language"] = omissions
            for lang, segments in units[old_key]["languages"].items():
                if lang in span["witnesses"]:
                    continue
                available = {segment["corresp"] for segment in segments}
                originals = [part["target"] for part in span["parts"]]
                if all(identity not in available for identity in originals):
                    span.setdefault("omission_by_language", {}).setdefault(
                        lang,
                        "No printed source counterpart for original parts: "
                        + ", ".join(originals),
                    )
            span["parts"] = [replacement]
        for collection, attribute in (
            ("instructions", "before_target"),
            ("junction_instructions", "source_target"),
        ):
            rewritten = []
            for instruction in item.get(collection, []):
                if not instruction.get(attribute):
                    rewritten.append(instruction)
                    continue
                if not instruction.get("witnesses"):
                    raise ValueError(
                        "A targeted documentary instruction requires witnesses"
                    )
                by_target = {}
                for lang in instruction["witnesses"]:
                    key = (lang, instruction[attribute])
                    if key not in targets or key not in retained_targets:
                        raise ValueError(
                            "Documentary instruction placement targets an absent source part"
                        )
                    by_target.setdefault(targets[key], []).append(lang)
                for target, witnesses in by_target.items():
                    copy = deepcopy(instruction)
                    copy[attribute] = target
                    copy["witnesses"] = witnesses
                    rewritten.append(copy)
            if collection in item:
                item[collection] = rewritten
    return documents, derived, selected, records
