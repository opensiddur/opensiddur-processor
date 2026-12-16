"""Apply reviewed name decisions with bounded, pointing-sensitive literal context.

This supplements the shared general vocabulary. It never infers a God-reference
from a bare office (king, father, master), an adjective or a word's spelling.
"""

import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache

from lxml import etree

from .divine_name_context_data import CONTEXT_NAMES, EDITION_CONTEXT_NAMES

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
NAME = J + "divineName"
_HISTORICAL_TITLES = ContextVar("historical_title_marking", default=False)


@contextmanager
def historical_title_marking():
    """Reproduce authenticated old recipe inputs; never use for final output.

    The caller must verify the complete correction contract and preimages
    before entering, and run current-policy cleanup/audit after leaving.
    """
    token = _HISTORICAL_TITLES.set(True)
    try:
        yield
    finally:
        _HISTORICAL_TITLES.reset(token)


BLOCKS = frozenset(
    T + tag for tag in ("p", "l", "ab", "head", "note", "rdg", "lem")
) | {J + "option"}


def normalized_map(text):
    """NFKD/space comparison text and exact original grapheme boundaries."""
    clusters = []
    for index, character in enumerate(text):
        if unicodedata.combining(character) and clusters:
            clusters[-1][1] = index + 1
        else:
            clusters.append([index, index + 1])
    chars, starts, ends = [], [], []
    for a, b in clusters:
        for character in unicodedata.normalize("NFKD", text[a:b]):
            character = " " if character.isspace() else character
            if character == " " and chars and chars[-1] == " ":
                ends[-1] = b
            else:
                chars.append(character)
                starts.append(a)
                ends.append(b)
    return "".join(chars), starts, ends


def joined_letter(text, index):
    """The base letter of the preceding grapheme, including pointed Hebrew."""
    while index >= 0 and (
        unicodedata.combining(text[index]) or text[index] == "\u034f"
    ):
        index -= 1
    return index >= 0 and text[index].isalpha()


def text_fields(root):
    """All text fields and their offsets, including tails but not root.tail."""
    fields, ranges = [], {}
    offset = 0

    def visit(node):
        nonlocal offset
        start = offset
        if node.text and isinstance(node.tag, str):
            fields.append((node, "text", offset, offset + len(node.text)))
            offset += len(node.text)
        for child in node:
            visit(child)
            if child.tail:
                fields.append((child, "tail", offset, offset + len(child.tail)))
                offset += len(child.tail)
        ranges[node] = (start, offset)

    visit(root)
    return fields, ranges


def block_view(block):
    """The block's words, excluding nested blocks such as speaker notes."""
    fields, ranges = text_fields(block)
    parts, positions, selected = [], [], []
    for node, attr, a, b in fields:
        owner = node if attr == "text" else node.getparent()
        ancestors = [owner, *owner.iterancestors()]
        nearest = next((n for n in ancestors if n.tag in BLOCKS), block)
        if nearest is not block:
            continue
        value = getattr(node, attr)
        parts.append(value)
        positions.extend(range(a, b))
        selected.append((node, attr, a, b))
    return "".join(parts), positions, fields, ranges


@lru_cache(maxsize=2)
def compiled_contexts(historical=False):
    rows = [(row, None) for row in CONTEXT_NAMES]
    rows.extend(
        (row, project)
        for project, contexts in EDITION_CONTEXT_NAMES.items()
        for row in contexts
    )
    from .divine_name_policy_context_data import EXPANDED_CONTEXTS

    rows.extend(EXPANDED_CONTEXTS)
    if historical:
        from .divine_name_title_context_data import HISTORICAL_TITLE_CONTEXTS

        rows.extend(HISTORICAL_TITLE_CONTEXTS)
    return _compile_context_rows(tuple(rows))


@lru_cache(maxsize=8)
def _compile_context_rows(rows):
    trie = {}
    for row, project in rows:
        language, before, name, after, typ, left, right = row[:7]
        branch = trie
        for character in name:
            branch = branch.setdefault(character, {})
        branch.setdefault(None, []).append((row, project))
    return trie


def context_matches(
    root,
    *,
    skipped,
    language,
    excluded=None,
    project_for_field=None,
    rows=None,
    include_marked=False,
    all_matches=False,
):
    """Return uncovered, nonoverlapping block intervals; make no changes."""
    trie = (
        compiled_contexts(_HISTORICAL_TITLES.get())
        if rows is None
        else _compile_context_rows(tuple(rows))
    )
    excluded = excluded or {}
    scopes = [
        n
        for n in root.iter(T + "text", T + "standOff")
        if not any(a.tag in {T + "text", T + "standOff"} for a in n.iterancestors())
    ] or [root]
    for block in (n for scope in scopes for n in scope.iter()):
        if block.tag not in BLOCKS or skipped(block):
            continue
        view, raw_positions, fields, ranges = block_view(block)
        text, starts, ends = normalized_map(view)
        candidates = []
        for start in range(len(text)):
            branch, end = trie, start
            while end < len(text) and text[end] in branch:
                branch = branch[text[end]]
                end += 1
                for row, project in branch.get(None, ()):
                    lang, before, _name, after, typ, left, right = row[:7]
                    joined_left, joined_right = (
                        row[7:] if len(row) == 9 else (False, False)
                    )
                    if joined_letter(text, start - 1) != joined_left:
                        continue
                    if (end < len(text) and text[end].isalpha()) != joined_right:
                        continue
                    if end < len(text) and (
                        unicodedata.combining(text[end]) or text[end] == "\u034f"
                    ):
                        continue
                    prefix, suffix = text[:start].strip(), text[end:].strip()
                    if not (prefix.endswith(before) and suffix.startswith(after)):
                        continue
                    if (left and prefix != before) or (right and suffix != after):
                        continue
                    a = raw_positions[starts[start]]
                    b = raw_positions[ends[end - 1] - 1] + 1
                    touched = [
                        (n, attr) for n, attr, lo, hi in fields if lo < b and hi > a
                    ]
                    if project is not None and (
                        project_for_field is None
                        or any(
                            project_for_field(n, attr) != project for n, attr in touched
                        )
                    ):
                        continue
                    owners = [
                        n if attr == "text" else n.getparent() for n, attr in touched
                    ]
                    if not owners or any(skipped(n) for n in owners):
                        continue
                    langs = [language(n).lower() for n in owners]
                    if lang == "en" and not all(v.startswith("en") for v in langs):
                        continue
                    if lang == "he" and any(v.startswith(("yi", "lad")) for v in langs):
                        continue
                    if any(lo < b and hi > a for lo, hi in excluded.get(block, ())):
                        continue
                    existing = list(block.iter(NAME))
                    if not include_marked and any(
                        ranges[n][0] <= a and b <= ranges[n][1] for n in existing
                    ):
                        continue
                    # A reviewed interval may enclose a previous whole name, but
                    # may not cut through it or silently discard its type.
                    for n in () if include_marked else existing:
                        lo, hi = ranges[n]
                        if lo < b and hi > a and not (a <= lo and hi <= b):
                            raise ValueError(
                                "Crossing reviewed Divine Name annotations"
                            )
                        if a <= lo < hi <= b and n.get("type") and n.get("type") != typ:
                            raise ValueError("Conflicting reviewed Divine Name type")
                        if a <= lo < hi <= b and set(n.attrib) - {"type"}:
                            raise ValueError(
                                "Reviewed name would discard existing name attributes"
                            )
                    candidates.append((a, b, typ))
        types_by_interval = {}
        for a, b, typ in candidates:
            if (a, b) in types_by_interval and types_by_interval[a, b] != typ:
                raise ValueError(
                    "Conflicting reviewed Divine Name types for same interval"
                )
            types_by_interval[a, b] = typ
        if all_matches:
            for a, b, typ in sorted(set(candidates)):
                yield block, a, b, typ
            continue
        kept = []
        for candidate in sorted(
            set(candidates), key=lambda v: (v[0], -v[1], v[2] or "")
        ):
            if kept and candidate[0] < kept[-1][1]:
                if candidate[1] > kept[-1][1]:
                    raise ValueError("Crossing reviewed Divine Name decisions")
                continue
            kept.append(candidate)
        for a, b, typ in kept:
            yield block, a, b, typ


def title_exclusions(root, *, skipped, language, project_for_field=None):
    """Current negative contexts override positives, except in authenticated replay."""
    if _HISTORICAL_TITLES.get():
        return {}
    from .divine_name_title_context_data import REJECTED_TITLE_CONTEXTS

    excluded = {}
    for block, a, b, _ in context_matches(
        root,
        skipped=skipped,
        language=language,
        project_for_field=project_for_field,
        rows=REJECTED_TITLE_CONTEXTS,
        include_marked=True,
        all_matches=True,
    ):
        excluded.setdefault(block, []).append((a, b))
    return excluded


def _append_text(parent, text):
    if not text:
        return
    if len(parent):
        parent[-1].tail = (parent[-1].tail or "") + text
    else:
        parent.text = (parent.text or "") + text


def _validate_interval(block, a, b):
    """Reject unsupported crossings before any of the collected marks is written."""
    _, ranges = text_fields(block)
    for child in block:
        lo, hi = ranges[child]
        if lo <= a < b <= hi:
            return _validate_interval(child, a - lo, b - lo)
    for child in block:
        lo, hi = ranges[child]
        if lo < b and hi > a and not (a <= lo and hi <= b):
            raise ValueError("Reviewed name crosses an inline container: " + child.tag)
        enclosed = (a <= lo and hi <= b and lo != hi) or a < lo < b
        if enclosed and any(node.tag in BLOCKS for node in child.iter()):
            raise ValueError("Reviewed name crosses an unrelated block")


def wrap_interval(block, a, b, typ):
    """Wrap an exact range, retaining all inline markup and source characters."""
    fields, ranges = text_fields(block)
    # Descend to the smallest container that owns the full interval.
    for child in block:
        lo, hi = ranges[child]
        if lo <= a < b <= hi:
            return wrap_interval(child, a - lo, b - lo, typ)
    for child in block:
        lo, hi = ranges[child]
        if lo < b and hi > a and not (a <= lo and hi <= b):
            raise ValueError("Reviewed name crosses an inline container: " + child.tag)
        enclosed = (a <= lo and hi <= b and lo != hi) or a < lo < b
        if enclosed and any(node.tag in BLOCKS for node in child.iter()):
            raise ValueError("Reviewed name crosses an unrelated block")
    # Enlarging a prior mark must not discard identifiers or presentation metadata.
    # A name's type is semantic and has already been checked above.
    for name in block.iter(NAME):
        lo, hi = ranges[name]
        if a <= lo < hi <= b and set(name.attrib) - {"type"}:
            raise ValueError("Reviewed name would discard existing name attributes")
    original = "".join(block.itertext())
    tokens = []
    if block.text:
        tokens.append((0, len(block.text), block.text))
    for child in list(block):
        lo, hi = ranges[child]
        tail = child.tail or ""
        tokens.append((lo, hi, child))
        if tail:
            tokens.append((hi, hi + len(tail), tail))
        child.tail = None
        block.remove(child)
    block.text = None
    mark = etree.Element(NAME, nsmap={"j": J[1:-1]})
    if typ:
        mark.set("type", typ)
    attached = False

    def destination():
        nonlocal attached
        if not attached:
            block.append(mark)
            attached = True
        return mark

    for lo, hi, value in tokens:
        if isinstance(value, str):
            if lo < a:
                _append_text(block, value[: max(0, min(hi, a) - lo)])
            start, stop = max(lo, a), min(hi, b)
            if start < stop:
                _append_text(destination(), value[start - lo : stop - lo])
            if hi > b:
                _append_text(block, value[max(0, b - lo) :])
        elif (a <= lo and hi <= b and lo != hi) or a < lo < b:
            destination().append(value)
        else:
            block.append(value)
    if not attached:
        raise ValueError("Empty reviewed Divine Name range")
    etree.strip_tags(mark, NAME)
    if "".join(block.itertext()) != original:
        raise ValueError("Reviewed Divine Name annotation changed source characters")
    return mark


def mark_context_names(
    root, *, skipped, language, excluded=None, project_for_field=None
):
    matches = list(
        context_matches(
            root,
            skipped=skipped,
            language=language,
            excluded=excluded,
            project_for_field=project_for_field,
        )
    )
    # Reverse offsets within each block, so earlier text positions stay valid.
    for block, a, b, _typ in matches:
        _validate_interval(block, a, b)
    for block, a, b, typ in reversed(matches):
        wrap_interval(block, a, b, typ)
    return len(matches)
