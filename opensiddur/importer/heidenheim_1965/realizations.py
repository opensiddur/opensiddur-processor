"""Canonical realizations without replacing the literal image evidence."""

import json
import re
import unicodedata
from copy import deepcopy

PLAIN_FRAGMENT_KEYS = {"scan", "printed_page", "text", "page_start", "join_next"}
PLAIN_SEGMENT_KEYS = {
    "paragraph",
    "fragments",
    "corresp",
    "source",
    # What kind of quotation the words are (an adaptation): a property of the
    # words, not of a place.
    "source_type",
    "source_reference",
    "source_reference_corresp",
    "chapter_corresp",
    "reference_unit",
    # The part this one divides (#451): a "prayer" milestone around its parts.
    "container",
    "end_reference",
    "source_reference_end",
    "source_reference_part",
}
OCCURRENCE_CONTROL_KEYS = {
    "conditions",
    "marked",
    "condition_instruction",
    "condition_instruction_language",
    "speaker",
    "speaker_before_reference",
    "instructions",
}
CANONICAL_OCCURRENCE_KEYS = {
    "paragraph",
    "fragments",
    "canonical",
    "canonical_end",
} | OCCURRENCE_CONTROL_KEYS


def validate_occurrence_controls(segment):
    """Controls stay at the printing; word hosts remain strictly plain."""
    conditions = segment.get("conditions", [])
    if not isinstance(conditions, list) or any(
        not isinstance(fs, dict)
        or not isinstance(fs.get("type"), str)
        or not isinstance(fs.get("features"), dict)
        or not fs["features"]
        for fs in conditions
    ):
        raise ValueError("Occurrence conditions require typed feature structures")
    if (
        segment.get("condition_instruction")
        or segment.get("condition_instruction_language")
    ) and not conditions:
        raise ValueError("Occurrence condition instruction requires conditions")
    if ("marked" in segment and type(segment["marked"]) is not bool) or (
        segment.get("marked") and not conditions
    ):
        raise ValueError("Marked occurrence requires a boolean and conditions")

    if "instructions" in segment:
        instructions = segment["instructions"]
        if (
            not isinstance(instructions, list)
            or not instructions
            or any(
                not isinstance(i, dict)
                or not {"language", "text"} <= set(i)
                or set(i) - {"language", "text", "type"}
                or i.get("type", "instruction") not in ("instruction", "description")
                or any(
                    not isinstance(i[k], str) or not i[k] for k in ("language", "text")
                )
                for i in instructions
            )
        ):
            raise ValueError(
                "Canonical occurrence instructions require literal language/text rubrics"
            )

    speaker = segment.get("speaker")
    if speaker is not None:
        from .units import ROLE_LABELS, SPEAKER_ROLES

        if not isinstance(speaker, dict):
            raise ValueError("Occurrence speaker requires a role or abbreviation")
        if "label" in speaker:
            valid = (
                isinstance(speaker["label"], str)
                and speaker.get("role") in SPEAKER_ROLES
            )
        elif "role" in speaker:
            # An abbreviation of a role named outright.
            valid = (
                isinstance(speaker.get("abbr"), str)
                and isinstance(speaker.get("expan"), str)
                and speaker["role"] in SPEAKER_ROLES
            )
        else:
            valid = isinstance(speaker.get("abbr"), str) and speaker.get(
                "expan"
            ) in set(ROLE_LABELS.values()) | {"חזן וקהל"}
        if not valid:
            raise ValueError("Unknown occurrence speaker role or expansion")
    if "speaker_before_reference" in segment and (
        not speaker or type(segment["speaker_before_reference"]) is not bool
    ):
        raise ValueError("Speaker position requires a speaker and boolean flag")


def join_source_fragments(fragments):
    text = ""
    previous = None
    for fragment in fragments:
        addition = fragment["text"]
        if (
            text
            and addition
            and not text[-1].isspace()
            and not addition[0].isspace()
            and addition[0] not in ",.;:!?)]"
            and not text.endswith("־")
            and not (previous and previous.get("join_next"))
        ):
            text += " "
        text += addition
        previous = fragment
    return text


def source_text(segments):
    return join_source_fragments(
        [f for segment in segments for f in segment["fragments"]]
    )


def occurrence_content(segment):
    """Printed parentheses belong to the occurrence's conditional, not its words."""
    validate_occurrence_controls(segment)
    text = source_text([segment])
    if segment.get("marked"):
        if (
            not segment.get("conditions")
            or len(segment["fragments"]) != 1
            or not text.startswith("(")
            or not text.endswith(")")
            or not text[1:-1].strip()
            or "(" in text[1:-1]
            or ")" in text[1:-1]
        ):
            raise ValueError(
                "Marked canonical occurrence requires one parenthesized source fragment"
            )
        return text[1:-1]
    return text


def segment_identity(segment):
    return (
        segment.get("corresp")
        or segment.get("source_reference_corresp")
        or segment.get("source_reference")
    )


def same_words(text):
    """Text compared as words: canonically equivalent marks, any spacing."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def overlays(readings, stem, lang=None):
    return [
        item
        for item in readings.get("wording_variants", [])
        if item["host"] == stem and (lang is None or item["lang"] == lang)
    ]


def selection(readings, stem):
    """Select the host's printed reading at the caller, never inside its ranges."""
    features = {}
    for item in overlays(readings, stem):
        if item.get("kind") == "optional":
            continue
        for index, reading in enumerate(item["readings"]):
            value = index == 0
            identity = reading["corresp"]
            if identity in features and features[identity] != value:
                raise ValueError("Inconsistent host wording: " + identity)
            features[identity] = value
    return [{"type": "opensiddur:variant", "features": features}] if features else []


def validate_pure_parts(unit):
    """A parts library is not a service occurrence or a whole canonical work."""
    allowed = {
        "stem",
        "urn",
        "title",
        "title_languages",
        "languages",
        "canonical_parts",
        "map_root",
        "omit_publication_urn",
    }
    if set(unit) - allowed:
        raise ValueError("Pure canonical parts cannot inherit occurrence controls")
    if not unit["languages"]:
        raise ValueError("Pure canonical parts require a language witness")
    for segments in unit["languages"].values():
        if not segments:
            raise ValueError("Pure canonical parts require identified words")
        for segment in segments:
            if (
                set(segment) - PLAIN_SEGMENT_KEYS
                or not segment_identity(segment)
                or not segment.get("fragments")
            ):
                raise ValueError("Pure canonical parts need plain identified segments")
            if any(
                set(fragment) - PLAIN_FRAGMENT_KEYS for fragment in segment["fragments"]
            ):
                raise ValueError(
                    "Pure canonical parts cannot carry source interpretations"
                )


def overlay_fragment(unit, segment, item):
    fragments = segment["fragments"]
    if len(fragments) == 1:
        if "fragment" in item:
            raise ValueError("Single-fragment overlay cannot specify a fragment index")
        return 0, fragments[0]
    if (
        # A literal context, or an in-place host, keeps the page turn between them.
        (
            unit.get("canonical_home", {}).get("context") != "literal"
            and not unit.get("in_place")
        )
        or type(item.get("fragment")) is not int
        or not 0 <= item["fragment"] < len(fragments)
    ):
        raise ValueError(
            "Multi-fragment overlay requires a literal-context home and explicit fragment index"
        )
    return item["fragment"], fragments[item["fragment"]]


def prepare_unit(unit, readings):
    """Overlay options on a copy; never edit the accepted source fragments."""
    if unit.get("canonical_parts"):
        validate_pure_parts(unit)
    result = deepcopy(unit)
    if unit.get("canonical_parts"):
        result["map_root"] = False
        result["omit_publication_urn"] = True
        for segments in result["languages"].values():
            for segment in segments:
                for fragment in segment["fragments"]:
                    fragment["page_start"] = False
    for lang, segments in result["languages"].items():
        for item in overlays(readings, unit["stem"], lang):
            matching = [s for s in segments if segment_identity(s) == item["identity"]]
            if len(matching) != 1:
                raise ValueError("Wording overlay needs one identified segment")
            fragment_index, fragment = overlay_fragment(unit, matching[0], item)
            if set(fragment) - PLAIN_FRAGMENT_KEYS - {"alternatives", "optional_spans"}:
                raise ValueError(
                    "Wording overlay cannot overlap source interpretations"
                )
            spans = [
                v
                for v in overlays(readings, unit["stem"], lang)
                if v["identity"] == item["identity"]
                and v.get("fragment", 0) == fragment_index
            ]
            if len(spans) != 1:
                raise ValueError(
                    "Use one nonoverlapping wording overlay per source segment"
                )
            if item.get("kind") == "optional":
                if (
                    item["printed"] != "(" + item["text"] + ")"
                    or fragment["text"].count(item["printed"]) != 1
                ):
                    raise ValueError(
                        "Optional wording must match one parenthesized source word"
                    )
                fragment.setdefault("optional_spans", []).append(deepcopy(item))
                continue
            if (
                not item["printed"]
                or fragment["text"].count(item["printed"]) != 1
                or len(item["readings"]) < 2
                or item["readings"][0]["text"] != item["printed"]
            ):
                raise ValueError(
                    "Wording overlay must preserve one exact printed reading first"
                )
            if any(
                not v["text"]
                or not v["corresp"].startswith("urn:x-opensiddur:condition:")
                for v in item["readings"]
            ):
                raise ValueError(
                    "Wording options need nonempty words and condition URNs"
                )
            words = [
                same_words(
                    json.dumps(
                        {k: v for k, v in reading.items() if k != "corresp"},
                        sort_keys=True,
                        ensure_ascii=False,
                    )
                )
                for reading in item["readings"]
            ]
            if len(set(words)) != len(words):
                raise ValueError(
                    f"{item.get('id', item['identity'])}: wording options must "
                    "differ in their words; printings that agree need no option"
                )
            choices = deepcopy(item["readings"])
            if any(
                "optional_spans" in choice for choice in choices
            ) and not fragment.get("optional_spans"):
                raise ValueError(
                    "Printing optionals require intrinsic source optional spans"
                )
            if fragment.get("optional_spans"):
                if (
                    unit.get("canonical_home", {}).get("preserve_intrinsic_optionals")
                    is not True
                    or item["printed"] != fragment["text"]
                    or choices[0].get("optional_spans") != fragment["optional_spans"]
                ):
                    raise ValueError(
                        "Intrinsic optionals require an explicit whole-fragment printing overlay"
                    )
                conditions = [v["condition"] for v in fragment["optional_spans"]]
                for choice in choices:
                    spans = choice.get("optional_spans", [])
                    if [v.get("condition") for v in spans] != conditions:
                        raise ValueError(
                            "Every printing must preserve the same intrinsic optional settings"
                        )
                    for span in spans:
                        if (
                            set(span) != {"printed", "text", "condition"}
                            or span["printed"] != "(" + span["text"] + ")"
                            or choice["text"].count(span["printed"]) != 1
                        ):
                            raise ValueError(
                                "Printing optional does not match its literal parenthesized source"
                            )
                fragment.pop("optional_spans")
            fragment.setdefault("alternatives", []).append(
                dict(printed=item["printed"], readings=choices)
            )
        if target := unit.get("canonical_whole"):
            # A complete short formula can share one range while its literal
            # source inventory retains the verse/invocation boundary.
            first = segments[0]
            if (
                len({s.get("paragraph", 1) for s in segments}) != 1
                or len({f["scan"] for s in segments for f in s["fragments"]}) != 1
                or any(set(s) - PLAIN_SEGMENT_KEYS for s in segments)
                or any(
                    set(f) - {"scan", "printed_page", "text", "page_start", "join_next"}
                    for s in segments
                    for f in s["fragments"]
                )
            ):
                raise ValueError(
                    "Whole canonical occurrence requires one plain source paragraph"
                )
            fragment = deepcopy(first["fragments"][0])
            fragment["text"] = source_text(segments)
            result["languages"][lang] = [
                dict(
                    paragraph=first.get("paragraph", 1),
                    canonical=target,
                    fragments=[fragment],
                )
            ]
    result["source_printings"] = {
        lang: list(unit.get("additional_printings", {}).get(lang, []))
        + [
            printing
            for item in overlays(readings, unit["stem"], lang)
            for printing in item.get("printings", [])
        ]
        for lang in unit["languages"]
    }
    return result


def _range_segments(readings, lang, target, target_end=None):
    matches = []
    for unit in readings["units"]:
        if lang not in unit["languages"]:
            continue
        if unit.get("reuse", {}).get(lang):
            continue
        segments = unit["languages"][lang]
        if (
            unit.get("canonical_parts")
            and target_end
            and any(segment_identity(v) == target for v in segments)
        ):
            raise ValueError("Noncontiguous canonical parts cannot be a range")
        if target == unit.get(
            "text_corresp", unit.get("canonical_home", {}).get("text_corresp")
        ):
            if target_end:
                raise ValueError("A whole-text identity cannot take a second endpoint")
            matches.append((unit, segments))
            continue
        # A part divided into parts is the run of segments it contains.
        contained = [i for i, s in enumerate(segments) if s.get("container") == target]
        if contained:
            if target_end or contained != list(range(contained[0], contained[-1] + 1)):
                raise ValueError("A divided part is one contiguous run: " + target)
            matches.append((unit, segments[contained[0] : contained[-1] + 1]))
            continue
        starts = [i for i, s in enumerate(segments) if segment_identity(s) == target]
        for start in starts:
            ends = [
                i
                for i, s in enumerate(segments)
                if i >= start and segment_identity(s) == (target_end or target)
            ]
            if len(ends) != 1:
                raise ValueError("Canonical range needs one ordered endpoint")
            matches.append((unit, segments[start : ends[0] + 1]))
    if len(matches) != 1:
        raise ValueError("Canonical range needs one host: " + target)
    return matches[0]


def canonical_text(readings, lang, target, settings, target_end=None):
    host, segments = _range_segments(readings, lang, target, target_end)
    result = []
    for segment in segments:
        allowed_segment = PLAIN_SEGMENT_KEYS | (
            {"instructions"}
            if host.get("canonical_home", {}).get("instructions_in_context") is True
            else set()
        )
        if set(segment) - allowed_segment:
            raise ValueError(
                "Canonical host must contain only plain reviewed words and identities"
            )
        if segment.get("instructions"):
            validate_occurrence_controls({"instructions": segment["instructions"]})
        for fragment_index, fragment in enumerate(segment["fragments"]):
            allowed = PLAIN_FRAGMENT_KEYS | (
                {"optional_spans"}
                if host.get("canonical_home", {}).get("preserve_intrinsic_optionals")
                is True
                else set()
            )
            if set(fragment) - allowed:
                raise ValueError(
                    "Canonical host fragment cannot carry unmodeled interpretations"
                )
            if (
                fragment["scan"] != segments[0]["fragments"][0]["scan"]
                and fragment.get("page_start", True)
                and host.get("canonical_home", {}).get("context") != "literal"
                # An in-place host's page turns are its printing's breaks in the
                # home, named by its section: another printing's caller skips them.
                and not host.get("in_place")
            ):
                raise ValueError("Canonical range crosses a printed source page")
            text = fragment["text"]
            for item in overlays(readings, host["stem"], lang):
                if item["identity"] != segment_identity(segment):
                    continue
                selected_index, _ = overlay_fragment(host, segment, item)
                if selected_index != fragment_index:
                    continue
                if item.get("kind") == "optional":
                    value = settings.get(item["condition"])
                    text = text.replace(
                        item["printed"],
                        item["text"]
                        if value is True
                        else ""
                        if value is False
                        else item["printed"],
                        1,
                    )
                    continue
                if any(v["corresp"] not in settings for v in item["readings"]):
                    raise ValueError(
                        "Canonical occurrence must declare every wording option"
                    )
                chosen = [
                    v for v in item["readings"] if settings.get(v["corresp"]) is True
                ]
                if len(chosen) != 1:
                    raise ValueError(
                        "Canonical occurrence must select exactly one known wording"
                    )
                if text.count(item["printed"]) != 1:
                    raise ValueError("Canonical wording span is missing or ambiguous")
                text = text.replace(item["printed"], chosen[0]["text"], 1)
            result.append(dict(fragment, text=text))
    return join_source_fragments(result)


def validate_occurrences(readings):
    """Every transclusion must reproduce its own image reading."""
    from .canonical_printings import bindings as printing_bindings

    printing_bindings(readings)
    by_stem = {u["stem"]: u for u in readings["units"]}
    if len(by_stem) != len(readings["units"]):
        raise ValueError("Duplicate unit stem")
    ids = [v["id"] for v in readings.get("wording_variants", [])]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate wording overlay id")
    for item in readings.get("wording_variants", []):
        if (
            item["host"] not in by_stem
            or item["lang"] not in by_stem[item["host"]]["languages"]
        ):
            raise ValueError("Wording overlay has no source host/language")
    for unit in readings["units"]:
        if unit.get("canonical_parts"):
            validate_pure_parts(unit)
        if any(
            fs["type"] != "opensiddur:variant"
            for fs in unit.get("wording_selection", [])
        ):
            raise ValueError("Wording selection may use only opensiddur:variant")
        if unit.get("text_corresp") or unit.get("canonical_home", {}).get(
            "text_corresp"
        ):
            if any(
                segment_identity(s)
                and not segment_identity(s).startswith("urn:x-opensiddur:text:bible:")
                for ss in unit["languages"].values()
                for s in ss
            ):
                raise ValueError(
                    "Whole formula identity cannot contain nested prayer-part milestones"
                )
        effective, _ = prepare_documents(unit, readings)
        settings = {
            key: value
            for fs in effective.get("wording_selection", [])
            if fs["type"] == "opensiddur:variant"
            for key, value in fs["features"].items()
        }
        used_features, required_guards = set(), set()
        for lang, segments in effective["languages"].items():
            for segment in segments:
                if not segment.get("canonical"):
                    continue
                host, source_segments = _range_segments(
                    readings, lang, segment["canonical"], segment.get("canonical_end")
                )
                source_ids = {segment_identity(s) for s in source_segments}
                # A guard on the home's words in this language is the caller's
                # to decide, like its wording.
                for fs in (
                    host.get("canonical_home", {})
                    .get("language_conditions", {})
                    .get(lang, [])
                ):
                    if fs["type"] == "opensiddur:variant":
                        used_features.update(fs["features"])
                        required_guards.update(fs["features"])
                for item in overlays(readings, host["stem"], lang):
                    if item["identity"] in source_ids:
                        used_features.update(
                            [item["condition"]]
                            if item.get("kind") == "optional"
                            else [reading["corresp"] for reading in item["readings"]]
                        )
        # A text printed in one language here and translated in another place of
        # the same printing (#451) also decides its translation's wording.
        printed = {
            segment.get("canonical") or segment_identity(segment)
            for segments in effective["languages"].values()
            for segment in segments
        }
        for item in readings.get("wording_variants", []):
            if item.get("kind") != "optional" and item["identity"] in printed:
                used_features.update(reading["corresp"] for reading in item["readings"])
        if set(settings) - used_features or any(
            not isinstance(v, bool) for v in settings.values()
        ):
            raise ValueError("Wording selection contains unused or nonboolean features")
        if required_guards - set(settings):
            # Otherwise the guarded words would be left undecided at the caller.
            raise ValueError(
                f"{unit['stem']}: a caller of guarded words must decide "
                + ", ".join(sorted(required_guards - set(settings)))
            )
        for lang, segments in effective["languages"].items():
            for segment in segments:
                target = segment.get("canonical")
                if not target:
                    continue
                fragments = segment["fragments"]
                if (
                    (
                        len(fragments) != 1
                        # An in-place printing's page turns are breaks in the home.
                        and not unit.get("in_place")
                        and not any(
                            v["caller"] == unit["stem"]
                            and v["lang"] == lang
                            and v["identity"] == target
                            for v in readings.get("canonical_printings", [])
                        )
                    )
                    or (
                        "instructions" in segment
                        and unit.get("canonical_home", {}).get(
                            "instructions_in_context"
                        )
                        is not True
                    )
                    or set(segment) - CANONICAL_OCCURRENCE_KEYS
                    or set(fragments[0]) - PLAIN_FRAGMENT_KEYS
                ):
                    raise ValueError(
                        "Canonical occurrence must be one plain source fragment"
                    )
                validate_occurrence_controls(segment)
                actual = canonical_text(
                    readings, lang, target, settings, segment.get("canonical_end")
                )
                if same_words(actual) != same_words(occurrence_content(segment)):
                    raise ValueError(
                        "Canonical occurrence differs from its image reading: "
                        + unit["stem"]
                        + "/"
                        + lang
                    )

    for unit in readings["units"]:
        if not unit.get("canonical_parts"):
            continue
        for lang, segments in unit["languages"].items():
            for segment in segments:
                identity = segment_identity(segment)
                attestations = [
                    s
                    for occurrence in readings["units"]
                    if occurrence is not unit
                    for s in occurrence["languages"].get(lang, [])
                    if s.get("canonical") == identity and not s.get("canonical_end")
                ]
                for fragment in segment["fragments"]:
                    if not any(
                        fragment["text"] == occurrence_content(attestation)
                        and all(
                            fragment.get(k) == witness.get(k)
                            for k in ("scan", "printed_page")
                        )
                        for attestation in attestations
                        for witness in attestation["fragments"]
                    ):
                        raise ValueError(
                            "Pure canonical part lacks a literal attestation: "
                            + identity
                        )
    pure_roots = {u["urn"] for u in readings["units"] if u.get("canonical_parts")}
    pure_ids = {
        segment_identity(s)
        for u in readings["units"]
        if u.get("canonical_parts")
        for ss in u["languages"].values()
        for s in ss
    }

    def target_bounds(raw, endpoint=None):
        from opensiddur.exporter.urn import split_range

        target = raw.partition("@")[0]
        parsed = split_range(target)
        return (
            (parsed[0], parsed[1])
            if parsed
            else (target, endpoint.partition("@")[0] if endpoint else None)
        )

    def check_target(raw, endpoint=None, literal=False):
        first, last = target_bounds(raw, endpoint)
        if first in pure_roots or last in pure_roots:
            raise ValueError("Pure canonical parts have no whole-library target")
        if last and (first in pure_ids or last in pure_ids):
            raise ValueError("Noncontiguous canonical parts cannot be a range")
        if literal and first in pure_ids:
            raise ValueError(
                "Printed pure-part occurrences require attested canonical pointers"
            )

    def check_citations(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in ("target", "targetEnd", "reference") and isinstance(
                    child, str
                ):
                    check_target(child, literal=True)
                else:
                    check_citations(child)
        elif isinstance(value, list):
            for child in value:
                check_citations(child)

    for unit in readings["units"]:
        check_citations(unit.get("citations", {}))
        check_citations(unit.get("canonical_home", {}).get("citations", {}))
        for target in unit.get("reuse", {}).values():
            check_target(target, literal=True)
        for segments in unit["languages"].values():
            for segment in segments:
                for key in ("repeat", "transclude"):
                    if segment.get(key):
                        check_target(segment[key], literal=True)
                cue = segment.get("repeat_cue", {})
                for key in ("target", "corresp"):
                    if cue.get(key):
                        check_target(cue[key], literal=True)

    def check_order(order):
        for occurrence in order:
            if occurrence.get("unit") in by_stem and by_stem[occurrence["unit"]].get(
                "canonical_parts"
            ):
                raise ValueError("Pure canonical parts cannot be a service occurrence")
            if reference := occurrence.get("reference"):
                # A single part is a supported canonical recitation reference;
                # it is backed by the library's checked literal attestation.
                check_target(reference["target"], reference.get("targetEnd"))
            check_order(occurrence.get("order", []))

    for key in ("source_order", "expanded_order"):
        check_order(readings.get(key, []))


def prepare_documents(unit, readings):
    """Keep contextual spines separate from the literal canonical home."""
    home_config = unit.get("canonical_home")
    if not home_config:
        return prepare_unit(unit, readings), None
    if (unit.get("instructions") and home_config.get("context") != "literal") or any(
        unit.get(k)
        for k in (
            "conditions",
            "marked",
            "head",
            "opening_page",
            "publication_context",
            "reuse",
            "text_corresp",
            "canonical_whole",
            "poetry",
            "citations",
            "wording_selection",
        )
    ):
        raise ValueError("Canonical home cannot inherit occurrence controls")
    flags = ("preserve_intrinsic_optionals", "instructions_in_context")
    if any(key in home_config and home_config[key] is not True for key in flags):
        raise ValueError("Canonical home interpretation flags must be explicitly true")
    for segments in unit["languages"].values():
        for segment in segments:
            allowed_segment = PLAIN_SEGMENT_KEYS | (
                {"instructions"}
                if home_config.get("instructions_in_context")
                else set()
            )
            allowed_fragment = PLAIN_FRAGMENT_KEYS | (
                {"optional_spans"}
                if home_config.get("preserve_intrinsic_optionals")
                else set()
            )
            if set(segment) - allowed_segment or any(
                set(f) - allowed_fragment for f in segment["fragments"]
            ):
                raise ValueError(
                    "Canonical home cannot inherit contextual interpretations"
                )
            if segment.get("instructions"):
                validate_occurrence_controls({"instructions": segment["instructions"]})
            if home_config.get("preserve_intrinsic_optionals"):
                for fragment in segment["fragments"]:
                    for span in fragment.get("optional_spans", []):
                        if (
                            set(span) != {"printed", "text", "condition"}
                            or not span["text"]
                            or "(" in span["text"]
                            or ")" in span["text"]
                            or span["printed"] != "(" + span["text"] + ")"
                            or fragment["text"].count(span["printed"]) != 1
                        ):
                            raise ValueError(
                                "Intrinsic home words require exact flat parenthesized source clauses"
                            )
    prepared = prepare_unit(unit, readings)
    home = {
        key: deepcopy(prepared[key])
        for key in ("stem", "languages", "source_printings", "source_notes")
        if key in prepared
    }
    # The text itself, not a printing of it: its pages are its printings'.
    home["canonical_text"] = True
    allowed = {
        "file",
        "urn",
        "title",
        "map_root",
        "omit_publication_urn",
        "text_corresp",
        "join_source_fragments",
        "context",
        "context_urn",
        "preserve_intrinsic_optionals",
        "instructions_in_context",
        "language_conditions",
        "citations",
        "translated_wording",
        # A text composed as verse is set as lines in its home, per language, as a
        # unit's own ``poetry`` is.
        "poetry",
    }
    if set(home_config) - allowed:
        raise ValueError("Canonical home configuration contains occurrence controls")
    poetry = home_config.get("poetry", {})
    if not isinstance(poetry, dict) or any(
        lang not in unit["languages"] or not isinstance(value, bool)
        for lang, value in poetry.items()
    ):
        raise ValueError("A home's poetry names its languages, each true or false")
    # A citation printed beside one printing of the words is that printing's: it
    # is set only where its condition (that printing) holds, since a note is set
    # at every occurrence of what it annotates.
    for lang, citations in home_config.get("citations", {}).items():
        if lang not in unit["languages"]:
            raise ValueError(f"Citation for a language the home lacks: {lang}")
        for citation in citations:
            if not citation.get("conditions"):
                raise ValueError(
                    "A canonical home's citation is a printing's, under its condition"
                )
            validate_occurrence_controls({"conditions": citation["conditions"]})
    for lang, conditions in home_config.get("language_conditions", {}).items():
        if lang not in unit["languages"]:
            raise ValueError(
                f"Language condition for a language the home lacks: {lang}"
            )
        validate_occurrence_controls({"conditions": conditions})
    if home_config.get("context", "canonical") not in ("canonical", "literal"):
        raise ValueError("Unknown canonical home context mode")
    if home_config.get("context") == "literal" and not all(
        any(
            right["scan"] != left["scan"] and right.get("page_start", True)
            for segment in segments
            for left, right in zip(segment["fragments"], segment["fragments"][1:])
        )
        for segments in unit["languages"].values()
    ):
        raise ValueError(
            "Literal home context requires a source page break inside a segment in each language"
        )
    if unit.get("in_place"):
        # Its printing is placed in the spine that prints it (units.placed_content):
        # it is the home's text, not a structure of its own to name.
        if "context_urn" in home_config:
            raise ValueError("An in-place host's context has no URN of its own")
        context_urn = None
    else:
        context_urn = home_config.get("context_urn", unit["urn"])
        if ":siddur:" not in context_urn or context_urn == home_config["urn"]:
            raise ValueError("Canonical home needs a distinct structural context URN")
    home.update(
        {
            k: deepcopy(v)
            for k, v in home_config.items()
            if k
            not in (
                "context",
                "context_urn",
                "preserve_intrinsic_optionals",
                "instructions_in_context",
            )
        }
    )
    home["title"] = deepcopy(home_config["title"])
    # Canonical text ranges do not carry an older context's page break.
    for segments in home["languages"].values():
        for segment in segments:
            if home_config.get("instructions_in_context"):
                segment.pop("instructions", None)
            for fragment in segment["fragments"]:
                fragment["page_start"] = False
    context = deepcopy(unit)
    context.pop("additional_printings", None)
    context["map_root"] = False
    if context_urn:
        context["publication_context"] = context_urn
    if home_config.get("context") == "literal":
        context["wording_selection"] = []
        for segments in context["languages"].values():
            for segment in segments:
                identity = segment_identity(segment)
                for key in (
                    "corresp",
                    "container",
                    "reference_unit",
                    "source",
                    "source_type",
                    "source_reference",
                    "source_reference_corresp",
                    "chapter_corresp",
                    "end_reference",
                    "source_reference_end",
                    "source_reference_part",
                ):
                    segment.pop(key, None)
                # The documentary witness keeps its exact printed pagination,
                # explicitly quoting the one canonical home instead of making
                # another unmarked copy or duplicate correspondence mapping.
                if identity:
                    segment["source"] = identity
        return context, home
    context["wording_selection"] = selection(readings, unit["stem"])
    # The host prints its words in each of its languages, so its context meets
    # the home's language guards (language_conditions) for them.
    guards = {}
    for lang, conditions in home_config.get("language_conditions", {}).items():
        if lang in unit["languages"]:
            for fs in conditions:
                if fs["type"] != "opensiddur:variant":
                    raise ValueError("A home's language guard is a variant feature")
                guards.update(fs["features"])
    if guards:
        if context["wording_selection"]:
            features = context["wording_selection"][0]["features"]
            if set(features) & set(guards):
                raise ValueError("A language guard is also a wording option")
            features.update(guards)
        else:
            context["wording_selection"] = [
                {"type": "opensiddur:variant", "features": guards}
            ]
    # A host printing one language of a text whose other language another unit
    # prints at the same place (#451) declares that printing's wording too, so
    # each language's spine selects the same printing (`translated_wording`).
    translated = home_config.get("translated_wording", {})
    if translated:
        homes = {segment_identity(s) for ss in unit["languages"].values() for s in ss}
        options = {
            reading["corresp"]
            for item in readings.get("wording_variants", [])
            if item.get("kind") != "optional"
            and item["identity"] in homes
            and item["lang"] not in unit["languages"]
            for reading in item["readings"]
        }
        if set(translated) - options or any(
            not isinstance(v, bool) for v in translated.values()
        ):
            raise ValueError(
                "A translated wording names another language's options of its text"
            )
        if context["wording_selection"]:
            context["wording_selection"][0]["features"].update(translated)
        else:
            context["wording_selection"] = [
                {"type": "opensiddur:variant", "features": dict(translated)}
            ]
    if home_config.get("text_corresp"):
        context["canonical_whole"] = home_config["text_corresp"]
        context = prepare_unit(context, dict(readings, wording_variants=[]))
    else:
        for segments in context["languages"].values():
            for segment in segments:
                identity = segment_identity(segment)
                if not identity:
                    raise ValueError(
                        "Canonical home context requires identified source parts"
                    )
                for key in (
                    "corresp",
                    "container",
                    "reference_unit",
                    "source",
                    "source_type",
                    "source_reference",
                    "source_reference_corresp",
                    "chapter_corresp",
                    "end_reference",
                    "source_reference_end",
                    "source_reference_part",
                ):
                    segment.pop(key, None)
                segment["canonical"] = identity
                if home_config.get("preserve_intrinsic_optionals"):
                    for fragment in segment["fragments"]:
                        fragment.pop("optional_spans", None)
                if set(segment) - CANONICAL_OCCURRENCE_KEYS:
                    raise ValueError(
                        "Generated canonical pointer contains unmodeled controls"
                    )
                validate_occurrence_controls(segment)
    return context, home


def validate_generated(documents, readings, volume):
    """Check actual range uniqueness and give every direct caller local defaults."""

    T = "{http://www.tei-c.org/ns/1.0}"
    J = "{http://jewishliturgy.org/ns/jlptei/2}"
    X = "{http://www.w3.org/XML/1998/namespace}"
    by_project = {}
    for path, root in documents:
        by_project.setdefault(path.parent.name, []).append(root)
    pure = {u["stem"]: u for u in readings["units"] if u.get("canonical_parts")}
    from .canonical_printings import in_place_breaks

    printed = {
        lang: {b[0] for b in in_place_breaks(readings, lang, volume)}
        for lang in volume.projects
    }
    for path, root in documents:
        if path.stem not in pure:
            continue
        # The only pages a pure part holds are those of the in-place printings of
        # its texts, one per printing (#451).
        if any(
            pb.get(X + "id") not in printed.get(root.get(X + "lang"), ())
            for pb in root.iter(T + "pb")
        ) or (
            root.xpath(
                ".//tei:body//tei:note | .//tei:body//j:conditional | "
                ".//tei:body//j:declare | .//tei:body//j:transclude | .//tei:body//tei:head",
                namespaces={"tei": T[1:-1], "j": J[1:-1]},
            )
            or any(node.get("corresp") for node in root.iter(T + "div"))
            or root.findall(".//" + T + "publicationStmt/" + T + "idno")
        ):
            raise ValueError(
                "Generated pure canonical parts must have no pages, roots or occurrence controls"
            )
    identities = {
        s[k]
        for u in readings["units"]
        for ss in u["languages"].values()
        for s in ss
        for k in ("canonical", "canonical_end")
        if s.get(k)
    }
    identities.update(
        u["canonical_whole"] for u in readings["units"] if u.get("canonical_whole")
    )
    for unit in readings["units"]:
        if unit.get("canonical_home"):
            context, home = prepare_documents(unit, readings)
            identities.update(
                segment_identity(v)
                for ss in home["languages"].values()
                for v in ss
                if segment_identity(v)
            )
            if home.get("map_root", True):
                identities.add(home["urn"])
            if home.get("text_corresp"):
                identities.add(home["text_corresp"])
            identities.update(
                s["canonical"]
                for ss in context["languages"].values()
                for s in ss
                if s.get("canonical")
            )
    for unit in readings["units"]:
        if not unit.get("canonical_home"):
            continue
        context, home = prepare_documents(unit, readings)
        config = unit["canonical_home"]
        for path, root in documents:
            # The same text's home in another language may share the file name.
            if (
                path.stem == config["file"]
                and root.get(X + "lang") in unit["languages"]
            ):
                from .canonical_printings import in_place_breaks, permitted_breaks

                expected = permitted_breaks(
                    readings, path.stem, root.get(X + "lang"), volume
                )
                # The opening pages of the in-place printings of its text.
                printed = in_place_breaks(readings, root.get(X + "lang"), volume)
                pages = list(root.iter(T + "pb"))
                actual = {
                    (pb.get(X + "id"), pb.get("ed"), pb.get("n"), pb.get("facs"))
                    for pb in pages
                }
                if actual - printed != expected or len(pages) != len(actual):
                    raise ValueError(
                        f"{path}: generated canonical home contains undeclared "
                        "source page breaks"
                    )
            # An in-place host has no context file: a file of its stem is its home.
            if path.stem == unit["stem"] and not unit.get("in_place"):
                canonical_root = config["urn"]
                if any(
                    e.get("corresp") == canonical_root for e in root.iter(T + "div")
                ):
                    raise ValueError("Canonical context duplicates the home identity")
                if config.get("context") == "literal":
                    from opensiddur.importer.util.internet_archive import page_image_url

                    lang = root.get(X + "lang")
                    fragments, expected_pbs, previous_scan = [], [], None
                    for segment in unit["languages"][lang]:
                        for fragment in segment["fragments"]:
                            if fragment["scan"] != previous_scan and fragment.get(
                                "page_start", True
                            ):
                                expected_pbs.append(
                                    (
                                        fragment.get("printed_page"),
                                        page_image_url(
                                            volume.identifier,
                                            int(fragment["scan"][1:]) - 1,
                                            size="",
                                        ),
                                        " ".join(
                                            join_source_fragments(fragments).split()
                                        ),
                                    )
                                )
                            fragments.append(fragment)
                            previous_scan = fragment["scan"]
                    actual_pbs, prefix = [], []

                    def walk(node, actual_pbs=actual_pbs, prefix=prefix):
                        # Rubrics are preserved in the documentary context,
                        # but are absent from the literal prayer fragments.
                        if node.tag == T + "note":
                            return
                        # A context break restates a page; it begins none.
                        if node.tag == T + "pb" and node.get("type") != "context":
                            actual_pbs.append(
                                (
                                    node.get("n"),
                                    # The page, whatever size of its image a
                                    # volume's presentation links (day two's
                                    # evening excerpts link medium images).
                                    re.sub(
                                        r"_[a-z]+(\.jpg)$", r"\1", node.get("facs", "")
                                    ),
                                    " ".join("".join(prefix).split()),
                                )
                            )
                        prefix.append(node.text or "")
                        for child in node:
                            walk(child)
                            prefix.append(child.tail or "")

                    body = root.find(T + "text/" + T + "body")
                    walk(body)
                    if actual_pbs != expected_pbs:
                        raise ValueError(
                            "Literal context must retain its raw source page breaks and positions"
                        )
        for lang in unit["languages"]:
            roots = by_project.get(volume.projects[lang], [])
            if not roots:
                continue
            expected = 0 if config.get("omit_publication_urn") else 1
            count = sum(
                1
                for root in roots
                for e in root.iter(T + "idno")
                if (e.text or "").partition("@")[0] == config["urn"]
            )
            if count != expected:
                raise ValueError(
                    "Canonical home needs exactly its declared publication identity"
                )
    canonical = set(identities)
    canonical.update(
        u["canonical_home"]["urn"] for u in readings["units"] if u.get("canonical_home")
    )
    context_stems = {
        u["stem"]
        for u in readings["units"]
        if u.get("canonical_home") and not u.get("in_place")
    }
    for path, root in documents:
        if path.stem in context_stems and any(
            e.get("corresp") in canonical for e in root.iter(T + "div")
        ):
            raise ValueError("Canonical context duplicates a canonical identity")
    for project, roots in by_project.items():
        publication_ids = [
            e.text
            for root in roots
            for e in root.findall(".//" + T + "publicationStmt/" + T + "idno")
            if e.get("type") == "urn" and e.text
        ]
        if len(publication_ids) != len(set(publication_ids)):
            raise ValueError("Duplicate generated publication URN in " + project)
        if project.endswith("-he") or project.endswith("-en"):
            # The expanded spine intentionally contains no prayer-word home.
            if project == volume.expanded:
                continue
            language = project.rsplit("-", 1)[-1]
            present = {
                segment_identity(v)
                for u in readings["units"]
                for v in u["languages"].get(language, [])
                if segment_identity(v)
            }
            present.update(
                v[k]
                for u in readings["units"]
                for v in u["languages"].get(language, [])
                for k in ("canonical", "canonical_end")
                if v.get(k)
            )
            present.update(
                u["canonical_whole"]
                for u in readings["units"]
                if language in u["languages"] and u.get("canonical_whole")
            )
            for u in readings["units"]:
                if language in u["languages"] and u.get("canonical_home"):
                    _, home = prepare_documents(u, readings)
                    if home.get("map_root", True):
                        present.add(home["urn"])
                    if home.get("text_corresp"):
                        present.add(home["text_corresp"])
            for identity in identities & present:
                matches = [
                    e
                    for root in roots
                    for e in root.iter()
                    if e.get("corresp") == identity
                ]
                if len(matches) != 1:
                    raise ValueError(
                        "Canonical target needs one generated home: "
                        + project
                        + " "
                        + identity
                    )
    caller_declarations(documents, readings, volume)


def caller_declarations(
    documents, readings, volume, *, insert=True, projects=None, guarded=None
):
    """Decide every wording option at every transclusion of an overlay host.

    A caller (a transclusion of a host, or of an overlay's identity or a range over
    it) that does not already decide an overlay's options gets a ``j:declare`` of
    its printed wording, the first reading true, around the transclusion; one that
    decides some options but not all is an error. With ``insert=False`` the
    documents are left as they are and the transclusions that would need such a
    declaration are returned as ``(path, target)``. With `projects`, a
    transclusion pinned to a project outside it (``target@project``) is not a
    caller of these hosts. `guarded` are the canonical printings' guards
    (`canonical_printings.guards`), computed from `documents` when not given; a
    caller whose documents hold no canonical home passes the guards of the
    documents that do.
    """
    from lxml import etree

    T = "{http://www.tei-c.org/ns/1.0}"
    J = "{http://jewishliturgy.org/ns/jlptei/2}"
    X = "{http://www.w3.org/XML/1998/namespace}"
    undecided = []
    pure = {u["stem"]: u for u in readings["units"] if u.get("canonical_parts")}
    by_stem = {u["stem"]: u for u in readings["units"]}
    groups = {}
    for item in readings.get("wording_variants", []):
        if item.get("kind") == "optional":
            continue
        host = by_stem[item["host"]]
        # Contextual files with a separate home declare their own selectors.
        targets = [item["identity"]]
        if not host.get("canonical_home"):
            targets.append(host["urn"])
        if host.get("canonical_home") and host["canonical_home"].get("map_root", True):
            targets.append(host["canonical_home"]["urn"])
        if host.get("canonical_home", {}).get("text_corresp"):
            targets.append(host["canonical_home"]["text_corresp"])
        for target in targets:
            group = {r["corresp"]: i == 0 for i, r in enumerate(item["readings"])}
            groups.setdefault(target, []).append(group)
    from .canonical_printings import guards as printing_guards

    if guarded is None:
        guarded = printing_guards(documents, readings, volume)
    for path, root in documents:
        active = []
        counter = 0
        used = {node.get(X + "id") for node in root.iter() if node.get(X + "id")}
        for node in list(root.iter()):
            if node.tag == J + "declare":
                features = {
                    f.get("name"): f[0].get("value") == "true"
                    for fs in node.iter(T + "fs")
                    if fs.get("type") == "opensiddur:variant"
                    for f in fs.findall(T + "f")
                }
                active.append((node.get(X + "id"), features))
            elif node.tag == J + "endDeclare":
                target = node.get("target", "").lstrip("#")
                active = [(key, features) for key, features in active if key != target]
            elif node.tag == J + "transclude":
                from opensiddur.exporter.urn import split_range

                pinned = node.get("target", "").partition("@")[2]
                if projects is not None and pinned and pinned not in projects:
                    continue
                if not node.get("target", "").startswith("urn:"):
                    # A pointer into a file (a flow of its blocks) names no host.
                    continue
                raw_target = node.get("target", "").partition("@")[0]
                parsed_range = split_range(raw_target)
                first = parsed_range[0] if parsed_range else raw_target
                if node.get("targetEnd") or (parsed_range and parsed_range[1]):
                    pure_ids = {
                        segment_identity(s)
                        for u in pure.values()
                        for ss in u["languages"].values()
                        for s in ss
                    }
                    if first in pure_ids:
                        raise ValueError(
                            "Noncontiguous canonical parts cannot be a transclusion range"
                        )
                # A range is a targetEnd, or written in the target (start-end).
                target = first
                range_end = node.get("targetEnd", "").partition("@")[0] or (
                    parsed_range[1] if parsed_range and parsed_range[1] else None
                )
                known = {
                    key: value
                    for _, features in active
                    for key, value in features.items()
                }
                defaults = {}
                target_groups = list(groups.get(target, []))
                if range_end and any(
                    overlays(readings, u["stem"])
                    and any(
                        segment_identity(s) == target
                        for s in u["languages"].get(root.get(X + "lang"), [])
                    )
                    for u in readings["units"]
                ):
                    end = range_end
                    language = root.get(X + "lang")
                    host, segments = _range_segments(readings, language, target, end)
                    for segment in segments:
                        target_groups.extend(groups.get(segment_identity(segment), []))
                for group in target_groups:
                    present = set(group) & known.keys()
                    if present and present != set(group):
                        raise ValueError(
                            "Caller must decide every wording option: " + target
                        )
                    if not present:
                        defaults.update(group)
                effective_settings = {**known, **defaults}
                for printing in guarded:
                    if effective_settings.get(printing["feature"]) is True and (
                        path.stem != printing["caller"]
                        or path.parent.name != volume.projects[printing["lang"]]
                    ):
                        raise ValueError(
                            "Printing wording selected outside its attested caller"
                        )
                if defaults and not insert:
                    undecided.append((path, node.get("target", "")))
                elif defaults:
                    parent = node.getparent()
                    index = parent.index(node)
                    identifier = "canonical_caller_wording_" + str(counter)
                    while identifier in used:
                        counter += 1
                        identifier = "canonical_caller_wording_" + str(counter)
                    used.add(identifier)
                    counter += 1
                    declare = etree.Element(
                        J + "declare", attrib={X + "id": identifier}
                    )
                    fs = etree.SubElement(declare, T + "fs", type="opensiddur:variant")
                    for key, value in defaults.items():
                        etree.SubElement(
                            etree.SubElement(fs, T + "f", name=key),
                            T + "binary",
                            value=str(value).lower(),
                        )
                    parent.insert(index, declare)
                    end = etree.Element(J + "endDeclare", target="#" + identifier)
                    end.tail = node.tail
                    node.tail = None
                    parent.insert(index + 2, end)
    return undecided
