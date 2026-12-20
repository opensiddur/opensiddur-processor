"""Factor complete Scripture witnesses without inventing verse paragraphs.

Current corpus references establish canonical extent. Source wording, paragraph
structure, page boundaries and intrinsic notes come only from the edition.
"""

import re
from copy import deepcopy

from lxml import etree

from opensiddur.common.subverse import VERSE_PARTS
from opensiddur.exporter.refdb import find_end_of_mapping, milestone_terminates
from opensiddur.exporter.urn import split_project, split_range
from opensiddur.importer.scan.authoring import feature_structures
from opensiddur.importer.scan.selectors import SourceSelectors

from .factoring import (
    JT,
    NS,
    T,
    _check_retired_references,
    _composition_signature,
    _drop,
    _mapped_events,
    _path,
    _xml_events,
)

X = "{http://www.w3.org/XML/1998/namespace}"
BIBLE = "urn:x-opensiddur:text:bible:"
SID = "urn:x-opensiddur:text:siddur:"
_LOCAL_SUFFIX = re.compile(r"(?:/[a-z0-9][a-z0-9_]*)+\Z")
_BIBLE = re.compile(
    r"urn:x-opensiddur:text:bible:([a-z][a-z0-9_]*)(/[1-9][0-9]*){0,2}\Z"
)


def _page_of(node):
    """A page break's page, whether it begins the page or restates it."""
    return {name: value for name, value in node.attrib.items() if name != "type"}


def _plain_page(node, *, exact=False):
    """Whether a page break has only an edition, scan and number, whether it
    begins its page or restates it (``@type="context"``)."""
    names = set(node.attrib) - {"type"}
    if node.get("type") not in (None, "context"):
        return False
    return names == {"ed", "facs", "n"} if exact else names <= {"ed", "facs", "n"}


def _bible(value):
    if not isinstance(value, str) or not _BIBLE.fullmatch(value):
        raise ValueError("Scripture identity must be a plain canonical Bible URN")
    return value[len(BIBLE) :].split("/")


def add_aligned_verse_parts(documents, records):
    """Expose registered clauses in exact, edition-specific source scopes."""
    roots = dict(documents)
    prepared, paths, count = [], set(), 0

    def word_fields(events):
        return [
            (kind, node)
            for kind, node, value in events
            if kind in {"text", "tail"} and value.strip()
        ]

    for record in records:
        path = record["path"]
        if path in paths or path not in roots:
            raise ValueError("Duplicate or absent verse-part source document")
        paths.add(path)
        original = roots[path]
        probe = deepcopy(original)
        verse = record["verse"]
        components = _bible(verse)
        if len(components) != 3:
            raise ValueError("Verse-part alignment requires a complete canonical verse")
        book, chapter, number = components
        names = [
            name for name, _ in VERSE_PARTS.get((book, int(chapter), int(number)), ())
        ]
        parts = record["parts"]
        if not names or names != [part["name"] for part in parts]:
            raise ValueError(
                "Verse-part alignment must follow its complete declared clause sequence"
            )
        before = _mapped_events(probe, verse)
        original_nodes = {node for _, node, _ in before}
        markers = set()
        selectors = SourceSelectors(probe)
        blocks, signatures = set(), []
        for part in parts:
            element = selectors.select(part)
            block = element.getparent()
            words = " ".join("".join(element.itertext()).split())
            if (
                element.tag != T + "seg"
                or block is None
                or block.tag not in {T + "p", T + "ab", T + "l"}
                or block in blocks
                or not part["incipit"]
                or not (
                    words == part["incipit"] or words.startswith(part["incipit"] + " ")
                )
            ):
                raise ValueError("Aligned verse clause differs from its bound source")
            blocks.add(block)
            target = verse + "/" + part["name"]
            if probe.xpath(".//*[@corresp=$identity]", identity=target):
                raise ValueError("Verse clause already has a correspondence")
            position = block.index(element)
            while position and block[position - 1].tag == T + "pb":
                position -= 1
            marker = etree.Element(
                T + "milestone", unit="verse-part", n=part["name"], corresp=target
            )
            block.insert(position, marker)
            markers.add(marker)
            leading_page = marker.getnext() is not element
            preceding = [
                node
                for node in element.xpath("preceding::tei:pb", namespaces=NS)
                if node in original_nodes and node.get("facs")
            ]
            if not leading_page and preceding and not part.get("resume_facs"):
                raise ValueError(
                    "Verse clause continuation requires its verified source page"
                )
            if resume := part.get("resume_facs"):
                # A standalone clause needs the source page even where the
                # complete verse has already displayed that page's link.
                if leading_page:
                    raise ValueError("Verse clause already has a source page marker")
                if (
                    not preceding
                    or preceding[-1].get("facs") != resume
                    or not _plain_page(preceding[-1])
                ):
                    raise ValueError(
                        "Verse clause continuation differs from the reviewed source page"
                    )
                page = etree.Element(T + "pb", attrib=dict(preceding[-1].attrib))
                # It restates the page: a page indicator, not a page start.
                page.set("type", "context")
                marker.addnext(page)
                markers.add(page)
            signatures.append((target, words))
        closer = etree.Element(T + "milestone", unit="verse-part")
        element.addnext(closer)
        markers.add(closer)
        assigned = []
        for target, expected in signatures:
            events = _mapped_events(probe, target)
            if _composition_signature(events)[0] != expected or any(
                node not in original_nodes and node not in markers
                for _, node, _ in events
            ):
                raise ValueError("Aligned verse clause does not select its exact words")
            assigned.extend(word_fields(events))
        if assigned != word_fields(before) or _composition_signature(
            before
        ) != _composition_signature(_mapped_events(probe, verse)):
            raise ValueError(
                "Aligned verse clauses do not cover the original verse in order"
            )
        prepared.append((original, probe))
        count += len(parts)
    for original, probe in prepared:
        original[:] = list(probe)
    return count


def _one(root, expression, **variables):
    nodes = root.xpath(expression, namespaces=NS, **variables)
    if len(nodes) != 1:
        raise ValueError("Scripture binding must resolve uniquely: " + expression)
    return nodes[0]


def _body(root):
    return _one(root, "./tei:text/tei:body")


def _verses(root, expected, *, inline=False, adjacent=False):
    markers = root.xpath(
        "./tei:text/tei:body//tei:milestone[@unit='verse'][@corresp]", namespaces=NS
    )
    if [n.get("corresp") for n in markers] != expected:
        raise ValueError(
            "Scripture verses must match the complete canonical extent in order"
        )
    ranges = []
    for position, start in enumerate(markers):
        following = [
            n
            for n in start.itersiblings()
            if n.tag == T + "milestone" and n.get("unit") == "verse"
        ]
        if not following or (
            following[0].get("corresp")
            and not (
                adjacent
                and position + 1 < len(markers)
                and following[0] is markers[position + 1]
            )
        ):
            raise ValueError("A Scripture verse needs an explicit same-block closer")
        end = following[0]
        container = start.getparent()
        if container.tag not in {T + "p", T + "ab", T + "l"} and not (
            inline and container.tag == T + "seg" and not container.attrib
        ):
            raise ValueError("Scripture verse boundaries must be in a source block")
        parent = start.getparent()
        payload = list(parent)[parent.index(start) + 1 : parent.index(end)]
        ranges.append((start, end, payload))
    return ranges


def _extent(originals, spec):
    work = spec["work"]
    components = _bible(work)
    kind = spec["extent"]["kind"]
    if (kind, len(components)) not in {("book", 1), ("chapter", 2)}:
        raise ValueError("Scripture work and declared extent kind disagree")
    book = BIBLE + components[0]
    reference = originals[_path(spec["extent"]["reference_path"])]
    if not reference.xpath(".//*[@corresp=$book]", book=book):
        raise ValueError("Canonical extent reference does not identify this Bible book")
    actual = []
    for node in reference.iter(T + "milestone"):
        value = node.get("corresp", "")
        if node.get("unit") != "verse" or not value.startswith(book + "/"):
            continue
        parts = _bible(value)
        if len(parts) == 3 and (kind == "book" or parts[:2] == components):
            actual.append(value)
    chapters = spec["extent"]["chapters"]
    expected = [verse for chapter in chapters for verse in chapter["verses"]]
    if not expected or actual != expected or len(set(actual)) != len(actual):
        raise ValueError(
            "Declared Scripture extent differs from the live canonical reference"
        )
    for chapter in chapters:
        parts = _bible(chapter["target"])
        if len(parts) != 2 or parts[0] != components[0]:
            raise ValueError("Chapter is outside the declared Scripture book")
        if chapter["verses"] != [
            chapter["target"] + "/" + str(i)
            for i in range(1, len(chapter["verses"]) + 1)
        ]:
            raise ValueError(
                "Canonical chapter must contain its full contiguous verse sequence"
            )
    return expected, chapters


def _publication(root, expected, replacement):
    node = _one(
        root, "./tei:teiHeader/tei:fileDesc/tei:publicationStmt/tei:idno[@type='urn']"
    )
    if node.text != expected:
        raise ValueError("Unexpected Scripture publication identity")
    node.text = replacement


def _note(root, binding):
    node = SourceSelectors(root).select({"xpath": binding["xpath"]})
    if node.tag != T + "note" or node.get("target") != binding["target"]:
        raise ValueError("Scripture note binding has changed its type or target")
    return node


def _anchor(root, target):
    if not target.startswith("#") or " " in target:
        raise ValueError("Scripture note requires one local anchor")
    node = _one(root, ".//*[@xml:id=$id]", id=target[1:])
    if node.tag != T + "anchor":
        raise ValueError("Scripture note target is not an anchor")
    return node


def _note_payload(note):
    node = deepcopy(note)
    node.attrib.pop("target", None)
    node.attrib.pop("targetEnd", None)
    node.tail = None
    return etree.tostring(node, method="c14n")


def _chapter_markers(provider, ranges, chapters, *, mapped_division=False):
    pairs = []
    for start, end, _ in ranges:
        preceding = [
            n
            for n in start.itersiblings(preceding=True)
            if n.tag == T + "milestone" and n.get("unit") == "chapter"
        ]
        following = [
            n
            for n in end.itersiblings()
            if n.tag == T + "milestone" and n.get("unit") == "chapter"
        ]
        if (
            not preceding
            or not preceding[0].get("corresp")
            or not following
            or following[0].get("corresp")
        ):
            raise ValueError(
                "Scripture verse needs its original local chapter marker pair"
            )
        pairs.append((preceding[0], following[0]))
    all_markers = list(_body(provider).iter(T + "milestone"))
    actual = {n for n in all_markers if n.get("unit") == "chapter"}
    if actual != {n for pair in pairs for n in pair} or len(actual) != 2 * len(ranges):
        raise ValueError("Unaccounted or overlapping source chapter markers")
    offset = 0
    for chapter in chapters:
        chunk = pairs[offset : offset + len(chapter["verses"])]
        if mapped_division:
            redundant = [marker for pair in chunk for marker in pair]
        else:
            chunk[0][0].set("corresp", chapter["target"])
            redundant = [p[0] for p in chunk[1:]] + [p[1] for p in chunk[:-1]]
        for n in redundant:
            _drop(n)
        offset += len(chunk)


def _source_content(root, old_root, expected, *, chapter_division=None):
    """Reject symbolic content and unrelated scopes, including wordless ones."""
    allowed = {
        T + name
        for name in (
            "body",
            "div",
            "p",
            "ab",
            "l",
            "seg",
            "pb",
            "milestone",
            "anchor",
            "choice",
            "sic",
            "corr",
        )
    } | {JT + name for name in ("divineName", "read", "written")}
    for node in _body(root).iter():
        if node.tag not in allowed:
            raise ValueError("Unsupported content in complete Scripture source")
        if node.get("source"):
            raise ValueError("Complete Scripture cannot absorb a foreign quotation")
        for identity in node.get("corresp", "").split():
            if node is chapter_division:
                continue
            if identity == old_root or identity.startswith(old_root + "/"):
                continue
            if (
                node.tag == T + "milestone"
                and node.get("unit") == "verse"
                and identity in expected
            ):
                continue
            raise ValueError("Foreign semantic scope in complete Scripture source")
        if node.tag == T + "milestone" and node.get("unit") not in {
            "prayer-part",
            "chapter",
            "verse",
        }:
            raise ValueError("Unsupported Scripture reference scope")
    for start, _, payload in _verses(
        root, expected, inline=chapter_division is not None
    ):
        if not _signature(payload, start.tail or "")[0]:
            raise ValueError("Complete Scripture requires literal words in every verse")


def _signature(nodes, leading="", aliases=None):
    """Compare words, inline semantics and page transitions at word offsets."""
    aliases = aliases or {}
    text, events, pages = leading, [], []

    def offset():
        return len(" ".join(text.split()))

    def walk(node):
        nonlocal text
        if node.tag in {T + "pb", T + "milestone"}:
            if len(node) or (node.text or "").strip():
                raise ValueError("Reference marker contains Scripture words")
            if node.tag == T + "pb":
                page = tuple(sorted(node.attrib.items()))
                if not pages or pages[-1][1] != page:
                    pages.append((offset(), page))
        elif node.tag == T + "seg" and not node.attrib:
            text += node.text or ""
            for child in node:
                walk(child)
        elif node.tag in {
            JT + "divineName",
            T + "choice",
            T + "sic",
            T + "corr",
            JT + "read",
            JT + "written",
            T + "anchor",
        }:
            attrs = tuple(
                sorted((k, aliases.get(v, v)) for k, v in node.attrib.items())
            )
            events.append((offset(), "start", node.tag, attrs))
            text += node.text or ""
            for child in node:
                walk(child)
            events.append((offset(), "end", node.tag))
        else:
            raise ValueError("Unsupported inline Scripture content: " + str(node.tag))
        text += node.tail or ""

    for node in nodes:
        walk(node)
    return " ".join(text.split()), events, pages


def _notes(root, bindings):
    selected = [(_note(root, binding), binding) for binding in bindings]
    actual = root.xpath("./tei:standOff//tei:note", namespaces=NS)
    if len(selected) != len(actual) or {n for n, _ in selected} != set(actual):
        raise ValueError("Every Scripture standoff note requires explicit ownership")
    for node, binding in selected:
        if node.get("targetEnd") or binding["owner"] not in {
            "caller",
            "provider",
            "duplicate",
        }:
            raise ValueError("Unsupported Scripture note ownership or range")
        _anchor(root, node.get("target"))
    owned_anchors = {node.get("target")[1:] for node, _ in selected}
    if set(_body(root).xpath(".//tei:anchor/@xml:id", namespaces=NS)) != owned_anchors:
        raise ValueError("Scripture body has an unowned annotation anchor")
    return selected


def _empty_note_groups(root):
    for group in root.xpath("./tei:standOff[@type='notes']", namespaces=NS):
        if not len(group):
            if (group.text or "").strip():
                raise ValueError("Unaccounted literal text in note group")
            _drop(group)


def _tidy_chapter_indentation(root):
    """Remove blank layout lines left by deleted block-only markers or notes."""
    for parent in root.iter(*(T + name for name in ("TEI", "text", "body", "div"))):
        if any(
            ancestor.get(X + "space") == "preserve"
            for ancestor in (parent, *parent.iterancestors())
        ):
            continue
        fields = [(parent, "text"), *((child, "tail") for child in parent)]
        if any((getattr(node, attr) or "").strip(" \t\r\n") for node, attr in fields):
            continue
        for node, attr in fields:
            value = getattr(node, attr)
            if value and value.count("\n") > 1:
                setattr(node, attr, "\n" + value.rsplit("\n", 1)[-1])


def _wordless_rows(node):
    # Only explicit inline instructions may retain literal words in the spine.
    if node.tag == T + "note" and node.get("type") in {"instruction", "description"}:
        return
    if (node.text or "").strip():
        raise ValueError("Documentary Scripture spine retains unowned literal words")
    for child in node:
        _wordless_rows(child)
        if (child.tail or "").strip():
            raise ValueError(
                "Documentary Scripture spine retains unowned literal words"
            )


def _source_occurrence(source, provider, binding, work, project):
    """Keep the reading root, with one call to the complete reusable work."""
    source_notes = _notes(source, binding.get("notes", []))
    provider_notes = _notes(provider, binding.get("notes", []))
    call = etree.Element(
        JT + "transclude", target=work + "@" + project, type="external"
    )
    for node, rule in source_notes:
        if rule["owner"] == "caller":
            if node.get("type") != "citation" or call.get(X + "id"):
                raise ValueError("Only one opening source citation is supported")
            call.set(X + "id", node.get("target")[1:])
        elif rule["owner"] == "provider":
            _drop(node)
        else:
            raise ValueError("Original source note cannot be a duplicate")
    for node, rule in provider_notes:
        if rule["owner"] == "caller":
            _drop(_anchor(provider, node.get("target")))
            _drop(node)
    holder = _one(source, "./tei:text/tei:body/tei:div")
    if holder.xpath(
        ".//tei:note | .//j:conditional | .//j:declare | .//tei:head", namespaces=NS
    ):
        raise ValueError("Source occurrence contains additional structural content")
    for child in list(holder):
        holder.remove(child)
    holder.text = None
    holder.append(call)


def _row_occurrences(
    row, binding, expected, ranges, project, provider_notes, *, flow=False
):
    holder = _one(row, "./tei:text/tei:body/tei:div")
    if holder.get("corresp") != binding["root"]:
        raise ValueError("Unexpected documentary Scripture occurrence root")
    records = binding["verses"]
    if [item["target"] for item in records] != expected:
        raise ValueError("Documentary rows do not cover the complete Scripture work")
    notes = _notes(row, binding.get("notes", []))
    aliases, caller_ids = {}, set()
    for node, rule in notes:
        anchor = _anchor(row, node.get("target"))
        if rule["owner"] == "duplicate":
            target = rule["provider_target"]
            candidates = [
                n
                for n, b in provider_notes
                if b["owner"] == "provider" and n.get("target") == target
            ]
            if len(candidates) != 1 or _note_payload(node) != _note_payload(
                candidates[0]
            ):
                raise ValueError("Duplicate apparatus differs from its provider note")
            aliases[anchor.get(X + "id")] = target[1:]
        elif rule["owner"] == "caller" and node.get("type") == "citation":
            caller_ids.add(anchor.get(X + "id"))
        else:
            raise ValueError("Unsupported documentary note ownership")
    retired = set()
    for record, (start, _, payload) in zip(records, ranges, strict=True):
        row_div = _one(
            holder, ".//tei:div[@corresp=$identity]", identity=record["identity"]
        )
        segment = _one(row_div, ".//tei:seg[@source=$verse]", verse=record["target"])
        if dict(segment.attrib) != {"source": record["target"], "type": "quotation"}:
            raise ValueError("Unexpected Scripture row envelope semantics")
        parent = segment.getparent()
        if parent.tag != T + "p":
            raise ValueError("Scripture row quotation is not in a paragraph")
        comparison = deepcopy(segment)
        comparison.attrib.clear()
        comparison.tail = None
        copies = [deepcopy(n) for n in payload]
        preceding_pages = [
            n for n in segment.itersiblings(preceding=True) if n.tag == T + "pb"
        ]
        row_payload = [comparison]
        if preceding_pages:
            resume = deepcopy(preceding_pages[0])
            resume.tail = None
            row_payload.insert(0, resume)
        if _signature(copies, start.tail or "") != _signature(
            row_payload, aliases=aliases
        ):
            raise ValueError(
                "Scripture row differs in words, markup or pages: " + record["target"]
            )
        markers = parent.xpath(
            "./tei:milestone[@unit='chapter' or @unit='verse']", namespaces=NS
        )
        if len(markers) != 4 or [m.get("unit") for m in markers] != [
            "chapter",
            "verse",
            "verse",
            "chapter",
        ]:
            raise ValueError("Unsupported documentary Scripture boundary shape")
        if any(m.get("corresp") for m in markers[2:]):
            raise ValueError("Scripture requires explicit boundary terminators")
        for marker in markers[:2]:
            identity = marker.get("corresp", "")
            if not identity.startswith(binding["root"] + "/"):
                raise ValueError("Foreign documentary Scripture identity")
            retired.add(identity)
        if markers[0].get("source") != record["target"].rsplit("/", 1)[0]:
            raise ValueError("Documentary chapter provenance differs from its verse")
        call = etree.Element(
            JT + "transclude", target=record["target"] + "@" + project, type="external"
        )
        if flow:
            call.set("type", "flow")
        for anchor in list(parent.iter(T + "anchor")):
            if anchor.get(X + "id") in caller_ids:
                if call.get(X + "id"):
                    raise ValueError("Multiple source captions in one verse")
                call.set(X + "id", anchor.get(X + "id"))
                _drop(anchor)
        call.tail = segment.tail
        parent.replace(segment, call)
        for marker in markers:
            _drop(marker)
    for node, rule in notes:
        if rule["owner"] == "duplicate":
            _drop(node)
    if holder.xpath(".//tei:seg[@source]", namespaces=NS):
        raise ValueError("Unaccounted documentary Scripture quotation")
    _wordless_rows(_body(row))
    if _body(row).xpath(".//j:transclude/@target", namespaces=NS) != [
        target + "@" + project for target in expected
    ]:
        raise ValueError(
            "Documentary Scripture spine contains unowned recitation calls"
        )
    return retired


def _inline_chapter_division(source, binding, work, expected, old_root):
    """Bind verse scopes already printed inside one complete named chapter."""
    chapter = _one(_body(source), "./tei:div/tei:div[@corresp=$work]", work=work)
    outer = chapter.getparent()
    if (
        list(outer) != [chapter]
        or (outer.text or "").strip()
        or (chapter.tail or "").strip()
    ):
        raise ValueError(
            "Complete chapter is not the original occurrence's sole division"
        )
    original = list(
        chapter.xpath(".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS)
    )
    bindings = binding["source_verses"]
    originals = [marker.get("corresp") for marker in original]
    if (
        len(set(originals)) != len(originals)
        or [b["target"] for b in bindings] != expected
        or [b["source"] for b in bindings] != originals
    ):
        raise ValueError(
            "Inline chapter verses differ from their ordered source bindings"
        )
    retired = set()
    for marker, item in zip(original, bindings, strict=True):
        alias, target = item["source"], item["target"]
        if alias != target:
            if not alias.startswith(old_root) or not _LOCAL_SUFFIX.fullmatch(
                alias[len(old_root) :]
            ):
                raise ValueError(
                    "Inline chapter verse does not belong to this occurrence"
                )
            retired.add(alias)
            marker.set("corresp", target)
    return chapter, retired


def _check_inline_verse_bounds(root, ranges):
    """Make the real refdb range agree with the validated literal payload."""

    def preserved(events):
        return [
            (kind, node, value)
            for kind, node, value in events
            if (kind in {"text", "tail"} and value.strip())
            or (kind == "open" and node.tag != T + "milestone")
        ]

    for start, _, payload in ranges:
        events = [("tail", start, start.tail or "")]
        for child in payload:
            events.extend(_xml_events(child))
            if child.tail:
                events.append(("tail", child, child.tail))
        if preserved(events) != preserved(_mapped_events(root, start.get("corresp"))):
            raise ValueError(
                "Inline Scripture verse resolver does not select the full payload"
            )


def _release_embedded_verse(originals, changed, binding, source_path, expected):
    """Leave an exact quotation in place when the complete chapter takes ownership."""
    path = _path(binding["path"])
    verse = binding["verse"]
    if (
        path.parent != source_path.parent
        or path == source_path
        or path not in originals
        or verse not in expected
    ):
        raise ValueError(
            "Embedded verse release must stay within the edition and extent"
        )
    probe = changed.get(path)
    if probe is None:
        probe = deepcopy(originals[path])
    marker = SourceSelectors(probe).select(binding)
    if (
        marker.tag != T + "milestone"
        or marker.get("unit") != "verse"
        or marker.get("corresp") != verse
    ):
        raise ValueError("Embedded quotation does not own the bound canonical verse")
    scope = _mapped_events(probe, verse)
    quote = [
        node
        for kind, node, _ in scope
        if kind == "open"
        and node.tag == T + "seg"
        and node.get("type") == "quotation"
        and node.get("source") == verse
    ]
    if len(quote) != 1:
        raise ValueError("Released verse must be one precisely attributed quotation")
    quoted_words = _composition_signature(list(_xml_events(quote[0])))[0]
    if not quoted_words or _composition_signature(scope)[0] != quoted_words:
        raise ValueError("The embedded verse includes words outside its quotation")
    work_prefix = verse.split("/", 1)[0] + "/"
    for other in originals.values():
        for node in other.iter():
            for key in ("target", "targetEnd"):
                # Do not silently switch an already-authored reference to a
                # distinct literal printing. It needs a reviewed selection.
                for token in (node.get(key) or "").split():
                    if not token.startswith(work_prefix):
                        continue
                    bare, _ = split_project(token)
                    bare = bare.split("#", 1)[0]
                    if any(
                        endpoint == verse or endpoint.startswith(verse + "/")
                        for endpoint in (split_range(bare) or (bare,))
                    ):
                        raise ValueError(
                            "Embedded verse release has an existing verse caller"
                        )
    del marker.attrib["corresp"]
    changed[path] = probe


def _whole_chapter_row(
    row, binding, source, ranges, work, project, source_notes, *, bounds=None
):
    """Replace one authored paragraph containing a complete Scripture chapter."""
    root = _one(_body(row), "./tei:div[@corresp=$identity]", identity=binding["root"])
    paragraph = SourceSelectors(row).select({"xpath": binding["whole_chapter"]})
    if paragraph.tag != T + "p" or root not in paragraph.iterancestors():
        raise ValueError("Complete chapter needs a paragraph in its bound row")
    prayer_envelope = bounds and binding.get("prayer_envelope") is True
    quotation = (
        _one(paragraph, "./tei:seg[@type='prayer']")
        if prayer_envelope
        else _one(paragraph, "./tei:seg[@source=$work]", work=work)
    )
    expected_envelope = (
        {"type": "prayer"} if prayer_envelope else {"type": "quotation", "source": work}
    )
    if dict(quotation.attrib) != expected_envelope:
        raise ValueError("Complete documentary chapter is not a literal quotation")
    verse_segments = quotation.xpath(".//tei:seg[@source]", namespaces=NS)
    if [n.get("source") for n in verse_segments] != [
        start.get("corresp") for start, _, _ in ranges
    ]:
        raise ValueError(
            "Complete documentary chapter has a missing or reordered verse"
        )
    verse_set = set(verse_segments)

    def transparent(node):
        if node in verse_set:
            return True
        return (
            node.tag == T + "seg"
            and (node is quotation or not node.attrib)
            and not (node.text or "").strip(" \t\r\n")
            and all(
                not (child.tail or "").strip(" \t\r\n") and transparent(child)
                for child in node
            )
        )

    if not transparent(quotation):
        raise ValueError("Complete chapter verses have unaccounted wrapper content")
    retired = set()
    permitted_sources = set(verse_segments)
    if not prayer_envelope:
        permitted_sources.add(quotation)
    for seg, (source_start, _, source_payload) in zip(
        verse_segments, ranges, strict=True
    ):
        if dict(seg.attrib) != {
            "type": "quotation",
            "source": source_start.get("corresp"),
        }:
            raise ValueError("Unexpected documentary Scripture verse envelope")
        markers = [c for c in seg if c.tag == T + "milestone"]
        if list(seg.iter(T + "milestone")) != markers or [
            m.get("unit") for m in markers
        ] != ["chapter", "verse", "verse", "chapter"]:
            raise ValueError("Complete documentary chapter has unbound verse markers")
        if (
            list(seg)[:2] != markers[:2]
            or list(seg)[-2:] != markers[2:]
            or (seg.text or "").strip(" \t\r\n")
            or any((m.tail or "").strip(" \t\r\n") for m in (markers[0], *markers[2:]))
        ):
            raise ValueError("Documentary verse has content outside its bounds")
        identities = [n.get("corresp", "") for n in markers[:2]]
        if (
            any(
                not identity.startswith(binding["root"])
                or not _LOCAL_SUFFIX.fullmatch(identity[len(binding["root"]) :])
                for identity in identities
            )
            or len(set(identities)) != len(identities)
            or bool(retired.intersection(identities))
            or any(n.get("corresp") for n in markers[2:])
            or markers[0].get("source") != work
        ):
            raise ValueError("Unexpected documentary Scripture marker ownership")
        retired.update(identities)
        permitted_sources.add(markers[0])
        a, z = seg.index(markers[1]) + 1, seg.index(markers[2])
        if _signature(list(seg)[a:z], markers[1].tail or "") != _signature(
            source_payload, source_start.tail or ""
        ):
            raise ValueError("Complete chapter verse differs in words, markup or pages")
    if set(root.xpath(".//*[@source]")) != permitted_sources:
        raise ValueError("Unaccounted Scripture attribution in the complete row")
    if (
        _composition_signature(list(_xml_events(_body(source))))[4]
        != _composition_signature(list(_xml_events(paragraph)))[4]
    ):
        raise ValueError(
            "Complete chapter page transitions differ from the documentary row"
        )
    notes = _notes(row, binding.get("notes", []))
    target = bounds[0] if bounds else work
    call = etree.Element(
        JT + "transclude",
        type="flow",
        target=target + "@" + project,
    )
    if bounds:
        call.set("targetEnd", bounds[1] + "@" + project)
    if len(notes) > 1 or len(source_notes) != len(notes):
        raise ValueError("Complete chapter supports one matched local citation")
    for (note, rule), (original, original_rule) in zip(
        notes, source_notes, strict=True
    ):
        anchor = _anchor(row, note.get("target"))
        original_anchor = _anchor(source, original.get("target"))
        has_preceding_words = False
        for kind, node, value in _xml_events(_body(source)):
            if node is original_anchor:
                break
            if kind in {"text", "tail"} and value.strip():
                has_preceding_words = True
                break
        if (
            rule["owner"] != "caller"
            or original_rule["owner"] != "caller"
            or note.get("type") != "citation"
            or _note_payload(note) != _note_payload(original)
            or anchor.getparent() is not paragraph
            or paragraph.index(anchor) >= paragraph.index(quotation)
            or has_preceding_words
        ):
            raise ValueError("Complete chapter has an unbound opening citation")
        call.set(X + "id", anchor.get(X + "id"))
        _drop(anchor)
    if " ".join("".join(_body(source).itertext()).split()) != " ".join(
        "".join(quotation.itertext()).split()
    ):
        raise ValueError("Complete chapter documentary words extend beyond its verses")
    call.tail = quotation.tail
    paragraph.replace(quotation, call)
    _wordless_rows(root)
    if root.xpath(".//j:transclude/@target", namespaces=NS) != [call.get("target")]:
        raise ValueError("Complete Scripture row has an unexpected transclusion")
    return retired


def factor_scripture_work(documents, specification):
    """Return new providers and wordless occurrences, after complete preflight.

    This contract consumes no review statuses, snapshots or approval hashes.
    Unsupported source shapes and incoming retired references fail atomically.
    """
    originals = {_path(path): root for path, root in documents}
    expected, chapters = _extent(originals, specification)
    providers, callers, rows = (
        specification[k] for k in ("providers", "callers", "documentary_callers")
    )
    if not providers or set(providers) != set(callers) or set(providers) != set(rows):
        raise ValueError(
            "Every Scripture language needs its provider and both occurrence bindings"
        )
    changed, retired, receipts = {}, set(), []
    for lang in providers:
        provider_path, source_path, row_path = (
            _path(record[lang]["path"]) for record in (providers, callers, rows)
        )
        if (
            provider_path in originals
            or len({provider_path, source_path, row_path}) != 3
        ):
            raise ValueError("Scripture provider must have a new, distinct output path")
        if len({p.parent for p in (provider_path, source_path, row_path)}) != 1:
            raise ValueError(
                "Scripture outputs must remain in the source edition project"
            )
        source, row = deepcopy(originals[source_path]), deepcopy(originals[row_path])
        if any(root.get(X + "lang") != lang for root in (source, row)):
            raise ValueError("Scripture witness language differs from its binding")
        source_root = _one(source, "./tei:text/tei:body/tei:div")
        old_root = callers[lang]["root"]
        if not old_root.startswith(SID) or source_root.get("corresp") != old_root:
            raise ValueError("Unexpected original Scripture occurrence root")
        inline = "whole_chapter" in rows[lang]
        chapter = None
        if inline:
            if specification["extent"]["kind"] != "chapter":
                raise ValueError("An inline complete Scripture row must be one chapter")
            chapter, aliases = _inline_chapter_division(
                source, providers[lang], specification["work"], expected, old_root
            )
            retired.update(aliases)
        _source_content(source, old_root, expected, chapter_division=chapter)
        source_ranges = _verses(source, expected, inline=inline)
        if inline:
            _check_inline_verse_bounds(source, source_ranges)
        provider = deepcopy(source)
        provider_ranges = _verses(provider, expected, inline=inline)
        _chapter_markers(provider, provider_ranges, chapters, mapped_division=inline)
        # The provider retains the original complete paragraph tree. Only its
        # occurrence labels disappear; they are never replacement text identities.
        provider_root = _one(provider, "./tei:text/tei:body/tei:div")
        for node in list(provider_root.iter(T + "milestone")):
            if node.get("unit") == "prayer-part":
                if node.get("corresp") and not node.get("corresp").startswith(
                    old_root + "/"
                ):
                    raise ValueError("Foreign liturgical scope inside Scripture source")
                _drop(node)
        if specification["extent"]["kind"] == "book":
            provider_root.set("corresp", specification["work"])
        else:
            provider_root.attrib.pop("corresp", None)
        project = source_path.parent.name
        row_publication = rows[lang]["root"] + "@" + project
        _publication(row, row_publication, row_publication)
        identities = {
            specification["work"],
            *expected,
            *(c["target"] for c in chapters),
        }
        relinquished = providers[lang].get("release_embedded_verses", [])
        if relinquished and not inline:
            raise ValueError(
                "Embedded verse release requires a complete inline chapter"
            )
        for binding in relinquished:
            _release_embedded_verse(originals, changed, binding, source_path, expected)
        for path, root in (originals | changed).items():
            if path.parent != source_path.parent or path in {source_path, row_path}:
                continue
            if any(
                set(node.get("corresp", "").split()) & identities
                for node in root.iter()
            ):
                raise ValueError(
                    "A Scripture identity already has an edition provider: " + str(path)
                )
        _publication(
            provider, old_root + "@" + project, specification["work"] + "@" + project
        )
        source_notes = _notes(source, callers[lang].get("notes", []))
        all_words = " ".join("".join(_body(source).itertext()).split())
        verse_words = " ".join(
            " ".join(
                _signature(payload, start.tail or "")[0]
                for start, _, payload in source_ranges
            ).split()
        )
        if all_words != verse_words:
            raise ValueError("Source has words outside its complete Scripture extent")
        for node in source_root.iter():
            for value in node.get("corresp", "").split():
                if value != old_root and value.startswith(old_root + "/"):
                    retired.add(value)
        if not callers[lang].get("retire_subordinate_aliases"):
            raise ValueError(
                "Whole Scripture caller must explicitly retire layout aliases"
            )
        if inline:
            retired.update(
                _whole_chapter_row(
                    row,
                    rows[lang],
                    source,
                    source_ranges,
                    specification["work"],
                    project,
                    source_notes,
                )
            )
        else:
            retired.update(
                _row_occurrences(
                    row, rows[lang], expected, source_ranges, project, source_notes
                )
            )
        _source_occurrence(
            source, provider, callers[lang], specification["work"], project
        )
        if inline:
            _check_inline_verse_bounds(
                provider, _verses(provider, expected, inline=True)
            )
            for occurrence in (source, row):
                if any(
                    identities.intersection(node.get("corresp", "").split())
                    for node in _body(occurrence).iter()
                ):
                    raise ValueError(
                        "Wordless Scripture occurrence defines a canonical unit"
                    )
        for tree in (source, row, provider):
            _empty_note_groups(tree)
        if inline:
            _tidy_chapter_indentation(provider)
        changed.update({provider_path: provider, source_path: source, row_path: row})
        receipts.append(
            {
                "language": lang,
                "verses": len(expected),
                "provider": str(provider_path),
                "caller": str(source_path),
                "rows": str(row_path),
            }
        )
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {
        "work": specification["work"],
        "witnesses": receipts,
    }


def _select_scripture_printing(call, flags, *, alternate, identifier):
    """Bind a documentary call without changing its neighbors' wording."""
    if call.getroottree().xpath("//*[@xml:id=$id]", id=identifier):
        raise ValueError(
            "Scripture printing selection ID already belongs to another scope"
        )
    declare = etree.Element(JT + "declare", {X + "id": identifier})
    feature_structures(
        declare,
        [
            {
                "type": "opensiddur:variant",
                "features": {
                    flags["primary"]: not alternate,
                    flags["alternate"]: alternate,
                },
            }
        ],
    )
    tail, call.tail = call.tail, None
    call.addprevious(declare)
    end = etree.Element(JT + "endDeclare", target="#" + identifier)
    end.tail = tail
    call.addnext(end)


def _alternate_scripture_ranges(source, binding, expected):
    """Recognize the second literal chapter without relying on its source labels alone."""
    root = _one(
        _body(source), "./tei:div[@corresp=$identity]", identity=binding["root"]
    )
    starts = root.xpath(".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS)
    if (
        [r["verse"] for r in binding["verses"]] != expected
        or [r["alias"] for r in binding["verses"]] != [n.get("corresp") for n in starts]
        or any(not n.get("corresp").startswith(binding["root"] + "/") for n in starts)
    ):
        raise ValueError("Alternative chapter differs from its bound verse sequence")
    for marker, verse in zip(starts, expected, strict=True):
        marker.set("corresp", verse)
    ranges = _verses(source, expected)
    for (start, _, payload), verse in zip(ranges, expected, strict=True):
        spans = [n for n in payload if n.tag == T + "seg" and n.get("source") == verse]
        if len(spans) != 1 or dict(spans[0].attrib) != {
            "source": verse,
            "type": "quotation",
        }:
            raise ValueError("Alternative verse lacks its literal transport envelope")
        if any(n.get("source") for n in spans[0].iterdescendants()):
            raise ValueError("Alternative verse includes an unowned real quotation")
        spans[0].attrib.clear()
        if not _signature(payload, start.tail or "")[0]:
            raise ValueError("Alternative Scripture reading has an empty verse")
    return ranges


def _check_literal_printing(root, ranges):
    """Require the full recited chapter to be partitioned by the bound verses."""
    if _composition_signature(list(_xml_events(_body(root))))[0] != " ".join(
        _signature(payload, start.tail or "")[0] for start, _, payload in ranges
    ):
        raise ValueError("Scripture printing includes words outside its bound verses")
    allowed = {
        T + name
        for name in (
            "body",
            "div",
            "p",
            "milestone",
            "seg",
            "anchor",
            "pb",
            "choice",
            "sic",
            "corr",
        )
    } | {JT + name for name in ("divineName", "read", "written")}
    if any(node.tag not in allowed for node in _body(root).iter()):
        raise ValueError("Scripture printing contains unbound source markup")


def _continuous_printing_separator(current, following):
    """Read the source whitespace between two adjacent inline verse wrappers."""
    start, end, _ = current
    envelope = start.getparent()
    # Neither the closer nor its wrapper's tail is part of the verse payload.
    suffix = list(end.itersiblings())
    separator = "".join((node.tail or "") for node in (end, *suffix, envelope))
    if (
        envelope.getnext() is not following[0].getparent()
        or len(suffix) > 1
        or any(
            node.tag != T + "milestone"
            or dict(node.attrib) != {"unit": "chapter"}
            or len(node)
            or node.text
            for node in suffix
        )
        or separator.strip(" \t\r\n")
    ):
        raise ValueError("Continuous Scripture has material between its verse ranges")
    return separator


def _scripture_printing_choice(first, other, flags, *, separator=""):
    start, end, content = first
    other_start, _, other_content = other
    if any(n.get("source") for node in content for n in node.iter()):
        raise ValueError("Primary verse is not its own literal Scripture text")
    choice = etree.Element(T + "choice")
    first_option = etree.SubElement(choice, JT + "option", corresp=flags["primary"])
    first_option.text, start.tail = start.tail, None
    first_option.extend(content)
    other_option = etree.SubElement(choice, JT + "option", corresp=flags["alternate"])
    other_option.text = other_start.tail
    other_option.extend(deepcopy(n) for n in other_content)
    if separator:
        if len(other_option):
            last = other_option[-1]
            last.tail = (last.tail or "") + separator
        else:
            other_option.text = (other_option.text or "") + separator
    end.addprevious(choice)


def _continuous_scripture_alternative(originals, binding, work, expected, flags):
    """Keep the already canonical paragraph and reuse it in a bounded local printing."""
    primary, alternate, rows = (
        binding[key] for key in ("primary", "alternate", "rows")
    )
    primary_path, alt_path, row_path = (
        _path(r["path"]) for r in (primary, alternate, rows)
    )
    caller_path = _path(primary["caller"])
    paths = {primary_path, alt_path, row_path, caller_path}
    if (
        _path(binding["provider"]) != primary_path
        or len(paths) != 4
        or len({p.parent for p in paths}) != 1
    ):
        raise ValueError(
            "Continuous Scripture requires its current same-edition provider"
        )
    canonical, second, row, caller = (
        deepcopy(originals[p]) for p in (primary_path, alt_path, row_path, caller_path)
    )
    project = primary_path.parent.name
    _publication(canonical, work + "@" + project, work + "@" + project)
    primary_ranges = _verses(canonical, expected, adjacent=True)
    if len({start.getparent() for start, _, _ in primary_ranges}) != 1:
        raise ValueError("Continuous Scripture primary must be one complete paragraph")
    requested = [record["target"] for record in alternate["source_verses"]]
    if not requested or requested[0] not in expected:
        raise ValueError("Continuous Scripture alternative has no canonical start")
    first = expected.index(requested[0])
    if (
        list(requested) != expected[first : first + len(requested)]
        or len(requested) < 2
    ):
        raise ValueError(
            "Continuous Scripture alternative must be a contiguous canonical range"
        )
    _check_literal_printing(canonical, primary_ranges)
    chapter = SourceSelectors(second).select(alternate["chapter"])
    if chapter.get("corresp"):
        raise ValueError(
            "Continuous alternate source must not already claim the chapter"
        )
    chapter.set("corresp", work)
    _, retired = _inline_chapter_division(
        second, alternate, work, requested, alternate["root"]
    )
    starts = chapter.xpath(".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS)
    envelopes = chapter.xpath(
        ".//tei:seg[@source=$chapter]", namespaces=NS, chapter=work
    )
    if envelopes:
        if (
            len(envelopes) != 1
            or dict(envelopes[0].attrib) != {"type": "quotation", "source": work}
            or any(envelopes[0] not in start.iterancestors() for start in starts)
        ):
            raise ValueError(
                "Continuous alternate chapter has an ambiguous transport span"
            )
        envelopes[0].attrib.clear()
    for start, verse in zip(starts, requested, strict=True):
        envelope = start.getparent()
        # Handle the same literal wrappers used by complete chapter rows.
        # The bounded verse helper sees a structural seg after this metadata is cleared.
        if dict(envelope.attrib) != {"type": "quotation", "source": verse}:
            raise ValueError(
                "Continuous alternate verse envelope differs from its source"
            )
        envelope.attrib.clear()
        provenance = _one(envelope, "./tei:milestone[@unit='chapter'][@source]")
        if provenance.get("source") != work:
            raise ValueError(
                "Continuous alternate source chapter differs from its text"
            )
        del provenance.attrib["source"]
    ranges = _verses(second, requested, inline=True)
    _check_literal_printing(second, ranges)
    _check_inline_verse_bounds(second, ranges)
    bounds = (requested[0], requested[-1]) if requested != expected else None
    notes = _notes(second, alternate["notes"])
    retired.update(
        _whole_chapter_row(
            row, rows, second, ranges, work, project, notes, bounds=bounds
        )
    )
    row_call = _one(_body(row), ".//j:transclude")
    _select_scripture_printing(
        row_call, flags, alternate=True, identifier="alternate_printing"
    )
    original_holder = _one(_body(second), "./tei:div")
    for node in original_holder.iter():
        identity = node.get("corresp") or ""
        if identity.startswith(alternate["root"] + "/"):
            retired.add(identity)
    _source_occurrence(second, deepcopy(second), alternate, work, project)
    alt_call = _one(original_holder, "./j:transclude")
    if bounds:
        alt_call.set("target", bounds[0] + "@" + project)
        alt_call.set("targetEnd", bounds[1] + "@" + project)
    alt_call.set("type", "flow")
    etree.SubElement(original_holder, T + "p").append(alt_call)
    _select_scripture_printing(
        alt_call, flags, alternate=True, identifier="alternate_printing"
    )
    morning_call = SourceSelectors(caller).select(primary["call"])
    if (
        morning_call.tag != JT + "transclude"
        or morning_call.get("target") != work + "@" + project
    ):
        raise ValueError("Continuous primary source has a different occurrence call")
    suffix = work.rsplit(":", 1)[1].replace("/", "_")
    _select_scripture_printing(
        morning_call, flags, alternate=False, identifier=f"primary_printing_{suffix}"
    )
    note = _note(canonical, primary["citation"])
    if note.get("type") != "citation" or note.get("target") != expected[0]:
        raise ValueError("Continuous primary citation must bind to the opening verse")
    identifier = f"primary_printing_citation_{suffix}"
    if morning_call.get(X + "id") or caller.xpath("//*[@xml:id=$id]", id=identifier):
        raise ValueError("Continuous primary opening already has a citation anchor")
    morning_call.set(X + "id", identifier)
    note.set("target", "#" + identifier)
    groups = caller.findall(T + "standOff")
    group = next((n for n in groups if n.get("type") == "notes"), None)
    if group is None:
        group = etree.Element(T + "standOff", type="notes")
        caller.find(T + "text").addprevious(group)
    _drop(note)
    group.append(note)
    _empty_note_groups(canonical)
    for index, (verse_range, other) in enumerate(
        zip(primary_ranges[first : first + len(requested)], ranges, strict=True)
    ):
        separator = (
            _continuous_printing_separator(other, ranges[index + 1])
            if index + 1 < len(ranges)
            else ""
        )
        _scripture_printing_choice(verse_range, other, flags, separator=separator)
    # The opening physical marker is redundant with the first primary option.
    # Do not emit that scan when the whole alternate chapter is selected.
    first_primary_page = _body(canonical).find(".//" + JT + "option/" + T + "pb")
    for page in _body(canonical).xpath(
        ".//tei:pb[not(ancestor::tei:p)]", namespaces=NS
    ):
        if first_primary_page is None or _page_of(page) != _page_of(first_primary_page):
            raise ValueError("Continuous printing has an unaccounted fixed source page")
        _drop(page)
    _tidy_chapter_indentation(canonical)
    _wordless_rows(_body(second))
    _verses(canonical, expected, adjacent=True)
    return {
        primary_path: canonical,
        alt_path: second,
        row_path: row,
        caller_path: caller,
    }, retired


def _excerpt_extent(originals, specification):
    """Attest a proper consecutive subset against the complete Bible chapter."""
    reference = deepcopy(specification)
    extent = reference["extent"]
    excerpt = extent.pop("excerpt")
    extent["kind"] = "chapter"
    whole, chapters = _extent(originals, reference)
    if (
        len(chapters) != 1
        or chapters[0]["target"] != specification["work"]
        or not 2 <= len(excerpt) < len(whole)
        or excerpt[0] not in whole
        or whole[whole.index(excerpt[0]) : whole.index(excerpt[0]) + len(excerpt)]
        != excerpt
    ):
        raise ValueError("Scripture excerpt must be a proper consecutive chapter range")
    return excerpt


def _reviewed_scripture_node(selectors, binding):
    node = selectors.select(binding)
    if node.tag != T + binding["tag"] or any(
        node.get(key) != value
        for key, value in binding.items()
        if key not in {"xpath", "tag", "literal", "references"}
    ):
        raise ValueError("Reviewed Scripture source attributes differ")
    return node


def _reviewed_scripture_range(root, selectors, binding, *, envelope=None):
    """Verify source words and page and attribution events before moving them."""
    start, stop = (
        _reviewed_scripture_node(selectors, binding[key])
        for key in ("start", "terminator")
    )
    actual_stop = next(
        (
            node
            for node in start.xpath("following::tei:milestone", namespaces=NS)
            if milestone_terminates(start, node)
        ),
        None,
    )
    last_path, include_tail = find_end_of_mapping(start)
    if envelope is None:
        events = _mapped_events(root, start.get("corresp"))
    else:
        # The default is an actual quotation. Take only the closed payload
        # proven inside this exact source span, leaving the quotation in place.
        if start.getparent() is not envelope or stop.getparent() is not envelope:
            raise ValueError("Reviewed Scripture quotation is not a bounded span")
        last_node = _one(root, last_path)
        stream = list(_xml_events(envelope))
        i = stream.index(("open", start, None))
        j = stream.index(("close", last_node, None)) + 1
        if include_tail and j < len(stream) and stream[j][:2] == ("tail", last_node):
            j += 1
        events = stream[i:j]
    if (
        start.get("unit") != "verse"
        or actual_stop is not stop
        or include_tail != binding["include_final_tail"]
        or not events
    ):
        raise ValueError("Reviewed Scripture verse no longer has the bound extent")
    for key, predicate in (
        ("pages", lambda n: n.tag == T + "pb"),
        ("attributions", lambda n: n.get("source") is not None),
    ):
        reported = [_reviewed_scripture_node(selectors, item) for item in binding[key]]
        found = [n for kind, n, _ in events if kind == "open" and predicate(n)]
        if reported != found:
            raise ValueError("Reviewed Scripture range has different provenance")
    words = " ".join("".join(value for _, _, value in events if value).split())
    if not words or words != binding["text"]:
        raise ValueError("Reviewed Scripture range has different words")
    return start, stop, events


def _paired_scripture_excerpt(originals, binding, work, expected, flags, spec):
    """Keep the same inclusion boundaries in both translations of an excerpt."""
    source_path, destination = (_path(binding[k]) for k in ("source", "provider"))
    if source_path.parent != destination.parent or destination in originals:
        raise ValueError("Paired excerpt requires a new same-edition provider")
    source = deepcopy(originals[source_path])
    selectors = SourceSelectors(source)
    root, container, chapter, publication = (
        _reviewed_scripture_node(selectors, binding[k])
        for k in ("root", "printed_container", "local_chapter", "publication")
    )
    project = source_path.parent.name
    old = root.get("corresp", "")
    lined = container.tag == T + "lg"
    fmt = (
        {"provider": "flat_l_under_div", "caller": "single_lg"}
        if lined
        else {"provider": "single_p", "caller": "single_p"}
    )
    if (
        not old.startswith(SID)
        or publication.text != old + "@" + project
        or root is not _one(_body(source), "./tei:div")
        or container.getparent() is not root
        or container.tag not in {T + "lg", T + "p"}
        or binding["format"] != fmt
        or chapter.get("source") != work
    ):
        raise ValueError("Paired Scripture excerpt differs from its printed container")
    records = binding["source_verses"]
    if [r["target"] for r in records] != expected:
        raise ValueError("Paired Scripture excerpt must cover its complete subset")
    readings = [_reviewed_scripture_range(source, selectors, r) for r in records]
    starts = [start for start, _, _ in readings]
    reprise = _reviewed_scripture_range(source, selectors, binding["closing_repeat"])
    repeat = reprise[0]
    start_blocks = {start.getparent() for start in [*starts, repeat]}
    furniture = [
        _reviewed_scripture_node(selectors, record)
        for record in binding["structural_markers"]
    ]
    if any(
        not (
            node.tag == T + "pb"
            and _plain_page(node, exact=True)
            or node.tag == T + "milestone"
            and dict(node.attrib) == {"unit": "chapter"}
        )
        or len(node)
        or (node.text or "").strip()
        for node in furniture
    ) or any(block.attrib for block in start_blocks):
        raise ValueError("Paired Scripture excerpt has unbound structural markup")
    structural = {
        _body(source),
        root,
        container,
        chapter,
        reprise[1],
        *start_blocks,
        *furniture,
    }
    attested = {
        node
        for _, _, events in [*readings, reprise]
        for kind, node, _ in events
        if kind == "open"
    }
    if set(_body(source).iter()) != structural | attested:
        raise ValueError("Paired Scripture excerpt has unbound body markup")
    if container.xpath(".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS) != [
        *starts,
        repeat,
    ]:
        raise ValueError("Paired Scripture excerpt has an unexpected verse or reprise")
    assigned = [
        (kind, node)
        for _, _, events in [*readings, reprise]
        for kind, node, value in events
        if value and value.strip()
    ]
    if assigned != [
        (kind, node)
        for kind, node, value in _xml_events(_body(source))
        if value and value.strip()
    ] or _body(source).xpath(".//*[@xml:id]|.//tei:anchor", namespaces=NS):
        raise ValueError("Paired Scripture excerpt has unbound words or local anchors")
    aliases = {
        r["target"]: n.get("corresp")
        for r, n in zip(records, starts, strict=True)
        if n.get("corresp") != r["target"]
    }
    if (
        any(not value.startswith(old + "/") for value in aliases.values())
        or not repeat.get("corresp", "").startswith(old + "/")
        or [*aliases.values(), repeat.get("corresp")]
        != binding["caller_retained_aliases"]
        or binding["closing_repeat"]["target"] != expected[-1]
    ):
        raise ValueError(
            "Paired Scripture excerpt changes a legacy occurrence identity"
        )
    notes = []
    for notespec in binding["preserved_notes"]:
        note = _reviewed_scripture_node(selectors, notespec)
        notes.append(note)
        refs = [_reviewed_scripture_node(selectors, r) for r in notespec["references"]]
        if " ".join("".join(note.itertext()).split()) != notespec[
            "literal"
        ] or refs != list(note.iter(T + "ref")):
            raise ValueError("Paired Scripture citation differs from the printed note")
    stands = source.findall(T + "standOff")
    if any(
        dict(group.attrib) != {"type": "notes"}
        or not len(group)
        or (group.text or "").strip()
        or (group.tail or "").strip()
        for group in stands
    ) or notes != [note for stand in stands for note in stand]:
        raise ValueError("Paired Scripture source has an unbound note")
    excerpt = work + "/" + _bible(expected[0])[-1] + "-" + _bible(expected[-1])[-1]
    provider = deepcopy(source)
    pp = SourceSelectors(provider)
    body = _reviewed_scripture_node(pp, binding["root"])
    view = _reviewed_scripture_node(pp, binding["printed_container"])
    provider_starts = [_reviewed_scripture_node(pp, r["start"]) for r in records]
    provider_repeat = _reviewed_scripture_node(pp, binding["closing_repeat"]["start"])
    _publication(provider, old + "@" + project, excerpt + "@" + project)
    body.attrib.pop("corresp")
    for annotation in list(provider.findall(T + "standOff")):
        provider.remove(annotation)
    _drop(_reviewed_scripture_node(pp, binding["local_chapter"]))
    for item, marker in zip(records, provider_starts, strict=True):
        marker.set("corresp", item["target"])
        for target in item["attributions"]:
            envelope = _reviewed_scripture_node(pp, target)
            if envelope.tag != T + "seg" or envelope.get("source") != item["target"]:
                raise ValueError("Paired Scripture excerpt has unowned attribution")
            del envelope.attrib["source"]
    terminal = etree.Element(T + "milestone", unit="verse")
    if lined:
        if list(view) != [n.getparent() for n in [*provider_starts, provider_repeat]]:
            raise ValueError("Paired Scripture lines have an unowned block")
        view.remove(provider_repeat.getparent())
        at = body.index(view)
        body[at : at + 1] = [*view, terminal]
    else:
        if provider_repeat.getparent() is not view or any(
            n.getparent() is not view for n in provider_starts
        ):
            raise ValueError("Paired Scripture paragraph has an unowned block")
        view[view.index(provider_repeat) :] = [terminal]
    changed = {source_path: source, destination: provider}
    alternate = binding.get("default_reading")
    qualified = spec["conditional_verse"]
    if alternate:
        if {"first": qualified, "last": qualified} not in spec["groups"]:
            raise ValueError(
                "Paired Scripture printing choice requires its exact scalar call"
            )
        quote_path = _path(alternate["source"])
        if (
            quote_path.parent != source_path.parent
            or quote_path in changed
            or not lined
            or qualified != expected[-1]
        ):
            raise ValueError(
                "Paired Scripture option needs the exact final-verse default"
            )
        quote = deepcopy(originals[quote_path])
        qs = SourceSelectors(quote)
        span = _reviewed_scripture_node(qs, alternate["quotation"])
        op, cl, _ = _reviewed_scripture_range(
            quote, qs, alternate["selection"], envelope=span
        )
        if (
            op.getparent() is not span
            or cl.getparent() is not span
            or span.get("source") != qualified
            or op.get("corresp") != qualified
            or alternate["operation"] != "release_only_canonical_corresp"
        ):
            raise ValueError("Paired Scripture default has changed its exact quotation")
        payload = list(span)[span.index(op) + 1 : span.index(cl)]
        mark = provider_starts[-1]
        closer = etree.SubElement(mark.getparent(), T + "milestone", unit="verse")
        _scripture_printing_choice(
            (mark, closer, list(mark.itersiblings())[:-1]),
            (op, cl, payload),
            {"primary": flags["alternate"], "alternate": flags["primary"]},
        )
        mark.getparent().remove(closer)
        del op.attrib["corresp"]
        changed[quote_path] = quote
    if lined:
        for part in starts:
            container.remove(part.getparent())
        container.insert(0, chapter)
        before = repeat.getparent()
    else:
        suffix = list(container)[container.index(repeat) :]
        container.text = None
        container[:] = [chapter, *suffix]
        before = repeat
    groups = spec["groups"]
    covered, exposed = [], set()
    for group in groups:
        first, last = group["first"], group["last"]
        if first not in expected or last not in expected:
            raise ValueError("Paired Scripture group lies outside the excerpt")
        group_extent = expected[expected.index(first) : expected.index(last) + 1]
        legacy = aliases.get(first)
        if (
            not group_extent
            or set(group_extent) & aliases.keys() != ({first} if legacy else set())
            or (legacy and first != last)
        ):
            raise ValueError("Paired Scripture grouping would widen a legacy scalar")
        covered.extend(group_extent)
        call = etree.Element(
            JT + "transclude", type="external", target=first + "@" + project
        )
        if first != last:
            call.set("targetEnd", last + "@" + project)
        if legacy:
            before.addprevious(
                etree.Element(T + "milestone", unit="prayer-part", corresp=legacy)
            )
            exposed.add(first)
        before.addprevious(call)
        if alternate and first == qualified:
            _select_scripture_printing(
                call, flags, alternate=True, identifier=alternate["declaration_id"]
            )
        if not lined:
            call.tail = " "
        if legacy:
            before.addprevious(etree.Element(T + "milestone", unit="prayer-part"))
    if covered != expected or exposed != set(aliases):
        raise ValueError(
            "Paired Scripture groups do not exhaust their attested verses in order"
        )
    if [
        n.get("corresp")
        for n in body.iter()
        if n.get("corresp", "").startswith("urn:x-opensiddur:text:")
    ] != expected:
        raise ValueError(
            "Paired Scripture provider claims material beyond its exact verses"
        )
    for path, other in (originals | changed).items():
        if (
            path.parent == source_path.parent
            and path != destination
            and any(
                set(expected).intersection(n.get("corresp", "").split())
                for n in other.iter()
            )
        ):
            raise ValueError("Paired Scripture excerpt has a competing verse provider")
    return changed, set()


def _excerpt_payloads(root, expected, work):
    """Bind a printing's exact verse payload, without its quotation envelope."""
    ranges, provenance = [], set()
    for start, end, nodes in _verses(root, expected):
        chapter = next(
            (n for n in start.itersiblings(preceding=True) if n.tag != T + "pb"),
            None,
        )
        envelopes = [n for n in nodes if n.tag == T + "seg"]
        if (
            chapter is None
            or chapter.tag != T + "milestone"
            or chapter.get("unit") != "chapter"
            or chapter.get("source") != work
            or not chapter.get("corresp", "").startswith(SID)
            or end.getnext() is None
            or dict(end.getnext().attrib) != {"unit": "chapter"}
            or (end.tail or "").strip()
            or len(envelopes) != 1
            or dict(envelopes[0].attrib)
            != {"source": start.get("corresp"), "type": "quotation"}
            or any(n.tag not in {T + "seg", T + "pb"} for n in nodes)
        ):
            raise ValueError("Unexpected source envelope at an excerpt verse")
        provenance.update((chapter, envelopes[0]))
        payload = [deepcopy(n) for n in nodes]
        next(n for n in payload if n.tag == T + "seg").attrib.clear()
        if not _signature(payload, start.tail or "")[0]:
            raise ValueError("Scripture excerpt contains an empty verse")
        ranges.append((start, end, payload))
    return ranges, provenance


def _excerpt_scripture_printing(originals, binding, work, expected, flags):
    primary, alternate, rows = (binding[k] for k in ("primary", "alternate", "rows"))
    primary_path, alt_path, row_path = (
        _path(r["path"]) for r in (primary, alternate, rows)
    )
    destination = _path(binding["provider"])
    paths = {primary_path, alt_path, row_path, destination}
    if (
        len(paths) != 4
        or len({p.parent for p in paths}) != 1
        or destination in originals
    ):
        raise ValueError("Scripture excerpt needs a separate same-edition provider")
    coda, direct, row = (
        deepcopy(originals[p]) for p in (primary_path, alt_path, row_path)
    )
    for root, record in ((coda, primary), (direct, alternate)):
        if _one(_body(root), "./tei:div").get("corresp") != record["root"]:
            raise ValueError("Scripture excerpt occurrence differs from its binding")
        _notes(root, [])
    defaults, _ = _excerpt_payloads(coda, expected, work)
    starts = _body(direct).xpath(
        ".//tei:milestone[@unit='verse'][@corresp]", namespaces=NS
    )
    aliases = [start.get("corresp") for start in starts]
    if (
        aliases != alternate["verse_aliases"]
        or len(aliases) != len(expected)
        or len(set(aliases)) != len(expected)
        or any(not a.startswith(alternate["root"] + "/") for a in aliases)
    ):
        raise ValueError("Scripture excerpt transport aliases differ from the source")
    for marker, identity in zip(starts, expected, strict=True):
        marker.set("corresp", identity)
    alternatives, transport = _excerpt_payloads(direct, expected, work)
    if (
        set(_body(direct).xpath(".//*[@source]")) != transport
        or len({start.getparent() for start, _, _ in alternatives}) != 1
    ):
        raise ValueError("Direct Scripture excerpt must be one bound literal paragraph")
    _check_literal_printing(direct, alternatives)
    publication = binding["publication"]
    if publication in (primary["root"], alternate["root"], rows["root"]):
        raise ValueError("Scripture excerpt needs a distinct structural publication")
    if not publication.startswith(SID) or not _LOCAL_SUFFIX.fullmatch(
        "/" + publication.removeprefix(SID)
    ):
        raise ValueError("Invalid structural publication for a Scripture excerpt")
    for path, root in originals.items():
        if path.parent != destination.parent:
            continue
        if any(
            publication in node.get("corresp", "").split()
            or (
                path != primary_path
                and set(expected).intersection(node.get("corresp", "").split())
            )
            for node in root.iter()
        ):
            raise ValueError("Scripture excerpt would create a competing provider")
    project = destination.parent.name
    retired = _row_occurrences(
        row, rows, expected, alternatives, project, [], flow=True
    )
    retired.update(aliases)
    for node in _body(direct).iter(T + "milestone"):
        identity = node.get("corresp")
        if identity and identity not in expected:
            if not identity.startswith(alternate["root"] + "/"):
                raise ValueError("Scripture excerpt would remove a foreign mapping")
            retired.add(identity)
    for number, call in enumerate(_body(row).iter(JT + "transclude"), 1):
        _select_scripture_printing(
            call, flags, alternate=True, identifier=f"excerpt_row_{number}"
        )
    provider = deepcopy(direct)
    section = _one(_body(provider), "./tei:div")
    _publication(
        provider, alternate["root"] + "@" + project, publication + "@" + project
    )
    section.set("corresp", publication)
    section[:] = []
    for verse, default, other in zip(expected, defaults, alternatives, strict=True):
        original, _, payload = default
        block = etree.SubElement(section, T + "p")
        start = etree.SubElement(block, T + "milestone", unit="verse", corresp=verse)
        start.tail = original.tail
        block.extend(payload)
        end = etree.SubElement(block, T + "milestone", unit="verse")
        _scripture_printing_choice((start, end, payload), other, flags)
        # Leave the coda's own text and actual quotation markup at its place.
        del original.attrib["corresp"]
    holder = _one(_body(direct), "./tei:div")
    holder[:] = []
    block = etree.SubElement(holder, T + "p")
    call = etree.SubElement(
        block,
        JT + "transclude",
        type="flow",
        target=expected[0] + "@" + project,
        targetEnd=expected[-1] + "@" + project,
    )
    _select_scripture_printing(
        call, flags, alternate=True, identifier="excerpt_printing"
    )
    _wordless_rows(_body(direct))
    _verses(provider, expected)
    return {
        primary_path: coda,
        alt_path: direct,
        row_path: row,
        destination: provider,
    }, retired


def align_partial_scripture_verse(documents, specification):
    """Share an attested half-verse without claiming the missing translation."""
    originals = {_path(path): root for path, root in documents}
    verse = specification["work"]
    _bible(verse)
    if len(_bible(verse)) != 3 or specification["half"] != "b":
        raise ValueError(
            "Partial Scripture alignment requires the attested second half"
        )
    target = verse + "/b"
    source_binding, partial_binding = (
        specification["witnesses"][lang] for lang in ("he", "en")
    )
    original_path, partial_path = (
        _path(record["path"]) for record in (source_binding, partial_binding)
    )
    bible = originals[_path(specification["reference_path"])]
    attest = _one(
        bible, ".//tei:milestone[@unit='half-verse'][@corresp=$target]", target=target
    )
    if (
        not _composition_signature(_mapped_events(bible, target))[0]
        or not _composition_signature(_mapped_events(bible, verse))[0]
    ):
        raise ValueError("Partial verse has no attested canonical extent")
    if any(n.get("corresp") == target for n in attest.iterancestors()):
        raise ValueError("Bible reference has a competing half-verse carrier")
    original, partial = (
        deepcopy(originals[path]) for path in (original_path, partial_path)
    )
    for path, lang, root in (
        (original_path, "he", original),
        (partial_path, "en", partial),
    ):
        if root.get(X + "lang") != lang:
            raise ValueError(
                "Partial Scripture witness differs from its reviewed language"
            )
        if any(
            (
                target in node.get("corresp", "").split()
                or (lang == "en" and verse in node.get("corresp", "").split())
            )
            for other_path, other in originals.items()
            if other_path.parent == path.parent
            for node in other.iter()
        ):
            raise ValueError(
                "Partial Scripture alignment would compete with an existing provider"
            )
    before = _composition_signature(_mapped_events(original, verse))
    selections = SourceSelectors(original)
    boundary = selections.select(source_binding["boundary"])
    page = selections.select(source_binding["page"])
    if (
        boundary.tag != T + "seg"
        or boundary.attrib
        or page.tag != T + "pb"
        or page.get("facs") != source_binding["page"]["facs"]
        or page not in {node for _, node, _ in _mapped_events(original, verse)}
        or not page.get("facs")
        or (page.tail or "").strip()
        or not _plain_page(page)
    ):
        raise ValueError(
            "Partial Scripture boundary is not in its literal source verse"
        )
    incipit = source_binding["boundary"]["incipit"]
    prefix = source_binding["boundary"]["before"]
    if not incipit or not prefix or not prefix[-1].isspace():
        raise ValueError("Partial Scripture boundary requires an exact word break")
    matches = []
    for node, attr in ((boundary, "text"), *((child, "tail") for child in boundary)):
        value = getattr(node, attr) or ""
        matches.extend(
            (node, attr, value, m.start() + len(prefix))
            for m in re.finditer(re.escape(prefix + incipit), value)
        )
    if len(matches) != 1:
        raise ValueError(
            "Partial Scripture boundary must match its exact start in the source"
        )
    node, attr, value, position = matches[0]
    begin = etree.Element(T + "milestone", unit="half-verse", n="b", corresp=target)
    page_copy = etree.Element(T + "pb", attrib=dict(page.attrib))
    setattr(node, attr, value[:position])
    page_copy.tail = value[position:]
    index = 0 if node is boundary else boundary.index(node) + 1
    boundary.insert(index, begin)
    boundary.insert(index + 1, page_copy)
    etree.SubElement(boundary, T + "milestone", unit="half-verse")
    if (
        _composition_signature(_mapped_events(original, verse)) != before
        or _composition_signature(_mapped_events(original, target))[0]
        != source_binding["words"]
    ):
        raise ValueError("Hebrew half-verse differs from the reviewed source coverage")
    selectors = SourceSelectors(partial)
    marker, closer, envelope, context = (
        selectors.select(partial_binding[key])
        for key in ("start", "end", "span", "chapter")
    )
    alias = partial_binding["alias"]
    chapter = verse.rsplit("/", 1)[0]
    if (
        not alias.startswith(SID)
        or dict(marker.attrib) != {"unit": "verse", "corresp": alias}
        or marker.tag != T + "milestone"
        or dict(closer.attrib) != {"unit": "verse"}
        or closer.tag != T + "milestone"
        or dict(envelope.attrib) != {"type": "quotation", "source": verse}
        or envelope.tag != T + "seg"
        or context.tag != T + "milestone"
        or context.get("unit") != "chapter"
        or context.get("source") != chapter
        or not context.get("corresp", "").startswith(SID)
        or any(
            node.getparent() is not marker.getparent()
            for node in (closer, envelope, context)
        )
        or envelope.getnext() is not closer
    ):
        raise ValueError("Partial translation differs from its reviewed literal span")
    before = _composition_signature(_mapped_events(partial, alias))
    if before[0] != partial_binding["words"]:
        raise ValueError("Partial translation has different wording or extent")
    marker.set("unit", "half-verse")
    marker.set("n", "b")
    marker.set("corresp", target)
    closer.set("unit", "half-verse")
    envelope.attrib.clear()
    del context.attrib["source"]
    after = _composition_signature(_mapped_events(partial, target))
    if tuple(after[i] for i in (0, 1, 2, 4, 6, 7)) != tuple(
        before[i] for i in (0, 1, 2, 4, 6, 7)
    ):
        raise ValueError(
            "Partial translation changes its literal words, Names, or source pages"
        )
    changed = {original_path: original, partial_path: partial}
    _check_retired_references(originals, changed, {alias})
    return sorted(changed.items()), {"work": verse, "partial": target}


def factor_scripture_half_row(documents, specification):
    """Use a complete existing half-verse for a word-for-word documentary row."""
    originals = {_path(path): root for path, root in documents}
    target = specification["work"]
    verse, _, half = target.rpartition("/")
    if len(_bible(verse)) != 3 or half not in {"a", "b"}:
        raise ValueError("Documentary Scripture row needs an exact half-verse")
    source_binding, row_binding = (specification[key] for key in ("provider", "row"))
    source_path, row_path = (
        _path(record["path"]) for record in (source_binding, row_binding)
    )
    if source_path == row_path or source_path.parent != row_path.parent:
        raise ValueError(
            "Scripture half-verse and row must be distinct same-edition files"
        )
    source, row = originals[source_path], deepcopy(originals[row_path])
    if row.get(X + "lang") != source.get(X + "lang"):
        raise ValueError("Scripture half-verse and row languages differ")
    _one(
        _body(source),
        ".//tei:milestone[@unit='half-verse'][@corresp=$target]",
        target=target,
    )
    expected = _composition_signature(_mapped_events(source, target))
    row_root = _one(
        _body(row), "./tei:div[@corresp=$identity]", identity=row_binding["root"]
    )
    block = SourceSelectors(row).select(row_binding["block"])
    if (
        block.tag != T + "p"
        or row_root not in block.iterancestors()
        or (block.text or "").strip()
        or row.xpath(
            ".//tei:standOff|.//tei:note|.//j:conditional|.//j:declare", namespaces=NS
        )
    ):
        raise ValueError("Scripture half-row has unowned content or paratext")
    quote = _one(block, ".//tei:seg[@source=$target]", target=target)
    if dict(quote.attrib) != {"source": target, "type": "quotation"}:
        raise ValueError(
            "Scripture half-row transport envelope differs from its binding"
        )
    markers = list(quote.iter(T + "milestone"))
    active = [m for m in markers if m.get("corresp")]
    if (
        [m.get("unit") for m in active] != ["chapter", "verse", "half-verse"]
        or [m.get("corresp") for m in active] != row_binding["retired"]
        or any(
            not m.get("corresp").startswith(row_binding["root"] + "/") for m in active
        )
        or [m.get("source") for m in active] != [verse.rsplit("/", 1)[0], verse, None]
        or active[-1].get("n") != half
        or set(_body(row).xpath(".//*[@source]")) != {quote, *active[:2]}
    ):
        raise ValueError(
            "Scripture half-row boundaries differ from reviewed local scopes"
        )
    quote.attrib.clear()
    for node in active[:2]:
        del node.attrib["source"]
    payload = _composition_signature(_mapped_events(row, active[-1].get("corresp")))
    archival = (0, 1, 2, 3, 4, 6, 7)
    if (
        tuple(payload[i] for i in archival) != tuple(expected[i] for i in archival)
        or _composition_signature(list(_xml_events(_body(row))))[0] != expected[0]
        or not expected[0]
    ):
        raise ValueError(
            "Scripture half-row differs in wording, markup or page provenance"
        )
    wrappers = [
        child for child in block if child is quote or child in quote.iterancestors()
    ]
    if len(wrappers) != 1:
        raise ValueError("Scripture half-row lacks one reviewed quotation wrapper")
    wrapper = wrappers[0]
    past = False
    for child in block:
        if child is wrapper:
            past = True
        elif (
            child.tag
            not in ({T + "milestone"} if past else {T + "pb", T + "milestone"})
            or child.get("corresp")
            or (child.tail or "").strip()
        ):
            raise ValueError("Unbound material around the Scripture half-row")
    if (wrapper.tail or "").strip():
        raise ValueError("Scripture half-row extends beyond its exact quotation")
    call = etree.Element(
        JT + "transclude",
        type="flow",
        target=target + "@" + source_path.parent.name,
    )
    call.tail = wrapper.tail
    block.replace(wrapper, call)
    _wordless_rows(_body(row))
    changed = {row_path: row}
    _check_retired_references(originals, changed, set(row_binding["retired"]))
    return sorted(changed.items()), {"work": target, "documentary": str(row_path)}


def factor_scripture_range_row(documents, specification):
    """Replace a pure documentary excerpt with its existing same-edition verses."""
    originals = {_path(path): root for path, root in documents}
    first, last = specification["work"], specification["target_end"]
    start, end = _bible(first), _bible(last)
    if len(start) != 3 or start[:-1] != end[:-1] or int(start[-1]) >= int(end[-1]):
        raise ValueError(
            "Documentary excerpt requires two ordered verses in one chapter"
        )
    chapter = first.rsplit("/", 1)[0]
    expected = [
        f"{chapter}/{index}" for index in range(int(start[-1]), int(end[-1]) + 1)
    ]
    source_path, row_path = (
        _path(specification[key]["path"]) for key in ("provider", "row")
    )
    if source_path == row_path or source_path.parent != row_path.parent:
        raise ValueError(
            "Documentary excerpt requires a distinct same-edition provider"
        )
    source, row = (deepcopy(originals[path]) for path in (source_path, row_path))
    if row.get(X + "lang") != source.get(X + "lang"):
        raise ValueError("Documentary excerpt differs from the provider's language")
    for verse in expected:
        start = _one(_body(source), ".//tei:milestone[@corresp=$verse]", verse=verse)
        envelope = start.getparent()
        if dict(envelope.attrib) == {"type": "quotation", "source": verse}:
            # On the proof copy, compare the canonical words and rich verse
            # payload independently of their source-container attributes.
            envelope.attrib.clear()
    ranges = _verses(source, expected, inline=True)
    retired = _whole_chapter_row(
        row,
        specification["row"],
        source,
        ranges,
        chapter,
        source_path.parent.name,
        _notes(source, []),
        bounds=(first, last),
    )
    changed = {row_path: row}
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {"work": first, "target_end": last}


def _scalar_scripture_extent(originals, specification):
    """Attest one real verse without treating it as a chapter range."""
    work = specification["work"]
    if len(_bible(work)) != 3:
        raise ValueError("A scalar Scripture printing requires one canonical verse")
    reference = deepcopy(specification)
    reference["work"] = work.rsplit("/", 1)[0]
    reference["extent"]["kind"] = "chapter"
    verses, _ = _extent(originals, reference)
    if work not in verses:
        raise ValueError("The canonical reference does not contain the reviewed verse")
    return [work]


def _scalar_scripture_printing(originals, binding, verse, expected, flags):
    printings = [binding[k] for k in ("primary", "alternate")]
    paths = [_path(r["path"]) for r in printings]
    primary_path, alt_path = paths
    target_path = _path(binding["provider"])
    if (
        len(set(paths + [target_path])) != 3
        or len({path.parent for path in paths + [target_path]}) != 1
        or target_path in originals
    ):
        raise ValueError("Scalar printing needs a separate same-edition provider")
    original, alternate = (deepcopy(originals[path]) for path in paths)
    for root, record in zip((original, alternate), printings, strict=True):
        if _one(_body(root), "./tei:div").get("corresp") != record["root"]:
            raise ValueError("Scalar Scripture occurrence differs from its binding")
        _notes(root, [])
    primary_start, _, nodes = _verses(original, expected)[0]
    segments = [node for node in nodes if node.tag == T + "seg"]
    if (
        len(segments) != 1
        or segments[0].get("source") != verse
        or set(segments[0].attrib) - {"source", "type"}
        or any(node.tag not in {T + "seg", T + "pb"} for node in nodes)
    ):
        raise ValueError(
            "Scalar Scripture default is not one complete literal quotation"
        )
    defaults = deepcopy(nodes)
    next(node for node in defaults if node.tag == T + "seg").attrib.clear()
    if any(
        verse in node.get("corresp", "").split()
        for path, root in originals.items()
        if path.parent == target_path.parent and path != primary_path
        for node in root.iter()
    ):
        raise ValueError("Scalar Scripture printing would create competing providers")
    quote = _one(_body(alternate), ".//tei:seg[@source=$verse]", verse=verse)
    if dict(quote.attrib) != {"source": verse, "type": "quotation"}:
        raise ValueError(
            "Scalar Scripture alternate is not the reviewed literal reading"
        )
    alt_start = _one(
        quote,
        "./tei:milestone[@unit='verse'][@corresp=$id]",
        id=binding["alternate"]["verse_alias"],
    )
    alt_start.set("corresp", verse)
    quote.attrib.clear()
    [other] = _verses(alternate, expected, inline=True)
    _check_literal_printing(alternate, [other])
    if _body(alternate).xpath(".//*[@source]"):
        raise ValueError("Scalar direct reading contains unaccounted attributions")
    block = next((n for n in quote.iterancestors() if n.tag == T + "p"), None)
    if block is None or set(_body(alternate).iter(T + "p")) != {block}:
        raise ValueError("Scalar direct reading must occupy one literal paragraph")
    wrappers = [n for n in block if n is quote or n in quote.iterancestors()]
    if len(wrappers) != 1 or (block.text or "").strip():
        raise ValueError("Scalar direct reading has an unbound row wrapper")
    wrapper = wrappers[0]
    if (wrapper.tail or "").strip() or any(
        node is not wrapper
        and (node.tag not in {T + "pb", T + "milestone"} or (node.tail or "").strip())
        for node in block
    ):
        raise ValueError("Scalar direct reading has words outside the approved span")
    prefix = [node for node in block if node is not wrapper and node.tag == T + "pb"]
    other_start, other_end, other_nodes = other
    if not any(node.tag == T + "pb" for node in other_nodes):
        if len(prefix) != 1:
            raise ValueError("Scalar direct reading has no unique facsimile")
        other = (other_start, other_end, [deepcopy(prefix[0]), *other_nodes])
    project = target_path.parent.name
    provider = deepcopy(alternate)
    section = _one(_body(provider), "./tei:div")
    _publication(provider, printings[1]["root"] + "@" + project, verse + "@" + project)
    section.attrib.pop("corresp")
    section[:] = []
    p = etree.SubElement(section, T + "p")
    start = etree.SubElement(p, T + "milestone", unit="verse", corresp=verse)
    start.tail = primary_start.tail
    p.extend(defaults)
    end = etree.SubElement(p, T + "milestone", unit="verse")
    _scripture_printing_choice((start, end, defaults), other, flags)
    del primary_start.attrib["corresp"]
    retired = {binding["alternate"]["verse_alias"]}
    for node in wrapper.iter(T + "milestone"):
        identity = node.get("corresp")
        if not identity or identity == verse:
            continue
        if not identity.startswith(printings[1]["root"] + "/"):
            raise ValueError("Scalar direct reading would remove an unrelated identity")
        retired.add(identity)
    call = etree.Element(
        JT + "transclude",
        type="flow",
        target=verse + "@" + project,
    )
    call.tail = wrapper.tail
    block.replace(wrapper, call)
    _select_scripture_printing(
        call, flags, alternate=True, identifier="scalar_printing"
    )
    _wordless_rows(_body(alternate))
    _verses(provider, expected)
    return {primary_path: original, alt_path: alternate, target_path: provider}, retired


def factor_scripture_printings(documents, specification):
    """Set two complete printings under one canonical chapter per language."""
    originals = {_path(path): root for path, root in documents}
    kind = specification["extent"]["kind"]
    excerpt = kind == "excerpt"
    scalar = kind == "scalar_verse"
    handlers = {"excerpt": _excerpt_extent, "scalar_verse": _scalar_scripture_extent}
    expected = (
        handlers[kind](originals, specification)
        if kind in handlers
        else _extent(originals, specification)[0]
    )
    work = specification["work"]
    flags = specification["printing_flags"]
    if (
        kind not in {"chapter", "excerpt", "scalar_verse"}
        or set(flags) != {"primary", "alternate"}
        or len(set(flags.values())) != 2
        or any(
            not re.fullmatch(
                re.escape(work.replace(":text:", ":condition:"))
                + r"(?:/[a-z][a-z0-9_]*)+",
                flag,
            )
            for flag in flags.values()
        )
    ):
        raise ValueError(
            "Complete Scripture printings require two chapter-local variants"
        )
    changed, retired, receipts = {}, set(), []
    if specification.get("shape") == "paired_groups" and (
        not excerpt
        or len(specification["witnesses"]) != 2
        or specification.get("default_printing") != "primary"
    ):
        raise ValueError(
            "Paired Scripture excerpt requires two complete witnesses and an explicit default"
        )
    for language, binding in specification["witnesses"].items():
        if excerpt or scalar or binding.get("shape") == "continuous":
            handler = {
                "excerpt": _excerpt_scripture_printing,
                "scalar_verse": _scalar_scripture_printing,
            }.get(kind, _continuous_scripture_alternative)
            if excerpt and specification.get("shape") == "paired_groups":
                outputs, aliases = _paired_scripture_excerpt(
                    originals, binding, work, expected, flags, specification
                )
            else:
                outputs, aliases = handler(originals, binding, work, expected, flags)
            if outputs.keys() & changed.keys() or any(
                root.get(X + "lang") != language for root in outputs.values()
            ):
                raise ValueError("Continuous printing differs from its bound edition")
            changed.update(outputs)
            retired.update(aliases)
            receipts.append(
                {"language": language, "chapter": work, "verses": len(expected)}
            )
            continue
        primary, alternate, rows = (
            binding[key] for key in ("primary", "alternate", "rows")
        )
        primary_path, alt_path, row_path = (
            _path(r["path"]) for r in (primary, alternate, rows)
        )
        destination = _path(binding["provider"])
        paths = {primary_path, alt_path, row_path, destination}
        if (
            len(paths) != 4
            or paths.intersection(changed)
            or len({p.parent for p in paths}) != 1
            or destination in originals
        ):
            raise ValueError(
                "Scripture printings require four distinct same-edition paths"
            )
        canonical, second, row = (
            deepcopy(originals[p]) for p in (primary_path, alt_path, row_path)
        )
        if any(root.get(X + "lang") != language for root in (canonical, second, row)):
            raise ValueError("Scripture printing languages differ from their bindings")
        project = destination.parent.name
        first_context = _one(
            _body(canonical), "./tei:div[@corresp=$id]", id=primary["root"]
        )
        first_chapter = _one(first_context, "./tei:div[@corresp=$work]", work=work)
        if list(first_context) != [first_chapter] or (first_context.text or "").strip():
            raise ValueError("Primary chapter is not the complete printing")
        primary_ranges = _verses(canonical, expected)
        if len({start.getparent() for start, _, _ in primary_ranges}) != len(expected):
            raise ValueError("Primary printings need one paragraph per verse")
        alternate_ranges = _alternate_scripture_ranges(second, alternate, expected)
        _check_literal_printing(canonical, primary_ranges)
        _check_literal_printing(second, alternate_ranges)
        occurrence = deepcopy(canonical)
        primary_old_ranges = _verses(occurrence, expected)
        primary_note = _note(occurrence, primary["citation"])
        if (
            primary_note.get("type") != "citation"
            or primary_note.get("target") != expected[0] + "@" + project
            or len(occurrence.xpath(".//tei:standOff/tei:note", namespaces=NS)) != 1
        ):
            raise ValueError(
                "Primary citation must bind exactly to the opening reading"
            )
        alt_notes = _notes(second, alternate["notes"])
        if len(alt_notes) != 1 or alt_notes[0][1]["owner"] != "caller":
            raise ValueError("Alternative chapter needs its original local citation")
        alt_anchor = _anchor(second, alt_notes[0][0].get("target"))
        p_alt = alternate_ranges[0][0].getparent()
        if any(start.getparent() is not p_alt for start, _, _ in alternate_ranges):
            raise ValueError("Alternative standalone printing paragraph shape changed")
        if alt_anchor.getparent() is not p_alt or p_alt.index(
            alt_anchor
        ) >= p_alt.index(alternate_ranges[0][0]):
            raise ValueError("Alternative citation is not at its original opening")
        retired.update(
            _row_occurrences(
                row,
                rows,
                expected,
                alternate_ranges,
                project,
                alt_notes,
                flow=True,
            )
        )
        row_calls = _body(row).xpath(".//j:transclude", namespaces=NS)
        for number, call in enumerate(row_calls, 1):
            _select_scripture_printing(
                call, flags, alternate=True, identifier=f"alternate_printing_{number}"
            )
        for number, (verse, first, other, previous) in enumerate(
            zip(
                expected,
                primary_ranges,
                alternate_ranges,
                primary_old_ranges,
                strict=True,
            ),
            1,
        ):
            _scripture_printing_choice(first, other, flags)
            old_start, old_end, old_content = previous
            old_start.tail = None
            for child in old_content:
                child.getparent().remove(child)
            call = etree.Element(
                JT + "transclude", target=verse + "@" + project, type="flow"
            )
            old_end.addprevious(call)
            _drop(old_start)
            _drop(old_end)
            if number == 1:
                identifier = "primary_printing_opening"
                primary_note.set("target", "#" + identifier)
                call.set(X + "id", identifier)
            _select_scripture_printing(
                call, flags, alternate=False, identifier=f"primary_printing_{number}"
            )
        # The transmission envelopes on the secondary pure reading are obsolete;
        # its printed chapter remains one paragraph and keeps its local citation.
        retired.update(x["alias"] for x in alternate["verses"])
        for node in list(p_alt):
            if node is alt_anchor:
                continue
            if node.tag == T + "milestone" and node.get("corresp"):
                identity = node.get("corresp")
                if identity not in expected and not identity.startswith(
                    alternate["root"] + "/"
                ):
                    raise ValueError(
                        "Alternative chapter contains an unrelated local identity"
                    )
                if identity not in expected:
                    retired.add(identity)
            p_alt.remove(node)
        p_alt.text = None
        alt_anchor.tail = None
        chapter_call = etree.SubElement(
            p_alt, JT + "transclude", target=work + "@" + project, type="flow"
        )
        _select_scripture_printing(
            chapter_call, flags, alternate=True, identifier="alternate_whole_printing"
        )
        # The canonical publication carries the two text printings, without the
        # service-position mappings or Torah citation in the primary occurrence.
        primary_pages = {
            tuple(sorted(_page_of(node).items()))
            for node in first_chapter.xpath(
                ".//j:option[@corresp=$flag]//tei:pb",
                namespaces=NS,
                flag=flags["primary"],
            )
        }
        for page in first_chapter.xpath(
            ".//tei:pb[not(ancestor::j:option)]", namespaces=NS
        ):
            if (
                len(primary_pages) != 1
                or tuple(sorted(_page_of(page).items())) not in primary_pages
            ):
                raise ValueError(
                    "Fixed page marker is not a redundant primary scan marker"
                )
            _drop(page)
        for node in list(first_chapter.iter(T + "milestone")):
            identity = node.get("corresp", "")
            if identity.startswith(primary["root"] + "/"):
                _drop(node)
            elif identity and identity not in expected:
                raise ValueError("Primary chapter carries a foreign text mapping")
        if any(n.tag == T + "head" for n in first_chapter.iter()):
            raise ValueError("Primary chapter has unreviewed local paratext")
        first_chapter.tail = None
        first_context.getparent().replace(first_context, first_chapter)
        for standoff in list(canonical.findall(T + "standOff")):
            if standoff.get("type") != "notes":
                raise ValueError("Unexpected primary Scripture standoff content")
            canonical.remove(standoff)
        _publication(canonical, primary["root"] + "@" + project, work + "@" + project)
        _one(_body(occurrence), "./tei:div/tei:div[@corresp=$id]", id=work).attrib.pop(
            "corresp"
        )
        identities = {work, *expected}
        for path, root in originals.items():
            if (
                path != primary_path
                and path.parent == destination.parent
                and any(
                    identities.intersection(node.get("corresp", "").split())
                    for node in root.iter()
                )
            ):
                raise ValueError(
                    "Scripture variant would create a competing canonical provider"
                )
        _verses(canonical, expected)
        _wordless_rows(_body(occurrence))
        _wordless_rows(_body(second))
        _tidy_chapter_indentation(canonical)
        changed.update(
            {
                primary_path: occurrence,
                alt_path: second,
                row_path: row,
                destination: canonical,
            }
        )
        receipts.append(
            {"language": language, "chapter": work, "verses": len(expected)}
        )
    _check_retired_references(originals, changed, retired)
    return sorted(changed.items()), {"work": work, "witnesses": receipts}
