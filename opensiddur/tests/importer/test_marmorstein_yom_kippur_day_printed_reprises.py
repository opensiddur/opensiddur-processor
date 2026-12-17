"""Synthetic canonical-provider and local-printing isolation regressions."""

import hashlib
import tempfile
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.exporter.cache import XMLCache
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
    service_document,
    source_witness,
)
from opensiddur.importer.marmorstein_yom_kippur_day.morning import witness_header
from opensiddur.importer.marmorstein_yom_kippur_day.printed_reprises import (
    amend_documents,
)
from opensiddur.importer.scan.authoring import XML, element, normalized_xml
from opensiddur.tests.exporter.registry_helpers import unchecked_registry

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
CANONICAL = "urn:x-opensiddur:text:prayer:synthetic_printing"
INITIAL = ROOT_URN + "/printings/synthetic/initial"
REPEATED = ROOT_URN + "/printings/synthetic/repetition"
SERVICE = ROOT_URN + "/shacharit/synthetic_repetition"
FLAGS = {
    key: identity.replace(":text:", ":condition:")
    for key, identity in [("initial", INITIAL), ("repetition", REPEATED)]
}


def unit(stem, identity, *, repeated):
    return {
        "stem": stem,
        "urn": identity,
        "title": {"he": "דוגמה", "en": "Example"},
        "languages": {
            lang: [
                {
                    "fragments": [
                        {
                            "scan": "s12" if repeated else "s10",
                            "printed_page": "6" if repeated else "5",
                            "text": ("חדש" if repeated else "ישן")
                            if lang == "he"
                            else ("new" if repeated else "old"),
                        }
                    ]
                }
            ]
            for lang in PROJECTS
        },
    }


def fixture(directory, *, old_verse=None):
    new = unit("repeated_words", REPEATED, repeated=True)
    recipe = {
        "title": {"he": "דוגמה", "en": "Example"},
        "units": [new],
        "order": [{"key": new["stem"]}],
        "corrections": [],
    }
    entry = {
        "canonical": CANONICAL,
        "current_stem": "canonical_words",
        "initial_stem": "initial_words",
        "repeated_stem": new["stem"],
        "initial_context": INITIAL,
        "repetition_context": REPEATED,
        "flags": FLAGS,
        "original": {},
    }
    recipe["printing_reuses"] = [entry]
    docs = []
    for lang, project in PROJECTS.items():
        base = directory / project
        base.mkdir()
        old_unit = unit("canonical_words", CANONICAL, repeated=False)
        if old_verse:
            old_unit["languages"][lang][0].update(
                source_reference=old_verse, source=old_verse
            )
        prior = source_witness(old_unit, lang)
        raw = normalized_xml(prior).encode("utf-8")
        entry["original"][lang] = {
            "xml": raw.decode("utf-8"),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }
        (base / "canonical_words.xml").write_bytes(raw)
        docs.append((base / "repeated_words.xml", source_witness(new, lang)))
        docs.append(
            (
                base / "repetition_service.xml",
                service_document(recipe, lang, service_urn=SERVICE),
            )
        )
        morning, body = witness_header(
            lang, project, "Service", ROOT_URN + "/synthetic_morning"
        )
        parent = element(body, "div")
        parent.set(XML + "id", "morning_blessings")
        for target in [CANONICAL, SERVICE, CANONICAL]:
            element(parent, "j:transclude", target=target + "@" + project)
        docs.append((base / "morning_prayers_service.xml", morning))
        earlier, earlier_body = witness_header(
            lang, project, "Earlier", ROOT_URN + "/synthetic_earlier"
        )
        element(
            element(earlier_body, "p"), "j:transclude", target=CANONICAL + "@" + project
        )
        snapshots = []
        for stem, root in [
            ("morning_prayers_service", morning),
            ("earlier_service", earlier),
        ]:
            raw = normalized_xml(root).encode("utf-8")
            (base / (stem + ".xml")).write_bytes(raw)
            snapshots.append(
                {
                    "stem": stem,
                    "xml": raw.decode("utf-8"),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                }
            )
        recipe.setdefault("printing_initial_callers", {})[lang] = snapshots
    return docs, recipe


class TestPrintedReprises(unittest.TestCase):
    def test_actual_resolution_keeps_both_printings_pages_and_local_selection(self):
        with tempfile.TemporaryDirectory() as temporary, unchecked_registry():
            directory = Path(temporary)
            documents, recipe = fixture(directory)
            amended = amend_documents(
                documents, recipe, directory, service_stem="repetition_service"
            )
            with ReferenceDatabase(directory / "references.sqlite") as database:
                for path, root in amended:
                    path.write_text(normalized_xml(root), encoding="utf-8")
                    database.index_file(path, path.parent.name, path.name)
                for lang, project in PROJECTS.items():
                    output = ExternalCompilerProcessor(
                        project,
                        "morning_prayers_service.xml",
                        linear_data=LinearData(xml_cache=XMLCache(directory)),
                        reference_database=database,
                    ).process()[0]
                    body = output.find(T + "text/" + T + "body")
                    text = " ".join("".join(body.itertext()).split())
                    self.assertEqual(
                        text, "ישן חדש ישן" if lang == "he" else "old new old"
                    )
                    pages = [node.get("facs") for node in output.iter(T + "pb")]
                    self.assertIn("/page/n9.jpg", pages[0])
                    self.assertIn("/page/n11.jpg", pages[len(pages) // 2])
                    self.assertIn("/page/n9.jpg", pages[-1])
                    canonical = [
                        path
                        for path, root in amended
                        if path.parent.name == project
                        and root.xpath("//*[@corresp=$identity]", identity=CANONICAL)
                    ]
                    self.assertEqual(
                        [path.name for path in canonical], ["canonical_words.xml"]
                    )
                    original = etree.fromstring(
                        recipe["printing_reuses"][0]["original"][lang]["xml"].encode(
                            "utf-8"
                        )
                    )
                    initial = next(
                        root
                        for path, root in amended
                        if path.parent.name == project and path.stem == "initial_words"
                    )
                    old = original.find(T + "text/" + T + "body/" + T + "div")
                    saved = initial.find(T + "text/" + T + "body/" + T + "div")
                    saved.set("corresp", CANONICAL)
                    self.assertEqual(etree.tostring(saved), etree.tostring(old))
                    isolated = ExternalCompilerProcessor(
                        project,
                        "earlier_service.xml",
                        linear_data=LinearData(xml_cache=XMLCache(directory)),
                        reference_database=database,
                    ).process()[0]
                    isolated_body = isolated.find(T + "text/" + T + "body")
                    self.assertEqual(
                        " ".join("".join(isolated_body.itertext()).split()),
                        "ישן" if lang == "he" else "old",
                    )
                    unscoped = ExternalCompilerProcessor(
                        project,
                        "canonical_words.xml",
                        linear_data=LinearData(xml_cache=XMLCache(directory)),
                        reference_database=database,
                    ).process()[0]
                    self.assertEqual(len(list(unscoped.iter(J + "option"))), 2)

    def test_quoted_verse_stays_addressable_in_the_initial_printing(self):
        verse = "urn:x-opensiddur:text:bible:isaiah/6/3"
        with tempfile.TemporaryDirectory() as temporary, unchecked_registry():
            directory = Path(temporary)
            documents, recipe = fixture(directory, old_verse=verse)
            with ReferenceDatabase(directory / "references.sqlite") as database:
                for project in PROJECTS.values():
                    prior = directory / project / "canonical_words.xml"
                    database.index_file(prior, project, prior.name)
                    self.assertEqual(
                        [
                            m.file_name
                            for m in database.get_urn_mappings(verse, project)
                        ],
                        [prior.name],
                    )
                amended = amend_documents(
                    documents, recipe, directory, service_stem="repetition_service"
                )
                for path, root in amended:
                    path.write_text(normalized_xml(root), encoding="utf-8")
                for project in PROJECTS.values():
                    database.sync_project(project, directory)
                for lang, project in PROJECTS.items():
                    with self.subTest(lang=lang):
                        old = "ישן" if lang == "he" else "old"
                        new = "חדש" if lang == "he" else "new"
                        for identity, filename in [
                            (verse, "initial_words.xml"),
                            (CANONICAL, "canonical_words.xml"),
                        ]:
                            providers = [
                                path.name
                                for path, root in amended
                                if path.parent.name == project
                                for node in root.iter()
                                if identity in node.get("corresp", "").split()
                            ]
                            self.assertEqual(providers, [filename])
                            self.assertEqual(
                                [
                                    m.file_name
                                    for m in database.get_urn_mappings(
                                        identity, project
                                    )
                                ],
                                [filename],
                            )
                        initial = etree.parse(
                            str(directory / project / "initial_words.xml")
                        )
                        snapshot = recipe["printing_reuses"][0]["original"][lang]["xml"]
                        prior = etree.fromstring(snapshot.encode("utf-8"))
                        self.assertEqual(
                            [dict(m.attrib) for m in initial.iter(T + "milestone")],
                            [dict(m.attrib) for m in prior.iter(T + "milestone")],
                        )
                        markers = initial.findall(
                            ".//" + T + "milestone[@unit='verse']"
                        )
                        self.assertEqual(
                            [(m.get("corresp"), m.get("unit")) for m in markers],
                            [(verse, "verse"), (None, "verse")],
                        )
                        quote = initial.find(".//" + T + "seg[@source]")
                        self.assertEqual(quote.get("source"), verse)
                        self.assertEqual("".join(quote.itertext()).strip(), old)
                        selector, body = witness_header(
                            lang,
                            project,
                            "Direct verse",
                            ROOT_URN + "/synthetic_direct_verse",
                        )
                        line = element(body, "p")
                        element(line, "j:transclude", target=verse + "@" + project)
                        direct = directory / project / "direct_verse.xml"
                        direct.write_text(normalized_xml(selector), encoding="utf-8")
                        database.index_file(direct, project, direct.name)
                        for stem, expected in [
                            ("direct_verse", old),
                            ("earlier_service", old),
                            ("repetition_service", new),
                            ("morning_prayers_service", f"{old} {new} {old}"),
                        ]:
                            output = ExternalCompilerProcessor(
                                project,
                                stem + ".xml",
                                linear_data=LinearData(xml_cache=XMLCache(directory)),
                                reference_database=database,
                            ).process()[0]
                            body = output.find(T + "text/" + T + "body")
                            self.assertEqual(
                                " ".join("".join(body.itertext()).split()), expected
                            )

    def test_semantic_guards_reject_foreign_language_missing_counterparts_and_wrong_calls(
        self,
    ):
        for change in ("language", "identity", "calls"):
            with (
                self.subTest(change=change),
                tempfile.TemporaryDirectory() as temporary,
            ):
                directory = Path(temporary)
                docs, recipe = fixture(directory)
                entry = recipe["printing_reuses"][0]
                if change == "language":
                    del recipe["units"][0]["languages"]["en"]
                elif change == "identity":
                    path = directory / PROJECTS["he"] / "canonical_words.xml"
                    root = etree.parse(str(path)).getroot()
                    root.find(T + "text/" + T + "body/" + T + "div").set(
                        "corresp", CANONICAL + "_different"
                    )
                    path.write_bytes(etree.tostring(root))
                else:
                    entry["occurrences"] = 2
                before = {path: path.read_bytes() for path in directory.glob("*/*.xml")}
                with self.assertRaises(ValueError):
                    amend_documents(
                        docs, recipe, directory, service_stem="repetition_service"
                    )
                self.assertEqual(
                    {path: path.read_bytes() for path in directory.glob("*/*.xml")},
                    before,
                )

    def test_context_and_normalized_filename_collisions_are_rejected(self):
        for change, message in [
            ("contexts", "contexts must be distinct"),
            ("normalized_filename", "canonical filename spelling"),
        ]:
            with (
                self.subTest(change=change),
                tempfile.TemporaryDirectory() as temporary,
            ):
                directory = Path(temporary)
                docs, recipe = fixture(directory)
                entry = recipe["printing_reuses"][0]
                if change == "contexts":
                    entry["initial_context"] = entry["repetition_context"]
                else:
                    entry["initial_stem"] = "hadash"
                    (directory / PROJECTS["he"] / "chadash.xml").write_text(
                        "unrelated", encoding="utf-8"
                    )
                with self.assertRaisesRegex(ValueError, message):
                    amend_documents(
                        docs, recipe, directory, service_stem="repetition_service"
                    )
                if change == "normalized_filename":
                    self.assertEqual(
                        (directory / PROJECTS["he"] / "chadash.xml").read_text(
                            encoding="utf-8"
                        ),
                        "unrelated",
                    )

    def test_unlisted_earlier_canonical_caller_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            docs, recipe = fixture(directory)
            original = recipe["printing_initial_callers"]["he"][1]["xml"]
            (directory / PROJECTS["he"] / "unlisted.xml").write_text(
                original, encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "unreviewed earlier caller"):
                amend_documents(
                    docs, recipe, directory, service_stem="repetition_service"
                )

    def test_other_pending_filename_cannot_normalize_over_initial_printing(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            docs, recipe = fixture(directory)
            recipe["printing_reuses"][0]["initial_stem"] = "chadash"
            unrelated = source_witness(
                unit("unrelated", ROOT_URN + "/unrelated", repeated=False), "he"
            )
            docs.append((directory / PROJECTS["he"] / "hadash.xml", unrelated))
            with self.assertRaisesRegex(ValueError, "collide after normalization"):
                amend_documents(
                    docs, recipe, directory, service_stem="repetition_service"
                )

    def test_surviving_context_provider_cannot_be_duplicated(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            docs, recipe = fixture(directory)
            other = source_witness(unit("other", INITIAL, repeated=False), "he")
            path = directory / PROJECTS["he"] / "other.xml"
            raw = normalized_xml(other)
            path.write_text(raw, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "context provider must be unique"):
                amend_documents(
                    docs, recipe, directory, service_stem="repetition_service"
                )
            self.assertEqual(path.read_text(encoding="utf-8"), raw)

    def test_current_literal_printing_is_used_and_selector_wrapper_cannot_recurse(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            docs, recipe = fixture(directory)
            entry = recipe["printing_reuses"][0]
            for lang, project in PROJECTS.items():
                path = directory / project / "canonical_words.xml"
                root = etree.parse(str(path)).getroot()
                root.find(
                    ".//" + T + "body//" + T + "p"
                ).text = "Current corrected words"
                path.write_bytes(etree.tostring(root))
                entry["original"][lang].update(
                    xml="invalid obsolete snapshot", sha256="stale"
                )
            for snapshots in recipe["printing_initial_callers"].values():
                for snapshot in snapshots:
                    snapshot.update(xml="invalid old caller", sha256="stale")
            result = amend_documents(
                docs, recipe, directory, service_stem="repetition_service"
            )
            outputs = dict(result)
            for project in PROJECTS.values():
                initial = outputs[directory / project / "initial_words.xml"]
                self.assertIn("Current corrected words", "".join(initial.itertext()))
            for path, root in result:
                path.write_bytes(etree.tostring(root))
            before = {path: path.read_bytes() for path in directory.glob("*/*.xml")}
            with self.assertRaisesRegex(ValueError, "literal source"):
                amend_documents(
                    docs, recipe, directory, service_stem="repetition_service"
                )
            self.assertEqual(
                {path: path.read_bytes() for path in directory.glob("*/*.xml")}, before
            )

    def test_printing_flags_and_service_marker_ids_cannot_collide(self):
        for case, message in [
            ("invalid flag", "condition URNs"),
            ("flag shared with another choice", "globally distinct"),
            ("existing service xml:id", "selection ID already present"),
        ]:
            with self.subTest(case=case), tempfile.TemporaryDirectory() as tmp:
                directory = Path(tmp)
                docs, recipe = fixture(directory)
                entry = recipe["printing_reuses"][0]
                entry["flags"] = dict(entry["flags"])
                if case == "invalid flag":
                    entry["flags"]["initial"] = CANONICAL
                elif case == "flag shared with another choice":
                    recipe["units"][0]["printed_occurrences"] = {
                        "he": [{"condition": entry["flags"]["repetition"]}]
                    }
                else:
                    for path, root in docs:
                        if path.stem == "repetition_service":
                            root.set(XML + "id", "repeated_words_printing_1")
                with self.assertRaisesRegex(ValueError, message):
                    amend_documents(
                        docs, recipe, directory, service_stem="repetition_service"
                    )

    def test_absent_amendment_preserves_existing_documents(self):
        documents = [(Path("example.xml"), etree.Element("example"))]
        self.assertIs(
            amend_documents(documents, {}, Path("unused"), service_stem="unused"),
            documents,
        )
