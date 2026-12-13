"""Consolidate reviewed literal printings under their existing canonical provider."""

import hashlib
import re
import unicodedata
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.common.validate_names import load_spellings, respell, respell_urns
from opensiddur.importer.scan.authoring import (
    XML,
    element,
    feature_structures,
    normalized_xml,
)

from . import PROJECTS
from .encoding import normalize_document_names
from .morning import T

NS = {"tei": T[1:-1]}
J = "{http://jewishliturgy.org/ns/jlptei/2}"


def normalized_snapshot(raw):
    """Apply current markup conventions to a separately hash-verified snapshot."""
    [(_, root)] = normalize_document_names(
        [(Path("snapshot.xml"), etree.fromstring(raw))]
    )
    return normalized_xml(root).encode("utf-8")


def trusted_printing_bytes(root):
    """Exact historical/current renderings of a trusted tree, never arbitrary disk XML.

    The legacy rendering predates shared Divine Name marking and whole-block
    milestone hoisting. Keep only the exact legacy, Name-normalized and current
    role-free renderings of this trusted tree. Arbitrary disk XML is never
    normalized here; changed words, extra trailing bytes and callers still fail.
    """
    xml = etree.tostring(root, encoding="unicode", pretty_print=True)
    legacy = "\u00a0".join(
        unicodedata.normalize("NFKD", part) for part in xml.split("\u00a0")
    ).replace(" ·", "\u00a0·")
    [(_, current)] = normalize_document_names([(Path("snapshot.xml"), deepcopy(root))])
    return {
        legacy.encode("utf-8"),
        normalized_xml(root).encode("utf-8"),
        normalized_xml(current).encode("utf-8"),
    }


def _division(root, identity):
    nodes = root.xpath(
        "./tei:text/tei:body/tei:div[@corresp=$identity]",
        namespaces=NS,
        identity=identity,
    )
    if len(nodes) != 1:
        raise ValueError("Printing requires one whole source division")
    return nodes[0]


def _declaration(parent, identity, flags, *, initial):
    marker = element(parent, "j:declare")
    marker.set(XML + "id", identity)
    feature_structures(
        marker,
        [
            {
                "type": "opensiddur:variant",
                "features": {
                    flags["initial"]: initial,
                    flags["repetition"]: not initial,
                },
            }
        ],
    )
    return marker


def _stem(record, field):
    value = record[field]
    if not re.fullmatch(r"[a-z0-9_]+", value):
        raise ValueError("Printing source filename must be a plain ASCII stem")
    if respell(value, load_spellings()) != value:
        raise ValueError(
            "Printing requires canonical filename spelling before collision checks"
        )
    return value


def _initial_printing(prior, entry, project):
    initial = deepcopy(prior)
    _division(initial, entry["canonical"]).set("corresp", entry["initial_context"])
    initial.find(
        T + "teiHeader/" + T + "fileDesc/" + T + "publicationStmt/" + T + "idno"
    ).text = entry["initial_context"] + "@" + project
    return initial


def verified_initial_paths(recipe, project_directory, sources):
    """Match surviving initial modules to a byte-identical regenerated earlier source."""
    paths = set()
    spellings = load_spellings()
    normalized_sources = {
        (lang, respell(stem, spellings)): root for (lang, stem), root in sources.items()
    }
    for entry in recipe.get("printing_reuses", []):
        current_stem = _stem(entry, "current_stem")
        initial_stem = _stem(entry, "initial_stem")
        for lang, project in PROJECTS.items():
            prior = normalized_sources.get((lang, current_stem))
            path = project_directory / project / (initial_stem + ".xml")
            if prior is None or not path.is_file():
                continue
            snapshot = entry["original"][lang]
            raw = snapshot["xml"].encode("utf-8")
            if hashlib.sha256(raw).hexdigest() != snapshot["sha256"]:
                raise ValueError("Original printing XML hash is stale")
            [(_, normalized)] = normalize_document_names([(path, deepcopy(prior))])
            if normalized_xml(normalized).encode("utf-8") != normalized_snapshot(raw):
                continue
            initial = _initial_printing(etree.fromstring(raw), entry, project)
            if path.read_bytes() in trusted_printing_bytes(initial):
                paths.add(path)
    return paths


def amend_documents(documents, recipe, project_directory, *, service_stem):
    """Keep one canonical provider, selecting each printing locally in its service.

    Prior source XML is an immutable, hash-bound input in the new source recipe.
    Its words and markup move intact to an edition-context module. The canonical
    file contains only a choice of transclusions; no duplicate canonical provider
    is introduced. Both documentary places declare their own printing selection.
    """
    entries = recipe.get("printing_reuses", [])
    if not entries:
        return documents
    roots = dict(documents)
    if len(roots) != len(documents):
        raise ValueError("Duplicate pending printing filename")
    directory = Path(project_directory)
    units = {unit["stem"]: unit for unit in recipe["units"]}
    identities = set()
    contexts = set()
    used_flags = {
        part["condition"]
        for unit in recipe["units"]
        for occurrences in unit.get("printed_occurrences", {}).values()
        for part in occurrences
    }
    claimed_paths = set()
    initial_callers = {}
    snapshots = recipe.get("printing_initial_callers", {})
    if set(snapshots) != set(PROJECTS):
        raise ValueError(
            "Printing amendment requires reviewed earlier caller snapshots"
        )
    for lang, project in PROJECTS.items():
        for snapshot in snapshots[lang]:
            path = directory / project / (_stem(snapshot, "stem") + ".xml")
            raw = snapshot["xml"].encode("utf-8")
            if hashlib.sha256(raw).hexdigest() != snapshot["sha256"]:
                raise ValueError("Earlier caller XML hash is stale")
            if path in initial_callers:
                raise ValueError("Duplicate earlier caller snapshot")
            initial_callers[path] = {
                "raw": raw,
                "root": roots.get(path, etree.fromstring(raw)),
                "calls": 0,
            }
    for entry in entries:
        canonical = entry["canonical"]
        if canonical in identities or canonical in contexts:
            raise ValueError("Duplicate canonical printing amendment")
        identities.add(canonical)
        pair = [entry["initial_context"], entry["repetition_context"]]
        if not all(
            isinstance(identity, str)
            and identity.startswith("urn:x-opensiddur:text:")
            and identity.split(":")[-1]
            for identity in [canonical, *pair]
        ):
            raise ValueError(
                "Printing canonical and context identities must be text URNs"
            )
        if len(set([canonical, *pair])) != 3 or any(
            identity in contexts or identity in identities for identity in pair
        ):
            raise ValueError("Printing contexts must be distinct and unique")
        if any(
            respell_urns(identity, load_spellings()) != identity for identity in pair
        ):
            raise ValueError("Printing contexts require canonical spelling")
        contexts.update(pair)
        if set(entry["original"]) != set(PROJECTS):
            raise ValueError(
                "Printing consolidation requires both reviewed language witnesses"
            )
        current_stem = _stem(entry, "current_stem")
        initial_stem = _stem(entry, "initial_stem")
        repeated_stem = _stem(entry, "repeated_stem")
        if len({current_stem, initial_stem, repeated_stem}) != 3:
            raise ValueError("Printing modules must have distinct filenames")
        unit = units[repeated_stem]
        if unit["urn"] != entry["repetition_context"] or set(unit["languages"]) != set(
            PROJECTS
        ):
            raise ValueError(
                "Printing context differs from the reviewed repeated witness"
            )
        flags = entry["flags"]
        if set(flags) != {"initial", "repetition"} or not all(
            isinstance(flag, str)
            and flag.startswith("urn:x-opensiddur:condition:")
            and flag.split(":")[-1]
            for flag in flags.values()
        ):
            raise ValueError(
                "Printing selections require initial and repetition condition URNs"
            )
        if set(flags.values()) & used_flags:
            raise ValueError("Printing selection identities must be globally distinct")
        used_flags.update(flags.values())
        if flags["initial"] == flags["repetition"]:
            raise ValueError("Distinct printings require distinct selection identities")
        for lang, project in PROJECTS.items():
            base = directory / project
            paths = {
                base / (stem + ".xml")
                for stem in [current_stem, initial_stem, repeated_stem]
            }
            if paths & claimed_paths:
                raise ValueError("Printing filenames collide between amendments")
            claimed_paths.update(paths)
            if base / (current_stem + ".xml") in roots:
                raise ValueError(
                    "Canonical provider filename collides with a new source"
                )
            original = entry["original"][lang]
            raw = original["xml"].encode("utf-8")
            if hashlib.sha256(raw).hexdigest() != original["sha256"]:
                raise ValueError("Original printing XML hash is stale")
            prior = etree.fromstring(raw)
            if prior.get(XML + "lang") != lang:
                raise ValueError("Original printing language mismatch")
            old = _division(prior, canonical)
            if any(
                canonical in (n.get("corresp") or "").split()
                for n in old.iterdescendants()
            ):
                raise ValueError(
                    "Printing consolidation cannot duplicate its canonical root"
                )
            if prior.find(T + "standOff") is not None:
                raise ValueError(
                    "Printing consolidation does not relocate source apparatus"
                )
            idno = prior.find(
                T + "teiHeader/" + T + "fileDesc/" + T + "publicationStmt/" + T + "idno"
            )
            if idno is None or idno.text != canonical + "@" + project:
                raise ValueError(
                    "Original publication does not match the canonical provider"
                )
            initial = _initial_printing(prior, entry, project)
            initial_path = base / (initial_stem + ".xml")
            if initial_path in roots:
                raise ValueError("Initial printing filename collides with this batch")
            repeated = roots[base / (repeated_stem + ".xml")]
            _division(repeated, entry["repetition_context"])
            wrapper = deepcopy(prior)
            provider = _division(wrapper, canonical)
            for child in list(provider):
                provider.remove(child)
            provider.text = None
            provider.attrib.pop("facs", None)
            choice = element(element(provider, "p"), "choice")
            for kind, target in [
                ("initial", entry["initial_context"]),
                ("repetition", entry["repetition_context"]),
            ]:
                option = element(choice, "j:option", corresp=flags[kind])
                element(
                    option,
                    "j:transclude",
                    type="external",
                    target=target + "@" + project,
                )
            bibl_path = (
                T + "teiHeader/" + T + "fileDesc/" + T + "sourceDesc/" + T + "bibl"
            )
            bibliography = wrapper.find(bibl_path)
            if bibliography is None:
                raise ValueError(
                    "Canonical printing provider requires its source bibliography"
                )
            existing = {
                tuple(sorted(node.attrib.items()))
                for node in bibliography.findall(T + "biblScope")
            }
            for scope in repeated.findall(bibl_path + "/" + T + "biblScope"):
                if tuple(sorted(scope.attrib.items())) not in existing:
                    bibliography.append(deepcopy(scope))
                    existing.add(tuple(sorted(scope.attrib.items())))
            provider_path = base / (current_stem + ".xml")
            expected = normalized_xml(wrapper).encode("utf-8")
            if provider_path.read_bytes() not in (
                {raw, normalized_snapshot(raw), expected}
                | trusted_printing_bytes(wrapper)
            ):
                raise ValueError(
                    "Canonical source changed after its printing was reviewed"
                )
            if (
                initial_path.exists()
                and initial_path.read_bytes() not in trusted_printing_bytes(initial)
            ):
                raise ValueError(
                    "Initial printing file already contains different evidence"
                )
            roots[provider_path] = wrapper
            roots[initial_path] = initial
            service = roots[base / (service_stem + ".xml")]
            calls = [
                n
                for n in service.iter(J + "transclude")
                if n.get("target") == entry["repetition_context"] + "@" + project
            ]
            if len(calls) != entry.get("occurrences", 1):
                raise ValueError(
                    "Repeated printing must replace exactly its reviewed service calls"
                )
            for number, call in enumerate(calls, 1):
                temporary = etree.Element("declarations")
                identity = repeated_stem + "_printing_" + str(number)
                if service.xpath("//*[@xml:id=$identity]", identity=identity):
                    raise ValueError(
                        "Repeated service printing selection ID already present"
                    )
                declaration = _declaration(temporary, identity, flags, initial=False)
                call.addprevious(declaration)
                end = etree.Element(J + "endDeclare", target="#" + identity)
                call.addnext(end)
                call.set("target", canonical + "@" + project)
            for caller_path, caller in initial_callers.items():
                if caller_path.parent.name != project:
                    continue
                calls = [
                    node
                    for node in caller["root"].iter(J + "transclude")
                    if node.get("target") in {canonical, canonical + "@" + project}
                ]
                for number, call in enumerate(calls, 1):
                    temporary = etree.Element("declarations")
                    identity = repeated_stem + "_initial_printing_" + str(number)
                    if caller["root"].xpath(
                        "//*[@xml:id=$identity]", identity=identity
                    ):
                        raise ValueError(
                            "Earlier caller printing selection already installed"
                        )
                    declaration = _declaration(temporary, identity, flags, initial=True)
                    call.addprevious(declaration)
                    call.addnext(etree.Element(J + "endDeclare", target="#" + identity))
                    caller["calls"] += 1
    for path, caller in initial_callers.items():
        if not caller["calls"]:
            raise ValueError("Earlier caller snapshot has no affected canonical call")
        expected = normalized_xml(caller["root"]).encode("utf-8")
        if path.exists() and path.read_bytes() not in (
            {caller["raw"], normalized_snapshot(caller["raw"]), expected}
            | trusted_printing_bytes(caller["root"])
        ):
            raise ValueError("Earlier caller changed after its printing was reviewed")
        roots[path] = caller["root"]
    for project in PROJECTS.values():
        for path in (directory / project).glob("*.xml"):
            if path in initial_callers or path.name == service_stem + ".xml":
                continue
            root = roots.get(path)
            if root is None:
                root = etree.parse(str(path)).getroot()
            if any(
                node.get("target")
                in {
                    identity
                    for canonical in identities
                    for identity in [canonical, canonical + "@" + project]
                }
                for node in root.iter(J + "transclude")
            ):
                raise ValueError("Canonical printing has an unreviewed earlier caller")
    spellings = load_spellings()
    normalized_paths = [
        path.with_name(respell(path.stem, spellings) + path.suffix) for path in roots
    ]
    if len(set(normalized_paths)) != len(normalized_paths):
        raise ValueError("Printing output filenames collide after normalization")
    pending_paths = set(normalized_paths)
    owners = {
        (project, identity): []
        for project in PROJECTS.values()
        for identity in contexts
    }
    surviving = list(roots.items())
    for project in PROJECTS.values():
        for path in (directory / project).glob("*.xml"):
            if path not in pending_paths:
                surviving.append((path, etree.parse(str(path)).getroot()))
    for path, root in surviving:
        for node in root.iter():
            for identity in node.get("corresp", "").split():
                key = (path.parent.name, respell_urns(identity, spellings))
                if key in owners:
                    owners[key].append(path)
    if any(len(paths) != 1 for paths in owners.values()):
        raise ValueError(
            "Printing context provider must be unique in the complete project"
        )
    return list(roots.items())
