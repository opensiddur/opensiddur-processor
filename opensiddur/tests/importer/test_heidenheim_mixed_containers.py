"""Synthetic source works that alternate poetry and prose proof texts."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.units import unit_document
from opensiddur.importer.heidenheim_1965.volume import Volume
from opensiddur.importer.scan.authoring import TEI, element, tei_document

T = "{" + TEI + "}"


def header(lang, project, title, urn):
    root, source = tei_document(lang, project, urn, title, "Synthetic source")
    element(source, "bibl", "Synthetic source")
    return (root, element(element(root, "text"), "body"))


VOLUME = Volume("synthetic-volume", {"he": "synthetic-editor-2000-he"}, header)


def unit():
    return {
        "stem": "mixed",
        "urn": "urn:x-opensiddur:text:poem:synthetic_mixed",
        "title": {"he": "Synthetic"},
        "poetry": {"he": True},
        "languages": {
            "he": [
                {
                    "paragraph": 1,
                    "source_container": "l",
                    "fragments": [{"scan": "s1", "text": "שִׁיר אֶחָד"}],
                },
                {
                    "paragraph": 2,
                    "source_container": "p",
                    "fragments": [
                        {"scan": "s1", "text": "מִשְׁפָּט שָׁלֵם"},
                        {"scan": "s2", "text": " וְהֶמְשֵׁכוֹ"},
                    ],
                },
                {
                    "paragraph": 3,
                    "source_container": "l",
                    "fragments": [{"scan": "s2", "text": "שִׁיר אַחֵר"}],
                },
            ]
        },
    }


def referenced_unit():
    data = unit()
    for i, segment in enumerate(data["languages"]["he"], 1):
        segment.update(
            corresp=data["urn"] + "/part_" + str(i),
            reference_unit="prayer-part",
            source="urn:x-opensiddur:text:prayer:synthetic",
            source_type="prayer",
        )
    return data


def documentary_recipe(data, row_members):
    return {
        "units": [data],
        "title": {"he": "Synthetic"},
        "order": [
            {
                "key": data["stem"],
                "witnesses": ["he"],
                "ranges": [
                    {
                        "target": members[0],
                        "witnesses": ["he"],
                        "parts": [
                            {"target": member, "witnesses": ["he"]}
                            for member in members
                        ],
                    }
                    for members in row_members
                ],
            }
        ],
    }


def anchored_source():
    data = referenced_unit()
    data["publication_context"] = (
        "urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic_anchor_ids"
    )
    data["map_root"] = False
    for part in data["languages"]["he"]:
        for fragment in part["fragments"]:
            fragment["text"] = "קְרִיאַת"
    return data


class TestMixedSourceContainers(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp_path = Path(temporary.name)

    def test_complete_work_keeps_prose_between_two_poetic_groups(self):
        root = unit_document(unit(), "he", VOLUME)
        source = root.find(T + "text/" + T + "body/" + T + "div")
        blocks = [node for node in source if node.tag in {T + "p", T + "lg"}]
        self.assertEqual(
            [etree.QName(node).localname for node in blocks], ["lg", "p", "lg"]
        )
        self.assertEqual(" ".join("".join(blocks[0].itertext()).split()), "שִׁיר אֶחָד")
        self.assertEqual(
            " ".join("".join(blocks[1].itertext()).split()), "מִשְׁפָּט שָׁלֵם וְהֶמְשֵׁכוֹ"
        )
        self.assertEqual(" ".join("".join(blocks[2].itertext()).split()), "שִׁיר אַחֵר")
        self.assertEqual(len(blocks[1].findall(T + "pb")), 1)

    def test_unannotated_older_units_keep_their_existing_poetry_default(self):
        data = unit()
        for segment in data["languages"]["he"]:
            segment.pop("source_container")
        root = unit_document(data, "he", VOLUME)
        self.assertEqual(len(root.findall(".//" + T + "lg")), 1)
        self.assertEqual(len(root.findall(".//" + T + "l")), 3)
        self.assertTrue(not root.findall(".//" + T + "p"))

    def test_one_continuous_prose_paragraph_can_have_several_reference_parts(self):
        data = unit()
        parts = data["languages"]["he"]
        parts[1]["paragraph"] = 1
        for part in parts[:2]:
            part["source_container"] = "p"
        root = unit_document(data, "he", VOLUME)
        self.assertEqual(len(root.findall(".//" + T + "p")), 1)
        self.assertIn("וְהֶמְשֵׁכוֹ", "".join(root.find(".//" + T + "p").itertext()))

    def test_unsupported_or_inconsistent_source_containers_are_rejected(self):
        for value in ["div", "note", None]:
            with self.subTest(value=value):
                data = unit()
                data["languages"]["he"][1]["source_container"] = value
                with self.assertRaisesRegex(ValueError, "Source container"):
                    unit_document(data, "he", VOLUME)
                data = deepcopy(unit())
                data["languages"]["he"][1]["paragraph"] = 1
                with self.assertRaisesRegex(ValueError, "cannot change"):
                    unit_document(data, "he", VOLUME)

    def test_source_anchor_follows_a_complete_word_across_acrostic_markup(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
            structured_fragment,
        )

        root = etree.Element(T + "p")
        lemma = "קְרִיאַת"
        text = lemma + " שְׁמֶךָ"
        structured_fragment(
            root,
            text,
            [
                {"kind": "acrostic", "printed": "קְ", "text_chars": [0, 2]},
                {
                    "kind": "anchor-after",
                    "printed": lemma,
                    "text_chars": [0, len(lemma)],
                    "id": "synthetic_variant",
                },
            ],
            "he",
            "synthetic",
        )
        self.assertEqual("".join(root.itertext()), text)
        anchor = root.find(T + "anchor")
        self.assertIsNot(anchor, None)
        self.assertEqual(anchor.tail, " שְׁמֶךָ")
        self.assertEqual(root.find(T + "seg").text, "קְ")

    def test_source_anchor_does_not_break_an_acrostic_divine_name(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
            structured_fragment,
        )

        root = etree.Element(T + "p")
        text = "אֵל בָּרוּךְ"
        structured_fragment(
            root,
            text,
            [
                {"kind": "acrostic", "printed": "אֵ", "text_chars": [0, 2]},
                {
                    "kind": "anchor-after",
                    "printed": "אֵל",
                    "text_chars": [0, 3],
                    "id": "synthetic_name_note",
                },
            ],
            "he",
            "synthetic",
        )
        self.assertEqual("".join(root.itertext()), text)
        name = root.find("{http://jewishliturgy.org/ns/jlptei/2}divineName")
        self.assertIsNot(name, None)
        self.assertEqual("".join(name.itertext()), "אֵל")
        self.assertEqual(name.getnext().tag, T + "anchor")
        self.assertEqual(name.getnext().tail, " בָּרוּךְ")

    def test_full_source_renderer_defers_anchor_validation_until_words_are_restored(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
            source_witness,
        )

        data = unit()
        data["publication_context"] = (
            "urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic_anchored"
        )
        data["map_root"] = False
        for number, part in enumerate(data["languages"]["he"], 1):
            part["corresp"] = data["publication_context"] + "/part_" + str(number)
        fragment = data["languages"]["he"][0]["fragments"][0]
        fragment["text"] = "קְרִיאַת שְׁמֶךָ"
        fragment["acrostic_spans"] = [
            {"kind": "acrostic", "printed": "קְ", "text_chars": [0, 2]}
        ]
        fragment["intrinsic_spans"] = [
            {
                "kind": "anchor-after",
                "printed": "קְרִיאַת",
                "text_chars": [0, len("קְרִיאַת")],
                "id": "synthetic_restored_note",
            }
        ]
        data["citations"] = {
            "he": [
                {
                    "scan": "s1",
                    "text": "נ״א קָרָאתָ",
                    "note_type": "commentary",
                    "text_type": "variant",
                    "target": "#synthetic_restored_note",
                }
            ]
        }
        root = source_witness(data, "he")
        anchor = root.find(".//" + T + "anchor")
        self.assertIsNot(anchor, None)
        self.assertEqual(
            root.find(T + "standOff/" + T + "note").get("target"),
            "#synthetic_restored_note",
        )
        self.assertIn("קְרִיאַת שְׁמֶךָ", "".join(root.find(T + "text").itertext()))

    def test_mixed_documentary_row_preserves_verse_and_prose_blocks(self):
        tmp_path = self.tmp_path
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_rows,
            documentary_views,
        )

        data = referenced_unit()
        data["documentary_mixed_rows"] = True
        for part, row in zip(data["languages"]["he"], [1, 1, 2], strict=True):
            part["documentary_row"] = row
        ids = [part["corresp"] for part in data["languages"]["he"]]
        recipe = documentary_recipe(data, [ids[:2], ids[2:]])
        source = unit_document(data, "he", VOLUME)
        original = etree.tostring(source)
        selected, views = documentary_views(recipe, {("he", data["stem"]): source})
        docs, rows, _, records = documentary_rows(
            selected,
            views,
            tmp_path,
            service_urn="urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic",
        )
        self.assertTrue(len(docs) == 1 and len(records) == 2)
        root = next(iter(rows.values()))
        holders = root.xpath(
            "//tei:div[@type='documentary-row']", namespaces={"tei": TEI}
        )
        self.assertEqual(len(holders), 2)
        self.assertEqual(
            [etree.QName(node).localname for node in holders[0]], ["lg", "p"]
        )
        self.assertIn("שִׁיר אֶחָד", "".join(holders[0].itertext()))
        self.assertIn("מִשְׁפָּט שָׁלֵם", "".join(holders[0].itertext()))
        self.assertIn("שִׁיר אַחֵר", "".join(holders[1].itertext()))
        self.assertEqual(etree.tostring(source), original)

    def test_parashah_ending_appears_only_on_last_documentary_fragment(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        data = referenced_unit()
        data["poetry"]["he"] = False
        for i, part in enumerate(data["languages"]["he"]):
            part["source_container"] = "p"
            part["paragraph"] = 1 if i < 2 else 2
            part["source_paragraph_type"] = "closed-1" if i < 2 else "open-1"
            part["documentary_row"] = i + 1
        ids = [part["corresp"] for part in data["languages"]["he"]]
        recipe = documentary_recipe(data, [[identity] for identity in ids])
        source = unit_document(data, "he", VOLUME)
        self.assertEqual(
            [node.get("type") for node in source.findall(".//" + T + "p")],
            ["closed-1", "open-1"],
        )
        _, views = documentary_views(recipe, {("he", data["stem"]): source})
        paragraphs = views["he", data["stem"]].findall(".//" + T + "p")
        self.assertEqual(
            [node.get("type") for node in paragraphs], [None, "closed-1", "open-1"]
        )
        self.assertNotIn("ס", "".join(source.find(T + "text").itertext()))

    def test_invalid_parashah_type_is_rejected(self):
        for kind in ["closed-4", "other", None]:
            with self.subTest(kind=kind):
                data = unit()
                data["languages"]["he"][1]["source_paragraph_type"] = kind
                with self.assertRaisesRegex(ValueError, "paragraph type"):
                    unit_document(data, "he", VOLUME)

    def test_anchor_ids_must_be_unique_across_all_fragments_even_without_notes(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
            source_witness,
        )

        data = anchored_source()
        for part in data["languages"]["he"][:2]:
            part["fragments"][0]["intrinsic_spans"] = [
                {
                    "kind": "anchor-after",
                    "printed": "קְרִיאַת",
                    "text_chars": [0, len("קְרִיאַת")],
                    "id": "duplicate_note",
                }
            ]
        with self.assertRaisesRegex(ValueError, "anchor ids"):
            source_witness(data, "he")

    def test_anchor_id_cannot_collide_with_a_generated_conditional(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
            source_witness,
        )

        data = anchored_source()
        f = data["languages"]["he"][0]["fragments"][0]
        lemma, optional = ("קְרִיאַת", "(רָצוֹן)")
        f["text"] = lemma + " " + optional
        f["intrinsic_spans"] = [
            {
                "kind": "anchor-after",
                "printed": lemma,
                "text_chars": [0, len(lemma)],
                "id": data["stem"] + "_he_0_0_1",
            },
            {
                "kind": "shabbat",
                "printed": optional,
                "text_chars": [len(lemma) + 1, len(f["text"])],
            },
        ]
        with self.assertRaisesRegex(ValueError, "anchor"):
            source_witness(data, "he")

    def test_documentary_half_verse_keeps_its_rewritten_parent_verse_identity(self):
        tmp_path = self.tmp_path
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_rows,
            documentary_views,
        )

        data = referenced_unit()
        data["poetry"]["he"] = False
        data["languages"]["he"] = data["languages"]["he"][:1]
        part = data["languages"]["he"][0]
        part["source_container"] = "p"
        part["documentary_row"] = 1
        verse = "urn:x-opensiddur:text:bible:synthetic/1/1"
        context = part["corresp"] + "/quotation"
        part.update(
            source=verse + "/a",
            source_type="quotation",
            source_reference=verse,
            chapter_corresp=context + "/chapter",
            source_reference_corresp=context + "/verse",
            source_reference_part={
                "unit": "half-verse",
                "n": "a",
                "corresp": context + "/verse/a",
            },
        )
        recipe = documentary_recipe(data, [[part["corresp"]]])
        selected, views = documentary_views(
            recipe, {("he", data["stem"]): unit_document(data, "he", VOLUME)}
        )
        _, rows, _, _ = documentary_rows(
            selected,
            views,
            tmp_path,
            service_urn="urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic_half",
        )
        root = next(iter(rows.values()))
        verses = [
            n
            for n in root.iter(T + "milestone")
            if n.get("unit") == "verse" and n.get("corresp")
        ]
        halves = [
            n
            for n in root.iter(T + "milestone")
            if n.get("unit") == "half-verse" and n.get("corresp")
        ]
        self.assertTrue(len(verses) == len(halves) == 1)
        self.assertEqual(halves[0].get("corresp"), verses[0].get("corresp") + "/a")

    def test_preserving_matching_source_rows_requires_explicit_opt_in(self):
        for preserve in [False, True]:
            with self.subTest(preserve=preserve):
                from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
                    documentary_views,
                )

                data = referenced_unit()
                data["poetry"]["he"] = False
                for number, part in enumerate(data["languages"]["he"], 1):
                    part["source_container"] = "p"
                    part["documentary_row"] = part["paragraph"] = number
                if preserve:
                    data["documentary_preserve_source_rows"] = True
                identities = [part["corresp"] for part in data["languages"]["he"]]
                recipe = documentary_recipe(
                    data, [[identity] for identity in identities]
                )
                source = unit_document(data, "he", VOLUME)
                paragraph = source.find(".//" + T + "p")
                paragraph.set(
                    "{http://www.w3.org/XML/1998/namespace}id", "original_paragraph"
                )
                original = etree.tostring(source)
                _, views = documentary_views(recipe, {("he", data["stem"]): source})
                view = views["he", data["stem"]]
                if preserve:
                    self.assertIs(view, source)
                    self.assertEqual(etree.tostring(view), original)
                else:
                    self.assertIsNot(view, source)
                    self.assertTrue(not view.xpath("//*[@xml:id='original_paragraph']"))
                    self.assertEqual(
                        view.find(".//" + T + "p").getparent().tag, T + "div"
                    )
                self.assertEqual(etree.tostring(source), original)

    def test_junction_instruction_follows_its_source_into_documentary_rows(self):
        tmp_path = self.tmp_path
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_rows,
            documentary_views,
        )

        data = referenced_unit()
        for number, part in enumerate(data["languages"]["he"], 1):
            part["documentary_row"] = number
        identities = [part["corresp"] for part in data["languages"]["he"]]
        recipe = documentary_recipe(data, [[identity] for identity in identities])
        instruction = {
            "text": "Begin at the selected passage",
            "language": "en",
            "witnesses": ["he"],
            "source_target": identities[0],
            "source_placement": "before",
        }
        recipe["order"][0]["junction_instructions"] = [instruction]
        source = unit_document(data, "he", VOLUME)
        selected, views = documentary_views(recipe, {("he", data["stem"]): source})
        _, _, order, _ = documentary_rows(
            selected,
            views,
            tmp_path,
            service_urn="urn:x-opensiddur:text:siddur:yom_kippur/daytime/synthetic",
        )
        rewritten = order["order"][0]
        self.assertEqual(
            rewritten["junction_instructions"][0]["source_target"],
            rewritten["ranges"][0]["parts"][0]["target"],
        )
        self.assertEqual(
            rewritten["junction_instructions"][0]["text"], instruction["text"]
        )
        self.assertEqual(instruction["source_target"], identities[0])

    def test_standalone_selection_label_has_valid_order_and_requires_condition(self):
        for has_condition in [False, True]:
            with self.subTest(has_condition=has_condition):
                from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import (
                    service_document,
                )

                data = referenced_unit()
                identities = [part["corresp"] for part in data["languages"]["he"]]
                recipe = documentary_recipe(
                    data, [[identity] for identity in identities]
                )
                instruction = {
                    "text": "In this rite,",
                    "language": "en",
                    "witnesses": ["he"],
                    "placement": "condition",
                    "source_target": identities[0],
                }
                if has_condition:
                    instruction["conditions"] = [
                        {
                            "type": "opensiddur:rite",
                            "features": {"frankfurt_am_main": False},
                        }
                    ]
                recipe["order"][0]["junction_instructions"] = [instruction]
                if not has_condition:
                    with self.assertRaisesRegex(ValueError, "condition label requires"):
                        service_document(recipe, "he")
                    continue
                root = service_document(recipe, "he")
                j = "{http://jewishliturgy.org/ns/jlptei/2}"
                opener = next(root.iter(j + "conditional"))
                self.assertEqual(opener[0].tag, T + "note")
                self.assertEqual("".join(opener[0].itertext()), instruction["text"])
                self.assertEqual(opener[1].tag, j + "all")
                self.assertEqual(opener.getnext().tag, j + "endConditional")
