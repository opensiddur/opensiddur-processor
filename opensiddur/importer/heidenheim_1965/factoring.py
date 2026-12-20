"""Expose reviewed shared text parts independently of documentary row layout.

This rendered-XML pass follows the rich source pipeline, rather than rebuilding
accepted words from plain strings. Its first contract covers complete coherent
blocks. A part cutting through a block requires an explicitly supported contract;
it must never be rounded to a convenient paragraph or page boundary.
"""

import re
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.urn_registry import COMPONENT_RE, parse_urn
from opensiddur.exporter.refdb import find_end_of_mapping
from opensiddur.importer.scan.authoring import TEI, J
from opensiddur.importer.scan.selectors import SourceSelectors

from .realizations import same_words

T = "{" + TEI + "}"
JT = "{" + J + "}"
BLOCKS = {T + name for name in ("p", "ab", "l")}
NS = {"tei": TEI, "j": J}


def _path(value):
    if not isinstance(value, (str, Path)):
        raise ValueError("Factoring document path must be a string or Path")
    path = Path(value)
    if str(path) != str(value) or len(path.parts) != 2 or path.suffix != ".xml":
        raise ValueError("Factoring requires a project/XML document path")
    if any(part in {".", ".."} for part in path.parts):
        raise ValueError("Factoring path escapes its project")
    return path


def _identity(value, *, namespaces=("prayer", "poem")):
    if not isinstance(value, str):
        raise ValueError("Canonical identity must be a string")
    urn = parse_urn(value)
    if (
        urn.type != "text"
        or urn.namespace not in namespaces
        or not urn.path
        or any(not COMPONENT_RE.fullmatch(part) for part in urn.path)
        or urn.project is not None
        or urn.fragment is not None
        or str(urn) != value
    ):
        raise ValueError("Canonical part requires an edition-independent text identity")


def _drop(node):
    """Remove only a marker, preserving its exact surrounding character data."""
    parent, previous, tail = node.getparent(), node.getprevious(), node.tail
    if tail:
        if previous is None:
            parent.text = (parent.text or "") + tail
        else:
            previous.tail = (previous.tail or "") + tail
    parent.remove(node)


def _unwrap(node):
    """Remove an approved empty envelope, retaining its children and whitespace."""
    parent, previous = node.getparent(), node.getprevious()
    position, children = parent.index(node), list(node)
    if node.text:
        if previous is None:
            parent.text = (parent.text or "") + node.text
        else:
            previous.tail = (previous.tail or "") + node.text
    for child in children:
        node.remove(child)
    if children:
        children[-1].tail = (children[-1].tail or "") + (node.tail or "")
    elif node.tail:
        if previous is None:
            parent.text = (parent.text or "") + node.tail
        else:
            previous.tail = (previous.tail or "") + node.tail
    parent.remove(node)
    for offset, child in enumerate(children):
        parent.insert(position + offset, child)
    return parent


def _content_follows(marker, block):
    """A closed source scope cannot claim later words or elements in its block."""
    if (marker.text or "").strip() or len(marker):
        return True
    node = marker
    while node is not block:
        if (node.tail or "").strip():
            return True
        for sibling in node.itersiblings():
            if (
                sibling.tag != T + "milestone"
                or (sibling.text or "").strip()
                or len(sibling)
                or (sibling.tail or "").strip()
            ):
                return True
        node = node.getparent()
    return False


def factor_whole_work(documents, specification):
    """Extract a reviewed complete one-paragraph work into its sole provider.

    The existing edition occurrence keeps its structural stanza/part selectors
    around an external call. Only explicitly reviewed quotation correspondences
    are unmapped; their citations, delimiters and wording stay intact. Unknown
    providers, paths, note ownership or references fail before returning outputs.
    """
    documents = list(documents)
    originals = {Path(path): root for path, root in documents}
    if len(originals) != len(documents):
        raise ValueError("Duplicate factoring document path")
    work = specification["work"]
    _identity(work)
    providers, callers = specification["providers"], specification["callers"]
    if not providers or set(providers) != set(callers):
        raise ValueError("Every whole-work language requires its occurrence")
    changed, receipts, retired = {}, [], set()
    for language, record in callers.items():
        path, destination = _path(record["path"]), _path(providers[language]["path"])
        if path not in originals:
            raise ValueError("Stale whole-work occurrence: " + str(path))
        if (
            providers[language].get("must_be_absent") is not True
            or destination in originals
            or destination in changed
            or destination.parent != path.parent
        ):
            raise ValueError("Whole-work provider requires a new same-project path")
        source = originals[path]
        if source.get("{http://www.w3.org/XML/1998/namespace}lang") != language:
            raise ValueError("Whole-work language differs from its binding")
        bodies = source.xpath("./tei:text/tei:body", namespaces=NS)
        if len(bodies) != 1 or source.xpath(".//tei:standOff", namespaces=NS):
            raise ValueError("Whole-work note ownership is not supported")
        body = bodies[0]
        if (
            len(source.find(T + "text")) != 1
            or len(body) != 1
            or (source.find(T + "text").text or "").strip()
            or (body.text or "").strip()
            or (body.tail or "").strip()
            or (body[0].tail or "").strip()
        ):
            raise ValueError("Whole-work requires one structural source division")
        outer = body[0]
        context, group, part = (
            record[key] for key in ("structural_root", "source_group", "source_part")
        )
        scope = record.get("source_scope", context)
        for identity in (context, scope, group, part):
            _identity(identity, namespaces=("siddur",))
        if (
            outer.tag != T + "div"
            or outer.get("corresp") != context
            or any(not value.startswith(scope + "/") for value in (group, part))
            or group == part
            or len(outer) != 1
            or (outer.text or "").strip()
        ):
            raise ValueError("Whole-work occurrence wrapper is not exact")
        whole = outer[0]
        if (
            whole.tag != T + "div"
            or whole.get("corresp") != work
            or (whole.tail or "").strip()
            or (whole.text or "").strip()
            or any(node.tag != T + "pb" for node in list(whole)[:-1])
            or not len(whole)
            or whole[-1].tag not in {T + "p", T + "ab"}
            or whole.xpath(".//tei:note|.//tei:head|.//j:transclude", namespaces=NS)
        ):
            raise ValueError("Whole-work requires a complete plain source paragraph")
        for other_path, root in originals.items():
            if other_path.parent == path.parent and other_path != path:
                if root.xpath(".//*[@corresp=$work]", namespaces=NS, work=work):
                    raise ValueError("Whole-work already has a competing provider")
        block = whole[-1]
        children = list(block)
        if len(children) < 4:
            raise ValueError("Whole-work scope lacks its complete boundaries")
        starts, ends = children[:2], children[-2:]
        expected = (("stanza", group), ("prayer-part", part))
        if (block.text or "").strip():
            raise ValueError("Whole-work words precede its selected scope")
        for marker, (unit, identity) in zip(starts, expected, strict=True):
            if (
                marker.tag != T + "milestone"
                or dict(marker.attrib) != {"unit": unit, "corresp": identity}
                or len(marker)
                or (marker.text or "").strip()
                or (marker.tail or "").strip()
            ):
                raise ValueError("Whole-work source scope starts inside its words")
        for marker, (unit, _) in zip(ends, expected, strict=True):
            if (
                marker.tag != T + "milestone"
                or dict(marker.attrib) != {"unit": unit}
                or len(marker)
                or (marker.text or "").strip()
                or (marker.tail or "").strip()
            ):
                raise ValueError("Whole-work source scope ends before its words")
        quotes = record.get("quote_corresp", [])
        if (
            not isinstance(quotes, list)
            or any(not isinstance(value, str) for value in quotes)
            or len(set(quotes)) != len(quotes)
        ):
            raise ValueError(
                "Whole-work quotations require distinct reviewed identities"
            )
        local = [
            node
            for node in whole.iter()
            if any(
                value.startswith("urn:x-opensiddur:text:siddur:")
                for value in node.get("corresp", "").split()
            )
        ]
        for identity in quotes:
            _identity(identity, namespaces=("siddur",))
        if sorted(node.get("corresp") for node in local) != sorted(
            [group, part, *quotes]
        ):
            raise ValueError("Whole-work has unreviewed structural text mappings")
        for node in local:
            if node.get("corresp") in quotes and (
                node.tag != T + "milestone"
                or node.get("unit") not in {"chapter", "verse"}
                or node.get("{http://www.w3.org/XML/1998/namespace}id")
            ):
                raise ValueError("Whole-work quotation correspondence is not a marker")
        ids = {
            node.get("{http://www.w3.org/XML/1998/namespace}id")
            for node in whole.iter()
            if node.get("{http://www.w3.org/XML/1998/namespace}id")
        }
        # Moving a note/condition target must not strand an outside document link.
        references = {"/" + str(path.with_suffix("")), "/" + str(path)}
        local_selectors = {context, group, part}
        references.update(local_selectors)
        references.update(value + "@" + path.parent.name for value in local_selectors)
        if ids:
            for other_path, root in originals.items():
                for node in root.iter():
                    if other_path == path and (
                        node is whole or whole in node.iterancestors()
                    ):
                        continue
                    for value in node.attrib.values():
                        for token in value.split():
                            stem, sep, fragment = token.partition("#")
                            if (
                                sep
                                and fragment in ids
                                and (
                                    (other_path == path and not stem)
                                    or stem in references
                                    or (
                                        other_path.parent == path.parent
                                        and stem
                                        in {
                                            path.name,
                                            path.stem,
                                            "./" + path.name,
                                            "./" + path.stem,
                                        }
                                    )
                                )
                            ):
                                raise ValueError(
                                    "Whole-work has an outside fragment reference"
                                )
        provider = deepcopy(source)
        provider_body = provider.find("./" + T + "text/" + T + "body")
        for child in list(provider_body):
            provider_body.remove(child)
        pure = deepcopy(whole)
        pure.tail = None
        provider_body.append(pure)
        pure_block = pure[-1]
        for marker in [*list(pure_block)[:2], *list(pure_block)[-2:]]:
            _drop(marker)
        for node in pure.iter():
            if node.get("corresp") in quotes:
                del node.attrib["corresp"]
        publications = provider.xpath(
            "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']",
            namespaces=NS,
        )
        if (
            len(publications) != 1
            or publications[0].text != context + "@" + path.parent.name
        ):
            raise ValueError("Whole-work publication differs from its bound occurrence")
        publications[0].text = work + "@" + path.parent.name
        retained_ids = {
            node.get("{http://www.w3.org/XML/1998/namespace}id")
            for node in provider.iter()
            if node.get("{http://www.w3.org/XML/1998/namespace}id")
        }
        for node in pure.iter():
            for value in node.attrib.values():
                for token in value.split():
                    stem, sep, fragment = token.partition("#")
                    if sep and (
                        (not stem and fragment not in retained_ids)
                        or stem in references
                        or stem
                        in {path.name, path.stem, "./" + path.name, "./" + path.stem}
                    ):
                        raise ValueError(
                            "Whole-work has an outgoing occurrence fragment reference"
                        )
        caller = deepcopy(source)
        holder = caller.find("./" + T + "text/" + T + "body")[0][0]
        del holder.attrib["corresp"]
        for child in list(holder):
            holder.remove(child)
        holder.text = None
        for marker in starts:
            copy = deepcopy(marker)
            copy.tail = None
            holder.append(copy)
        etree.SubElement(
            holder,
            JT + "transclude",
            type="external",
            target=work + "@" + path.parent.name,
        )
        for marker in ends:
            copy = deepcopy(marker)
            copy.tail = None
            holder.append(copy)
        changed[path], changed[destination] = caller, provider
        retired.update(quotes)
        receipts.append(
            {
                "source": str(path),
                "provider": str(destination),
                "work": work,
                "unmapped_quotes": quotes,
            }
        )
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {"work": work, "witnesses": receipts}


def _check_retired_references(originals, changed, retired, *, released=()):
    """Check both definitions and incoming references, including publications."""
    if not retired and not released:
        return
    prefix = "urn:x-opensiddur:text:siddur:"
    for path, root in (originals | changed).items():
        for node in root.iter():
            values = list(node.attrib.values())
            if node.tag == T + "idno" and node.get("type") == "urn":
                values.append(node.text or "")
            for value in values:
                if prefix not in value:
                    continue
                for token in value.split():
                    # Compare real URI boundaries, not every retired identity
                    # against every attribute in a full project corpus.
                    if not token.startswith(prefix):
                        continue
                    if (
                        re.split(r"[@#]", token, maxsplit=1)[0] in released
                        or token in retired
                        or any(
                            token[: boundary.start()] in retired
                            for boundary in re.finditer(r"[/@#]", token)
                        )
                    ):
                        raise ValueError(
                            f"Unreviewed incoming retired reference: {path}: {token}"
                        )


def _xml_events(node):
    """Document-order fields, retaining meaningful tails before a terminator."""
    yield "open", node, None
    if node.text:
        yield "text", node, node.text
    for child in node:
        yield from _xml_events(child)
        if child.tail:
            yield "tail", child, child.tail
    yield "close", node, None


def _mapped_events(root, identity):
    nodes = root.xpath(".//*[@corresp=$identity]", namespaces=NS, identity=identity)
    if len(nodes) != 1:
        raise ValueError("Canonical composition unit must resolve uniquely")
    start = nodes[0]
    if any(
        ancestor.tag in {JT + "divineName", T + "choice"}
        or any(
            ancestor.get(key)
            for key in (
                "source",
                "rend",
                "rendition",
                "{http://www.w3.org/XML/1998/namespace}space",
            )
        )
        for ancestor in start.iterancestors()
    ):
        raise ValueError("Composition unit begins inside an unbound semantic span")
    end_path, include_tail = find_end_of_mapping(start)
    ends = root.xpath(end_path, namespaces=NS)
    if len(ends) != 1:
        raise ValueError("Canonical composition unit has no unique terminator")
    end = ends[0]
    events = list(_xml_events(root))
    first = next(
        i
        for i, (kind, node, _) in enumerate(events)
        if kind == "open" and node is start
    )
    last = (
        next(
            i
            for i, (kind, node, _) in enumerate(events)
            if kind == "close" and node is end
        )
        + 1
    )
    if include_tail and last < len(events) and events[last][:2] == ("tail", end):
        last += 1
    if last <= first:
        raise ValueError("Canonical composition unit has reversed endpoints")
    return events[first:last]


def _composition_signature(events):
    """Compare wording and semantic spans without imposing display blocks."""
    text, names, choices, sources, pages = "", [], [], [], []
    inline_spans, languages, binding_spaces = [], [], []
    language_attr = "{http://www.w3.org/XML/1998/namespace}lang"
    layout = {
        T + tag for tag in ("body", "div", "p", "ab", "l", "lg", "pb", "milestone")
    }
    for kind, node, value in events:
        if not isinstance(node.tag, str):
            raise ValueError("Unsupported non-element composition content")
        # Notes belong to the occurrence and are checked separately. Their tail
        # is outside the note, and can still carry recitation words.
        ancestors = list(node.iterancestors())
        note_context = any(a.tag == T + "note" for a in ancestors)
        if kind != "tail" and node.tag == T + "note":
            continue
        if note_context:
            continue
        if kind in {"text", "tail"}:
            for index, char in enumerate(value):
                if char in {"\u00a0", "\u202f", "\u2060", "\ufeff"}:
                    binding_spaces.append((len(same_words(text + value[:index])), char))
            if value.strip():
                contexts = ([node] if kind == "text" else []) + ancestors
                language = next(
                    (
                        item.get(language_attr)
                        for item in contexts
                        if item.get(language_attr)
                    ),
                    None,
                )
                if languages and languages[-1][0] == language:
                    languages[-1][1] += value
                else:
                    languages.append([language, value])
            elif languages:
                languages[-1][1] += value
            text += value
            continue
        if kind != "open":
            continue
        offset = len(same_words(text))
        if node.tag in {JT + "divineName", T + "choice"}:
            copy = deepcopy(node)
            copy.tail = None
            target = names if node.tag == JT + "divineName" else choices
            target.append((offset, etree.tostring(copy, method="c14n", exclusive=True)))
        if node.get("source"):
            sources.append(
                (
                    offset,
                    node.get("source"),
                    node.get("type"),
                    same_words("".join(node.itertext())),
                )
            )
        if node.tag == T + "pb":
            # A page indicator (`@type="context"`) names the same page.
            page = tuple(sorted(i for i in node.attrib.items() if i[0] != "type"))
            if not pages or pages[-1][1] != page:
                pages.append((offset, page))
        elif node.tag not in {JT + "divineName", T + "choice", T + "milestone"}:
            attrs = tuple(
                sorted(
                    (key, value)
                    for key, value in node.attrib.items()
                    if node.tag not in layout
                    or key not in {"corresp", "facs", language_attr}
                )
            )
            if attrs or node.tag not in layout | {T + "seg"}:
                inline_spans.append(
                    (offset, node.tag, attrs, same_words("".join(node.itertext())))
                )
    return (
        same_words(text),
        names,
        choices,
        sources,
        pages,
        inline_spans,
        [(language, same_words(words)) for language, words in languages],
        binding_spaces,
    )


def _match_documentary_variant_notes(source, caller, bindings, originals, path):
    """Retire only proven copies of variant notes already carried by the canon."""
    xml_id = "{http://www.w3.org/XML/1998/namespace}id"
    anchors = {}
    for binding in bindings:
        intrinsic, duplicate = binding["source"], binding["row"]
        if intrinsic in anchors.values() or duplicate in anchors:
            raise ValueError("A documentary annotation needs a unique source pair")

        def select(root, identifier):
            found = root.xpath(
                ".//tei:anchor[@xml:id=$id]", namespaces=NS, id=identifier
            )
            notes = root.xpath(
                "./tei:standOff[@type='notes']/tei:note[@target=$target]",
                namespaces=NS,
                target="#" + identifier,
            )
            if (
                len(found) != 1
                or dict(found[0].attrib) != {xml_id: identifier}
                or len(found[0])
                or found[0].text
                or len(notes) != 1
                or notes[0].get("type") != "commentary"
                or set(notes[0].attrib)
                - {
                    "type",
                    "target",
                    "facs",
                    "{http://www.w3.org/XML/1998/namespace}lang",
                }
                or not notes[0].xpath(".//tei:seg[@type='variant']", namespaces=NS)
                or notes[0].xpath(".//*[@xml:id]|.//j:condition", namespaces=NS)
            ):
                raise ValueError(
                    "Documentary variant attachment differs from its binding"
                )
            return found[0], notes[0]

        _, source_note = select(source, intrinsic)
        anchor, duplicate_note = select(caller, duplicate)
        # Scan all original files for references to the exact retired fragment.
        # Purely local uses of the same ID in another file are unrelated.
        for other_path, root in originals.items():
            for node in root.xpath(
                "//*[contains(@target, $term) or contains(@targetEnd, $term) or contains(@corresp, $term) or contains(@source, $term) or contains(@ref, $term)]",
                term="#" + duplicate,
            ):
                for value in node.attrib.values():
                    for token in value.split():
                        stem, sep, fragment = token.partition("#")
                        if not sep or fragment != duplicate:
                            continue
                        addressed = (
                            stem.split("@", 1)[0].lstrip("/")
                            in {str(path), str(path.with_suffix(""))}
                            or (
                                other_path.parent == path.parent
                                and stem.lstrip("./") in {path.name, path.stem}
                            )
                            or (other_path == path and not stem)
                            or (
                                stem.startswith("urn:x-opensiddur:")
                                and _has_document_selector(caller, stem)
                            )
                        )
                        if addressed and not (
                            other_path == path
                            and node.tag == T + "note"
                            and token == "#" + duplicate
                            and node.get("target") == token
                        ):
                            raise ValueError(
                                "Documentary variant has another fragment reference"
                            )
        copy = deepcopy(duplicate_note)
        copy.set("target", "#" + intrinsic)
        if etree.tostring(copy, method="c14n", exclusive=True) != etree.tostring(
            source_note, method="c14n", exclusive=True
        ):
            raise ValueError("Documentary variant is not the same printed note")
        anchor.set(xml_id, intrinsic)  # Only for exact signature comparison.
        anchors[duplicate] = intrinsic
        group = duplicate_note.getparent()
        _drop(duplicate_note)
        if not len(group):
            if ((group.text or "") + (group.tail or "")).strip():
                raise ValueError(
                    "Unexpected literal text around the documentary note group"
                )
            group.getparent().remove(group)
    return anchors


def _has_document_selector(root, token):
    bare = token.split("@", 1)[0]
    return bool(
        root.xpath(
            ".//*[@corresp=$urn]|.//tei:idno[@type='urn' and (text()=$token or text()=$urn)]",
            urn=bare,
            token=token,
            namespaces=NS,
        )
    )


def _plain_composition(root, *, allowed_anchors=(), guards=()):
    """The initial container seam excludes annotations and setting scopes.

    More complex forms need explicit ownership support, rather than dropping
    their notes, choices of recitation, or dependencies to fit this contract.
    """
    ids = set(root.xpath(".//*[@xml:id]/@xml:id", namespaces=NS))
    anchors = set(root.xpath(".//tei:anchor/@xml:id", namespaces=NS))
    guard_ids = {
        start.get("{http://www.w3.org/XML/1998/namespace}id") for start, _ in guards
    }
    if (
        ids != set(allowed_anchors) | guard_ids
        or anchors != set(allowed_anchors)
        or len(root.xpath(".//tei:anchor", namespaces=NS)) != len(anchors)
        or any(
            node.tag != T + "note"
            or node.get("type") != "commentary"
            or node.get("target", "").removeprefix("#") not in ids
            for stand in root.xpath(".//tei:standOff", namespaces=NS)
            for node in stand
        )
        or (not allowed_anchors and root.xpath(".//tei:standOff", namespaces=NS))
    ):
        raise ValueError("Complete-container annotation ownership is not configured")
    unsupported = {
        JT + name
        for name in (
            "transclude",
            "conditional",
            "endConditional",
            "condition",
            "declare",
            "endDeclare",
        )
    }
    allowed_controls = {node for pair in guards for node in pair}
    if any(
        node.tag in unsupported and node not in allowed_controls for node in root.iter()
    ):
        raise ValueError("Complete-container controls require explicit ownership")


def _intrinsic_guard(tree, binding, id_key):
    """Verify one complete, explicitly bound conditional phrase."""
    xml_id = "{http://www.w3.org/XML/1998/namespace}id"
    identifier = binding[id_key]
    token = "#" + identifier
    starts = tree.xpath(".//j:conditional[@xml:id=$id]", namespaces=NS, id=identifier)
    ends = tree.xpath(".//j:endConditional[@target=$id]", namespaces=NS, id=token)
    if len(starts) != 1 or len(ends) != 1 or starts[0].getnext() is not ends[0]:
        raise ValueError("Reviewed intrinsic conditional no longer encloses its phrase")
    start, end = starts[0], ends[0]
    expected = [
        (JT + "conditional", {xml_id: identifier, "type": binding["type"]}),
        (JT + "all", {}),
        (T + "fs", {"type": binding["fs_type"]}),
        (T + "f", {"name": binding["feature"]}),
        (T + "binary", {"value": binding["value"]}),
    ]
    controls = list(start.iter())
    if (
        binding["operator"] != "all"
        or [(n.tag, dict(n.attrib)) for n in controls] != expected
        or any(len(n) != (i < len(controls) - 1) for i, n in enumerate(controls))
        or any(
            (n.text or "").strip() or (n is not start and (n.tail or "").strip())
            for n in controls
        )
        or dict(end.attrib) != {"target": token}
        or len(end)
        or (end.text or "").strip()
        or (start.tail or "").strip() != binding["exact_text"]
        or not binding["exact_text"]
    ):
        raise ValueError(
            "Reviewed intrinsic conditional differs in markup, setting or text"
        )
    return start, end


def _bind_authored_groups(root, selected, work, groups, retired):
    """Name real stanza/part scopes before replacing the independent printed rows."""
    before = _composition_signature(list(_xml_events(selected)))
    original_order = list(selected.iter())
    original_blocks = [node for node in original_order if node.tag in BLOCKS]
    if not groups or len(groups) != len(original_blocks):
        raise ValueError("Authored groups must cover the complete source in order")
    selectors = SourceSelectors(root)
    seen = set()
    for rule, block in zip(groups, original_blocks, strict=True):
        if selectors.select(rule["block"]) is not block:
            raise ValueError("Authored stanza differs from its reviewed block")
        stanza = rule["target"]
        _identity(stanza)
        if (
            not stanza.startswith(work + "/")
            or stanza in seen
            or selected.xpath(".//*[@corresp=$id]", id=stanza)
            or block.xpath(".//tei:milestone[@unit='stanza']", namespaces=NS)
        ):
            raise ValueError("Authored stanza has a competing or invalid extent")
        seen.add(stanza)
        parts = rule["parts"]
        part_sources = [
            [part["source"], *part.get("interior_sources", ())] for part in parts
        ]
        markers = block.xpath(
            "./tei:milestone[@unit='prayer-part'][@corresp]", namespaces=NS
        )
        closers = block.xpath(
            "./tei:milestone[@unit='prayer-part'][not(@corresp)]", namespaces=NS
        )
        if (
            len(parts) < 2
            or [marker.get("corresp") for marker in markers]
            != [identity for sources in part_sources for identity in sources]
            or (
                closers
                and (
                    closers != [block[-1]]
                    or dict(closers[0].attrib) != {"unit": "prayer-part"}
                    or len(closers[0])
                    or (closers[0].text or "").strip()
                    or (closers[0].tail or "").strip()
                )
            )
            or (block.text or "").strip()
            or block[0] is not markers[0]
        ):
            raise ValueError("Authored parts do not identify the original exact spans")
        starts = iter(markers)
        for part, sources in zip(parts, part_sources, strict=True):
            target = part["target"]
            _identity(target)
            if (
                not target.startswith(stanza + "/")
                or target in seen
                or selected.xpath(".//*[@corresp=$id]", id=target)
            ):
                raise ValueError("Authored part has a competing or invalid extent")
            seen.add(target)
            for i, identity in enumerate(sources):
                marker = next(starts)
                _identity(identity, namespaces=("siddur",))
                if (
                    dict(marker.attrib) != {"unit": "prayer-part", "corresp": identity}
                    or len(marker)
                    or (marker.text or "").strip()
                    or identity in retired
                ):
                    raise ValueError("Reviewed layout marker differs from its source")
                retired.add(identity)
                if i:
                    _drop(marker)
                else:
                    marker.set("corresp", target)
        begin = etree.Element(T + "milestone", unit="stanza", corresp=stanza)
        block.addprevious(begin)
        block.addnext(etree.Element(T + "milestone", unit="stanza"))
        if not closers:
            etree.SubElement(block, T + "milestone", unit="prayer-part")
    if _composition_signature(list(_xml_events(selected))) != before:
        raise ValueError("Naming authored groups changes the composition")


def _name_reviewed_source_markers(selected, work, records, retired):
    """Reuse reviewed source bounds without deriving identity from a display row."""
    before = _composition_signature(list(_xml_events(selected)))
    bound, targets = set(), set()
    for binding in records:
        old, target = binding["source"], binding["target"]
        _identity(old, namespaces=("siddur",))
        markers = selected.xpath(
            ".//tei:milestone[@corresp=$identity]", namespaces=NS, identity=old
        )
        if (
            len(markers) != 1
            or markers[0] in bound
            or markers[0].get("unit") not in {"stanza", "prayer-part"}
            or dict(markers[0].attrib)
            != {"unit": markers[0].get("unit"), "corresp": old}
            or len(markers[0])
            or (markers[0].text or "").strip()
        ):
            raise ValueError(
                "Reviewed composition marker differs from its source bounds"
            )
        marker = markers[0]
        bound.add(marker)
        retired.add(old)
        if binding.get("keep_boundary"):
            if target is not None:
                raise ValueError(
                    "A retained anonymous boundary cannot also name a part"
                )
            del marker.attrib["corresp"]
            continue
        if target is None:
            if marker.get("unit") != "prayer-part":
                raise ValueError("Only an internal part marker may be removed")
            _drop(marker)
        else:
            _identity(target)
            if (
                not target.startswith(work + "/")
                or target in targets
                or selected.xpath(".//*[@corresp=$identity]", identity=target)
            ):
                raise ValueError(
                    "Reviewed composition name would compete with another scope"
                )
            targets.add(target)
            marker.set("corresp", target)
    if _composition_signature(list(_xml_events(selected))) != before:
        raise ValueError("Naming reviewed source markers changes the composition")


def _place_reviewed_stanzas(source, selected, work, groups, marker_names):
    """Place independently reviewed stanza edges across the original source blocks."""
    selectors = SourceSelectors(source)
    original = list(_xml_events(selected))
    positions = {(kind, node): i for i, (kind, node, _) in enumerate(original)}
    named_parts = {binding["source"]: binding["target"] for binding in marker_names}

    def edge(binding):
        if len(binding) != 1:
            raise ValueError("Reviewed stanza edge requires one source boundary")
        side, detail = next(iter(binding.items()))
        anchor = selectors.select(detail)
        if (
            side not in {"before", "after"}
            or selected not in anchor.iterancestors()
            or anchor.tag not in BLOCKS | {T + "milestone"}
            or dict(anchor.attrib) != detail["attributes"]
        ):
            raise ValueError("Reviewed stanza edge differs from its source boundary")
        return (
            side,
            anchor,
            positions[("open" if side == "before" else "close", anchor)],
        )

    def insert(where, nodes):
        side, anchor, _ = where
        parent = anchor.getparent()
        at = parent.index(anchor) + (side == "after")
        parent[at:at] = nodes

    placed, seen, previous_end = [], set(), -1
    for group in groups:
        identity = group["target"]
        _identity(identity)
        first, last = edge(group["start"]), edge(group["end"])
        if (
            not identity.startswith(work + "/")
            or identity in seen
            or selected.xpath(".//*[@corresp=$id]", id=identity)
            or not previous_end <= first[2] < last[2]
            or not group["canonical_words"]
        ):
            raise ValueError(
                "Reviewed stanza is empty, out of order, or already defined"
            )
        previous_end = last[2]
        seen.add(identity)
        part_end = first[2]
        for binding in group["children"]:
            opened = edge({"before": binding["start"]})
            closed = edge(binding["end"])
            target = binding["target"]
            if (
                opened[2] != part_end
                or not opened[2] < closed[2] <= last[2]
                or not target.startswith(identity + "/")
                or named_parts.get(opened[1].get("corresp")) != target
            ):
                raise ValueError(
                    "Reviewed stanza children do not partition the selected span"
                )
            part_end = closed[2]
        if group["children"] and part_end != last[2]:
            raise ValueError("Reviewed stanza closes beyond its last child")
        closers = [etree.Element(T + "milestone", unit="stanza")]
        if group["children"]:
            closers.insert(0, etree.Element(T + "milestone", unit="prayer-part"))
        placed.append(
            (
                first,
                last,
                etree.Element(T + "milestone", unit="stanza", corresp=identity),
                closers,
            )
        )
    if not placed:
        raise ValueError("Reviewed stanza contract is empty")
    for _, last, _, closers in placed:
        insert(last, closers)
    for first, _, marker, _ in placed:
        insert(first, [marker])
    if _composition_signature(list(_xml_events(selected))) != _composition_signature(
        original
    ):
        raise ValueError("Authoring reviewed stanza edges changes the composition")


def _local_note_offset(events, target):
    for index, (kind, node, _) in enumerate(events):
        if kind == "open" and node is target:
            return len(_composition_signature(events[:index])[0])
    raise ValueError("Local note lies outside its selected source scope")


def _review_container_local_notes(
    source, caller, caller_selectors, block, unit, canonical
):
    """Bind printed interior captions and suffix cues without making new text parts."""
    bindings = unit.get("local_notes", ())
    if not bindings:
        return []
    xml_id = "{http://www.w3.org/XML/1998/namespace}id"
    events = list(_xml_events(block))
    length = len(_composition_signature(events)[0])
    source_selectors = SourceSelectors(source)
    reported, prepared = set(), []
    for rule in bindings:
        note = caller_selectors.select(rule)
        offset = _local_note_offset(events, note)
        if (
            note in reported
            or note.tag != T + "note"
            or note.get("type") != rule["type"]
            or note.get("facs") != rule["facs"]
            or note.get("corresp") != rule["role"]
            or note.get("source") is not None
            or "".join(note.itertext()).strip() != rule["caption"]
            or offset != rule["offset"]
            or any(k in note.attrib for k in (xml_id, "target", "targetEnd", "ana"))
            or note.xpath(
                ".//*[@xml:id]|.//j:conditional|.//j:transclude", namespaces=NS
            )
            or [n.get("target") for n in note.iter(T + "ref")] != rule["references"]
        ):
            raise ValueError("Local documentary note differs from its reviewed binding")
        reported.add(note)
        if rule["position"] == "suffix":
            if (
                offset != length
                or "provider_page" in rule
                or rule["type"] != "instruction"
            ):
                raise ValueError(
                    "Reviewed documentary suffix is not after the whole unit"
                )
            prepared.append((note, None, None))
            continue
        page = source_selectors.select(rule["provider_page"])
        anchor = rule["anchor"]
        if (
            rule["position"] != "interior"
            or not 0 < offset < length
            or rule["type"] != "description"
            or not (rule["role"] or "").startswith("urn:x-opensiddur:instruction:role/")
            or rule["references"]
            or page.tag != T + "pb"
            or page.get("facs") != rule["provider_page"]["facs"]
            or (page.tail or "").strip()
            or _local_note_offset(canonical, page) != offset
            or not COMPONENT_RE.fullmatch(anchor)
            or any(
                r.xpath(".//*[@xml:id=$id]", namespaces=NS, id=anchor)
                for r in (source, caller)
            )
            or any(p is page or a == anchor for _, p, a in prepared)
        ):
            raise ValueError("Interior caption has no exact reviewed source attachment")
        prepared.append((note, page, anchor))
    return prepared


def _review_documentary_frames(source, selected, caller, bindings, context):
    """Prove that the words outside a work are retained in the service."""
    source_selectors, caller_selectors = (
        SourceSelectors(source),
        SourceSelectors(caller),
    )
    provider_blocks, service_rows = [], []
    for binding in bindings:
        provider = source_selectors.select({"xpath": binding["provider_block"]})
        row = caller_selectors.select({"xpath": binding["service_row"]})
        holder = caller_selectors.select({"xpath": binding["service_block"]})
        if (
            provider.tag not in BLOCKS
            or holder.tag not in BLOCKS
            or selected in provider.iterancestors()
            or provider in provider_blocks
            or row in service_rows
            or row not in holder.iterancestors()
            or row.get("corresp") != binding["row"]
        ):
            raise ValueError("Documentary frame is not outside its composition")
        original = _composition_signature(list(_xml_events(provider)))
        retained = _composition_signature(list(_xml_events(holder)))
        if original != retained or original[0] != binding["words"]:
            raise ValueError(
                "Documentary frame differs from the retained service words"
            )
        provider_blocks.append(provider)
        service_rows.append(row)
    scopes = {selected, *provider_blocks}
    covered = {node for scope in scopes for node in scope.iter()}
    body = source.find("./" + T + "text/" + T + "body")
    envelopes = {T + tag for tag in ("body", "div", "lg", "milestone", "pb")}
    for kind, node, field in _xml_events(body):
        if node in covered and (kind != "tail" or node not in scopes):
            continue
        if kind == "open":
            scope = node.get("corresp", "")
            if (
                node.tag not in envelopes
                or set(node.attrib) - {"corresp", "facs", "ed", "n", "unit"}
                or (scope and scope != context and not scope.startswith(context + "/"))
            ):
                raise ValueError("Source has unowned markup outside its composition")
        elif kind in {"text", "tail"} and field.strip():
            raise ValueError("Source has unbound material outside its composition")
    return service_rows


def factor_complete_container(documents, specification):
    """Keep one rich canonical work and replace complete documentary units.

    This extends the existing strict whole-work seam to continuous poetry and
    multi-block prose. It does not infer boundaries from rows or captions: every
    caller unit must already have its canonical scope in the current source.
    """
    documents = list(documents)
    originals = {_path(path): root for path, root in documents}
    if len(originals) != len(documents):
        raise ValueError("Duplicate factoring document path")
    work = specification["work"]
    _identity(work)
    providers, callers = specification["providers"], specification["callers"]
    if not providers or set(providers) != set(callers):
        raise ValueError("Complete-container languages need their actual callers")
    changed, retired, released, receipts = {}, set(), set(), []
    for language, binding in providers.items():
        destination = _path(binding["path"])
        path, caller_path = (
            _path(binding["source_path"]),
            _path(callers[language]["path"]),
        )
        existing = binding.get("reuse_existing") is True
        retain_occurrence = binding.get("retain_occurrence_identity") is True
        if retain_occurrence and not existing:
            raise ValueError(
                "Only a live provider can retain an existing occurrence identity"
            )
        if (
            path == caller_path
            or len({path.parent, caller_path.parent, destination.parent}) != 1
            or destination in changed
            or (
                (destination != path or destination not in originals)
                if existing
                else (
                    destination in {path, caller_path}
                    or binding.get("must_be_absent") is not True
                    or destination in originals
                )
            )
        ):
            raise ValueError(
                "Complete-container provider needs an exact same-edition file"
            )
        occurrence, caller = (deepcopy(originals[p]) for p in (path, caller_path))
        source = deepcopy(occurrence)
        if any(
            r.get("{http://www.w3.org/XML/1998/namespace}lang") != language
            for r in (source, caller)
        ):
            raise ValueError("Complete-container language differs from its binding")
        pairs = callers[language].get("variant_notes", [])
        allowed = (
            _match_documentary_variant_notes(
                source, caller, pairs, originals, caller_path
            )
            if pairs and existing
            else {}
        )
        if pairs and not existing:
            raise ValueError("Variant reuse requires an existing composition provider")
        units = callers[language]["units"]
        frames = callers[language].get("retained_frames", ())
        exact_blocks = [unit.get("provider_block") for unit in units]
        if any(exact_blocks) and not existing:
            raise ValueError("Exact documentary blocks require an existing provider")
        if frames and (retain_occurrence or not all(exact_blocks)):
            raise ValueError("A framed work requires exact documentary blocks")
        xml_id = "{http://www.w3.org/XML/1998/namespace}id"
        guard_pairs = {}
        source_guards, caller_guards = [], []
        for unit in units:
            for guard in unit.get("intrinsic_conditions", ()):
                if not existing:
                    raise ValueError(
                        "Intrinsic condition reuse requires an existing provider"
                    )
                src = _intrinsic_guard(source, guard, "source_start")
                row = _intrinsic_guard(caller, guard, "caller_start")
                if src in source_guards or row in caller_guards:
                    raise ValueError("Duplicate intrinsic condition binding")
                source_guards.append(src)
                caller_guards.append(row)
                guard_pairs.setdefault(unit["holder_xpath"], []).append((src, row))
                token = "#" + guard["caller_start"]
                for other_path, other in originals.items():
                    references = other.xpath(
                        "//*[contains(@target,$id) or contains(@targetEnd,$id) or contains(@corresp,$id) or contains(@source,$id) or contains(@ref,$id)]",
                        id=token,
                    )
                    if any(
                        value.endswith(token)
                        and not (
                            other_path == caller_path
                            and node.tag == JT + "endConditional"
                            and value == token
                        )
                        for node in references
                        for attribute in (
                            "target",
                            "targetEnd",
                            "corresp",
                            "source",
                            "ref",
                        )
                        for value in node.get(attribute, "").split()
                    ):
                        raise ValueError(
                            "Intrinsic conditional has an outside fragment reference"
                        )
        _plain_composition(
            source, allowed_anchors=allowed.values(), guards=source_guards
        )
        _plain_composition(
            caller, allowed_anchors=allowed.values(), guards=caller_guards
        )
        if source.xpath(
            "./tei:text/tei:body//tei:note | ./tei:text/tei:body//tei:head",
            namespaces=NS,
        ):
            raise ValueError("Intrinsic composition notes need explicit ownership")
        body = source.find("./" + T + "text/" + T + "body")
        selected = SourceSelectors(source).select({"xpath": binding["container_xpath"]})
        context = binding["structural_root"]
        retained_rows = (
            _review_documentary_frames(source, selected, caller, frames, context)
            if frames
            else []
        )
        if (
            body is None
            or len(body) != 1
            or body[0].tag != T + "div"
            or body[0].get("corresp") != context
            or not context.startswith("urn:x-opensiddur:text:siddur:")
            or len(body[0]) != 1
            or (not existing and body[0][0] is not selected)
            or (existing and body[0] not in selected.iterancestors())
            or (body.text or "").strip()
            or (body[0].text or "").strip()
            or (body[0].tail or "").strip()
            or (selected.tail or "").strip()
            or selected.tag not in ({T + "div", T + "lg"} if existing else {T + "div"})
            or selected.get("corresp") != work
            or len(source.find(T + "text")) != 1
            or set(body[0].attrib) - {"corresp", "facs"}
            or (body[0].get("facs") and body[0].get("facs") != selected.get("facs"))
        ):
            raise ValueError("Complete-container source is not the complete bound work")
        if (
            existing
            and not frames
            and any(
                node is not selected
                and selected not in node.iterancestors()
                and (
                    node.tag not in {T + "body", T + "div", T + "lg", T + "pb"}
                    or (node.text or "").strip()
                    or (node.tail or "").strip()
                    or (node is not body[0] and node.get("corresp"))
                )
                for node in body.iter()
            )
        ):
            raise ValueError(
                "Existing provider contains unbound material outside the work"
            )
        reviewed_names = binding.get("reviewed_marker_names")
        reviewed_stanzas = binding.get("reviewed_stanzas")
        if reviewed_names is not None:
            if not existing or "authored_groups" in binding:
                raise ValueError(
                    "Reviewed source names require one existing composition"
                )
            if reviewed_stanzas is not None:
                _place_reviewed_stanzas(
                    source, selected, work, reviewed_stanzas, reviewed_names
                )
            _name_reviewed_source_markers(selected, work, reviewed_names, retired)
            for stanza in reviewed_stanzas or ():
                events = _mapped_events(source, stanza["target"])
                if _composition_signature(events)[0] != stanza["canonical_words"]:
                    raise ValueError("Review-bound stanza selects different words")
        elif reviewed_stanzas is not None:
            raise ValueError("Reviewed stanzas require explicit source-marker bindings")
        groups = binding.get("authored_groups")
        if groups is not None:
            if not existing:
                raise ValueError(
                    "Authored group assignment requires an existing complete source"
                )
            _bind_authored_groups(source, selected, work, groups, retired)
        retained_verses = {}
        for node in selected.iter():
            if node.get("source") and any(
                v == work or v.startswith(work + "/")
                for v in node.get("source").split()
            ):
                raise ValueError(
                    "Composition still attributes words to its own identity"
                )
            value = node.get("corresp")
            if value and not (
                value == work
                or value.startswith(work + "/")
                or value.startswith(context + "/")
            ):
                quote = node.getparent()
                if (
                    node.tag != T + "milestone"
                    or node.get("unit") != "verse"
                    or quote.tag != T + "seg"
                    or quote.get("type") != "quotation"
                    or quote.get("source") != value
                    or not any(
                        sibling.tag == T + "milestone"
                        and sibling.get("unit") == "verse"
                        and not sibling.get("corresp")
                        for sibling in node.itersiblings()
                    )
                ):
                    raise ValueError(
                        "Composition has an unconfigured foreign text scope"
                    )
                _identity(value, namespaces=("bible",))
                if value in retained_verses:
                    raise ValueError("Composition contains a duplicate quoted verse")
                retained_verses[value] = (
                    quote,
                    _composition_signature(list(_xml_events(quote))),
                )
            if value and (value == work or value.startswith(work + "/")):
                _identity(value)
        if list(retained_verses) != binding.get("retained_quote_verses", []):
            raise ValueError("Composition quotation bindings differ from the source")
        whole_events = list(_xml_events(selected))
        fields = {
            (kind, node): position
            for position, (kind, node, value) in enumerate(whole_events)
            if kind in {"text", "tail"} and value.strip()
        }
        signatures, event_ranges, assigned_fields = [], [], []
        blocks_to_identify = []
        for unit in units:
            if unit.get("provider_block"):
                node = SourceSelectors(source).select({"xpath": unit["provider_block"]})
                fragment = unit["fragment"]
                if (
                    node.tag not in BLOCKS
                    or selected not in node.iterancestors()
                    or not COMPONENT_RE.fullmatch(fragment)
                    or node.get(xml_id) is not None
                    or any(
                        r.xpath(".//*[@xml:id=$id]", namespaces=NS, id=fragment)
                        for r in (source, caller)
                    )
                    or any(
                        n is node or key == fragment for n, key in blocks_to_identify
                    )
                    or unit.get("target") != work
                ):
                    raise ValueError(
                        "Documentary block is not an exact part of its provider"
                    )
                blocks_to_identify.append((node, fragment))
                events = list(_xml_events(node))
            else:
                _identity(unit["target"])
                if unit["target"] != work and not unit["target"].startswith(work + "/"):
                    raise ValueError(
                        "Documentary unit is outside its canonical composition"
                    )
                events = _mapped_events(source, unit["target"])
            for kind, node, value in events:
                if kind in {"text", "tail"} and value.strip():
                    if (kind, node) not in fields:
                        raise ValueError(
                            "Composition unit reaches outside its source container"
                        )
                    assigned_fields.append(fields[kind, node])
            signatures.append(_composition_signature(events))
            event_ranges.append(events)
        for node, fragment in blocks_to_identify:
            node.set(xml_id, fragment)
        whole_signature = _composition_signature(whole_events)
        if (
            not signatures
            or any(not signature[0] for signature in signatures)
            or assigned_fields != list(fields.values())
            or same_words(" ".join(s[0] for s in signatures)) != whole_signature[0]
        ):
            raise ValueError(
                "Documentary units do not cover the complete composition in order"
            )
        outer = caller.find("./" + T + "text/" + T + "body/" + T + "div")
        if (
            outer is None
            or outer.get("corresp") != callers[language]["structural_root"]
        ):
            raise ValueError("Complete-container caller root differs from its binding")
        caller_publication = caller.xpath(
            "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']",
            namespaces=NS,
        )
        if (
            len(caller_publication) != 1
            or caller_publication[0].text
            != callers[language]["structural_root"] + "@" + path.parent.name
        ):
            raise ValueError(
                "Complete-container caller publication differs from its binding"
            )
        positions = {node: i for i, node in enumerate(outer.iterdescendants())}
        selectors = SourceSelectors(caller)
        blocks = [selectors.select({"xpath": unit["holder_xpath"]}) for unit in units]
        order = [positions.get(block, -1) for block in blocks]
        if -1 in order or order != sorted(set(order)):
            raise ValueError(
                "Composition callers must be in their bound root and in order"
            )
        for unit, signature, block, events in zip(
            units, signatures, blocks, event_ranges, strict=True
        ):
            if unit.get("layout") == "source":
                payload = []
                for child in block:
                    payload.extend(_xml_events(child))
                    if child.tail:
                        payload.append(("tail", child, child.tail))
                source_blocks = [
                    node.tag
                    for kind, node, _ in _mapped_events(source, unit["target"])
                    if kind == "open" and node.tag in BLOCKS
                ]
                if (
                    len(units) != 1
                    or unit["target"] != work
                    or unit.get("local_notes")
                    or block.tag != T + "div"
                    or dict(block.attrib) != {"type": "documentary-row"}
                    or (block.text or "").strip()
                    or block.xpath(
                        ".//tei:note|.//tei:head|.//*[@corresp]", namespaces=NS
                    )
                    or source_blocks
                    != [node.tag for node in block.iter() if node.tag in BLOCKS]
                    or _composition_signature(payload) != signature
                ):
                    raise ValueError(
                        "Complete documentary container differs from its source blocks"
                    )
                block[:] = []
                block.text = None
                etree.SubElement(
                    block,
                    JT + "transclude",
                    type="external",
                    target=work + "@" + path.parent.name,
                )
                scope = unit.get("retain_row_scope")
                if scope:
                    wrapper = block.getparent()
                    if (
                        not scope.startswith(callers[language]["structural_root"] + "/")
                        or wrapper.tag != T + "div"
                        or dict(wrapper.attrib) != {"corresp": scope}
                        or list(wrapper) != [block]
                        or (wrapper.text or "").strip()
                        or (block.tail or "").strip()
                        or caller.xpath(
                            ".//tei:milestone[@unit='stanza']", namespaces=NS
                        )
                    ):
                        raise ValueError(
                            "Whole documentary row has an unbound structural scope"
                        )
                    # Preserve this existing exact row in both projections. An
                    # outer div may disappear when the compiler hoists the
                    # nested parallel stream; a bounded milestone survives.
                    del wrapper.attrib["corresp"]
                    wrapper.insert(
                        0, etree.Element(T + "milestone", unit="stanza", corresp=scope)
                    )
                    wrapper.append(etree.Element(T + "milestone", unit="stanza"))
                continue
            if unit.get("layout") is not None:
                raise ValueError("Unknown documentary unit layout")
            if block.tag not in BLOCKS or (block.text or "").strip():
                raise ValueError(
                    "Complete-container caller requires disjoint complete blocks"
                )
            for (source_start, _), (start, end) in guard_pairs.get(
                unit["holder_xpath"], ()
            ):
                if block not in start.iterancestors() or unit["target"] == work:
                    raise ValueError(
                        "Intrinsic conditional is outside the reviewed caller part"
                    )
                # The condition is removed with this duplicate row payload. The
                # canonical source retains its original id and closed extent.
                start.set(xml_id, source_start.get(xml_id))
                end.set("target", "#" + source_start.get(xml_id))
            if _composition_signature(list(_xml_events(block))) != signature:
                raise ValueError(
                    "Documentary unit differs in words, markup, language or page provenance"
                )
            local_notes = _review_container_local_notes(
                source, caller, selectors, block, unit, events
            )
            prefix = []
            for child in block:
                if child.tag in {T + "milestone", T + "pb"} or child.tag == T + "note":
                    if child.tag == T + "note" and child.get("type") not in {
                        "description",
                        "instruction",
                        "citation",
                        "commentary",
                    }:
                        raise ValueError("Unsupported occurrence annotation")
                    if (child.tail or "").strip():
                        raise ValueError(
                            "Occurrence prefix ends inside recitation words"
                        )
                    prefix.append(child)
                else:
                    break
            moved_notes = {note for note, _, _ in local_notes}
            if (moved_notes & set(prefix)) or any(
                note not in prefix and note not in moved_notes
                for note in block.iter(T + "note")
            ):
                raise ValueError(
                    "Interior occurrence captions need explicit anchored ownership"
                )
            for child in list(block):
                block.remove(child)
            block.text = None
            block.extend(prefix)
            call = etree.SubElement(
                block,
                JT + "transclude",
                type="flow",
                target=(
                    f"/{destination.parent.name}/{destination.stem}#{unit['fragment']}"
                    if unit.get("provider_block")
                    else unit["target"] + "@" + path.parent.name
                ),
            )
            attached = None
            for note, page, anchor in local_notes:
                note.tail = None
                if page is None:
                    block.append(note)
                    continue
                page.addnext(
                    etree.Element(
                        T + "anchor",
                        {"{http://www.w3.org/XML/1998/namespace}id": anchor},
                    )
                )
                note.set(
                    "target", f"/{destination.parent.name}/{destination.stem}#{anchor}"
                )
                if attached is None:
                    attached = etree.SubElement(call, T + "standOff", type="notes")
                attached.append(note)
        caller_body = caller.find("./" + T + "text/" + T + "body")
        frame_nodes = {node for row in retained_rows for node in row.iter()}
        if any(
            (start.getparent() is not None and caller in start.iterancestors())
            for start, _ in caller_guards
        ):
            raise ValueError("Wordless occurrence retains a copied intrinsic condition")
        remaining = _composition_signature(
            [
                item
                for item in _xml_events(caller_body)
                if item[1] not in frame_nodes
                or (item[0] == "tail" and item[1] in retained_rows)
            ]
        )
        if any(remaining[:4]):
            raise ValueError(
                "Complete-container occurrence retains unowned words or semantic spans"
            )
        for node in caller_body.iter():
            if node in frame_nodes:
                continue
            if any(
                value.startswith(
                    (
                        "urn:x-opensiddur:text:prayer:",
                        "urn:x-opensiddur:text:poem:",
                        "urn:x-opensiddur:text:bible:",
                    )
                )
                for value in node.get("corresp", "").split()
            ):
                raise ValueError(
                    "Wordless occurrence retains a canonical text definition"
                )
        mapped_values = [
            node.get("corresp")
            for node in selected.iter()
            if node.get("corresp") == work
            or node.get("corresp", "").startswith(work + "/")
        ]
        mapped = set(mapped_values)
        if len(mapped) != len(mapped_values):
            raise ValueError("Composition contains a duplicate canonical definition")
        scopes = {
            identity: _composition_signature(_mapped_events(source, identity))
            for identity in mapped_values
        }
        # Preserve the meaningful occurrence root and its service-alignment
        # descendants. Only the literal layout part definitions retire.
        for node in selected.iter():
            value = node.get("corresp", "")
            if value.startswith(context + "/"):
                if node.tag != T + "milestone":
                    raise ValueError("Structural composition mapping is not a marker")
                retired.add(value)
                # Keep an anonymous terminator: removing this marker could
                # extend an earlier canonical refrain into the next stanza.
                del node.attrib["corresp"]
        for other_path, other in originals.items():
            if other_path.parent == path.parent and other_path not in {
                path,
                caller_path,
            }:
                if any(
                    set(n.get("corresp", "").split()) & mapped for n in other.iter()
                ):
                    raise ValueError(
                        "Canonical composition unit has a competing provider"
                    )
        if frames:
            for node in body.iter(T + "milestone"):
                value = node.get("corresp", "")
                if value.startswith(context + "/"):
                    retired.add(value)
            selected.getparent().remove(selected)
            selected.tail = None
            outer_source = body[0]
            outer_source.clear(keep_tail=True)
            outer_source.append(selected)
            # The old root no longer publishes prayer words. Its independently
            # defined service alignment descendants still belong to the service.
            released.add(context)
        elif existing:
            if not retain_occurrence:
                del body[0].attrib["corresp"]
                retired.add(context)
        else:
            body.remove(body[0])
            selected.tail = None
            body.append(selected)
        for identity, signature in scopes.items():
            if _composition_signature(_mapped_events(source, identity)) != signature:
                raise ValueError(
                    f"Extraction changes the canonical scope of {identity}"
                )
        for verse, (quote, signature) in retained_verses.items():
            if (
                not source.xpath(
                    ".//tei:milestone[@corresp=$verse]", namespaces=NS, verse=verse
                )
                or _composition_signature(list(_xml_events(quote))) != signature
            ):
                raise ValueError(f"Extraction changes the quoted verse {verse}")
        publication = source.xpath(
            "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']",
            namespaces=NS,
        )
        if (
            len(publication) != 1
            or publication[0].text != context + "@" + path.parent.name
        ):
            raise ValueError("Complete-container publication differs from its source")
        if not retain_occurrence:
            publication[0].text = work + "@" + path.parent.name
        if existing:
            changed.update({destination: source, caller_path: caller})
        else:
            occurrence_body = occurrence.find("./" + T + "text/" + T + "body")
            occurrence_root = occurrence_body[0]
            occurrence_root.remove(occurrence_root[0])
            occurrence_root.text = None
            etree.SubElement(
                occurrence_root,
                JT + "transclude",
                type="external",
                target=work + "@" + path.parent.name,
            )
            changed.update({path: occurrence, destination: source, caller_path: caller})
        receipts.append(
            {
                "language": language,
                "provider": str(destination),
                "caller": str(caller_path),
                "units": len(units),
            }
        )
    _check_retired_references(originals, changed, retired, released=released)
    return sorted(changed.items()), {"work": work, "witnesses": receipts}


def _remove_reviewed_alignment(caller, binding, source_calls):
    """Remove a fully bound wordless row sequence, never source text scopes."""
    selected = caller.xpath(binding["holder_xpath"], namespaces=NS)
    if len(selected) != 1:
        raise ValueError("Documentary alignment holder differs from its preimage")
    holder = selected[0]
    calls = holder.xpath(".//j:transclude/@target", namespaces=NS)
    if calls != source_calls:
        raise ValueError("Alignment holder does not contain the reviewed calls")
    markers = holder.xpath(".//tei:milestone", namespaces=NS)
    if not markers:
        raise ValueError("Documentary alignment sequence differs from its preimage")
    before_holder = list(caller.iter())[: list(caller.iter()).index(holder)]
    for unit in {node.get("unit") for node in markers}:
        prior = [
            node
            for node in before_holder
            if node.tag == T + "milestone" and node.get("unit") == unit
        ]
        if prior and prior[-1].get("corresp") is not None:
            raise ValueError("Alignment holder inherits an unclosed outside scope")
        if [node for node in markers if node.get("unit") == unit][-1].get(
            "corresp"
        ) is not None:
            raise ValueError("Alignment holder leaves an outside scope open")
    retired = set()
    for marker in markers:
        if (
            marker.get("unit") not in {"stanza", "prayer-part"}
            or set(marker.attrib) - {"unit", "corresp"}
            or len(marker)
            or (marker.text or "").strip()
            or (marker.tail or "").strip()
        ):
            raise ValueError("Alignment removal would discard meaningful markup")
        identity = marker.get("corresp")
        if identity is not None:
            if not identity.startswith("urn:x-opensiddur:text:siddur:"):
                raise ValueError("Cannot remove a shared canonical alignment boundary")
            retired.add(identity)
        _drop(marker)
    return retired


def _marked_part_has_words(marker, block):
    """Exclude notes and controls when checking a marked part is nonempty."""
    if (marker.tail or "").strip():
        return True
    for sibling in marker.itersiblings():
        if sibling.tag == T + "milestone" and sibling.get("unit") in {
            "prayer-part",
            "stanza",
        }:
            break
        for node in sibling.iter():
            if any(
                parent.tag in {T + "note", JT + "conditional", JT + "declare"}
                for parent in (node, *node.iterancestors())
                if parent is not block
            ):
                continue
            if (node.text or "").strip():
                return True
            if node is not sibling and (node.tail or "").strip():
                return True
        if (sibling.tail or "").strip():
            return True
    return False


def factor_whole_blocks(documents, specification):
    """Return private changed trees and a receipt; never mutate input trees.

    Every provider/caller preimage is bound, each source unit must occupy exactly
    one complete block, and each occurrence calls the same shared unit in both
    languages. Any unknown incoming reference or duplicate provider rejects the
    entire operation. Source quotation markup and character data stay intact.
    """
    documents = list(documents)
    originals = {Path(path): root for path, root in documents}
    if len(originals) != len(documents):
        raise ValueError("Duplicate factoring document path")
    work = specification["work"]
    _identity(work)
    for option in ("preserve_caller_verse_rows", "unwrap_prayer_scaffolding"):
        if option in specification and type(specification[option]) is not bool:
            raise ValueError("Factoring option requires a strict bool: " + option)
    preserve_rows = specification.get("preserve_caller_verse_rows", False)
    if specification["unit"] not in {"stanza", "prayer-part"}:
        raise ValueError("Unsupported coherent text-part unit")
    parts = specification["parts"]
    targets = [part["target"] for part in parts]
    if not targets or len(set(targets)) != len(targets):
        raise ValueError("Factoring requires distinct real canonical parts")
    for target in targets:
        _identity(target)
        if not target.startswith(work + "/"):
            raise ValueError("Canonical part must belong to its reviewed work")
    units = [part.get("unit", specification["unit"]) for part in parts]
    if any(unit not in {"stanza", "prayer-part"} for unit in units):
        raise ValueError("Unsupported coherent text-part unit")
    containers = specification.get("containers", [])
    container_targets = set()
    occupied = set()
    for container in containers:
        target = container["target"]
        _identity(target)
        if target in targets or target in container_targets:
            raise ValueError("Duplicate canonical container")
        members = container["members"]
        if not members or any(member not in targets for member in members):
            raise ValueError("Container requires reviewed whole-block members")
        positions = [targets.index(member) for member in members]
        if positions != list(range(positions[0], positions[-1] + 1)):
            raise ValueError("Container members must be consecutive and ordered")
        if not target.startswith(work + "/") or any(
            not member.startswith(target + "/") for member in members
        ):
            raise ValueError("Container must own its canonical child parts")
        if container["unit"] != "stanza" or any(
            units[position] != "prayer-part" for position in positions
        ):
            raise ValueError("Nested stanza requires prayer-part children")
        if occupied.intersection(positions):
            raise ValueError("Overlapping canonical containers are unsupported")
        occupied.update(positions)
        container_targets.add(target)
    source_markers = {part["source"] for part in parts} | {
        part["source_group"] for part in parts
    }
    retired = {
        value
        for value in source_markers
        if value.startswith("urn:x-opensiddur:text:siddur:")
    }
    for value in specification.get("retired_context_prefixes", []):
        if not isinstance(value, str) or not value.startswith(
            "urn:x-opensiddur:text:siddur:"
        ):
            raise ValueError(
                "Retired context prefix must be an explicit structural identity"
            )
        retired.add(value)
    for part in parts:
        if not part["source"].startswith("urn:x-opensiddur:text:siddur:") or (
            part["source_group"] not in retired
            and part["source_group"] != part["target"]
        ):
            raise ValueError("Unreviewed canonical identity replacement")
    if len({part["source"] for part in parts}) != len(parts):
        raise ValueError("Duplicate source part binding")
    changed = {}

    def document(record):
        path = _path(record["path"])
        if path not in originals:
            raise ValueError("Stale factoring document: " + str(path))
        return path, changed.setdefault(path, deepcopy(originals[path]))

    receipts = []
    providers = specification["providers"]
    if not providers or set(providers) != set(specification["callers"]):
        raise ValueError("Every source language requires its reviewed caller")
    for language, record in providers.items():
        provider_path, provider = document(record)
        if provider.get("{http://www.w3.org/XML/1998/namespace}lang") != language:
            raise ValueError("Provider language does not match its reviewed binding")
        project = provider_path.parent.name
        # Newly exposed child identities must not be provided elsewhere, or at
        # a second location in this document.
        for path, root in originals.items():
            if path.parent.name != project:
                continue
            for node in root.iter():
                named = set((node.get("corresp") or "").split()) & (
                    set(targets) | container_targets
                )
                if node.tag == T + "idno" and node.get("type") == "urn":
                    named |= {(node.text or "").split("@", 1)[0]} & (
                        set(targets) | container_targets
                    )
                if named and not (
                    path == provider_path
                    and node.tag == T + "milestone"
                    and node.get("unit") == specification["unit"]
                    and all(
                        any(part["source_group"] == target for part in parts)
                        for target in named
                    )
                ):
                    raise ValueError("Canonical part already has a provider")
        roots = provider.xpath(
            ".//tei:body//tei:div[@corresp=$work]", namespaces=NS, work=work
        )
        if len(roots) != 1:
            raise ValueError("Factoring requires one whole-work provider")
        whole = roots[0]
        whole_order = list(whole.iter())
        caller_path, caller = document(specification["callers"][language])
        if caller.get("{http://www.w3.org/XML/1998/namespace}lang") != language:
            raise ValueError("Caller language does not match its reviewed binding")
        used_blocks = set()
        ordered_blocks = []
        calls = []
        for part in parts:
            groups = whole.xpath(
                ".//tei:milestone[@corresp=$group]",
                namespaces=NS,
                group=part["source_group"],
            )
            if len(groups) != 1 or groups[0].get("unit") != specification["unit"]:
                raise ValueError("Source group binding is missing or ambiguous")
            markers = whole.xpath(
                ".//tei:milestone[@corresp=$source]",
                namespaces=NS,
                source=part["source"],
            )
            if len(markers) != 1 or markers[0].getparent().tag not in BLOCKS:
                raise ValueError("Source part is not one bounded coherent block")
            marker = markers[0]
            block = marker.getparent()
            group = groups[0]
            active_groups = [
                node
                for node in whole_order[: whole_order.index(marker)]
                if node.tag == T + "milestone" and node.get("unit") == group.get("unit")
            ]
            if not active_groups or active_groups[-1] is not group:
                raise ValueError("Source group closes before its own part")
            if group.getparent() is block:
                if block.index(group) >= block.index(marker):
                    raise ValueError("Source group must precede its own part")
            elif (
                group.getparent() is not block.getparent()
                or group.getnext() is not block
            ):
                raise ValueError("Source group is not adjacent to its own block")
            if block in used_blocks:
                raise ValueError(
                    "Multiple parts require a reviewed within-block contract"
                )
            used_blocks.add(block)
            ordered_blocks.append(block)
            other_parts = block.xpath(
                ".//tei:milestone[@unit=$unit][@corresp]",
                namespaces=NS,
                unit=marker.get("unit"),
            )
            if other_parts != [marker]:
                raise ValueError("Part boundary cuts through its source block")
            block_order = list(block.iter())
            terminators = [
                node
                for node in block_order[block_order.index(marker) + 1 :]
                if node.tag == T + "milestone"
                and node.get("unit") in {marker.get("unit"), group.get("unit")}
                and node.get("corresp") is None
            ]
            if any(_content_follows(end, block) for end in terminators):
                raise ValueError("Source words follow the part terminator")
            if (block.text or "").strip() or any(
                node.tag != T + "milestone"
                or node.get("unit") not in {marker.get("unit"), group.get("unit")}
                or (node.tail or "").strip()
                for node in list(block)[: block.index(marker)]
            ):
                raise ValueError("Part starts after source words or contextual content")
            if block.xpath(
                ".//tei:note[@type='instruction' or @type='description']|.//j:declare|.//j:conditional",
                namespaces=NS,
            ):
                raise ValueError(
                    "Contextual content requires explicit occurrence relocation"
                )
            old_target = part["source"] + "@" + project
            matches = caller.xpath(
                ".//j:transclude[@target=$target]", namespaces=NS, target=old_target
            )
            if len(matches) != 1:
                raise ValueError(
                    "Part requires exactly one reviewed documentary occurrence"
                )
            call = matches[0]
            envelope, transparent = call, []
            while (
                envelope.getparent() is not None
                and envelope.getparent().tag == T + "seg"
            ):
                segment = envelope.getparent()
                if (
                    segment.attrib
                    or list(segment) != [envelope]
                    or (segment.text or "").strip()
                    or (envelope.tail or "").strip()
                ):
                    raise ValueError("Caller segment has meaningful inline semantics")
                transparent.append(segment)
                envelope = segment
            wrapper = envelope.getparent()
            if wrapper is None:
                raise ValueError("Caller requires a containing service structure")
            if call.get("type", "external") not in (
                "external",
                "flow",
            ) or call.get("targetEnd"):
                raise ValueError(
                    "Caller wrapper requires an explicit preserved structure"
                )
            if wrapper.tag in BLOCKS:
                allowed = {T + name for name in ("note", "pb", "milestone")} | {
                    JT + name
                    for name in (
                        "conditional",
                        "endConditional",
                        "declare",
                        "endDeclare",
                    )
                }
                if (
                    wrapper.attrib
                    or (wrapper.text or "").strip()
                    or any(
                        (node is not envelope and node.tag not in allowed)
                        or (node.tail or "").strip()
                        for node in wrapper
                    )
                ):
                    raise ValueError("Caller block contains unreviewed literal content")
            elif wrapper.tag not in {T + name for name in ("div", "lg", "body")}:
                raise ValueError("Unsupported direct caller structure")
            calls.append((call, wrapper, part, transparent))
        # The reviewed parts account for every source block of this work.
        all_blocks = {node for node in whole.iter() if node.tag in BLOCKS}
        if all_blocks != used_blocks:
            raise ValueError("Reviewed parts do not cover the complete work")
        if ordered_blocks != [node for node in whole.iter() if node in used_blocks]:
            raise ValueError("Reviewed part sequence differs from the source order")
        if whole.xpath(
            ".//j:declare|.//j:conditional|.//tei:note[@type='instruction' or @type='description']",
            namespaces=NS,
        ):
            raise ValueError("Provider context needs explicit occurrence relocation")
        first_block_position = min(whole_order.index(block) for block in used_blocks)
        for node in whole.iter():
            in_block = any(
                parent in used_blocks for parent in (node, *node.iterancestors())
            )
            if (
                not in_block
                and isinstance(node.tag, str)
                and (
                    node.tag not in {T + "div", T + "lg", T + "milestone", T + "pb"}
                    or (
                        node.tag == T + "pb"
                        and whole_order.index(node) > first_block_position
                    )
                )
            ):
                raise ValueError(
                    "Content outside blocks requires explicit part ownership"
                )
            spans = [(node.getparent(), node.tail)]
            if isinstance(node.tag, str):
                spans.insert(0, (node, node.text))
            for owner, text in spans:
                ancestors = [] if owner is None else [owner, *owner.iterancestors()]
                if (
                    text
                    and text.strip()
                    and not any(
                        parent in used_blocks or parent.tag == T + "note"
                        for parent in ancestors
                    )
                ):
                    raise ValueError("Source words lie outside the reviewed blocks")
        group_markers = list(whole.iter(T + "milestone"))
        source_units = {
            node.get("unit")
            for node in group_markers
            if node.get("corresp") in source_markers
        }
        for node in group_markers:
            if node.get("unit") in source_units:
                if node.get("corresp") not in source_markers | {None}:
                    raise ValueError("Unreviewed reference sequence in provider")
                _drop(node)
        scaffolding = []
        if specification.get("unwrap_prayer_scaffolding", False):
            scaffolding = [
                node
                for node in whole.iter(T + "seg")
                if dict(node.attrib) == {"type": "prayer"}
            ]
            for node in reversed(scaffolding):
                _unwrap(node)
        for block, part in zip(ordered_blocks, parts, strict=True):
            parent = block.getparent()
            unit = part.get("unit", specification["unit"])
            start = etree.Element(T + "milestone", unit=unit, corresp=part["target"])
            end = etree.Element(T + "milestone", unit=unit)
            parent.insert(parent.index(block), start)
            parent.insert(parent.index(block) + 1, end)
        for container in containers:
            first, last = (
                ordered_blocks[targets.index(container["members"][index])]
                for index in (0, -1)
            )
            parent = first.getparent()
            if last.getparent() is not parent:
                raise ValueError("Canonical container crosses source block parents")
            # Include the child's own boundary markers in the parent range.
            parent.insert(
                parent.index(first.getprevious()),
                etree.Element(
                    T + "milestone", unit=container["unit"], corresp=container["target"]
                ),
            )
            parent.insert(
                parent.index(last.getnext()) + 1,
                etree.Element(T + "milestone", unit=container["unit"]),
            )
        for call, wrapper, part, transparent in calls:
            call.set("target", part["target"] + "@" + project)
            for segment in transparent:
                _unwrap(segment)
            if wrapper.tag not in BLOCKS:
                continue
            if wrapper.tag == T + "l" and preserve_rows:
                # Documentary verse rows may order calls without containing
                # literal prayer words. Their lg/l structure still determines
                # verse layout in single-language output; canonical identities
                # and the transcluded source blocks remain independent of it.
                continue
            parent = _unwrap(wrapper)
            # An lg containing only transclusion placeholders has no literal
            # verse lines. The transcluded source supplies its own verse block.
            if parent.tag == T + "lg" and not any(
                node.tag in {T + "l", T + "lg"} for node in parent
            ):
                if parent.attrib:
                    raise ValueError(
                        "Verse wrapper attributes require explicit relocation"
                    )
                parent.tag = T + "div"
        body = provider.find(".//" + T + "body")
        if any(
            value.startswith("urn:x-opensiddur:text:siddur:")
            for node in body.iter()
            for value in (node.get("corresp") or "").split()
        ):
            raise ValueError("Unmapped structural identity remains in the provider")
        receipts.append(
            {
                "language": language,
                "provider": str(provider_path),
                "caller": str(caller_path),
                "parts": len(parts),
                "removed_scaffolding_segments": len(scaffolding),
                "preserved_caller_verse_rows": sum(
                    preserve_rows and wrapper.tag == T + "l"
                    for _, wrapper, _, _ in calls
                ),
            }
        )
    # Definitions and callers must agree across the entire supplied corpus.
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {"work": work, "witnesses": receipts}


def _marked_spoken_signature(root, identity, ignored_anchors=()):
    """Keep the recitation comparison independent of a moved caption guard."""
    controls = {JT + "conditional", JT + "endConditional"}
    return _composition_signature(
        (kind, node, value)
        for kind, node, value in _mapped_events(root, identity)
        if (kind == "tail" or node.tag not in controls)
        and not any(ancestor.tag in controls for ancestor in node.iterancestors())
        and (
            kind == "tail"
            or node.tag != T + "anchor"
            or node.get("{http://www.w3.org/XML/1998/namespace}id")
            not in ignored_anchors
        )
    )


def _marked_caption_nodes(guard, expected, provider, caller):
    """Validate one exact source caption and its complete local condition."""
    from opensiddur.importer.scan.amendments import caption_key

    xml_id = "{http://www.w3.org/XML/1998/namespace}id"
    nodes = []
    for tag in (JT + "conditional", T + "note", JT + "endConditional"):
        if guard is None or guard.tag != tag:
            raise ValueError("Guarded caption differs from its source binding")
        nodes.append(guard)
        guard = guard.getnext()
    start, note, end = nodes
    if any((node.tail or "").strip() for node in nodes):
        raise ValueError("Caption relocation would move prayer words")
    if (
        note.get("type") != "description"
        or not isinstance(expected, dict)
        or not expected.get("role", "").startswith("urn:x-opensiddur:instruction:role/")
        or note.get("corresp") != expected["role"]
        or caption_key("".join(note.itertext())) != expected.get("caption")
        or any(key in note.attrib for key in (xml_id, "target", "targetEnd"))
        or note.xpath(
            ".//tei:ref|.//tei:ptr|.//tei:anchor|.//j:transclude|.//*[@xml:id]",
            namespaces=NS,
        )
    ):
        raise ValueError("Caption relocation requires a local speaker label")
    identifier = start.get(xml_id)
    if not identifier or end.get("target") != "#" + identifier:
        raise ValueError("Caption guard does not close its own scope")
    if caller.xpath("//*[@xml:id=$id]", namespaces=NS, id=identifier):
        raise ValueError("Caption ID already exists in the caller")
    if any(
        "#" + identifier in value.split()
        for node in provider.iter()
        if node is not end
        for value in node.attrib.values()
    ):
        raise ValueError("Moved caption has an unreviewed local reference")
    return nodes


def factor_marked_spans(documents, specification):
    """Factor reviewed whole stanzas and their already marked internal parts.

    Unlike ``factor_whole_blocks``, this contract keeps continuous source
    paragraphs intact. Every group occupies one complete p/ab/l; an internal
    part must already start at a direct child milestone. Only explicitly bound
    guarded captions may move to their corresponding service occurrence.
    The canonical targets are supplied for complete, independently identified
    stanzas and their authored parts. This helper never infers a boundary from a
    documentary row or a role change.
    """
    documents = list(documents)
    originals = {Path(path): root for path, root in documents}
    if len(originals) != len(documents):
        raise ValueError("Duplicate factoring document path")
    work = specification["work"]
    _identity(work)
    groups = specification["groups"]
    parts = [part for group in groups for part in group["parts"]]
    sources = [part["source"] for part in parts]
    targets = [part["target"] for part in parts]
    parents = [group["target"] for group in groups]
    if not groups or len(set(sources)) != len(sources):
        raise ValueError("Marked factoring requires distinct source parts")
    if len(set(parents)) != len(parents) or len(set(targets)) != len(targets):
        raise ValueError("Marked factoring requires distinct canonical parts")
    for group in groups:
        _identity(group["target"])
        if not group["target"].startswith(work + "/"):
            raise ValueError("Canonical stanza lies outside its work")
        if not group["parts"]:
            raise ValueError(
                "Marked contract requires a complete stanza or authored children"
            )
        for part in group["parts"]:
            _identity(part["target"])
            if part["target"] in set(parents) and part["target"] != group["target"]:
                raise ValueError("A canonical child cannot duplicate another stanza")
            _identity(part["source"], namespaces=("siddur",))
            if len(group["parts"]) == 1:
                if part["target"] != group["target"]:
                    raise ValueError("A complete stanza must reuse its parent identity")
            elif not part["target"].startswith(group["target"] + "/"):
                raise ValueError("Internal part must belong to its stanza")
    if not specification["providers"] or set(specification["providers"]) != set(
        specification["callers"]
    ):
        raise ValueError("Every source language requires its reviewed caller")
    changed, receipts = {}, []

    def document(record, language):
        path = _path(record["path"])
        if path not in originals:
            raise ValueError("Stale factoring document: " + str(path))
        root = changed.setdefault(path, deepcopy(originals[path]))
        if root.get("{http://www.w3.org/XML/1998/namespace}lang") != language:
            raise ValueError("Factoring language differs from its reviewed binding")
        return path, root

    retired = set(sources)
    for language, record in specification["providers"].items():
        path, provider = document(record, language)
        caller_path, caller = document(specification["callers"][language], language)
        if path == caller_path or path.parent != caller_path.parent:
            raise ValueError("Provider and service require distinct same-project files")
        project = path.parent.name
        caller_record = specification["callers"][language]
        if "remove_alignment" in caller_record:
            retired.update(
                _remove_reviewed_alignment(
                    caller,
                    caller_record["remove_alignment"],
                    [part["source"] + "@" + project for part in parts],
                )
            )
        roots = provider.xpath(
            ".//tei:body//tei:div[@corresp=$work]", namespaces=NS, work=work
        )
        if len(roots) != 1:
            raise ValueError("Marked factoring requires one whole-work provider")
        whole = roots[0]
        whole_order = list(whole.iter())
        existing_parts = whole.xpath(".//*[@corresp]", namespaces=NS)
        if any(
            node.get("corresp") in set(targets) - set(parents)
            for node in existing_parts
        ):
            raise ValueError("Canonical child already has a provider")
        if any(
            set((node.get("corresp") or "").split()) & set(parents)
            and (
                node.tag != T + "milestone"
                or node.get("unit") != "stanza"
                or node.get("corresp") not in parents
            )
            for node in existing_parts
        ):
            raise ValueError("Canonical stanza has a competing definition")
        for other_path, other in originals.items():
            if other_path == path or other_path.parent != path.parent:
                continue
            if any(
                set((node.get("corresp") or "").split())
                & (set(targets) | set(parents) | {work})
                for node in other.iter()
            ):
                raise ValueError("Canonical part already has another provider")
            if any(
                (node.text or "").split("@", 1)[0]
                in set(targets) | set(parents) | {work}
                for node in other.iter(T + "idno")
                if node.get("type") == "urn"
            ):
                raise ValueError("Canonical work already has another publication")
        # The sole printing wrapper is metadata, not a second provider of words.
        old_printing = record["printing_identity"]
        _identity(old_printing, namespaces=("siddur",))
        wrapper = whole.getparent()
        if (
            wrapper is None
            or wrapper.tag != T + "div"
            or wrapper.get("corresp") != old_printing
        ):
            raise ValueError("Unexpected printing wrapper")
        publication = provider.xpath(
            ".//tei:publicationStmt/tei:idno[@type='urn']", namespaces=NS
        )
        if len(publication) != 1 or publication[0].text != old_printing + "@" + project:
            raise ValueError("Unexpected printing publication identity")
        del wrapper.attrib["corresp"]
        publication[0].text = work + "@" + project
        retired.add(old_printing)
        body = provider.find(".//" + T + "body")
        for node in body.iter():
            inside = node is whole or whole in node.iterancestors()
            parent = node.getparent()
            tail_inside = parent is whole or (
                parent is not None and whole in parent.iterancestors()
            )
            if (not inside and (node.text or "").strip()) or (
                not tail_inside and (node.tail or "").strip()
            ):
                raise ValueError(
                    "Publication has source words outside the canonical work"
                )
        blocks = whole.xpath(".//tei:p|.//tei:ab|.//tei:l", namespaces=NS)
        if len(blocks) != len(groups):
            raise ValueError("Marked groups must cover every complete source block")
        moves, calls, rewritten_scopes = [], [], {}
        for group, block in zip(groups, blocks, strict=True):
            stanza = group.get("source_stanza", group["target"])
            group_markers = whole.xpath(
                ".//tei:milestone[@unit='stanza'][@corresp=$target]",
                namespaces=NS,
                target=stanza,
            )
            if len(group_markers) != 1:
                raise ValueError("Missing or repeated canonical stanza")
            group_marker = group_markers[0]
            if not (
                (group_marker.getparent() is block)
                or (
                    group_marker.getparent() is block.getparent()
                    and group_marker.getnext() is block
                )
            ):
                raise ValueError("Stanza marker is not adjacent to its complete block")
            if stanza != group["target"]:
                _identity(stanza, namespaces=("siddur",))
                if set(group_marker.attrib) != {"unit", "corresp"}:
                    raise ValueError(
                        "Superseded stanza requires its original structural marker"
                    )
                if stanza in retired:
                    raise ValueError(
                        "Superseded stanza cannot also name a recitation part"
                    )
                group_marker.set("corresp", group["target"])
                rewritten_scopes[stanza] = group["target"]
                rewritten_scopes.update(
                    (part["source"], part["target"]) for part in group["parts"]
                )
            markers = block.xpath(
                "./tei:milestone[@unit='prayer-part'][@corresp]", namespaces=NS
            )
            if [node.get("corresp") for node in markers] != [
                part["source"] for part in group["parts"]
            ]:
                raise ValueError("Internal boundaries differ from reviewed parts")
            for marker in markers:
                active_groups = [
                    node
                    for node in whole_order[: whole_order.index(marker)]
                    if node.tag == T + "milestone" and node.get("unit") == "stanza"
                ]
                if not active_groups or active_groups[-1] is not group_marker:
                    raise ValueError("Stanza scope closes before its own part")
            for end in block.xpath(
                ".//tei:milestone[@unit='prayer-part' or @unit='stanza'][not(@corresp)]",
                namespaces=NS,
            ):
                if whole_order.index(end) > whole_order.index(
                    markers[0]
                ) and _content_follows(end, block):
                    raise ValueError("Source words follow a marked part terminator")
            preamble = list(block)[: block.index(markers[0])]
            if (block.text or "").strip() or any(
                node.tag != T + "milestone"
                or node.get("unit") != "stanza"
                or (node.tail or "").strip()
                for node in preamble
            ):
                raise ValueError("Words or context precede the first source part")
            for marker, part in zip(markers, group["parts"], strict=True):
                if set(marker.attrib) != {"unit", "corresp"} or len(marker):
                    raise ValueError(
                        "Part marker carries unreviewed identity or semantics"
                    )
                if not _marked_part_has_words(marker, block):
                    raise ValueError("A canonical part cannot contain only metadata")
                matches = caller.xpath(
                    ".//j:transclude[@target=$target]",
                    namespaces=NS,
                    target=part["source"] + "@" + project,
                )
                if len(matches) != 1:
                    raise ValueError("Part requires exactly one service occurrence")
                call = matches[0]
                if call.get("type", "external") not in (
                    "external",
                    "flow",
                ) or call.get("targetEnd"):
                    raise ValueError("Marked parts require complete external calls")
                if call.getparent().tag not in BLOCKS:
                    raise ValueError("Marked caller must preserve its original row")
                row = call.getparent()
                allowed = {T + name for name in ("note", "pb", "milestone")} | {
                    JT + name
                    for name in (
                        "conditional",
                        "endConditional",
                        "declare",
                        "endDeclare",
                    )
                }
                if (row.text or "").strip() or any(
                    (node is not call and node.tag not in allowed)
                    or (node.tail or "").strip()
                    for node in row
                ):
                    raise ValueError("Caller row contains unreviewed literal words")
                call.set("target", part["target"] + "@" + project)
                calls.append(call)
                expected_prefix = record.get("caption_prefixes", {}).get(part["source"])
                if expected_prefix is not None:
                    if (marker.tail or "").strip():
                        raise ValueError("Source words precede the guarded caption")
                    moves.append(
                        (
                            call,
                            _marked_caption_nodes(
                                marker.getnext(), expected_prefix, provider, caller
                            ),
                        )
                    )
                interior = record.get("interior_captions", {}).get(part["source"], [])
                if (
                    interior
                    and caller_record.get("attach_captions_to_calls") is not True
                ):
                    raise ValueError("Interior captions require anchored call notes")
                for binding in interior:
                    scope = _mapped_events(provider, part["source"])
                    matches = [
                        node
                        for kind, node, _ in scope
                        if kind == "open"
                        and node.tag == JT + "conditional"
                        and node.get("{http://www.w3.org/XML/1998/namespace}id")
                        == binding["guard_id"]
                    ]
                    if len(matches) != 1 or matches[0].getparent() is not block:
                        raise ValueError(
                            "Interior caption is outside its bound source part"
                        )
                    if any(matches[0] in prefix for _, prefix in moves):
                        raise ValueError("Caption is already bound to a call")
                    moves.append(
                        (
                            call,
                            _marked_caption_nodes(
                                matches[0], binding, provider, caller
                            ),
                        )
                    )
                if len(group["parts"]) == 1:
                    _drop(marker)
                else:
                    marker.set("corresp", part["target"])
            # End each child before the next whole stanza. Parent markers stay
            # separate, so the two children never truncate their enclosing unit.
            if len(group["parts"]) > 1:
                for old_end in block.xpath(
                    ".//tei:milestone[@unit='prayer-part'][not(@corresp)]",
                    namespaces=NS,
                ):
                    if dict(old_end.attrib) != {"unit": "prayer-part"} or len(old_end):
                        raise ValueError("Old part terminator has unreviewed semantics")
                    _drop(old_end)
                parent = block.getparent()
                parent.insert(
                    parent.index(block) + 1,
                    etree.Element(T + "milestone", unit="prayer-part"),
                )
        caption_anchors = set()
        call_annotations = {}
        for call, prefix in moves:
            attached = caller_record.get("attach_captions_to_calls") is True
            if attached:
                xml_id = "{http://www.w3.org/XML/1998/namespace}id"
                guard, note, _ = prefix
                identity = guard.get(xml_id)
                if (
                    set(guard.attrib) != {xml_id}
                    or (guard.text or "").strip()
                    or not len(guard)
                    or (
                        call not in call_annotations
                        and call.find(T + "standOff") is not None
                    )
                ):
                    raise ValueError("Cannot attach this caption guard to the call")
                anchor = etree.Element(T + "anchor", {xml_id: identity})
                guard.addprevious(anchor)
                caption_anchors.add(identity)
                local = deepcopy(note)
                local.tail = None
                local.set("target", f"/{project}/{path.stem}#{identity}")
                leading, local.text = local.text, None
                condition = etree.Element(JT + "condition")
                condition.extend(deepcopy(child) for child in guard)
                condition.tail = leading
                local.insert(0, condition)
                if call not in call_annotations:
                    call_annotations[call] = etree.SubElement(
                        call, T + "standOff", type="notes"
                    )
                call_annotations[call].append(local)
            for node in prefix:
                # Whitespace belongs to its original text position. Leave that
                # tail there, and move the entire guarded caption's elements.
                tail, node.tail = node.tail, None
                previous, parent = node.getprevious(), node.getparent()
                parent.remove(node)
                if previous is None:
                    parent.text = (parent.text or "") + (tail or "")
                else:
                    previous.tail = (previous.tail or "") + (tail or "")
                if not attached:
                    call.addprevious(node)
        if whole.xpath(
            ".//j:conditional|.//j:declare|.//tei:note[@type='description' or @type='instruction']",
            namespaces=NS,
        ):
            raise ValueError("Unreviewed contextual content remains in pure provider")
        expected_caption_keys = set(record.get("caption_prefixes", {})) | set(
            record.get("interior_captions", {})
        )
        if not expected_caption_keys <= set(sources):
            raise ValueError("Caption binding does not name a reviewed part")
        unmap = record.get("unmap_quotation_contexts", [])
        if len(unmap) != len(set(unmap)):
            raise ValueError("Duplicate quotation-context binding")
        for identity in unmap:
            matches = whole.xpath(
                ".//tei:milestone[@corresp=$identity]", namespaces=NS, identity=identity
            )
            if len(matches) != 1 or matches[0].get("unit") not in {"chapter", "verse"}:
                raise ValueError("Quotation context is not one chapter/verse milestone")
            del matches[0].attrib["corresp"]
            retired.add(identity)
        for binding in specification["callers"][language].get("annotation_targets", []):
            matches = caller.xpath(
                ".//tei:standOff/tei:note[@target=$old]",
                namespaces=NS,
                old=binding["before"],
            )
            if len(matches) != 1:
                raise ValueError("Annotation differs from its reviewed binding")
            if binding["after"] not in {target + "@" + project for target in targets}:
                raise ValueError("Annotation must retain a reviewed part attachment")
            matches[0].set("target", binding["after"])
        if any(
            token.startswith("urn:x-opensiddur:text:siddur:")
            for node in whole.iter()
            for token in (node.get("corresp") or "").split()
        ):
            raise ValueError("Unmapped structural text remains in provider")
        for original, target in rewritten_scopes.items():
            if _marked_spoken_signature(
                originals[path], original
            ) != _marked_spoken_signature(provider, target, caption_anchors):
                raise ValueError(
                    f"Marked factoring changes the selected source scope of {target}"
                )
        receipts.append(
            {
                "language": language,
                "groups": len(groups),
                "parts": len(calls),
                "moved_captions": len(moves),
            }
        )
    retired.update(
        group["source_stanza"]
        for group in groups
        if "source_stanza" in group and group["source_stanza"] != group["target"]
    )
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {"work": work, "witnesses": receipts}
