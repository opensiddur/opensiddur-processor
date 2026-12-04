"""Synthetic canonical-provider and local-printing isolation regressions."""

import hashlib
import json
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
    validate_batch_isolation,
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

    def test_guards_reject_changed_baselines_missing_counterparts_and_unplaced_calls(
        self,
    ):
        for change, message in [
            ("hash", "hash is stale"),
            ("language", "both reviewed"),
            ("current", "changed after"),
            ("calls", "exactly its reviewed"),
        ]:
            with (
                self.subTest(change=change),
                tempfile.TemporaryDirectory() as temporary,
            ):
                directory = Path(temporary)
                docs, recipe = fixture(directory)
                entry = recipe["printing_reuses"][0]
                if change == "hash":
                    entry["original"]["he"]["sha256"] = "wrong"
                elif change == "language":
                    del entry["original"]["en"]
                elif change == "current":
                    (directory / PROJECTS["he"] / "canonical_words.xml").write_text(
                        "changed", encoding="utf-8"
                    )
                else:
                    entry["occurrences"] = 2
                with self.assertRaisesRegex(ValueError, message):
                    amend_documents(
                        docs, recipe, directory, service_stem="repetition_service"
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

    def test_rebuild_accepts_only_the_hash_bound_relocated_verse(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            repetition_before_selichot as final,
        )

        with tempfile.TemporaryDirectory() as temporary, unchecked_registry():
            directory = Path(temporary)
            source = directory / "source"
            previous = source / "batches" / "nishmat_s58_s101"
            previous.mkdir(parents=True)
            future = source / final.BATCH
            future.mkdir(parents=True)
            verse = "urn:x-opensiddur:text:bible:isaiah/6/3"
            docs, recipe = fixture(directory, old_verse=verse)
            roots = dict(docs)
            originals = {}
            old_unit = unit("canonical_words", CANONICAL, repeated=False)
            for lang in PROJECTS:
                old_unit["languages"][lang][0].update(
                    source_reference=verse, source=verse
                )
            prior_recipe = {
                "title": recipe["title"],
                "units": [old_unit],
                "order": [{"key": "canonical_words"}],
                "corrections": [],
            }
            for lang, project in PROJECTS.items():
                base = directory / project
                roots.pop(base / "morning_prayers_service.xml")
                (base / "morning_prayers_service.xml").unlink()
                (base / "earlier_service.xml").unlink()
                raw = normalized_xml(service_document(prior_recipe, lang)).encode(
                    "utf-8"
                )
                (base / "nishmat_service.xml").write_bytes(raw)
                recipe["printing_initial_callers"][lang] = [
                    {
                        "stem": "nishmat_service",
                        "xml": raw.decode("utf-8"),
                        "sha256": hashlib.sha256(raw).hexdigest(),
                    }
                ]
                roots.pop(base / "repetition_service.xml")
                roots[base / (final.SERVICE_STEM + ".xml")] = service_document(
                    recipe, lang, service_urn=final.SERVICE_URN
                )
                originals[lang, "canonical_words"] = etree.parse(
                    str(base / "canonical_words.xml")
                ).getroot()
            prior_bytes = json.dumps(prior_recipe).encode("utf-8")
            prior_digest = hashlib.sha256(prior_bytes).hexdigest()
            (previous / "resolved.json").write_bytes(prior_bytes)
            (previous / "encoding_recipe.json").write_text(
                json.dumps({**prior_recipe, "resolved_sha256": prior_digest}),
                encoding="utf-8",
            )
            (previous / "source_approval.json").write_text(
                json.dumps(
                    {
                        "status": "approved_source_only",
                        "working_readings_sha256": prior_digest,
                    }
                ),
                encoding="utf-8",
            )
            resolved = json.dumps(recipe).encode("utf-8")
            digest = hashlib.sha256(resolved).hexdigest()
            (future / "resolved.json").write_bytes(resolved)
            (future / "encoding_recipe.json").write_text(
                json.dumps({**recipe, "resolved_sha256": digest}), encoding="utf-8"
            )
            approval = future / "source_approval.json"
            approval.write_text(
                json.dumps(
                    {
                        "status": "approved_source_only",
                        "working_readings_sha256": digest,
                    }
                ),
                encoding="utf-8",
            )
            amended = amend_documents(
                list(roots.items()), recipe, directory, service_stem=final.SERVICE_STEM
            )
            from opensiddur.importer.marmorstein_yom_kippur_eve.build import (
                normalize_document_names,
            )
            from opensiddur.importer.scan.authoring import write_documents
            from opensiddur.importer.util.validation import validate

            write_documents(normalize_document_names(amended), validator=validate)
            final.preflight_existing_printings(source, directory)
            validate_batch_isolation(prior_recipe, previous, directory, originals)
            changed = originals.copy()
            earlier = etree.fromstring(
                etree.tostring(originals["he", "canonical_words"])
            )
            earlier.find(".//" + T + "seg[@source]").text = "שונה"
            changed["he", "canonical_words"] = earlier
            with self.assertRaisesRegex(ValueError, "identity already exists"):
                validate_batch_isolation(prior_recipe, previous, directory, changed)
            base = directory / PROJECTS["he"]
            for name, message in [
                ("canonical_words.xml", "Canonical source changed"),
                ("nishmat_service.xml", "Earlier caller changed"),
                ("initial_words.xml", "different evidence"),
            ]:
                with self.subTest(name=name):
                    path = base / name
                    clean = path.read_bytes()
                    path.write_bytes(clean + b"\n")
                    with self.assertRaisesRegex(ValueError, message):
                        final.preflight_existing_printings(source, directory)
                    self.assertEqual(path.read_bytes(), clean + b"\n")
                    if name == "initial_words.xml":
                        with self.assertRaisesRegex(
                            ValueError, "identity already exists"
                        ):
                            validate_batch_isolation(
                                prior_recipe, previous, directory, originals
                            )
                    path.write_bytes(clean)
            from unittest.mock import patch

            from opensiddur.importer.marmorstein_yom_kippur_day import continuation

            def drifted(unit, lang):
                witness = source_witness(unit, lang)
                witness.find(".//" + T + "seg[@source]").text = "changed"
                return witness

            before = {path: path.read_bytes() for path, _ in amended}
            with patch.object(continuation, "source_witness", side_effect=drifted):
                with self.assertRaisesRegex(
                    ValueError, "Regenerated original printing differs"
                ):
                    final.preflight_existing_printings(source, directory)
            self.assertEqual(before, {path: path.read_bytes() for path, _ in amended})

            def drifted_caller(recipe, lang):
                caller = service_document(recipe, lang)
                caller.find(".//" + T + "body").set("n", "changed")
                return caller

            with patch.object(
                continuation, "service_document", side_effect=drifted_caller
            ):
                with self.assertRaisesRegex(
                    ValueError, "Regenerated earlier caller differs"
                ):
                    final.preflight_existing_printings(source, directory)
            self.assertEqual(before, {path: path.read_bytes() for path, _ in amended})
            intruder = base / "unrelated.xml"
            intruder.write_bytes((base / "initial_words.xml").read_bytes())
            with self.assertRaisesRegex(ValueError, "identity already exists"):
                validate_batch_isolation(prior_recipe, previous, directory, originals)
            intruder.unlink()
            approval.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "approval is missing or stale"):
                validate_batch_isolation(prior_recipe, previous, directory, originals)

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
