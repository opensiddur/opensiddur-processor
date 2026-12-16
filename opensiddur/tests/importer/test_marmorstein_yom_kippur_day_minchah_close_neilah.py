"""Synthetic coverage, service hierarchy and translation gaps across Neilah."""

import json
import tempfile
import unittest
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, PROJECTS
from opensiddur.importer.marmorstein_yom_kippur_day import minchah_close_neilah as stage
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
    J,
    T,
    provider,
    synthetic_batch,
)

NS = {"tei": T[1:-1], "j": J[1:-1]}


def fixture(directory):
    source, projects = synthetic_batch(directory)
    earlier = source / BOOK / "batches/musaf_close_minchah_s486_s541"
    data = json.loads((earlier / "encoding_recipe.json").read_text(encoding="utf-8"))
    (earlier / "encoding_recipe.json").unlink()
    data["service_titles"] = {
        "minchah_close": {"he": "סיום מנחה", "en": "Minchah conclusion"},
        "neilah": {"he": "נעילה", "en": "Neilah"},
    }
    for item, phase in zip(data["order"], stage.SERVICES, strict=True):
        item["service"] = phase
        item["group"] = stage.SERVICES[phase][0] + "/synthetic_group"
        item["heading"] = {"he": "כותרת", "en": "Source heading"}
        item["source_heading_evidence"] = {
            "he": {"scan": "s1", "printed_page": "1"},
            "en": {"scan": "s2", "printed_page": "1"},
        }
    # The first work has no translation; the next service has both witnesses.
    first = data["units"][0]
    del first["languages"]["en"]
    del first["poetry"]["en"]
    item = data["order"][0]
    item["witnesses"] = ["he"]
    del item["heading"]["en"]
    del item["source_heading_evidence"]["en"]
    for span in item["ranges"]:
        span["witnesses"] = ["he"]
        for part in span["parts"]:
            part["witnesses"] = ["he"]
    batch = source / BOOK / stage.BATCH
    batch.mkdir(parents=True)
    (batch / "encoding_recipe.json").write_text(json.dumps(data), encoding="utf-8")
    if not (batch / "resolved.json").exists():
        (batch / "resolved.json").write_text(json.dumps(data), encoding="utf-8")
    for lang, project in PROJECTS.items():
        for urn, stem in stage.PREDECESSORS.values():
            (projects / project / (stem + ".xml")).write_bytes(
                etree.tostring(provider(lang, urn))
            )
    return source, projects, batch


def chain_fixture(directory):
    """Three independently named synthetic batches sharing one service index."""
    from opensiddur.importer.marmorstein_yom_kippur_day import (
        minchah_repetition,
        musaf_close_minchah,
    )

    source, projects = synthetic_batch(directory)
    original_path = source / BOOK / musaf_close_minchah.BATCH / "encoding_recipe.json"
    original = json.loads(original_path.read_text())

    def renamed(value, prefix):
        if isinstance(value, dict):
            return {key: renamed(child, prefix) for key, child in value.items()}
        if isinstance(value, list):
            return [renamed(child, prefix) for child in value]
        if isinstance(value, str):
            return value.replace("closing", prefix + "_closing").replace(
                "afternoon", prefix + "_afternoon"
            )
        return value

    original_path.write_text(json.dumps(renamed(original, "earlier")))
    repeated = renamed(original, "repeated")
    repeated.pop("service_titles")
    repeated["title"] = {"he": "חזרה", "en": "Repetition"}
    for item in repeated["order"]:
        item.pop("service")
    path = source / BOOK / minchah_repetition.BATCH / "encoding_recipe.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(repeated))
    later = renamed(original, "later")
    later["service_titles"] = {
        "minchah_close": {"he": "סיום", "en": "Conclusion"},
        "neilah": {"he": "נעילה", "en": "Neilah"},
    }
    for item, phase in zip(later["order"], stage.SERVICES, strict=True):
        item["service"] = phase
    path = source / BOOK / stage.BATCH / "encoding_recipe.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(later))
    return source, projects


def projection_fixture(directory, stem="synthetic_projection"):
    source, projects, batch = fixture(directory)
    path = batch / "encoding_recipe.json"
    data = json.loads(path.read_text())
    unit = data["units"][1]
    verse = "urn:x-opensiddur:text:bible:psalms/145/1"
    for lang, parts in unit["languages"].items():
        template = parts[0]
        selected = []
        for number, words in ((1, "First words."), (2, "Last words.")):
            part = deepcopy(template)
            part.update(paragraph=number, documentary_row=number)
            part["corresp"] = template["corresp"] + "_" + str(number)
            part["source"] = verse
            part["source_type"] = "quotation"
            part["fragments"][0]["text"] = words
            selected.append(part)
        unit["languages"][lang] = selected
    item = data["order"][1]
    item["ranges"] = [
        {
            "target": part["corresp"],
            "witnesses": list(PROJECTS),
            "parts": [{"target": part["corresp"], "witnesses": list(PROJECTS)}],
        }
        for part in unit["languages"]["he"]
    ]
    spec = {
        "stem": stem,
        "source_key": unit["stem"],
        "verse": verse,
        "context": stage.ROOT_URN + "/synthetic_projection",
        "languages": ["he"],
    }
    data["canonical_verse_projections"] = [spec]
    path.write_text(json.dumps(data))
    return source, projects, spec, verse


class TestMinchahCloseNeilah(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_authoring_changes_load_without_approval_receipts(self):
        _, _, batch = fixture(self.directory)
        data = stage.load_recipe(batch)
        data["units"][0]["languages"]["he"][0]["fragments"][0]["text"] = "שִׁנּוּי"
        data["canonical_verse_projections"] = []
        (batch / "encoding_recipe.json").write_text(json.dumps(data), encoding="utf-8")
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(stage.load_recipe(batch), data)

    def test_every_source_has_one_consecutive_service_in_declared_order(self):
        _, _, batch = fixture(self.directory)
        original = stage.load_recipe(batch)
        for change in (
            "unowned",
            "unknown",
            "reversed",
            "crossed",
            "no_title",
            "missing_service",
            "missing_stem",
        ):
            with self.subTest(change=change):
                data = json.loads(json.dumps(original))
                if change == "unowned":
                    data["units"].append({"stem": "orphan"})
                elif change == "unknown":
                    data["order"][0]["key"] = "absent"
                elif change == "reversed":
                    data["order"].reverse()
                elif change == "crossed":
                    repeated = dict(data["order"][0], service="neilah")
                    data["order"].append(repeated)
                elif change == "missing_service":
                    del data["order"][0]["service"]
                elif change == "missing_stem":
                    del data["units"][0]["stem"]
                else:
                    del data["service_titles"]["neilah"]["en"]
                (batch / "encoding_recipe.json").write_text(
                    json.dumps(data), encoding="utf-8"
                )
                if not (batch / "resolved.json").exists():
                    (batch / "resolved.json").write_text(
                        json.dumps(data), encoding="utf-8"
                    )
                with self.assertRaises(ValueError):
                    stage.load_recipe(batch)

    def test_documentary_hierarchy_roles_gap_and_idempotent_calls(self):
        source, projects, _ = fixture(self.directory)
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        self.assertEqual(stage.main(args), 0)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})
        self.assertFalse((projects / PROJECTS["en"] / "closing.xml").exists())
        for lang, project in PROJECTS.items():
            for phase, (urn, stem) in stage.SERVICES.items():
                if lang == "en" and phase == "minchah_close":
                    self.assertFalse((projects / project / (stem + ".xml")).exists())
                    continue
                tree = etree.parse(str(projects / project / (stem + ".xml")))
                outer = tree.find(T + "text/" + T + "body/" + T + "div")
                self.assertEqual(outer.get("corresp"), urn)
                groups = outer.findall(T + "div")
                if lang == "he" or phase == "neilah":
                    self.assertEqual(len(groups), 1)
                    self.assertEqual(
                        groups[0].find(T + "head").text,
                        "כותרת" if lang == "he" else "Source heading",
                    )
                    self.assertTrue(list(groups[0].iter(J + "transclude")))
                else:
                    self.assertFalse(list(outer.iter(J + "transclude")))
                _, previous_stem = stage.PREDECESSORS[phase]
                previous = etree.parse(
                    str(projects / project / (previous_stem + ".xml"))
                )
                calls = previous.xpath(
                    "//j:transclude[@target=$target]",
                    namespaces=NS,
                    target=urn + "@" + project,
                )
                self.assertEqual(len(calls), 1)
                old_label = previous.find(".//" + T + "note")
                self.assertEqual(
                    old_label.get("corresp"), "urn:x-opensiddur:instruction:role/reader"
                )
        tree = etree.parse(
            str(projects / PROJECTS["he"] / "afternoon_service_rows.xml")
        )
        captions = tree.xpath("//tei:note[@type='description']", namespaces=NS)
        self.assertTrue(captions)
        self.assertTrue(all(caption.get("corresp") is None for caption in captions))
        self.assertIn("קו״ח", "".join(tree.getroot().itertext()))

    def test_standalone_predecessor_rebuild_preserves_its_conclusion(self):
        source, projects, _ = fixture(self.directory)
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        stage.main(["--source-root", str(source), "--project-directory", str(projects)])
        for lang, project in PROJECTS.items():
            for phase, preserve in (("minchah_close", stage.preserve_conclusion),):
                previous_urn, _ = stage.PREDECESSORS[phase]
                root = preserve(provider(lang, previous_urn), lang, source, projects)
                calls = list(root.iter(J + "transclude"))
                if lang == "en":
                    self.assertNotIn(
                        stage.SERVICES[phase][0] + "@" + project,
                        [c.get("target") for c in calls],
                    )
                else:
                    self.assertEqual(
                        calls[-1].get("target"),
                        stage.SERVICES[phase][0] + "@" + project,
                    )

    def test_existing_earlier_call_keeps_only_explicitly_known_later_service(self):
        continuation = stage.continuation
        earlier = stage.ROOT_URN + "/minchah"
        later = stage.SERVICES["neilah"][0]
        root = continuation.append_service(provider(), "he", stage.ROOT_URN, earlier)
        root = continuation.append_service(root, "he", stage.ROOT_URN, later)
        before = etree.tostring(root)
        kept = continuation.append_service(
            root, "he", stage.ROOT_URN, earlier, following_targets=(later,)
        )
        self.assertEqual(etree.tostring(kept), before)
        calls = list(kept.iter(J + "transclude"))
        self.assertEqual(
            [call.get("target") for call in calls[-2:]],
            [earlier + "@" + PROJECTS["he"], later + "@" + PROJECTS["he"]],
        )
        for change in ("undeclared", "wrong_language", "inline", "words", "duplicate"):
            with self.subTest(change=change):
                changed = etree.fromstring(before)
                tail = list(changed.iter(J + "transclude"))[-1]
                following = (later,)
                if change == "undeclared":
                    following = ()
                elif change == "wrong_language":
                    tail.set("target", later + "@" + PROJECTS["en"])
                elif change == "inline":
                    tail.set("type", "inline")
                elif change == "words":
                    etree.SubElement(tail.getparent(), T + "p").text = "Stray words"
                else:
                    following = (later, later)
                with self.assertRaisesRegex(ValueError, "exactly once at the end"):
                    continuation.append_service(
                        changed,
                        "he",
                        stage.ROOT_URN,
                        earlier,
                        following_targets=following,
                    )

    def test_absent_earlier_service_cannot_be_appended_after_its_successor(self):
        continuation = stage.continuation
        earlier = stage.ROOT_URN + "/minchah"
        later = stage.SERVICES["neilah"][0]
        root = continuation.append_service(provider(), "he", stage.ROOT_URN, later)
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "earlier service after"):
            continuation.append_service(
                root, "he", stage.ROOT_URN, earlier, following_targets=(later,)
            )
        self.assertEqual(etree.tostring(root), before)

    def test_wrong_or_unqualified_structural_calls_are_rejected_before_insertion(self):
        continuation = stage.continuation
        earlier = stage.ROOT_URN + "/minchah"
        later = stage.SERVICES["neilah"][0]
        for identity in (earlier, later):
            for qualifier in ("", "@" + PROJECTS["en"]):
                with self.subTest(identity=identity, qualifier=qualifier):
                    root = provider()
                    section = root.find(T + "text/" + T + "body/" + T + "div")
                    etree.SubElement(
                        section, J + "transclude", target=identity + qualifier
                    )
                    before = etree.tostring(root)
                    with self.assertRaisesRegex(ValueError, "own edition"):
                        continuation.append_service(
                            root,
                            "he",
                            stage.ROOT_URN,
                            earlier,
                            following_targets=(later,),
                        )
                    self.assertEqual(etree.tostring(root), before)

    def test_actual_predecessor_stages_keep_later_calls_and_exact_bytes(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            minchah_repetition,
            musaf_close_minchah,
        )

        source, projects = chain_fixture(self.directory)
        for module in (musaf_close_minchah, minchah_repetition, stage):
            self.enterContext(patch.object(module, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        for module in (musaf_close_minchah, minchah_repetition, stage):
            self.assertEqual(module.main(args), 0)
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        for module in (minchah_repetition, musaf_close_minchah, stage):
            self.assertEqual(module.main(args), 0)
            self.assertEqual(
                before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )
        for project in PROJECTS.values():
            tree = etree.parse(str(projects / project / "index.xml"))
            calls = [node.get("target") for node in tree.iter(J + "transclude")]
            self.assertEqual(
                calls[-2:],
                [
                    stage.ROOT_URN + "/minchah@" + project,
                    stage.SERVICES["neilah"][0] + "@" + project,
                ],
            )
        missing = (
            projects / PROJECTS["he"] / (stage.SERVICES["minchah_close"][1] + ".xml")
        )
        missing.unlink()
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        with self.assertRaisesRegex(ValueError, "provider is missing"):
            minchah_repetition.main(args)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})

    def test_full_build_dispatches_repetition_then_neilah_with_same_arguments(self):
        import hashlib

        from opensiddur.importer.marmorstein_yom_kippur_day import (
            build,
            minchah_repetition,
        )

        source = self.directory / "sources" / BOOK
        source.mkdir(parents=True)
        raw = b'{"pages": []}'
        (source / "front_resolved.json").write_bytes(raw)
        (source / "front_layout.json").write_text("{}")
        front = source / "batches/front_matter_s1_s4"
        front.mkdir(parents=True)
        (front / "checklist.json").write_text(
            json.dumps(
                {
                    "gates": {
                        "adjudication": {
                            "resolved_sha256": hashlib.sha256(raw).hexdigest()
                        }
                    }
                }
            )
        )
        for batch in (minchah_repetition.BATCH, stage.BATCH):
            path = source / batch / "encoding_recipe.json"
            path.parent.mkdir(parents=True)
            path.write_text("{}")
        self.enterContext(
            patch.object(build, "opening_document", lambda lang, *args: provider(lang))
        )
        self.enterContext(
            patch.object(build, "write_documents", lambda *args, **kwargs: [])
        )
        calls = []
        for name, module in (("repetition", minchah_repetition), ("neilah", stage)):
            self.enterContext(
                patch.object(
                    module,
                    "main",
                    lambda argv, name=name: calls.append((name, argv)) or 0,
                )
            )
        args = Namespace(
            source_root=self.directory / "sources",
            project_directory=self.directory / "project",
        )
        self.assertEqual(build._build(args), 0)
        expected = [
            "--source-root",
            str(args.source_root),
            "--project-directory",
            str(args.project_directory),
        ]
        self.assertEqual(calls, [("repetition", expected), ("neilah", expected)])

    def test_grouped_projection_keeps_bilingual_labels_in_their_condition(self):
        source, projects, _, _ = projection_fixture(self.directory)
        path = source / BOOK / stage.BATCH / "encoding_recipe.json"
        data = json.loads(path.read_text())
        item = data["order"][1]
        item["conditions"] = [
            {"type": "opensiddur:holiday-aggregate", "features": {"shabbat": True}}
        ]
        item["condition_labels"] = [
            {"witnesses": [lang], "language": lang, "text": "On Shabbat"}
            for lang in PROJECTS
        ]
        path.write_text(json.dumps(data))
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        self.assertEqual(
            stage.main(
                ["--source-root", str(source), "--project-directory", str(projects)]
            ),
            0,
        )
        for project in PROJECTS.values():
            root = etree.parse(
                str(projects / project / (stage.SERVICES["neilah"][1] + ".xml"))
            )
            self.assertEqual(
                root.xpath("//j:conditional/tei:note/text()", namespaces=NS),
                ["On Shabbat"],
            )
        self.assertEqual(len(list(projects.rglob("synthetic_projection.xml"))), 1)

    def test_closing_instruction_cannot_claim_an_excluded_language(self):
        source, projects, _, _ = projection_fixture(self.directory)
        path = source / BOOK / stage.BATCH / "encoding_recipe.json"
        data = json.loads(path.read_text())
        span = data["order"][1]["ranges"][0]
        span["witnesses"] = ["he"]
        part = span["parts"][0]
        part["witnesses"] = ["he"]
        part["instructions_after"] = [
            {
                "text": "Printed direction",
                "type": "description",
                "language": "he",
                "witnesses": ["he", "en"],
            }
        ]
        path.write_text(json.dumps(data))
        before = {str(p): p.read_bytes() for p in projects.rglob("*.xml")}
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        with self.assertRaisesRegex(
            ValueError, "excluded part witness|strand a printed direction"
        ):
            stage.main(
                ["--source-root", str(source), "--project-directory", str(projects)]
            )
        self.assertEqual(
            before, {str(p): p.read_bytes() for p in projects.rglob("*.xml")}
        )

    def test_projection_is_emitted_once_and_never_added_to_either_service(self):
        source, projects, spec, verse = projection_fixture(self.directory)
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        self.assertEqual(len(list(projects.rglob("synthetic_projection.xml"))), 1)
        projected = etree.parse(
            str(projects / PROJECTS["he"] / "synthetic_projection.xml")
        )
        self.assertEqual(
            projected.xpath("//tei:milestone[@unit='verse']/@corresp", namespaces=NS),
            [verse],
        )
        for project in PROJECTS.values():
            for _, stem in stage.SERVICES.values():
                path = projects / project / (stem + ".xml")
                if (
                    project == PROJECTS["en"]
                    and stem == stage.SERVICES["minchah_close"][1]
                ):
                    self.assertFalse(path.exists())
                    continue
                service = etree.parse(str(path))
                targets = service.xpath("//j:transclude/@target", namespaces=NS)
                expected_stem = (
                    "closing"
                    if stem == stage.SERVICES["minchah_close"][1]
                    else "afternoon"
                )
                expected_rows = 1 if expected_stem == "closing" else 2
                urn = next(
                    urn
                    for urn, selected_stem in stage.SERVICES.values()
                    if selected_stem == stem
                )
                expected = [
                    urn
                    + "/rows/"
                    + expected_stem
                    + "/row_"
                    + str(number)
                    + "@"
                    + project
                    for number in range(1, expected_rows + 1)
                ]
                if project == PROJECTS["en"] and expected_stem == "closing":
                    expected = []
                self.assertEqual(targets, expected)
        forbidden = {verse, spec["context"]}
        for project in PROJECTS.values():
            for path in (projects / project).glob("*_service_rows.xml"):
                row = etree.parse(str(path))
                self.assertFalse(
                    forbidden.intersection(
                        target.partition("@")[0]
                        for target in row.xpath("//j:transclude/@target", namespaces=NS)
                    )
                )
        collision = projects / PROJECTS["he"] / "foreign_projection.xml"
        collision.write_bytes(etree.tostring(provider("he", verse)))
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        with self.assertRaisesRegex(
            ValueError, "Canonical source identity already exists"
        ):
            stage.main(args)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})

    def test_respelled_projection_still_rejects_a_foreign_canonical_provider(self):
        from opensiddur.common.validate_names import Spellings
        from opensiddur.importer.marmorstein_yom_kippur_eve import build as eve_build

        spelling = Spellings(frozenset(), {"legacy": "normalized"})
        self.enterContext(
            patch.object(stage.continuation, "load_spellings", lambda: spelling)
        )
        self.enterContext(patch.object(eve_build, "load_spellings", lambda: spelling))
        source, projects, _, verse = projection_fixture(
            self.directory, "legacy_projection"
        )
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        self.assertTrue(
            (projects / PROJECTS["he"] / "normalized_projection.xml").exists()
        )
        self.assertFalse((projects / PROJECTS["he"] / "legacy_projection.xml").exists())
        collision = projects / PROJECTS["he"] / "other_projection.xml"
        collision.write_bytes(etree.tostring(provider("he", verse)))
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        with self.assertRaisesRegex(
            ValueError, "Canonical source identity already exists"
        ):
            stage.main(args)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})

    def test_existing_canonical_wrapper_renderer_assembles_a_reusable_source(self):
        source, projects, batch = fixture(self.directory)
        path = batch / "encoding_recipe.json"
        recipe = json.loads(path.read_text())
        canonical = "urn:x-opensiddur:text:prayer:synthetic_complete"
        recipe["canonical_wrappers"] = [
            {
                "stem": "complete_source",
                "urn": canonical,
                "source_key": "closing",
                "title": {"he": "מקור שלם", "en": "Complete source"},
            }
        ]
        path.write_text(json.dumps(recipe))
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        output = projects / PROJECTS["he"] / "complete_source.xml"
        tree = etree.parse(str(output))
        self.assertEqual(
            tree.find(T + "text/" + T + "body/" + T + "div").get("corresp"), canonical
        )
        expected = [
            part["target"] + "@" + PROJECTS["he"]
            for span in recipe["order"][0]["ranges"]
            for part in span["parts"]
        ]
        self.assertEqual(tree.xpath("//j:transclude/@target", namespaces=NS), expected)
        self.assertFalse(tree.xpath("//tei:note[@type='description']", namespaces=NS))
        self.assertFalse((projects / PROJECTS["en"] / "complete_source.xml").exists())
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        self.assertEqual(stage.main(args), 0)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})
        foreign = projects / PROJECTS["he"] / "foreign_canonical.xml"
        foreign.write_bytes(etree.tostring(provider("he", canonical)))
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        with self.assertRaisesRegex(
            ValueError, "Canonical source identity already exists"
        ):
            stage.main(args)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})

    def test_respelled_canonical_wrapper_identity_and_filename_rebuild(self):
        from opensiddur.common.validate_names import Spellings
        from opensiddur.importer.marmorstein_yom_kippur_eve import build as eve_build

        spelling = Spellings(frozenset(), {"legacy": "normalized"})
        self.enterContext(
            patch.object(stage.continuation, "load_spellings", lambda: spelling)
        )
        self.enterContext(patch.object(eve_build, "load_spellings", lambda: spelling))
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        for number, stem in enumerate(("complete_source", "legacy_source")):
            with self.subTest(stem=stem):
                source, projects, batch = fixture(self.directory / str(number))
                path = batch / "encoding_recipe.json"
                recipe = json.loads(path.read_text())
                recipe["canonical_wrappers"] = [
                    {
                        "stem": stem,
                        "urn": "urn:x-opensiddur:text:prayer:legacy_complete",
                        "source_key": "closing",
                        "title": {"he": "מקור", "en": "Source"},
                    }
                ]
                path.write_text(json.dumps(recipe))
                args = [
                    "--source-root",
                    str(source),
                    "--project-directory",
                    str(projects),
                ]
                self.assertEqual(stage.main(args), 0)
                output = (
                    projects
                    / PROJECTS["he"]
                    / (stem.replace("legacy", "normalized") + ".xml")
                )
                root = etree.parse(str(output))
                self.assertEqual(
                    root.find(T + "text/" + T + "body/" + T + "div").get("corresp"),
                    "urn:x-opensiddur:text:prayer:normalized_complete",
                )
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                self.assertEqual(stage.main(args), 0)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_bad_retained_conclusion_qualifiers_fail_through_repetition_main(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            minchah_repetition,
            musaf_close_minchah,
        )

        for module in (musaf_close_minchah, minchah_repetition, stage):
            self.enterContext(patch.object(module, "validate", lambda xml: (True, [])))
        for number, qualifier in enumerate(("", "@" + PROJECTS["en"])):
            with self.subTest(qualifier=qualifier):
                source, projects = chain_fixture(self.directory / str(number))
                args = [
                    "--source-root",
                    str(source),
                    "--project-directory",
                    str(projects),
                ]
                for module in (musaf_close_minchah, minchah_repetition, stage):
                    module.main(args)
                path = projects / PROJECTS["he"] / (stage.PREVIOUS_STEM + ".xml")
                tree = etree.parse(str(path))
                target = stage.SERVICES["minchah_close"][0]
                call = tree.xpath(
                    "//j:transclude[@target=$target]",
                    namespaces=NS,
                    target=target + "@" + PROJECTS["he"],
                )[0]
                call.set("target", target + qualifier)
                path.write_bytes(etree.tostring(tree))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with self.assertRaisesRegex(ValueError, "own edition"):
                    minchah_repetition.main(args)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_ranged_structural_calls_fail_before_stage_writes(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            minchah_repetition,
            musaf_close_minchah,
        )

        for module in (musaf_close_minchah, minchah_repetition, stage):
            self.enterContext(patch.object(module, "validate", lambda xml: (True, [])))
        for phase in stage.SERVICES:
            with self.subTest(phase=phase):
                source, projects = chain_fixture(self.directory / phase)
                args = [
                    "--source-root",
                    str(source),
                    "--project-directory",
                    str(projects),
                ]
                for module in (musaf_close_minchah, minchah_repetition, stage):
                    module.main(args)
                predecessor = stage.PREDECESSORS[phase][1]
                path = projects / PROJECTS["he"] / (predecessor + ".xml")
                tree = etree.parse(str(path))
                target = stage.SERVICES[phase][0] + "@" + PROJECTS["he"]
                call = tree.xpath(
                    "//j:transclude[@target=$target]", namespaces=NS, target=target
                )[0]
                call.set("targetEnd", target + "/last")
                path.write_bytes(etree.tostring(tree))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                runner = (
                    minchah_repetition
                    if phase == "minchah_close"
                    else musaf_close_minchah
                )
                with self.assertRaisesRegex(ValueError, "whole-service scope"):
                    runner.main(args)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_pre_normalization_amender_rejects_respelled_projection_collision(self):
        from opensiddur.common.validate_names import Spellings

        continuation = stage.continuation
        spelling = Spellings(frozenset(), {"legacy": "normalized"})
        self.enterContext(
            patch.object(continuation, "load_spellings", lambda: spelling)
        )
        source, projects, spec, verse = projection_fixture(
            self.directory, "legacy_projection"
        )
        recipe_path = source / BOOK / stage.BATCH / "encoding_recipe.json"
        data = json.loads(recipe_path.read_text())
        data["title"] = {"he": "תפלה", "en": "Synthetic service"}
        recipe_path.write_text(json.dumps(data))
        for lang, project in PROJECTS.items():
            morning = provider(lang)
            morning.find(T + "text/" + T + "body/" + T + "div").set(
                "{http://www.w3.org/XML/1998/namespace}id", "morning_blessings"
            )
            (projects / project / "morning_prayers_service.xml").write_bytes(
                etree.tostring(morning)
            )
        (projects / PROJECTS["he"] / "foreign_projection.xml").write_bytes(
            etree.tostring(provider("he", verse))
        )
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}

        def amend(documents, recipe, project_directory):
            return documents + [
                (
                    project_directory / PROJECTS["he"] / (spec["stem"] + ".xml"),
                    provider("he", verse),
                )
            ]

        with self.assertRaisesRegex(
            ValueError, "Canonical source identity already exists"
        ):
            continuation.main(
                ["--source-root", str(source), "--project-directory", str(projects)],
                batch_name=stage.BATCH,
                recipe_loader=stage.load_recipe,
                service_urn=stage.SERVICES["neilah"][0],
                service_stem="synthetic_service",
                document_amender=amend,
            )
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})

    def test_misplaced_or_duplicate_neilah_fails_through_earlier_stage(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            minchah_repetition,
            musaf_close_minchah,
        )

        for module in (musaf_close_minchah, minchah_repetition, stage):
            self.enterContext(patch.object(module, "validate", lambda xml: (True, [])))
        for number, duplicate in enumerate((False, True)):
            with self.subTest(duplicate=duplicate):
                source, projects = chain_fixture(self.directory / str(number))
                args = [
                    "--source-root",
                    str(source),
                    "--project-directory",
                    str(projects),
                ]
                for module in (musaf_close_minchah, minchah_repetition, stage):
                    module.main(args)
                path = projects / PROJECTS["he"] / "index.xml"
                tree = etree.parse(str(path))
                earlier = tree.xpath(
                    "//j:transclude[@target=$target]",
                    namespaces=NS,
                    target=stage.ROOT_URN + "/minchah@" + PROJECTS["he"],
                )[0]
                later = tree.xpath(
                    "//j:transclude[@target=$target]",
                    namespaces=NS,
                    target=stage.SERVICES["neilah"][0] + "@" + PROJECTS["he"],
                )[0]
                placed = deepcopy(later) if duplicate else later
                earlier.addprevious(placed)
                path.write_bytes(etree.tostring(tree))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with self.assertRaisesRegex(ValueError, "exactly once at the end"):
                    musaf_close_minchah.main(args)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_malformed_group_fields_have_labelled_errors(self):
        _, _, batch = fixture(self.directory)
        path = batch / "encoding_recipe.json"
        original = json.loads(path.read_text())
        for field in (
            "missing_key",
            "array_key",
            "array_service",
            "null_titles",
            "null_title",
        ):
            with self.subTest(field=field):
                data = deepcopy(original)
                if field == "missing_key":
                    del data["order"][0]["key"]
                elif field == "array_key":
                    data["order"][0]["key"] = []
                elif field == "array_service":
                    data["order"][0]["service"] = []
                elif field == "null_titles":
                    data["service_titles"] = None
                else:
                    data["service_titles"]["neilah"] = None
                path.write_text(json.dumps(data))
                with self.assertRaisesRegex(ValueError, "Minchah/Neilah"):
                    stage.load_recipe(batch)

    def test_missing_retained_provider_fails_before_rewriting(self):
        source, projects, _ = fixture(self.directory)
        urn, _ = stage.SERVICES["minchah_close"]
        previous = projects / PROJECTS["he"] / (stage.PREVIOUS_STEM + ".xml")
        root = stage.continuation.append_service(
            provider("he", stage.PREVIOUS_URN), "he", stage.PREVIOUS_URN, urn
        )
        previous.write_bytes(etree.tostring(root))
        before = previous.read_bytes()
        with self.assertRaisesRegex(ValueError, "provider is missing"):
            stage.preserve_conclusion(
                provider("he", stage.PREVIOUS_URN), "he", source, projects
            )
        self.assertEqual(previous.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
