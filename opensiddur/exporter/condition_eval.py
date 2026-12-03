"""Parse and evaluate j:conditional feature structures."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

from lxml import etree
from lxml.etree import ElementBase

from opensiddur.exporter.conditional_settings import (
    J_ALL,
    J_ANY,
    J_NONE,
    J_ONE,
    TEI_FS,
    TEI_NOTE,
    fs_features,
    parse_f_value,
)
from opensiddur.exporter.constants import PROCESSING_NAMESPACE, is_element_node
from opensiddur.exporter.feature_registry import require_valid_fs
from opensiddur.exporter.linear import NumericValue, TwilightValue, Undefined


class TriState(StrEnum):
    TRUE = "true"
    FALSE = "false"
    UNDEFINED = "undefined"


class _SettingLookup(Protocol):
    def get_active_setting(self, fs_type: str, feature_name: str) -> Any | None: ...


@dataclass(frozen=True)
class FeatureCondition:
    fs_type: str
    feature_name: str
    value: Any


@dataclass(frozen=True)
class FsCondition:
    fs_type: str
    features: tuple[FeatureCondition, ...]


@dataclass(frozen=True)
class CombinatorCondition:
    op: str  # ALL, ANY, NONE, ONE
    children: tuple[ConditionNode, ...]


ConditionNode = FsCondition | CombinatorCondition


_COMBINATOR_TAGS = {
    J_ALL: "ALL",
    J_ANY: "ANY",
    J_NONE: "NONE",
    J_ONE: "ONE",
}


def _parse_fs_condition(fs_element: ElementBase) -> FsCondition:
    fs_type, features = fs_features(fs_element)
    condition = FsCondition(
        fs_type=fs_type,
        features=tuple(
            FeatureCondition(
                fs_type=fs_type,
                feature_name=f_el.get("name"),
                value=parse_f_value(f_el, in_condition=True),
            )
            for f_el in features
        ),
    )
    # After parsing, so that a malformed value is reported as one.
    require_valid_fs(fs_element, in_condition=True)
    return condition


def _parse_condition_node(element: ElementBase) -> ConditionNode:
    if element.tag == TEI_FS:
        return _parse_fs_condition(element)
    if element.tag in _COMBINATOR_TAGS:
        children = tuple(_parse_condition_node(child) for child in element)
        if not children:
            raise ValueError(f"{element.tag} requires at least one child condition")
        return CombinatorCondition(op=_COMBINATOR_TAGS[element.tag], children=children)
    raise ValueError(f"Unexpected condition element {element.tag!r}")


def _condition_children(conditional_el: ElementBase) -> list[ElementBase]:
    """Return condition AST source children.

    Excluded: tei:note, comments and PIs, and anything the compiler added in its processing
    namespace (an electronic book's p:pinned).
    """
    return [
        child
        for child in conditional_el
        if is_element_node(child)
        and child.tag != TEI_NOTE
        and not child.tag.startswith(f"{{{PROCESSING_NAMESPACE}}}")
    ]


def parse_condition_element(conditional_el: ElementBase) -> ConditionNode:
    """Parse condition specification from a j:conditional or j:condition element."""
    children = _condition_children(conditional_el)
    if not children:
        raise ValueError(
            f"{etree.QName(conditional_el).localname} requires at least one condition child"
        )
    if len(children) == 1:
        return _parse_condition_node(children[0])
    return CombinatorCondition(
        op="ALL",
        children=tuple(_parse_condition_node(child) for child in children),
    )


def _is_undefined(value: Any) -> bool:
    return value is Undefined


def _single_value_match(active: Any, condition: Any) -> TriState:
    if _is_undefined(active) or _is_undefined(condition):
        return TriState.UNDEFINED
    if isinstance(condition, tuple) and condition and condition[0] == "vNot":
        inner = _single_value_match(active, condition[1])
        if inner == TriState.UNDEFINED:
            return TriState.UNDEFINED
        if inner == TriState.TRUE:
            return TriState.FALSE
        return TriState.TRUE
    if isinstance(condition, tuple) and not (condition and condition[0] == "vNot"):
        # tei:vAlt
        results = [_single_value_match(active, alt) for alt in condition]
        return _combine_any(results)
    if isinstance(condition, NumericValue):
        # A declared value reaches the stack as a NumericValue; YAML puts a plain number there.
        active_number = active.value if isinstance(active, NumericValue) else active
        if not isinstance(active_number, (int, float)):
            return TriState.FALSE
        if condition.max_value is not None:
            if condition.value <= active_number <= condition.max_value:
                return TriState.TRUE
            return TriState.FALSE
        return TriState.TRUE if active_number == condition.value else TriState.FALSE
    if isinstance(condition, bool):
        # A binary condition asks whether a value is true, by the conversion programming
        # languages make: 0 and False are false, any other number true. So `binary true` on
        # a day-numbered holiday means "on any day of it", not "on its first day". (An unset
        # value never reaches here: it is undefined, above.)
        active_value = active.value if isinstance(active, NumericValue) else active
        if isinstance(active_value, (int, float)):
            return TriState.TRUE if bool(active_value) == condition else TriState.FALSE
    return TriState.TRUE if active == condition else TriState.FALSE


def _combine_all(results: list[TriState]) -> TriState:
    if not results:
        return TriState.TRUE
    if all(r == TriState.TRUE for r in results):
        return TriState.TRUE
    # A false conjunct settles the conjunction, whatever else is unknown -- Kleene's rule,
    # and checked before undefined for that reason. Deferring to undefined kept text that
    # is known not to be said: a weekday volume declaring musaf false still carried the
    # Festival Musaf Kedushah, because nothing had said whether it was one of the regalim
    # -- and nothing could, the festival weeks having weekdays in them.
    if any(r == TriState.FALSE for r in results):
        return TriState.FALSE
    return TriState.UNDEFINED


def _combine_any(results: list[TriState]) -> TriState:
    if not results:
        return TriState.FALSE
    if any(r == TriState.TRUE for r in results):
        return TriState.TRUE
    if any(r == TriState.UNDEFINED for r in results):
        return TriState.UNDEFINED
    return TriState.FALSE


def _combine_one(results: list[TriState]) -> TriState:
    if not results:
        return TriState.FALSE
    true_count = sum(1 for r in results if r == TriState.TRUE)
    if true_count > 1:
        return TriState.FALSE
    if true_count == 1:
        if any(r == TriState.UNDEFINED for r in results):
            return TriState.UNDEFINED
        return TriState.TRUE
    if any(r == TriState.UNDEFINED for r in results):
        return TriState.UNDEFINED
    return TriState.FALSE


def _combine_none(results: list[TriState]) -> TriState:
    if not results:
        return TriState.TRUE
    if any(r == TriState.TRUE for r in results):
        return TriState.FALSE
    if any(r == TriState.UNDEFINED for r in results):
        return TriState.UNDEFINED
    return TriState.TRUE


def _combine(op: str, results: list[TriState]) -> TriState:
    if op == "ALL":
        return _combine_all(results)
    if op == "ANY":
        return _combine_any(results)
    if op == "ONE":
        return _combine_one(results)
    if op == "NONE":
        return _combine_none(results)
    raise ValueError(f"Unknown combinator {op!r}")


def _evaluate_fs(node: FsCondition, processor: _SettingLookup) -> TriState:
    results: list[TriState] = []
    for feature in node.features:
        active = processor.get_active_setting(feature.fs_type, feature.feature_name)
        if active is None:
            active = Undefined
        results.append(_single_value_match(active, feature.value))
    return _combine_all(results)


def evaluate_condition(node: ConditionNode, processor: _SettingLookup) -> TriState:
    """Evaluate a parsed condition against the processor's active settings.

    Between sunset and nightfall a feature may hold its value on each of two days (a
    TwilightValue). The condition is then decided only if it comes out the same on both: it
    is evaluated whole for the day that is ending and for the day that is beginning, so that
    a condition true either way -- the sixth day or the seventh -- is true.
    """
    if any(
        isinstance(processor.get_active_setting(fs_type, feature_name), TwilightValue)
        for fs_type, feature_name in condition_features(node)
    ):
        ending = _evaluate(node, _OnDay(processor, 0))
        starting = _evaluate(node, _OnDay(processor, 1))
        return ending if ending == starting else TriState.UNDEFINED
    return _evaluate(node, processor)


class _OnDay:
    """A view of the active settings from one of the two days of bein hashmashot."""

    def __init__(self, processor: _SettingLookup, day: int):
        self._processor = processor
        self._day = day

    def get_active_setting(self, fs_type: str, feature_name: str) -> Any:
        value = self._processor.get_active_setting(fs_type, feature_name)
        return value.on_day(self._day) if isinstance(value, TwilightValue) else value


def _evaluate(node: ConditionNode, processor: _SettingLookup) -> TriState:
    if isinstance(node, FsCondition):
        return _evaluate_fs(node, processor)
    return _combine(node.op, [_evaluate(child, processor) for child in node.children])


# ── JSON ─────────────────────────────────────────────────────────────────────
#
# An electronic book carries its undecided conditions to the reader's device as JSON, and
# evaluates them there (html/assets/condition.js). The shapes:
#
#   condition   {"op": "all"|"any"|"none"|"one", "args": [condition, ...]}
#               {"fs": "<tei:fs/@type>", "f": [{"name": "<tei:f/@name>", "v": <value>}, ...]}
#   value       true | false                      tei:binary
#               "<text>"                          tei:string, tei:symbol
#               {"num": n} | {"num": n, "max": m} tei:numeric
#               {"undefined": true}               tei:default, tei:symbol[@value='undefined']
#               {"alt": [value, ...]}             tei:vAlt
#               {"not": value}                    tei:vNot
#
# A *setting* -- an active value, rather than one a condition asks for -- is true, false, a
# string, a plain number (as YAML gives it), {"num": n} (as a tei:numeric declaration gives
# it), null for undefined, or {"twilight": [ending, starting]} for a value bein hashmashot
# gives on each of the two days. A binary condition reads either kind of number by its truth:
# zero is false, anything else true.


def _condition_value_to_json(value: Any) -> Any:
    if value is Undefined:
        return {"undefined": True}
    if isinstance(value, NumericValue):
        encoded = {"num": value.value}
        if value.max_value is not None:
            encoded["max"] = value.max_value
        return encoded
    if isinstance(value, tuple):
        if value and value[0] == "vNot":
            return {"not": _condition_value_to_json(value[1])}
        return {"alt": [_condition_value_to_json(alt) for alt in value]}
    if isinstance(value, (bool, str)):
        return value
    raise ValueError(f"Cannot encode condition value {value!r}")


def _condition_value_from_json(encoded: Any) -> Any:
    if isinstance(encoded, (bool, str)):
        return encoded
    if isinstance(encoded, dict):
        if encoded.get("undefined"):
            return Undefined
        if "num" in encoded:
            return NumericValue(value=encoded["num"], max_value=encoded.get("max"))
        if "not" in encoded:
            return ("vNot", _condition_value_from_json(encoded["not"]))
        if "alt" in encoded:
            return tuple(_condition_value_from_json(alt) for alt in encoded["alt"])
    raise ValueError(f"Cannot decode condition value {encoded!r}")


def condition_to_json(node: ConditionNode) -> dict[str, Any]:
    """The JSON form of a parsed condition."""
    if isinstance(node, FsCondition):
        return {
            "fs": node.fs_type,
            "f": [
                {"name": f.feature_name, "v": _condition_value_to_json(f.value)}
                for f in node.features
            ],
        }
    return {
        "op": node.op.lower(),
        "args": [condition_to_json(child) for child in node.children],
    }


def condition_from_json(encoded: dict[str, Any]) -> ConditionNode:
    """A parsed condition from its JSON form."""
    if "fs" in encoded:
        return FsCondition(
            fs_type=encoded["fs"],
            features=tuple(
                FeatureCondition(
                    fs_type=encoded["fs"],
                    feature_name=f["name"],
                    value=_condition_value_from_json(f["v"]),
                )
                for f in encoded["f"]
            ),
        )
    return CombinatorCondition(
        op=encoded["op"].upper(),
        children=tuple(condition_from_json(child) for child in encoded["args"]),
    )


def value_to_json(value: Any) -> Any:
    """The JSON form of an active setting value."""
    if value is Undefined:
        return None
    if isinstance(value, NumericValue):
        encoded = {"num": value.value}
        if value.max_value is not None:
            encoded["max"] = value.max_value
        return encoded
    if isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, TwilightValue):
        return {
            "twilight": [value_to_json(value.ending), value_to_json(value.starting)]
        }
    raise ValueError(f"Cannot encode setting value {value!r}")


def value_from_json(encoded: Any) -> Any:
    """An active setting value from its JSON form."""
    if encoded is None:
        return Undefined
    if isinstance(encoded, dict) and "twilight" in encoded:
        ending, starting = encoded["twilight"]
        return TwilightValue(
            ending=value_from_json(ending), starting=value_from_json(starting)
        )
    if isinstance(encoded, dict):
        return NumericValue(value=encoded["num"], max_value=encoded.get("max"))
    return encoded


def condition_features(node: ConditionNode) -> set[tuple[str, str]]:
    """Every (fs type, feature name) a condition reads."""
    if isinstance(node, FsCondition):
        return {(f.fs_type, f.feature_name) for f in node.features}
    return set().union(*(condition_features(child) for child in node.children))
