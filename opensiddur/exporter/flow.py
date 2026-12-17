"""Flow transclusion: render a range inside the caller's own block.

``j:transclude type="flow"`` sits between the other two types. Like an external
transclusion, and unlike an inline one, it keeps Names, quotations, choices,
page markers, anchors, conditions, annotations and provenance. Only the
provider's paragraph, line and line-group boundaries yield, so the caller's
existing paragraph, anonymous block or line is the block.
"""

import re
import unicodedata

from .constants import JLPTEI_NAMESPACE, PROCESSING_NAMESPACE, TEI_NS, XML_NS
from .urn import split_project, split_range
from .xml_id_ref import parse_file_fragment_ref

T = "{" + TEI_NS + "}"
J = "{" + JLPTEI_NAMESPACE + "}"
P = "{" + PROCESSING_NAMESPACE + "}"
ALIGNMENT_TARGET = P + "alignment-target"
XML_SPACE = "{" + XML_NS + "}space"
CALLER_BLOCKS = {T + name for name in ("l", "p", "ab")}
COMPOSITION_BLOCKS = {T + name for name in ("body", "div", "lg")}
SOURCE_BLOCKS = CALLER_BLOCKS | COMPOSITION_BLOCKS
BOOKKEEPING = {T + name for name in ("anchor", "milestone", "note", "pb")} | {
    J + name for name in ("conditional", "endConditional", "declare", "endDeclare")
}
NONRECITATION = BOOKKEEPING | {T + "fs", T + "standOff"}
UNSUPPORTED = {T + name for name in ("head", "list", "table", "figure")} | {
    P + "parallel"
}
CANONICAL_TEXT = tuple(
    "urn:x-opensiddur:text:" + namespace + ":"
    for namespace in ("prayer", "poem", "bible")
)
_BIBLE_VERSE = re.compile(
    r"(urn:x-opensiddur:text:bible:[a-z][a-z0-9_]*/[1-9][0-9]*)/([1-9][0-9]*)"
)
_EXACT_BLOCK = re.compile(r"/[a-z][a-z0-9_-]*/[a-z][a-z0-9_]*#[a-zA-Z_][a-zA-Z0-9_.-]*")
_POEM_PART = re.compile(
    r"(urn:x-opensiddur:text:poem:[a-z][a-z0-9_]*)"
    r"(?:/[a-z0-9][a-z0-9_]*)+"
)


def exact_block_pointer(target):
    """Accept only a project-qualified, non-ranged XML id for local projection."""
    return parse_file_fragment_ref(target) if _EXACT_BLOCK.fullmatch(target) else None


def requested(element):
    """A flow call, in authored (``j:transclude``) or compiled (``p:transclude``) form."""
    return element.get("type") == "flow"


def _one_chapter_range(target, end):
    start, project = split_project(target)
    finish, end_project = split_project(end)
    first = _BIBLE_VERSE.fullmatch(start)
    last = _BIBLE_VERSE.fullmatch(finish)
    return (
        first is not None
        and last is not None
        and "#" not in end
        and project == end_project
        and first[1] == last[1]
        and int(first[2]) < int(last[2])
    )


def _one_poem_range(target, end):
    """Both endpoints name distinct, disjoint parts of one poem in one edition."""
    start, project = split_project(target)
    finish, end_project = split_project(end)
    first = _POEM_PART.fullmatch(start)
    last = _POEM_PART.fullmatch(finish)
    return (
        first is not None
        and last is not None
        and bool(project)
        and project == end_project
        and first[1] == last[1]
        and start != finish
        and not start.startswith(finish + "/")
        and not finish.startswith(start + "/")
    )


def validate_call(element):
    """Require one canonical or exact local block call inside a wordless caller."""
    if not requested(element):
        return
    parent = element.getparent()
    target = element.get("target", "")
    bare, _ = split_project(target)
    local = exact_block_pointer(target)
    end = element.get("targetEnd")
    if (
        parent is None
        or parent.tag not in CALLER_BLOCKS
        or (
            end is not None
            and not (_one_chapter_range(target, end) or _one_poem_range(target, end))
        )
        or (
            not local
            and (
                not target.startswith(CANONICAL_TEXT)
                or "#" in target
                or split_range(bare) is not None
            )
        )
        or (parent.text or "").strip()
        or any((child.tail or "").strip() for child in parent)
        or any(
            child is not element and child.tag not in BOOKKEEPING for child in parent
        )
    ):
        raise ValueError(
            "Flow transclusion requires one exact call in a wordless p, ab or l"
        )


def alignment_target(element, open_ancestors=()):
    """The shared text key for the whole authored row, including its lead-ins."""
    block = element
    if element.tag in {T + "lg", T + "div"}:
        if len(element) != 1 or element[0].tag not in CALLER_BLOCKS:
            return None
        block = element[0]
    elif element.tag in CALLER_BLOCKS:
        parent = element.getparent()
        if (
            parent is not None
            and parent in open_ancestors
            and parent.tag in {T + "lg", T + "div"}
            and len(parent) == 1
        ):
            return None  # The one-block wrapper owns the row boundary.
    else:
        return None
    calls = [
        child for child in block if child.tag == J + "transclude" and requested(child)
    ]
    if len(calls) != 1:
        return None
    validate_call(calls[0])
    if calls[0].get("targetEnd") or exact_block_pointer(calls[0].get("target")):
        # Its first part does not name the whole row; retain any genuinely
        # shared occurrence correspondence, but do not infer text alignment.
        return None
    return split_project(calls[0].get("target"))[0]


def project(compiled):
    """Make compiled source block carriers transparent to display layout."""
    previous, boundary = "", False

    def field(node, name):
        nonlocal previous, boundary
        value = getattr(node, name)
        if not value:
            return
        if (
            boundary
            and previous
            and not previous.isspace()
            and previous not in "־\u2060\ufeff\u00ad"
            and not value[0].isspace()
            and value[0] not in ",.;:!?)]}׃־\u2060\ufeff"
            and not unicodedata.category(value[0]).startswith("M")
        ):
            setattr(node, name, " " + value)
        previous, boundary = value[-1], False

    def discard_indentation(node, name):
        value = getattr(node, name)
        if value and "\n" in value and not value.strip(" \t\n\r"):
            setattr(node, name, None)

    def walk(node, preserve_space):
        nonlocal boundary
        if node.tag in NONRECITATION or node.get(P + "local-instruction") == "true":
            return
        if node.tag in UNSUPPORTED:
            raise ValueError(
                "Flow transclusion cannot flatten a heading, list, table or parallel block"
            )
        word_layout = node.get(XML_SPACE)
        preserve_space = (
            preserve_space if word_layout is None else word_layout == "preserve"
        )
        # These source containers are about to become inline. Formatting
        # between their children would then turn into visible word space,
        # especially immediately after a source backlink.
        structural_indent = node.tag in COMPOSITION_BLOCKS and not preserve_space
        if structural_indent:
            discard_indentation(node, "text")
        block = node.tag in SOURCE_BLOCKS
        if block:
            node.tag = T + "seg"
            boundary = True
        field(node, "text")
        for child in node:
            walk(child, preserve_space)
            if structural_indent:
                discard_indentation(child, "tail")
            field(child, "tail")
        if block:
            boundary = True

    inherited_space = next(
        (
            parent.get(XML_SPACE)
            for parent in compiled.iterancestors()
            if XML_SPACE in parent.attrib
        ),
        None,
    )
    walk(compiled, inherited_space == "preserve")
