"""Synthetic incremental regeneration and missing-translation behavior."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, PROJECTS
from opensiddur.importer.marmorstein_yom_kippur_day import minchah_repetition as stage
from opensiddur.tests.importer.test_marmorstein_yom_kippur_day_musaf_close_minchah import (
    J,
    T,
    provider,
    synthetic_batch,
)

NS = {"tei": T[1:-1], "j": J[1:-1]}


def fixture(directory):
    source, projects = synthetic_batch(directory)
    old = source / BOOK / "batches/musaf_close_minchah_s486_s541/encoding_recipe.json"
    data = json.loads(old.read_text())
    old.unlink()
    data.pop("service_titles")
    data["title"] = {"he": "חזרה", "en": "Repetition"}
    for item in data["order"]:
        item.pop("service")
    # An actual Hebrew-only unit followed by a bilingual unit must not borrow
    # an English witness from another occurrence of the same canonical text.
    first = data["units"][0]
    del first["languages"]["en"]
    del first["poetry"]["en"]
    data["order"][0]["witnesses"] = ["he"]
    for span in data["order"][0]["ranges"]:
        span["witnesses"] = ["he"]
        for part in span["parts"]:
            part["witnesses"] = ["he"]
    batch = source / BOOK / stage.BATCH
    batch.mkdir(parents=True)
    (batch / "encoding_recipe.json").write_text(json.dumps(data))
    if not (batch / "resolved.json").exists():
        (batch / "resolved.json").write_text(json.dumps(data))
    for lang, project in PROJECTS.items():
        path = projects / project / (stage.PREVIOUS_STEM + ".xml")
        path.write_bytes(etree.tostring(provider(lang, stage.PREVIOUS_URN)))
    return source, projects, batch


class TestMinchahRepetition(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def test_apparatus_separator_is_removed_before_punctuation_in_both_views(self):
        source, projects, batch = fixture(self.directory)
        path = batch / "encoding_recipe.json"
        data = json.loads(path.read_text())
        unit = data["units"][1]
        fragment = unit["languages"]["en"][0]["fragments"][0]
        fragment.update(
            text="Prayer words :",
            intrinsic_spans=[
                {
                    "kind": "anchor-after",
                    "printed": "words",
                    "text_chars": [7, 12],
                    "id": "variant_anchor",
                }
            ],
        )
        unit["citations"] = {
            "en": [
                {
                    "scan": "s1",
                    "text": "Alternative reading",
                    "note_type": "commentary",
                    "text_type": "variant",
                    "target": "#variant_anchor",
                }
            ]
        }
        path.write_text(json.dumps(data))
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        self.assertEqual(
            stage.main(
                ["--source-root", str(source), "--project-directory", str(projects)]
            ),
            0,
        )
        for stem in ("afternoon", "afternoon_service_rows"):
            tree = etree.parse(str(projects / PROJECTS["en"] / (stem + ".xml")))
            body = tree.find(T + "text/" + T + "body")
            self.assertEqual(
                "Prayer words:", " ".join("".join(body.itertext()).split())
            )
            (variant,) = tree.xpath("//tei:seg[@type='variant']", namespaces=NS)
            self.assertEqual("Alternative reading", "".join(variant.itertext()))

    def test_regeneration_keeps_gap_literal_roles_and_single_continuation(self):
        source, projects, _ = fixture(self.directory)
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        before = {p: p.read_bytes() for p in projects.rglob("*.xml")}
        self.assertEqual(stage.main(args), 0)
        self.assertEqual(before, {p: p.read_bytes() for p in projects.rglob("*.xml")})
        self.assertFalse((projects / PROJECTS["en"] / "closing.xml").exists())
        for lang, project in PROJECTS.items():
            previous = projects / project / (stage.PREVIOUS_STEM + ".xml")
            tree = etree.parse(str(previous))
            target = stage.SERVICE_URN + "@" + project
            self.assertEqual(
                len(
                    tree.xpath(
                        "//j:transclude[@target=$target]",
                        namespaces=NS,
                        target=target,
                    )
                ),
                1,
            )
            # Local caption cleanup must not alter previously accepted labels.
            label = tree.find(".//" + T + "note")
            self.assertEqual(
                label.get("corresp"), "urn:x-opensiddur:instruction:role/reader"
            )
            retained = stage.preserve_repetition(
                provider(lang, stage.PREVIOUS_URN), lang, source, projects
            )
            self.assertEqual(
                list(retained.iter(J + "transclude"))[-1].get("target"), target
            )
        source_tree = etree.parse(str(projects / PROJECTS["he"] / "closing.xml"))
        self.assertTrue(
            all(
                n.get("corresp") is None
                for n in source_tree.xpath(
                    "//tei:note[@type='description']", namespaces=NS
                )
            )
        )

    def test_missing_existing_continuation_provider_fails_before_rewriting(self):
        source, projects, _ = fixture(self.directory)
        lang = "he"
        path = projects / PROJECTS[lang] / (stage.PREVIOUS_STEM + ".xml")
        original = stage.append_service(
            provider(lang, stage.PREVIOUS_URN),
            lang,
            stage.PREVIOUS_URN,
            stage.SERVICE_URN,
        )
        path.write_bytes(etree.tostring(original))
        before = path.read_bytes()
        with self.assertRaisesRegex(ValueError, "provider is missing"):
            stage.preserve_repetition(
                provider(lang, stage.PREVIOUS_URN), lang, source, projects
            )
        self.assertEqual(path.read_bytes(), before)

    def test_reading_corrections_do_not_require_old_approval_hash(self):
        _, _, batch = fixture(self.directory)
        data = stage.load_recipe(batch)
        data["units"][0]["languages"]["he"][0]["fragments"][0]["text"] = "תִּקּוּן"
        (batch / "encoding_recipe.json").write_text(json.dumps(data))
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text(json.dumps(data))
        self.assertEqual(stage.load_recipe(batch), data)
        data["service_corrections"] = [{"text": "unsupported"}]
        (batch / "encoding_recipe.json").write_text(json.dumps(data))
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            stage.load_recipe(batch)

    def test_explicit_instruction_only_item_links_source_without_reciting_unit(self):
        source, projects, batch = fixture(self.directory)
        path = batch / "encoding_recipe.json"
        recipe = json.loads(path.read_text())
        instruction = {
            "key": recipe["order"][0]["key"],
            "ranges": [],
            "instructions_only": True,
            "instructions": [
                {
                    "text": "Alternative in the original scan",
                    "language": "en",
                    "witnesses": ["he"],
                    "reference": "https://example.org/alternative.jpg",
                }
            ],
        }
        recipe["order"].insert(0, instruction)
        path.write_text(json.dumps(recipe))
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(0, stage.main(args))
        tree = etree.parse(
            str(projects / PROJECTS["he"] / (stage.SERVICE_STEM + ".xml"))
        )
        (link,) = tree.xpath(
            "//tei:note/tei:ref[@target='https://example.org/alternative.jpg']",
            namespaces=NS,
        )
        self.assertEqual("Alternative in the original scan", link.text)
        self.assertFalse(
            link.getparent().getparent().xpath(".//j:transclude", namespaces=NS)
        )
        # An accidental empty range list still fails; the omission must be explicit.
        del recipe["order"][0]["instructions_only"]
        path.write_text(json.dumps(recipe))
        with self.assertRaisesRegex(ValueError, "must contain a range"):
            stage.main(args)
