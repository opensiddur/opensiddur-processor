"""Shared-index appends preserve service order and exact rebuild bytes."""

import json
import tempfile
import unicodedata
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day import neilah_close as stage
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_minchah_close_neilah import (
    chain_fixture,
)
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
    provider,
    synthetic_batch,
)

NS = {"tei": "http://www.tei-c.org/ns/1.0", "j": "http://jewishliturgy.org/ns/jlptei/2"}


def fixture(directory):
    source, projects = synthetic_batch(directory)
    old = source / BOOK / "batches/musaf_close_minchah_s486_s541/encoding_recipe.json"
    original = json.loads(old.read_text())
    old.unlink()
    unit, order = original["units"][0], original["order"][0]
    context, stem = unit["urn"], unit["stem"]

    def rename(value, new_context, new_stem):
        if isinstance(value, dict):
            return {k: rename(v, new_context, new_stem) for k, v in value.items()}
        if isinstance(value, list):
            return [rename(v, new_context, new_stem) for v in value]
        if isinstance(value, str):
            return value.replace(context, new_context).replace(stem, new_stem)
        return value

    data = deepcopy(original)
    data.update(units=[], order=[], service_titles={})
    for number, phase in enumerate(stage.SERVICES):
        new_context = ROOT_URN + "/synthetic_conclusion/" + str(number)
        new_stem = "conclusion_synthetic_" + str(number)
        data["units"].append(rename(unit, new_context, new_stem))
        item = rename(order, new_context, new_stem)
        item["service"] = phase
        data["order"].append(item)
        data["service_titles"][phase] = {"he": "מקור", "en": "Source"}
    batch = source / BOOK / stage.BATCH
    batch.mkdir(parents=True)
    (batch / "encoding_recipe.json").write_text(json.dumps(data))
    if not (batch / "resolved.json").exists():
        (batch / "resolved.json").write_text(json.dumps(data))
    for lang, project in PROJECTS.items():
        (projects / project / "neilah_service.xml").write_bytes(
            etree.tostring(provider(lang, ROOT_URN + "/neilah"))
        )
    return source, projects, batch


def complete_chain_fixture(directory):
    """Install independently named source recipes for all four related stages."""
    source, projects = chain_fixture(directory)
    with tempfile.TemporaryDirectory() as temporary:
        _, _, batch = fixture(Path(temporary))
        destination = source / BOOK / stage.BATCH
        destination.mkdir(parents=True)
        (destination / "encoding_recipe.json").write_bytes(
            (batch / "encoding_recipe.json").read_bytes()
        )
    return source, projects


class TestNeilahConclusion(unittest.TestCase):
    def test_full_build_requires_preceding_recipe_before_writing(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build

        with tempfile.TemporaryDirectory() as directory:
            source, projects, _ = fixture(Path(directory))
            before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with self.assertRaisesRegex(
                ValueError, "requires its preceding opening recipe"
            ):
                build.main(
                    ["--source-root", str(source), "--project-directory", str(projects)]
                )
            self.assertEqual(
                before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def build_chain(self, directory, *, conclusion=True):
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            minchah_close_neilah,
            minchah_repetition,
            musaf_close_minchah,
        )

        source, projects = complete_chain_fixture(directory)
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        stages = [musaf_close_minchah, minchah_repetition, minchah_close_neilah]
        if conclusion:
            stages.append(stage)
        for selected in stages:
            with patch.object(selected, "validate", return_value=(True, [])):
                self.assertEqual(0, selected.main(args))
        return source, projects, args

    def assert_complete_service_order(self, projects):
        for project in PROJECTS.values():
            index = etree.parse(str(projects / project / "index.xml"))
            calls = index.xpath("//j:transclude/@target", namespaces=NS)
            expected = [
                urn + "@" + project
                for urn in (
                    ROOT_URN + "/minchah",
                    ROOT_URN + "/neilah",
                    *stage.ROOT_SERVICES,
                )
            ]
            self.assertEqual(expected, calls[-len(expected) :])
            for target in expected:
                self.assertEqual(1, calls.count(target))
            neilah = etree.parse(str(projects / project / "neilah_service.xml"))
            sections = neilah.xpath("//tei:body/tei:div", namespaces=NS)
            self.assertEqual(1, len(sections))
            section = sections[0]
            self.assertEqual(ROOT_URN + "/neilah", section.get("corresp"))
            destination = stage.SERVICES["neilah_close"][0] + "@" + project
            self.assertEqual(
                [destination],
                neilah.xpath(
                    "//j:transclude[@target=$target]/@target",
                    namespaces=NS,
                    target=destination,
                ),
            )
            self.assertEqual(destination, section[-1].get("target"))
            self.assertEqual("external", section[-1].get("type"))
            self.assertIsNone(section[-1].get("targetEnd"))

    def test_standalone_neilah_opening_rebuild_preserves_complete_later_output(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import minchah_close_neilah

        with tempfile.TemporaryDirectory() as temporary:
            _, projects, args = self.build_chain(Path(temporary))
            first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with patch.object(
                minchah_close_neilah, "validate", return_value=(True, [])
            ):
                self.assertEqual(0, minchah_close_neilah.main(args))
            self.assertEqual(
                first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )
            self.assert_complete_service_order(projects)

    def test_standalone_neilah_opening_rebuild_requires_conclusion_provider(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import minchah_close_neilah

        for lang, project in PROJECTS.items():
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as temporary:
                _, projects, args = self.build_chain(Path(temporary))
                (
                    projects / project / (stage.SERVICES["neilah_close"][1] + ".xml")
                ).unlink()
                first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with (
                    patch.object(
                        minchah_close_neilah, "validate", return_value=(True, [])
                    ),
                    self.assertRaisesRegex(ValueError, "provider is missing"),
                ):
                    minchah_close_neilah.main(args)
                self.assertEqual(
                    first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_standalone_minchah_opening_rebuild_preserves_complete_index_tail(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_close_minchah

        with tempfile.TemporaryDirectory() as temporary:
            _, projects, args = self.build_chain(Path(temporary))
            first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with patch.object(musaf_close_minchah, "validate", return_value=(True, [])):
                self.assertEqual(0, musaf_close_minchah.main(args))
            self.assertEqual(
                first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )
            self.assert_complete_service_order(projects)

    def test_minchah_opening_rebuild_also_keeps_preconclusion_neilah_checkpoint(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_close_minchah

        with tempfile.TemporaryDirectory() as temporary:
            _, projects, args = self.build_chain(Path(temporary), conclusion=False)
            first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with patch.object(musaf_close_minchah, "validate", return_value=(True, [])):
                self.assertEqual(0, musaf_close_minchah.main(args))
            self.assertEqual(
                first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def test_minchah_opening_rebuild_rejects_partial_new_index_tail_before_writing(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_close_minchah

        with tempfile.TemporaryDirectory() as temporary:
            _, projects, args = self.build_chain(Path(temporary))
            path = projects / PROJECTS["he"] / "index.xml"
            index = etree.parse(str(path))
            last = index.xpath("//j:transclude", namespaces=NS)[-1]
            last.getparent().remove(last)
            path.write_bytes(etree.tostring(index))
            first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
            with (
                patch.object(musaf_close_minchah, "validate", return_value=(True, [])),
                self.assertRaisesRegex(ValueError, "complete ordered index tail"),
            ):
                musaf_close_minchah.main(args)
            self.assertEqual(
                first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )

    def test_reviewed_complete_tail_requires_missing_provider_even_when_call_removed(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day import musaf_close_minchah

        for remove_call in (False, True):
            with (
                self.subTest(remove_call=remove_call),
                tempfile.TemporaryDirectory() as temporary,
            ):
                _, projects, args = self.build_chain(Path(temporary))
                directory = projects / PROJECTS["he"]
                (directory / "memorial_service.xml").unlink()
                if remove_call:
                    path = directory / "index.xml"
                    root = etree.parse(str(path))
                    last = root.xpath("//j:transclude", namespaces=NS)[-1]
                    last.getparent().remove(last)
                    path.write_bytes(etree.tostring(root))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with (
                    patch.object(
                        musaf_close_minchah, "validate", return_value=(True, [])
                    ),
                    self.assertRaisesRegex(
                        ValueError, "following service provider is missing"
                    ),
                ):
                    musaf_close_minchah.main(args)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_installed_final_providers_require_calls_in_each_language(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import minchah_close_neilah

        for lang in PROJECTS:
            with self.subTest(lang=lang), tempfile.TemporaryDirectory() as temporary:
                _, projects, args = self.build_chain(Path(temporary))
                path = projects / PROJECTS[lang] / "index.xml"
                root = etree.parse(str(path))
                for call in root.xpath("//j:transclude", namespaces=NS):
                    if call.get("target", "").partition("@")[0] in stage.ROOT_SERVICES:
                        call.getparent().remove(call)
                path.write_bytes(etree.tostring(root))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                with (
                    patch.object(
                        minchah_close_neilah, "validate", return_value=(True, [])
                    ),
                    self.assertRaisesRegex(ValueError, "complete ordered index tail"),
                ):
                    minchah_close_neilah.main(args)
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_private_full_replay_reconstructs_but_requires_final_closure(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import build, continuation

        for outcome in ("success", "missing_tail", "failure"):
            with (
                self.subTest(outcome=outcome),
                tempfile.TemporaryDirectory() as temporary,
            ):
                source, projects, args = self.build_chain(Path(temporary))
                before = {p: p.read_bytes() for p in projects.rglob("*.xml")}

                def replay(options, outcome=outcome, source=source):
                    self.assertTrue(continuation._complete_replay.get())
                    # A private intermediate index may temporarily have no tail.
                    path = options.project_directory / PROJECTS["he"] / "index.xml"
                    original = path.read_bytes()
                    root = etree.parse(str(path))
                    for call in root.xpath("//j:transclude", namespaces=NS):
                        if (
                            call.get("target", "").partition("@")[0]
                            in stage.ROOT_SERVICES
                        ):
                            call.getparent().remove(call)
                    path.write_bytes(etree.tostring(root))
                    self.assertTrue(
                        stage.installed_root_witnesses(
                            source, options.project_directory
                        )
                    )
                    if outcome == "failure":
                        raise ValueError("late replay failure")
                    if outcome == "success":
                        path.write_bytes(original)

                with patch.object(build, "_build", side_effect=replay):
                    if outcome == "success":
                        self.assertEqual(0, build.main(args))
                    else:
                        with self.assertRaises(ValueError):
                            build.main(args)
                self.assertFalse(continuation._complete_replay.get())
                self.assertEqual(
                    before, {p: p.read_bytes() for p in projects.rglob("*.xml")}
                )

    def test_multiple_sections_append_to_one_index_once_in_source_order(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, _ = fixture(Path(directory))
            args = ["--source-root", str(source), "--project-directory", str(projects)]
            with patch.object(stage, "validate", return_value=(True, [])):
                self.assertEqual(0, stage.main(args))
                first = {p: p.read_bytes() for p in projects.rglob("*.xml")}
                self.assertEqual(0, stage.main(args))
            self.assertEqual(
                first, {p: p.read_bytes() for p in projects.rglob("*.xml")}
            )
            for project in PROJECTS.values():
                index = etree.parse(str(projects / project / "index.xml"))
                calls = index.xpath("//j:transclude/@target", namespaces=NS)
                expected = [urn + "@" + project for urn in stage.ROOT_SERVICES]
                self.assertEqual(expected, calls[-len(expected) :])
                for target in expected:
                    self.assertEqual(1, calls.count(target))
                neilah = etree.parse(str(projects / project / "neilah_service.xml"))
                self.assertEqual(
                    stage.SERVICES["neilah_close"][0] + "@" + project,
                    neilah.xpath("//j:transclude/@target", namespaces=NS)[-1],
                )
                self.assertIn(
                    unicodedata.normalize("NFKD", "פָּתַֽח"),
                    "".join(index.getroot().itertext()),
                )

    def test_preserving_conclusion_requires_its_provider(self):
        with tempfile.TemporaryDirectory() as directory:
            source, projects, _ = fixture(Path(directory))
            args = ["--source-root", str(source), "--project-directory", str(projects)]
            with patch.object(stage, "validate", return_value=(True, [])):
                stage.main(args)
            root = provider("he", ROOT_URN + "/neilah")
            retained = stage.preserve_conclusion(root, "he", source, projects)
            self.assertEqual(
                1,
                len(
                    retained.xpath(
                        "//j:transclude[@target=$target]",
                        namespaces=NS,
                        target=stage.SERVICES["neilah_close"][0] + "@" + PROJECTS["he"],
                    )
                ),
            )
            (
                projects / PROJECTS["he"] / (stage.SERVICES["neilah_close"][1] + ".xml")
            ).unlink()
            with self.assertRaisesRegex(ValueError, "provider is missing"):
                stage.preserve_conclusion(root, "he", source, projects)
