"""Synthetic service boundaries and transcription-only batch authoring."""

import hashlib
import json
import tempfile
import unicodedata
import unittest
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day import BOOK, PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day import musaf_close_minchah as stage
from opensiddur.importer.marmorstein_yom_kippur_day.musaf_close_minchah import (
    append_service,
    literal_speaker_captions,
    load_recipe,
    service_recipe,
)

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"


NS = {"tei": T[1:-1], "j": J[1:-1]}


def recipe():
    return {
        "service_titles": {
            "musaf_close": {"he": "סיום", "en": "Conclusion"},
            "minchah": {"he": "מנחה", "en": "Minchah"},
        },
        "units": [
            {
                "stem": "closing",
                "languages": {"he": [{"paragraph": 1, "documentary_row": 2}]},
            },
            {
                "stem": "afternoon",
                "languages": {"he": [{"paragraph": 1, "documentary_row": 1}]},
            },
        ],
        "order": [
            {"key": "closing", "service": "musaf_close"},
            {"key": "afternoon", "service": "minchah"},
        ],
    }


def provider(lang="he", urn=ROOT_URN):
    root = etree.fromstring(
        f'<TEI xmlns="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="{lang}"><teiHeader><fileDesc><publicationStmt><idno type="urn">{urn}@{PROJECTS[lang]}</idno></publicationStmt></fileDesc></teiHeader><text><body><div corresp="{urn}"><p>פָּתַֽח</p><note type="description" corresp="urn:x-opensiddur:instruction:role/reader">Earlier reader label</note><j:transclude target="urn:x-opensiddur:text:prayer:synthetic"/></div></body></text></TEI>'.encode()
    )
    return root


def synthetic_batch(tmp_path):
    data = recipe()
    for item, unit in zip(data["order"], data["units"], strict=True):
        context = ROOT_URN + "/" + item["service"] + "/synthetic/" + unit["stem"]
        unit.update(
            urn=context,
            publication_context=context,
            map_root=False,
            title={"he": "מקור", "en": "Source"},
            poetry={"he": False, "en": False},
        )
        unit["languages"] = {
            lang: [
                {
                    "paragraph": 1,
                    "documentary_row": 1,
                    "corresp": context + "/part",
                    "reference_unit": "prayer-part",
                    "fragments": [
                        {
                            "scan": "s1",
                            "printed_page": "1",
                            "text": "תְּפִלָּה" if lang == "he" else "Prayer words",
                        }
                    ],
                    "source": "urn:x-opensiddur:text:prayer:synthetic",
                    "source_type": "prayer",
                }
            ]
            for lang in PROJECTS
        }
        instruction = {
            "type": "description",
            "language": "he",
            "witnesses": ["he"],
            "text": "קו״ח",
            "corresp": "urn:x-opensiddur:instruction:role/reader_and_congregation",
            "abbreviations": [{"abbr": "קו״ח", "expan": "קהל וחזן"}],
        }
        item.update(
            witnesses=list(PROJECTS),
            prose_range=True,
            ranges=[
                {
                    "target": context + "/part",
                    "witnesses": list(PROJECTS),
                    "parts": [
                        {
                            "target": context + "/part",
                            "witnesses": list(PROJECTS),
                            "instructions": [instruction],
                        }
                    ],
                }
            ],
        )
    batch = tmp_path / "sources" / BOOK / stage.BATCH
    batch.mkdir(parents=True)
    (batch / "encoding_recipe.json").write_text(json.dumps(data), encoding="utf-8")
    if not (batch / "resolved.json").exists():
        (batch / "resolved.json").write_text(json.dumps(data), encoding="utf-8")
    projects = tmp_path / "project"
    for lang, project in PROJECTS.items():
        directory = projects / project
        directory.mkdir(parents=True)
        for stem, urn in [
            ("index", ROOT_URN),
            (stage.MUSAF_PREVIOUS_STEM, stage.MUSAF_PREVIOUS_URN),
        ]:
            (directory / (stem + ".xml")).write_bytes(
                etree.tostring(provider(lang, urn))
            )
    return (tmp_path / "sources", projects)


class TestMusafCloseMinchah(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp_path = Path(temporary.name)

    def test_source_repeat_link_targets_the_retained_documentary_row(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.documentary_rows import (
            documentary_rows,
        )
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            source_witness,
        )

        source_root, projects = synthetic_batch(self.tmp_path)
        data = load_recipe(source_root / BOOK / stage.BATCH)
        selected = service_recipe(data, "minchah")
        unit = selected["units"][0]
        part = unit["languages"]["he"][0]["corresp"]
        originals = {
            (lang, unit["stem"]): source_witness(unit, lang) for lang in PROJECTS
        }
        pure = originals[("he", unit["stem"])]
        paragraph = pure.find(".//" + T + "body//" + T + "p")
        etree.SubElement(
            paragraph, T + "ref", target=part + "@" + PROJECTS["he"]
        ).text = "Repeat the refrain"
        etree.SubElement(paragraph, T + "ref", target=part + "@another-edition-he")
        before = etree.tostring(pure)
        _, rows, _, _ = documentary_rows(
            selected, originals, projects, service_urn=ROOT_URN + "/minchah"
        )
        rendered = rows[("he", unit["stem"] + "_service_rows")]
        links = rendered.findall(".//" + T + "body//" + T + "ref")
        self.assertEqual(
            links[0].get("target"),
            ROOT_URN + "/minchah/rows/" + unit["stem"] + "/row_1@" + PROJECTS["he"],
        )
        self.assertEqual(links[1].get("target"), part + "@another-edition-he")
        self.assertEqual(etree.tostring(pure), before)

    def test_source_data_loads_without_review_status_hash_or_receipt(self):
        tmp_path = self.tmp_path
        data = recipe()
        path = tmp_path / "encoding_recipe.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(load_recipe(tmp_path), data)
        data["units"][0]["languages"]["he"][0]["fragments"] = [{"text": "מְתֻקָּן"}]
        path.write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(load_recipe(tmp_path), data)

    def test_service_selection_keeps_pure_paragraph_and_documentary_row_distinct(self):
        data = recipe()
        original = deepcopy(data)
        selected = service_recipe(data, "musaf_close")
        self.assertEqual(selected["units"], [original["units"][0]])
        self.assertEqual(selected["order"], [original["order"][0]])
        self.assertEqual(
            selected["units"][0]["languages"]["he"][0],
            {"paragraph": 1, "documentary_row": 2},
        )
        self.assertEqual(data, original)

    def test_service_recipe_rejects_missing_or_crossed_sources(self):
        tmp_path = self.tmp_path
        for change in ["unowned", "reordered", "cross_service"]:
            with self.subTest(change=change):
                data = recipe()
                if change == "unowned":
                    data["units"].append({"stem": "orphan"})
                elif change == "reordered":
                    data["order"].reverse()
                else:
                    data["order"].append({"key": "closing", "service": "minchah"})
                (tmp_path / "encoding_recipe.json").write_text(
                    json.dumps(data), encoding="utf-8"
                )
                if not (tmp_path / "resolved.json").exists():
                    (tmp_path / "resolved.json").write_text(
                        json.dumps(data), encoding="utf-8"
                    )
                with self.assertRaises(ValueError):
                    load_recipe(tmp_path)

    def test_append_is_language_qualified_idempotent_and_preserves_existing_words(self):
        original = provider()
        before = etree.tostring(original)
        target = ROOT_URN + "/minchah"
        result = append_service(original, "he", ROOT_URN, target)
        self.assertEqual(etree.tostring(original), before)
        self.assertEqual(
            result.find(".//" + T + "p").text, unicodedata.normalize("NFKD", "פָּתַֽח")
        )
        calls = list(result.iter(J + "transclude"))
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[-1].get("target"), target + "@" + PROJECTS["he"])
        self.assertEqual(
            etree.tostring(append_service(result, "he", ROOT_URN, target)),
            etree.tostring(result),
        )
        with self.assertRaisesRegex(ValueError, "language"):
            append_service(original, "en", ROOT_URN, target)

    def test_append_refuses_duplicate_or_misplaced_service_calls(self):
        target = ROOT_URN + "/minchah"
        root = append_service(provider(), "he", ROOT_URN, target)
        section = root.find(".//" + T + "div")
        etree.SubElement(section, T + "p").text = "later words"
        with self.assertRaisesRegex(ValueError, "exactly once at the end"):
            append_service(root, "he", ROOT_URN, target)
        root = append_service(provider(), "he", ROOT_URN, target)
        section = root.find(".//" + T + "div")
        section.append(deepcopy(section[-1]))
        with self.assertRaisesRegex(ValueError, "exactly once at the end"):
            append_service(root, "he", ROOT_URN, target)

    def test_different_printed_abbreviations_keep_local_caption_words(self):
        root = provider()
        section = root.find(".//" + T + "div")
        for caption in ("קו״ח", "חו״ק"):
            note = etree.SubElement(
                section,
                T + "note",
                type="description",
                corresp="urn:x-opensiddur:instruction:role/reader_and_congregation",
            )
            note.text = caption
        prayer = etree.SubElement(
            section, T + "seg", corresp="urn:x-opensiddur:text:prayer:synthetic"
        )
        prayer.text = "תְּפִלָּה"
        literal_speaker_captions([(None, root)])
        notes = list(root.iter(T + "note"))
        self.assertEqual([note.text for note in notes][-2:], ["קו״ח", "חו״ק"])
        self.assertTrue(all(note.get("corresp") is None for note in notes))
        self.assertEqual(
            prayer.get("corresp"), "urn:x-opensiddur:text:prayer:synthetic"
        )

    def test_unsupported_authoring_amendments_are_not_silently_ignored(self):
        tmp_path = self.tmp_path
        for field in [
            "service_corrections",
            "canonical_wrappers",
            "canonical_verse_projections",
            "unhandled_amendment",
        ]:
            with self.subTest(field=field):
                data = recipe()
                data[field] = [{"text": "must not be dropped"}]
                (tmp_path / "encoding_recipe.json").write_text(
                    json.dumps(data), encoding="utf-8"
                )
                if not (tmp_path / "resolved.json").exists():
                    (tmp_path / "resolved.json").write_text(
                        json.dumps(data), encoding="utf-8"
                    )
                with self.assertRaisesRegex(ValueError, "Unsupported"):
                    load_recipe(tmp_path)

    def test_missing_counterpart_service_title_is_a_recipe_error(self):
        tmp_path = self.tmp_path
        data = recipe()
        del data["service_titles"]["minchah"]["en"]
        (tmp_path / "encoding_recipe.json").write_text(
            json.dumps(data), encoding="utf-8"
        )
        if not (tmp_path / "resolved.json").exists():
            (tmp_path / "resolved.json").write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "title in each language"):
            load_recipe(tmp_path)

    def test_append_rejects_foreign_publication_identity_or_inline_existing_call(self):
        root = provider()
        root.find(".//" + T + "idno").text = (
            "urn:x-opensiddur:text:siddur:foreign@" + PROJECTS["he"]
        )
        with self.assertRaisesRegex(ValueError, "identity"):
            append_service(root, "he", ROOT_URN, ROOT_URN + "/minchah")
        root = append_service(provider(), "he", ROOT_URN, ROOT_URN + "/minchah")
        list(root.iter(J + "transclude"))[-1].set("type", "inline")
        with self.assertRaisesRegex(ValueError, "exactly once at the end"):
            append_service(root, "he", ROOT_URN, ROOT_URN + "/minchah")

    def test_real_stage_keeps_new_literal_captions_and_earlier_provider_labels(self):
        tmp_path = self.tmp_path
        source, projects = synthetic_batch(tmp_path)
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        args = ["--source-root", str(source), "--project-directory", str(projects)]
        self.assertEqual(stage.main(args), 0)
        before = {
            str(path.relative_to(projects)): path.read_bytes()
            for path in projects.rglob("*.xml")
        }
        self.assertEqual(stage.main(args), 0)
        self.assertEqual(
            before,
            {
                str(path.relative_to(projects)): path.read_bytes()
                for path in projects.rglob("*.xml")
            },
        )
        for project in PROJECTS.values():
            for path in (projects / project).glob("*.xml"):
                root = etree.parse(str(path))
                notes = root.xpath("//tei:note[@type='description']", namespaces=NS)
                if path.stem in {"index", stage.MUSAF_PREVIOUS_STEM}:
                    self.assertEqual(
                        notes[0].get("corresp"),
                        "urn:x-opensiddur:instruction:role/reader",
                    )
                    continue
                self.assertTrue(
                    not any(
                        note.get("corresp", "").startswith(
                            "urn:x-opensiddur:instruction:role/"
                        )
                        for note in notes
                    )
                )
                self.assertTrue(
                    not root.xpath("//@ana[contains(.,'instruction:role/')]")
                )
            root = etree.parse(
                str(projects / PROJECTS["he"] / "afternoon_service_rows.xml")
            )
            self.assertEqual(root.xpath("//tei:abbr/text()", namespaces=NS), ["קו״ח"])
            self.assertEqual(
                root.xpath("//tei:expan/text()", namespaces=NS), ["קהל וחזן"]
            )

    def test_stage_refuses_foreign_existing_service_before_writing_anything(self):
        tmp_path = self.tmp_path
        source, projects = synthetic_batch(tmp_path)
        target = projects / PROJECTS["he"] / "minchah_service.xml"
        target.write_bytes(etree.tostring(provider("he", ROOT_URN + "/foreign")))
        before = {str(path): path.read_bytes() for path in projects.rglob("*.xml")}
        self.enterContext(patch.object(stage, "validate", lambda xml: (True, [])))
        with self.assertRaisesRegex(ValueError, "identity"):
            stage.main(
                ["--source-root", str(source), "--project-directory", str(projects)]
            )
        self.assertEqual(
            before, {str(path): path.read_bytes() for path in projects.rglob("*.xml")}
        )

    def test_full_recipe_chain_dispatches_musaf_close_minchah(self):
        tmp_path = self.tmp_path
        from opensiddur.importer.marmorstein_yom_kippur_day import (
            build,
        )

        source = tmp_path / "sources" / BOOK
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
        batch = source / stage.BATCH
        batch.mkdir(parents=True)
        (batch / "encoding_recipe.json").write_text("{}")
        if not (batch / "resolved.json").exists():
            (batch / "resolved.json").write_text("{}")
        self.enterContext(
            patch.object(build, "opening_document", lambda lang, *args: provider(lang))
        )
        self.enterContext(
            patch.object(build, "write_documents", lambda *args, **kwargs: [])
        )
        calls = []
        self.enterContext(
            patch.object(stage, "main", lambda args: calls.append(args) or 0)
        )
        self.assertEqual(
            build._build(
                Namespace(
                    source_root=tmp_path / "sources",
                    project_directory=tmp_path / "project",
                )
            ),
            0,
        )
        self.assertEqual(
            calls,
            [
                [
                    "--source-root",
                    str(tmp_path / "sources"),
                    "--project-directory",
                    str(tmp_path / "project"),
                ]
            ],
        )
