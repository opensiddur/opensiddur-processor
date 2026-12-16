"""A bounded expanded module reuses the shared order and compiler machinery."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import yaml
from lxml import etree

from opensiddur.exporter.cache import XMLCache
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import ConditionalSettingEntry, LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.urn import UrnResolver
from opensiddur.importer.marmorstein_yom_kippur_day import (
    EXPANDED,
    PROJECTS,
    neilah_close,
    roundtrip,
)
from opensiddur.importer.marmorstein_yom_kippur_day.expanded_closing import ROOT, plan
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_neilah_close import (
    fixture,
)

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
CORE = "urn:x-opensiddur:text:prayer:kaddish/"
ALEINU = "urn:x-opensiddur:text:siddur:chol/shacharit/conclusion/aleinu"
VEYITTEN = "urn:x-opensiddur:text:prayer:veyitten_lekha_haelohim"
PSALM = "urn:x-opensiddur:text:bible:psalms/128"
DEPENDENCY = "hasiddur_hashalem-birnbaum-1949-he"
INDEX_BYTES = f'<TEI xmlns="{T[1:-1]}"><text><body><div>existing expanded index</div></body></text></TEI>'.encode()
UNRELATED_BYTES = f'<TEI xmlns="{T[1:-1]}"><text><body><div>unrelated existing module</div></body></text></TEI>'.encode()


def reference(target):
    return {"reference": {"target": target}}


def specification():
    core = [CORE + part for part in ("yitgaddal", "yehe_shemeh", "yitbarakh")]
    tail = [CORE + part for part in ("yatom/yehe_shelama", "yatom/oseh_shalom")]
    return {
        "stem": "synthetic_expanded_closing",
        "urn": ROOT + "maariv",
        "title": {"he": "סיום", "en": "Closing module"},
        "dependencies": [
            {
                "project": DEPENDENCY,
                "source": "/" + DEPENDENCY + "/index#project_source_bibl",
                "reason": "Calendar-responsive Kaddish parts missing from this volume.",
            }
        ],
        "order": [
            {
                "section": "full_kaddish",
                "conditions": [
                    {"type": "opensiddur:quorum", "features": {"minyan": True}}
                ],
                "order": [
                    reference(t) for t in core + [CORE + "titqabbal/text"] + tail
                ],
            },
            {
                "section": "shabbat_addition",
                "conditions": [
                    {
                        "type": "opensiddur:holiday-aggregate",
                        "features": {"motzaei-shabbat": True},
                    },
                ],
                "condition_rubrics": {"he": "במוצאי שבת", "en": "On Saturday night"},
                "order": [reference(VEYITTEN), reference(PSALM)],
            },
            reference(ALEINU),
            {
                "section": "mourners_kaddish",
                "conditions": [
                    {"type": "opensiddur:quorum", "features": {"minyan": True}}
                ],
                "order": [reference(t) for t in core + tail],
            },
        ],
    }


class TestExpandedClosing(unittest.TestCase):
    def test_actual_compilation_has_once_aleinu_and_local_calendar_and_quorum(self):
        spec = specification()
        original = deepcopy(spec)
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            directory = base / "project"
            docs, profiles = plan({"expanded_closing": spec}, directory)
            self.assertEqual(spec, original)
            self.assertEqual(len(docs), 1)
            self.assertEqual(docs[0][0].parent.name, EXPANDED)
            self.assertNotEqual(docs[0][0].name, "index.xml")
            settings = yaml.safe_load(profiles[0][1])
            self.assertNotIn("parallel", settings)
            self.assertEqual(
                settings["priority"]["transclusion"],
                [PROJECTS["he"], DEPENDENCY, EXPANDED],
            )
            self.assertEqual(settings["book"]["file_name"], spec["stem"] + ".xml")
            root = docs[0][1]
            self.assertEqual(
                root.xpath(
                    "//tei:sourceDesc/tei:bibl/tei:ptr/@target",
                    namespaces={"tei": T[1:-1]},
                ),
                [
                    f"/{PROJECTS['he']}/index#daytime_source_bibl",
                    spec["dependencies"][0]["source"],
                ],
            )
            targets = root.xpath("//j:transclude/@target", namespaces={"j": J[1:-1]})
            self.assertEqual(targets.count(ALEINU), 1)
            self.assertFalse(any("@" in target for target in targets))
            words = {
                target: "W" + str(i) for i, target in enumerate(dict.fromkeys(targets))
            }
            for i, (target, word) in enumerate(words.items()):
                tree = etree.fromstring(
                    f'<TEI xmlns="{T[1:-1]}" xmlns:j="{J[1:-1]}" xml:lang="he"><teiHeader><fileDesc><publicationStmt><idno>{target}@{DEPENDENCY}</idno></publicationStmt></fileDesc></teiHeader><text><body><div corresp="{target}"><p>{word}</p></div></body></text></TEI>'
                )
                if target == CORE + "yitbarakh":
                    p = tree.find(".//" + T + "p")
                    c = etree.SubElement(
                        p,
                        J + "conditional",
                        attrib={"{http://www.w3.org/XML/1998/namespace}id": "ten_days"},
                    )
                    fs = etree.SubElement(
                        c, T + "fs", type="opensiddur:holiday-aggregate"
                    )
                    f = etree.SubElement(fs, T + "f", name="aseret-ymei-tshuva")
                    etree.SubElement(f, T + "binary", value="true")
                    c.tail = "DOUBLE"
                    etree.SubElement(p, J + "endConditional", target="#ten_days")
                docs.append(
                    (directory / DEPENDENCY / ("provider_" + str(i) + ".xml"), tree)
                )
            with ReferenceDatabase(base / "private.sqlite") as database:
                for path, tree in docs:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(etree.tostring(tree))
                    database.index_file(path, path.parent.name, path.name)
                [mapping] = UrnResolver(database).resolve(spec["urn"] + "@" + EXPANDED)
                for minyan, shabbat in (
                    (True, True),
                    (False, True),
                    (True, False),
                    (True, None),
                ):
                    with self.subTest(minyan=minyan, shabbat=shabbat):
                        state = LinearData(
                            xml_cache=XMLCache(directory),
                            project_priority=[PROJECTS["he"], DEPENDENCY, EXPANDED],
                            annotation_projects=[],
                        )
                        for fs, feature, value in (
                            ("opensiddur:quorum", "minyan", minyan),
                            (
                                "opensiddur:holiday-aggregate",
                                "motzaei-shabbat",
                                shabbat,
                            ),
                            (
                                "opensiddur:holiday-aggregate",
                                "aseret-ymei-tshuva",
                                True,
                            ),
                        ):
                            if value is None:
                                continue
                            state.conditional_settings.append(
                                ConditionalSettingEntry(
                                    declare_id="test",
                                    fs_type=fs,
                                    feature_name=feature,
                                    value=value,
                                    source="init",
                                )
                            )
                        nodes = ExternalCompilerProcessor(
                            EXPANDED,
                            mapping.file_name,
                            mapping.element_path,
                            mapping.end_element_path or mapping.element_path,
                            include_tail_after_end=mapping.end_includes_tail,
                            linear_data=state,
                            reference_database=database,
                        ).process()
                        text = " ".join("".join(n.itertext()) for n in nodes)
                        self.assertEqual(text.count(words[ALEINU]), 1)
                        self.assertEqual(
                            text.count(words[CORE + "yitgaddal"]), 2 if minyan else 0
                        )
                        self.assertEqual(
                            text.count(words[CORE + "titqabbal/text"]),
                            1 if minyan else 0,
                        )
                        self.assertEqual(
                            text.count(words[VEYITTEN]),
                            1 if shabbat is not False else 0,
                        )
                        self.assertEqual(
                            text.count(words[PSALM]), 1 if shabbat is not False else 0
                        )
                        self.assertNotIn("DOUBLE", text)
                        self.assertEqual(
                            len(state.conditional_settings),
                            3 if shabbat is not None else 2,
                        )
                        if shabbat is None:
                            self.assertIn("On Saturday night", text)

    def test_invalid_specs_fail_and_absent_feature_produces_nothing(self):
        self.assertEqual(plan({}, Path("/synthetic/project")), ([], []))
        for mutate in (
            lambda s: s.update(stem="../index"),
            lambda s: s.update(urn="urn:x-opensiddur:text:siddur:other"),
            lambda s: s["order"].append(reference(ALEINU + "@edition")),
            lambda s: s["order"].append(
                reference("urn:x-opensiddur:text:prayer:unregistered_synthetic")
            ),
            lambda s: s["order"].append(
                reference("urn:x-opensiddur:text:bible:pslams/128")
            ),
            lambda s: s["order"].append(
                reference("urn:x-opensiddur:text:bible:psalms/99999")
            ),
            lambda s: s["order"].append({"unit": "source"}),
            lambda s: s["order"][0].update(role="reader"),
            lambda s: s["order"][0].update(
                declarations=[
                    {"type": "opensiddur:quorum", "features": {"unknown": True}}
                ]
            ),
        ):
            spec = specification()
            mutate(spec)
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                plan({"expanded_closing": spec}, Path("/synthetic/project"))

    def test_atomic_full_build_promotes_expanded_artifacts_and_preserves_existing_files(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source, projects = base / "sources", base / "project"
            source.mkdir()
            existing = projects / EXPANDED
            existing.mkdir(parents=True)
            (existing / "index.xml").write_bytes(INDEX_BYTES)
            (existing / "unrelated.xml").write_bytes(UNRELATED_BYTES)
            (existing / "unrelated.txt").write_bytes(b"unrelated bytes")
            spec = specification()

            def staged(args):
                staged_existing = args.project_directory / EXPANDED
                self.assertEqual(
                    (staged_existing / "index.xml").read_bytes(),
                    INDEX_BYTES,
                )
                self.assertEqual(
                    (staged_existing / "unrelated.xml").read_bytes(),
                    UNRELATED_BYTES,
                )
                documents, profiles = plan(
                    {"expanded_closing": spec}, args.project_directory
                )
                for path, tree in documents:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(etree.tostring(tree))
                for path, text in profiles:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(text)
                return 0

            args = ["--source-root", str(source), "--project-directory", str(projects)]
            with patch.object(build, "_build", side_effect=staged):
                self.assertEqual(build.main(args), 0)
                before = {
                    p.relative_to(base): p.read_bytes()
                    for p in base.rglob("*")
                    if p.is_file()
                }
                self.assertEqual(build.main(args), 0)
                self.assertEqual(
                    before,
                    {
                        p.relative_to(base): p.read_bytes()
                        for p in base.rglob("*")
                        if p.is_file()
                    },
                )
            module = existing / (spec["stem"] + ".xml")
            profile = base / "settings" / EXPANDED / (spec["stem"] + ".yaml")
            self.assertTrue(module.is_file())
            self.assertEqual(
                yaml.safe_load(profile.read_text())["book"]["file_name"], module.name
            )
            self.assertEqual((existing / "index.xml").read_bytes(), INDEX_BYTES)
            self.assertEqual((existing / "unrelated.xml").read_bytes(), UNRELATED_BYTES)
            self.assertEqual(
                (existing / "unrelated.txt").read_bytes(), b"unrelated bytes"
            )

            def failed(args):
                staged(args)
                (args.project_directory / EXPANDED / module.name).write_bytes(
                    b"unaccepted module"
                )
                raise ValueError("review did not complete")

            with (
                patch.object(build, "_build", side_effect=failed),
                self.assertRaisesRegex(ValueError, "review did not complete"),
            ):
                build.main(args)
            self.assertEqual(
                before,
                {
                    p.relative_to(base): p.read_bytes()
                    for p in base.rglob("*")
                    if p.is_file()
                },
            )

    def test_stage_owns_module_and_profile_and_rebuilds_without_changing_index(self):
        with tempfile.TemporaryDirectory() as temporary:
            source, projects, batch = fixture(Path(temporary))
            recipe = json.loads((batch / "encoding_recipe.json").read_text())
            recipe["expanded_closing"] = specification()
            (batch / "encoding_recipe.json").write_text(json.dumps(recipe))
            if not (batch / "resolved.json").exists():
                (batch / "resolved.json").write_text(json.dumps(recipe))
            index = projects / EXPANDED / "index.xml"
            index.parent.mkdir()
            index.write_bytes(INDEX_BYTES)
            owned, profiles = set(), set()
            doc_token, settings_token = (
                roundtrip._owned.set(owned),
                roundtrip._owned_settings.set(profiles),
            )
            try:
                args = [
                    "--source-root",
                    str(source),
                    "--project-directory",
                    str(projects),
                ]
                with patch.object(neilah_close, "validate", lambda xml: (True, [])):
                    self.assertEqual(neilah_close.main(args), 0)
                    before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                    self.assertEqual(neilah_close.main(args), 0)
                    self.assertEqual(
                        before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                    )
            finally:
                roundtrip._owned.reset(doc_token)
                roundtrip._owned_settings.reset(settings_token)
            self.assertEqual(index.read_bytes(), INDEX_BYTES)
            self.assertIn(Path(EXPANDED) / "synthetic_expanded_closing.xml", owned)
            self.assertIn(
                Path("settings") / EXPANDED / "synthetic_expanded_closing.yaml",
                profiles,
            )


class TestExpandedClosingOwnership(unittest.TestCase):
    def test_index_profile_collisions_and_renamed_identity_preserve_bytes(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            projects = base / "project"
            spec = specification()
            spec["stem"] = "index"
            with self.assertRaises(ValueError):
                plan({"expanded_closing": spec}, projects)
            self.assertFalse(projects.exists())
            profile = base / "settings" / EXPANDED / "undated.yaml"
            profile.parent.mkdir(parents=True)
            for content in (
                "book:\n  project: " + EXPANDED + "\n  file_name: index.xml\n",
                "unidentifiable scalar",
                "book: [",
            ):
                profile.write_text(content)
                spec = specification()
                spec["stem"] = "undated"
                with self.subTest(content=content), self.assertRaises(ValueError):
                    plan({"expanded_closing": spec}, projects)
                self.assertEqual(profile.read_text(), content)
                self.assertFalse(projects.exists())
            profile.unlink()
            spec = specification()
            docs, _ = plan({"expanded_closing": spec}, projects)
            old_path, original = docs[0]
            old_path.parent.mkdir(parents=True)
            renamed = deepcopy(spec)
            renamed["stem"] = "different_name"
            for claim in ("both", "body", "publication"):
                tree = deepcopy(original)
                if claim == "body":
                    tree.find(
                        T
                        + "teiHeader/"
                        + T
                        + "fileDesc/"
                        + T
                        + "publicationStmt/"
                        + T
                        + "idno"
                    ).text = "different publication"
                if claim == "publication":
                    tree.find(T + "text/" + T + "body/" + T + "div").set(
                        "corresp", "urn:x-opensiddur:text:siddur:other"
                    )
                old_path.write_bytes(etree.tostring(tree))
                before = {p: p.read_bytes() for p in base.rglob("*") if p.is_file()}
                with (
                    self.subTest(claim=claim),
                    self.assertRaisesRegex(
                        ValueError, "already exists at another file"
                    ),
                ):
                    plan({"expanded_closing": renamed}, projects)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in base.rglob("*") if p.is_file()}
                )

    def test_atomic_profile_collision_does_not_promote_earlier_source_files(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            source, projects = base / "sources", base / "project"
            source.mkdir()
            existing = projects / EXPANDED / "index.xml"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(INDEX_BYTES)
            profile = base / "settings" / EXPANDED / "undated.yaml"
            profile.parent.mkdir(parents=True)
            profile.write_text(
                "book:\n  project: " + EXPANDED + "\n  file_name: index.xml\n"
            )
            before = {
                p.relative_to(base): p.read_bytes()
                for p in base.rglob("*")
                if p.is_file()
            }
            spec = specification()
            spec["stem"] = "undated"

            def staged(args):
                earlier = args.project_directory / PROJECTS["he"] / "unaccepted.xml"
                earlier.parent.mkdir(parents=True, exist_ok=True)
                earlier.write_bytes(b"<unaccepted/>")
                plan({"expanded_closing": spec}, args.project_directory)
                self.fail("Unrelated profile was not rejected")

            args = ["--source-root", str(source), "--project-directory", str(projects)]
            with (
                patch.object(build, "_build", side_effect=staged),
                self.assertRaisesRegex(ValueError, "unrelated settings profile"),
            ):
                build.main(args)
            self.assertEqual(
                before,
                {
                    p.relative_to(base): p.read_bytes()
                    for p in base.rglob("*")
                    if p.is_file()
                },
            )
