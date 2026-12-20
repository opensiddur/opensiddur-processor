"""Instructions attached to one call, at real anchors inside its selected text."""

import hashlib
import unicodedata
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path

from lxml import etree

from .constants import JLPTEI_NAMESPACE, PROCESSING_NAMESPACE, RUBRIC_NOTE_TYPES, TEI_NS
from .xml_id_ref import parse_file_fragment_ref

T = "{" + TEI_NS + "}"
J = "{" + JLPTEI_NAMESPACE + "}"
P = "{" + PROCESSING_NAMESPACE + "}"
X = "{http://www.w3.org/XML/1998/namespace}"
LOCAL_GROUP = P + "local-instruction"


@contextmanager
def call_frame(processor, call):
    """Scope local instructions to the actual source call, including nested calls."""
    key = (processor.project, processor.file_name, call.getroottree().getpath(call))
    stack = processor.linear_data.local_instruction_calls
    stack.append(key)
    try:
        yield
    finally:
        if not stack or stack.pop() != key:
            raise ValueError("Unbalanced call-local instruction scope")


def active_reference(reference, linear_data):
    return (
        reference.local_scope is not None
        and (reference.project, reference.file_name, reference.local_scope)
        in linear_data.local_instruction_calls
    )


def is_compiling(reference, linear_data):
    return (reference.project, reference.file_name, reference.element_path) in (
        linear_data.compiling_local_instructions
    )


def validate_targets(processor, call, selected):
    """Require each interior instruction to name an anchor in this selected range.

    A documentary annotation pointer is a file/anchor, never an alignment or new
    canonical text identity. A missing, foreign or out-of-range anchor fails.
    """
    children = list(call)
    if not children:
        return
    if (call.get("type") or "external") not in ("external", "flow"):
        raise ValueError(
            "Interior instructions require an external or flow transclusion"
        )
    if (
        len(children) != 1
        or children[0].tag != T + "standOff"
        or children[0].get("type") != "notes"
    ):
        raise ValueError("A call may contain one notes standOff only")
    if (
        (call.text or "").strip()
        or (children[0].tail or "").strip()
        or (children[0].text or "").strip()
    ):
        raise ValueError("A call cannot contain unbound literal words")
    start, end = selected.start, selected.end
    if (start.project, start.file_name) != (end.project, end.file_name):
        raise ValueError("Interior instructions require a single-file selected range")
    tree = processor.linear_data.xml_cache.parse_xml(
        start.project, start.file_name
    ).getroot()
    namespaces = {k: v for k, v in tree.nsmap.items() if k}
    namespaces.setdefault("tei", TEI_NS)
    namespaces.setdefault("j", JLPTEI_NAMESPACE)
    first = tree.xpath(start.element_path, namespaces=namespaces)
    last = tree.xpath(end.end_element_path or end.element_path, namespaces=namespaces)
    if len(first) != 1 or len(last) != 1:
        raise ValueError("Interior instruction range bounds must resolve uniquely")
    positions = {n: i for i, n in enumerate(tree.iter())}
    a = positions[first[0]]
    z = max(positions[n] for n in last[0].iter())
    for note in children[0]:
        if note.tag != T + "note" or note.get("type") not in RUBRIC_NOTE_TYPES:
            raise ValueError(
                "Call-local annotations must be instructions or descriptions"
            )
        target = note.get("target", "")
        pointer = parse_file_fragment_ref(target)
        if pointer is None or note.get("targetEnd") is not None:
            raise ValueError(
                "An interior instruction requires a single file/anchor target"
            )
        if (pointer.project, pointer.file_stem) != (
            start.project,
            Path(start.file_name).stem,
        ):
            raise ValueError(
                "Interior instruction target is outside the selected source file"
            )
        anchors = tree.xpath("//*[@xml:id=$id]", id=pointer.fragment)
        if (
            len(anchors) != 1
            or anchors[0].tag != T + "anchor"
            or not a <= positions[anchors[0]] <= z
        ):
            raise ValueError(
                "Interior instruction anchor is missing or outside the selected range"
            )
        if (note.tail or "").strip():
            raise ValueError("Call-local standOff contains unbound words")


def condition_slot(processor, original):
    """Lower a local whole-note condition through the normal conditional pipeline.

    The placeholder is replaced by the already selected/compiled instruction.
    This retains electronic unknown conditions around the whole rubric, without
    compiling its wording twice or re-running instruction substitution.
    """
    group = etree.Element(T + "seg", type=original.get("type"))
    group.set(LOCAL_GROUP, "true")
    identity = (
        "local_instruction_"
        + hashlib.sha256(
            repr(
                (
                    processor.linear_data.local_instruction_calls,
                    original.getroottree().getpath(original),
                )
            ).encode()
        ).hexdigest()[:24]
    )
    condition = original.find(J + "condition")
    if condition is not None:
        opener = deepcopy(condition)
        opener.tag = J + "conditional"
        opener.set(X + "id", identity)
        opener.tail = None
        group.append(opener)
    placeholder = etree.SubElement(group, T + "anchor")
    placeholder.set(X + "id", identity + "_slot")
    if condition is not None:
        etree.SubElement(group, J + "endConditional", target="#" + identity)
    processor.root_tree = group
    compiled = processor.process(group)
    slots = list(compiled.iter(T + "anchor"))
    if not slots:
        return None
    if len(slots) != 1:
        raise ValueError("Interior instruction condition produced an ambiguous slot")
    return compiled, slots[0]


def fill_slot(slot, note):
    group, placeholder = slot
    note.tail = placeholder.tail
    placeholder.getparent().replace(placeholder, note)
    opener, closer = group.find(J + "conditional"), group.find(J + "endConditional")
    if opener is not None and closer is not None:
        for edge, marker in (("before", opener), ("after", closer)):
            if note.get(P + "rubric-space-" + edge) == "true":
                marker.set(P + "rubric-boundary-" + edge, "true")
        note.set(P + "rubric-spaces-on-markers", "true")
    return group


def repoint_instruction(processor, compiled, source):
    """Point the instruction at the callee's compiled anchor, never its caller."""
    pointer = parse_file_fragment_ref(source.get("target", ""))
    if pointer is None or (pointer.project, pointer.file_stem) != (
        processor.project,
        Path(processor.file_name).stem,
    ):
        raise ValueError("Interior instruction is being set outside its source")
    tree = processor.linear_data.xml_cache.parse_xml(
        processor.project, processor.file_name
    )
    (anchor,) = tree.xpath("//*[@xml:id=$id]", id=pointer.fragment)
    namespaces = {"tei": TEI_NS}
    eligible = (
        "[not(ancestor::tei:note or ancestor::tei:fs or ancestor::tei:teiHeader)]"
    )
    before = anchor.xpath(
        "preceding::text()" + eligible + "[string(.) != ''][1]", namespaces=namespaces
    )
    after = anchor.xpath(
        "following::text()" + eligible + "[string(.) != ''][1]", namespaces=namespaces
    )
    block_tags = {T + name for name in ("p", "ab", "l", "head")}
    block = next(
        (node for node in anchor.iterancestors() if node.tag in block_tags), None
    )

    def within_block(values):
        if not values or block is None:
            return []
        owner = values[0].getparent()
        if values[0].is_tail:
            owner = owner.getparent()
        return values if owner is block or block in owner.iterancestors() else []

    before, after = within_block(before), within_block(after)
    if before and (
        before[0][-1].isalnum()
        or unicodedata.category(before[0][-1]) in {"Mn", "Pe", "Po"}
    ):
        compiled.set(P + "rubric-space-before", "true")
    if after and (after[0][0].isalnum() or unicodedata.category(after[0][0]) == "Ps"):
        compiled.set(P + "rubric-space-after", "true")
    compiled.set("target", "#" + pointer.fragment + "_" + processor._get_path_hash())
    compiled.attrib.pop("targetEnd", None)


def compile_instruction(insertion, owner, original):
    """Exclude only this note while its own words/transclusions are compiled."""
    key = (owner.project, owner.file_name, original.getroottree().getpath(original))
    active = insertion.linear_data.compiling_local_instructions
    if key in active:
        raise ValueError("A local instruction cannot compile itself")
    active.add(key)
    try:
        return _compile_instruction(insertion, owner, original)
    finally:
        active.remove(key)


def _compile_instruction(insertion, owner, original):
    """Select wording only after the original place's condition has admitted it."""
    from .compiler import CompilerProcessor, _AnnotationCommand

    gate_processor = CompilerProcessor(
        insertion.project,
        insertion.file_name,
        linear_data=insertion.linear_data,
        reference_database=insertion._refdb,
    )
    slot = condition_slot(gate_processor, original)
    if slot is None:
        return None
    alternatives, command = owner._annotate(original, root=owner.root_tree)
    if command == _AnnotationCommand.OMIT:
        return None
    if command == _AnnotationCommand.REPLACE:
        if len(alternatives) != 1 or alternatives[0].tag != T + "note":
            raise ValueError("An interior instruction wording must remain one note")
        note = alternatives[0]
    else:
        # Process the actual immutable source node. The normal condition handler
        # omits its metadata; retaining source ancestry keeps nested calls bound
        # to the same occurrence paths recorded in the reference database.
        note = owner.process(original)
    if note.get(X + "lang") is None:
        language = owner._get_in_scope_language(original)
        if language:
            note.set(X + "lang", language)
    repoint_instruction(insertion, note, original)
    return fill_slot(slot, note)
