"""Intentional partial documentary renditions keep their pure provider whole."""

import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.marmorstein_yom_kippur_day.documentary_rows import (
    documentary_rows,
)

T = "{http://www.tei-c.org/ns/1.0}"
J = "{http://jewishliturgy.org/ns/jlptei/2}"
XML = "{http://www.w3.org/XML/1998/namespace}"
URN = "urn:x-opensiddur:text:poem:synthetic"


class PartialDocumentaryRowsTest(unittest.TestCase):
    def fixture(self, chosen=(2, 3)):
        root = etree.Element(T + "TEI")
        root.set(XML + "lang", "he")
        header = etree.SubElement(root, T + "teiHeader")
        description = etree.SubElement(header, T + "fileDesc")
        statement = etree.SubElement(description, T + "publicationStmt")
        etree.SubElement(statement, T + "idno").text = "pure-source"
        source = etree.SubElement(description, T + "sourceDesc")
        etree.SubElement(source, T + "p").text = "Original source credits"
        notes = etree.SubElement(root, T + "standOff", type="notes")
        etree.SubElement(notes, T + "note", target="#anchor").text = "Source note"
        section = etree.SubElement(
            etree.SubElement(etree.SubElement(root, T + "text"), T + "body"),
            T + "div",
            corresp=URN,
        )
        segments = []
        for number in range(1, 4):
            paragraph = etree.SubElement(section, T + "p")
            if number == 2:
                condition = etree.SubElement(paragraph, J + "conditional")
                condition.set(XML + "id", "condition")
                etree.SubElement(condition, T + "fs", type="synthetic")
            etree.SubElement(
                paragraph,
                T + "milestone",
                unit="prayer-part",
                corresp=f"{URN}/{number}",
            )
            etree.SubElement(
                paragraph, T + "pb", facs=f"https://example.test/n{number}"
            )
            etree.SubElement(
                paragraph, T + "seg", type="prayer"
            ).text = f"Words {number}"
            if number == 2:
                etree.SubElement(paragraph, T + "anchor").set(XML + "id", "anchor")
                etree.SubElement(paragraph, J + "endConditional", target="#condition")
            etree.SubElement(paragraph, T + "milestone", unit="prayer-part")
            segments.append({"paragraph": number, "corresp": f"{URN}/{number}"})
        unit = {
            "stem": "synthetic",
            "urn": URN,
            "languages": {"he": segments},
            "documentary_part_selection": {"he": [f"{URN}/{n}" for n in chosen]},
        }
        recipe = {
            "units": [unit],
            "order": [
                {
                    "key": "synthetic",
                    "witnesses": ["he"],
                    "ranges": [
                        {
                            "target": f"{URN}/{n}",
                            "witnesses": ["he"],
                            "parts": [{"target": f"{URN}/{n}", "witnesses": ["he"]}],
                        }
                        for n in chosen
                    ],
                }
            ],
        }
        return recipe, {("he", "synthetic"): root}

    def derive(self, recipe, sources):
        return documentary_rows(
            recipe, sources, Path("/synthetic-projects"), service_urn=URN + "/service"
        )

    def test_implicit_full_selection_reanchors_part_notes(self):
        recipe, sources = self.fixture((1, 2, 3))
        recipe["units"][0].pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        note = root.find(T + "standOff/" + T + "note")
        note.set("target", URN + "/1")
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        note = result.find(T + "standOff/" + T + "note")
        self.assertTrue(note.get("target").startswith("#"))
        self.assertTrue(note.get("targetEnd").startswith("#"))
        for attr in ("target", "targetEnd"):
            self.assertEqual(
                len(result.xpath("//*[@xml:id=$id]", id=note.get(attr)[1:])), 1
            )
        self.assertEqual(before, etree.tostring(root))

    def test_full_division_note_keeps_its_complete_extent(self):
        recipe, sources = self.fixture((1, 2, 3))
        recipe["units"][0].pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        note = root.find(T + "standOff/" + T + "note")
        note.set("target", URN)
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        target = result.find(T + "standOff/" + T + "note").get("target")
        matches = result.xpath("//*[@xml:id=$id]", id=target[1:])
        self.assertEqual(matches, [result.find(T + "text/" + T + "body/" + T + "div")])
        self.assertEqual(before, etree.tostring(root))

    def test_partial_division_note_cannot_narrow_its_extent(self):
        recipe, sources = self.fixture()
        sources[("he", "synthetic")].find(T + "standOff/" + T + "note").set(
            "target", URN
        )
        with self.assertRaisesRegex(ValueError, "source division note cannot narrow"):
            self.derive(recipe, sources)

    def test_implicit_repacking_rejects_group_analysis_before_loss(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        recipe, sources = self.fixture((1, 2, 3))
        unit = recipe["units"][0]
        unit.pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        section = root.find(T + "text/" + T + "body/" + T + "div")
        group = etree.SubElement(section, T + "lg", ana="urn:analysis:group")
        for paragraph in list(section.findall(T + "p")):
            paragraph.tag = T + "l"
            group.append(paragraph)
        for n, part in enumerate(unit["languages"]["he"], 1):
            part["documentary_row"] = n + 1
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "analysis or provenance scope"):
            documentary_views(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_implicit_repacking_rejects_unaccounted_heading(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        recipe, sources = self.fixture((1, 2, 3))
        unit = recipe["units"][0]
        unit.pop("documentary_part_selection")
        for n, part in enumerate(unit["languages"]["he"], 1):
            part["documentary_row"] = n + 1
        root = sources[("he", "synthetic")]
        section = root.find(T + "text/" + T + "body/" + T + "div")
        section.insert(0, etree.Element(T + "head"))
        section[0].text = "Printed source heading"
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "outside source content"):
            documentary_views(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_repacking_keeps_referenced_header_paragraph(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        recipe, sources = self.fixture((1, 2, 3))
        unit = recipe["units"][0]
        unit.pop("documentary_part_selection")
        for n, part in enumerate(unit["languages"]["he"], 1):
            part["documentary_row"] = n + 1
        root = sources[("he", "synthetic")]
        root.findall(".//" + T + "endConditional")
        for node in list(root.iter(J + "conditional")) + list(
            root.iter(J + "endConditional")
        ):
            node.getparent().remove(node)
        header = root.find(
            T + "teiHeader/" + T + "fileDesc/" + T + "sourceDesc/" + T + "p"
        )
        header.set(XML + "id", "header_source")
        note = root.find(T + "standOff/" + T + "note")
        note.set("target", "#header_source")
        before = etree.tostring(root)
        _, views = documentary_views(recipe, sources)
        self.assertEqual(
            views[("he", "synthetic")]
            .find(T + "teiHeader/" + T + "fileDesc/" + T + "sourceDesc/" + T + "p")
            .get(XML + "id"),
            "header_source",
        )
        self.assertEqual(before, etree.tostring(root))

    def test_retained_biblical_context_note_is_rebound(self):
        recipe, sources = self.fixture((1, 2, 3))
        recipe["units"][0].pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        content = root.find(".//" + T + "seg")
        content.insert(0, etree.Element(T + "milestone", unit="verse", corresp=verse))
        root.find(T + "standOff/" + T + "note").set("target", verse)
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        target = result.find(T + "standOff/" + T + "note").get("target")
        self.assertNotEqual(target, verse)
        self.assertEqual(len(result.xpath("//*[@corresp=$value]", value=target)), 1)
        self.assertEqual(before, etree.tostring(root))

    def test_biblical_note_range_cannot_cross_or_end_in_omitted_rows(self):
        for end in (2, 3):
            with self.subTest(end=end):
                recipe, sources = self.fixture((1, 3))
                root = sources[("he", "synthetic")]
                for n, content in enumerate(root.iter(T + "seg"), 1):
                    content.insert(
                        0,
                        etree.Element(
                            T + "milestone",
                            unit="verse",
                            corresp=f"urn:x-opensiddur:text:bible:psalms/1/{n}",
                        ),
                    )
                note = root.find(T + "standOff/" + T + "note")
                note.set("target", "urn:x-opensiddur:text:bible:psalms/1/1")
                note.set("targetEnd", f"urn:x-opensiddur:text:bible:psalms/1/{end}")
                before = etree.tostring(root)
                with self.assertRaisesRegex(
                    ValueError, "crosses an omitted source part"
                ):
                    self.derive(recipe, sources)
                self.assertEqual(before, etree.tostring(root))

    def test_whole_verse_note_cannot_lose_its_continuation(self):
        recipe, sources = self.fixture((1, 3))
        root = sources[("he", "synthetic")]
        content = root.find(".//" + T + "seg")
        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        content.insert(0, etree.Element(T + "milestone", unit="verse", corresp=verse))
        root.find(T + "standOff/" + T + "note").set("target", verse)
        with self.assertRaisesRegex(ValueError, "crosses an omitted source part"):
            self.derive(recipe, sources)

    def test_note_on_wholly_omitted_part_range_is_omitted_with_its_words(self):
        recipe, sources = self.fixture((3,))
        root = sources[("he", "synthetic")]
        note = root.find(T + "standOff/" + T + "note")
        note.set("target", URN + "/1")
        note.set("targetEnd", URN + "/2")
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        self.assertEqual(result.findall(T + "standOff/" + T + "note"), [])
        self.assertEqual(before, etree.tostring(root))

    def test_retained_verse_range_ignores_next_verse_structural_prefix(self):
        recipe, sources = self.fixture((1, 2))
        root = sources[("he", "synthetic")]
        for n, content in enumerate(root.iter(T + "seg"), 1):
            marker = etree.Element(
                T + "milestone",
                unit="verse",
                corresp=f"urn:x-opensiddur:text:bible:psalms/1/{n}",
            )
            marker.tail, content.text = content.text, None
            content.insert(0, marker)
            if n == 3:
                content.insert(
                    0,
                    etree.Element(
                        T + "milestone",
                        unit="chapter",
                        corresp="urn:x-opensiddur:text:bible:psalms/2",
                    ),
                )
        note = root.find(T + "standOff/" + T + "note")
        note.set("target", "urn:x-opensiddur:text:bible:psalms/1/1")
        note.set("targetEnd", "urn:x-opensiddur:text:bible:psalms/1/2")
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        note = result.find(T + "standOff/" + T + "note")
        for attr in ("target", "targetEnd"):
            self.assertEqual(
                len(result.xpath("//*[@corresp=$value]", value=note.get(attr))), 1
            )
        self.assertEqual(before, etree.tostring(root))

    def test_omitted_boundary_cannot_widen_retained_reference_scope(self):
        recipe, sources = self.fixture((1, 3))
        root = sources[("he", "synthetic")]
        for n, content in enumerate(root.iter(T + "seg"), 1):
            if n == 3:
                continue
            marker = etree.Element(
                T + "milestone",
                unit="verse",
                corresp=f"urn:x-opensiddur:text:bible:psalms/1/{n}",
            )
            marker.tail, content.text = content.text, None
            content.insert(0, marker)
        root.find(T + "standOff/" + T + "note").set(
            "target", "urn:x-opensiddur:text:bible:psalms/1/1"
        )
        before = etree.tostring(root)
        with self.assertRaisesRegex(
            ValueError, "cannot change retained reference scopes"
        ):
            self.derive(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_row_replacement_keeps_each_ranges_actual_witnesses(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
            validate_documentary_recipe,
        )

        recipe, sources = self.fixture((1,))
        root = sources[("he", "synthetic")]
        root.remove(root.find(T + "standOff"))
        english = deepcopy(root)
        english.set(XML + "lang", "en")
        sources[("en", "synthetic")] = english
        unit = recipe["units"][0]
        unit["languages"]["en"] = deepcopy(unit["languages"]["he"])
        unit["documentary_part_selection"]["en"] = [URN + "/1"]
        recipe["title"] = {"he": "Source service", "en": "Source service"}
        span = recipe["order"][0]["ranges"][0]
        span["witnesses"] = ["he", "en"]
        span["parts"][0]["omission_by_language"] = {"en": "Printed omission"}
        second = deepcopy(span)
        second["parts"][0]["witnesses"] = ["en"]
        second["parts"][0]["omission_by_language"] = {"he": "Printed omission"}
        recipe["order"][0]["ranges"].append(second)
        _, derived, selected, _ = self.derive(recipe, sources)
        validate_documentary_recipe(selected, derived)
        for lang in ("he", "en"):
            service = service_document(selected, lang, service_urn=URN + "/service")
            calls = list(service.iter(J + "transclude"))
            self.assertEqual(len(calls), 1)
            self.assertIn("/row_1@", calls[0].get("target"))
        self.assertEqual(
            [span["parts"][0]["witnesses"] for span in selected["order"][0]["ranges"]],
            [["he"], ["en"]],
        )

    def test_language_specific_rows_keep_selection_and_absence_evidence(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.continuation import (
            service_document,
            validate_documentary_recipe,
        )

        for distinct_parts, narrow_ranges in (
            (False, True),
            (True, False),
            (True, True),
        ):
            with self.subTest(
                distinct_parts=distinct_parts, narrow_ranges=narrow_ranges
            ):
                recipe, sources = self.fixture((1,))
                root = sources[("he", "synthetic")]
                root.remove(root.find(T + "standOff"))
                english = deepcopy(root)
                english.set(XML + "lang", "en")
                sources[("en", "synthetic")] = english
                unit = recipe["units"][0]
                unit["languages"]["en"] = deepcopy(unit["languages"]["he"])
                if distinct_parts:
                    for segment in unit["languages"]["en"]:
                        old = segment["corresp"]
                        segment["corresp"] += "_en"
                        english.xpath("//*[@corresp=$v]", v=old)[0].set(
                            "corresp", segment["corresp"]
                        )
                else:
                    unit["languages"]["en"][0]["paragraph"] = 7
                en_part = unit["languages"]["en"][0]["corresp"]
                unit["documentary_part_selection"]["en"] = [en_part]
                recipe["title"] = {"he": "Service", "en": "Service"}
                first = recipe["order"][0]["ranges"][0]
                first["witnesses"] = ["he"] if narrow_ranges else ["he", "en"]
                first["parts"][0]["witnesses"] = (
                    ["he"] if distinct_parts else ["he", "en"]
                )
                second = deepcopy(first)
                second["parts"][0]["target"] = en_part
                second["witnesses"] = ["en"] if narrow_ranges else ["he", "en"]
                second["parts"][0]["witnesses"] = (
                    ["en"] if distinct_parts else ["he", "en"]
                )
                if not distinct_parts:
                    first["omission_by_language"] = {
                        "en": "Separate English occurrence"
                    }
                    second["omission_by_language"] = {
                        "he": "Separate Hebrew occurrence"
                    }
                recipe["order"][0]["ranges"].append(second)
                if not distinct_parts:
                    recipe["order"][0]["instructions"] = [
                        {
                            "text": "Local direction",
                            "type": "instruction",
                            "language": "en",
                            "witnesses": ["he", "en"],
                            "before_target": URN + "/1",
                        }
                    ]
                _, derived, selected, _ = self.derive(recipe, sources)
                validate_documentary_recipe(selected, derived)
                for lang in ("he", "en"):
                    service = service_document(
                        selected, lang, service_urn=URN + "/service"
                    )
                    calls = list(service.iter(J + "transclude"))
                    self.assertEqual(len(calls), 1)
                    if not distinct_parts:
                        notes = [
                            note
                            for note in service.iter(T + "note")
                            if "Local direction" in "".join(note.itertext())
                        ]
                        self.assertEqual(len(notes), 1)
                        self.assertLess(
                            list(service.iter()).index(notes[0]),
                            list(service.iter()).index(calls[0]),
                        )
                    expected = 1 if distinct_parts or lang == "he" else 7
                    self.assertIn(f"/row_{expected}@", calls[0].get("target"))

    def test_targeted_instruction_cannot_disappear_with_empty_witnesses(self):
        for collection, attribute in (
            ("instructions", "before_target"),
            ("junction_instructions", "source_target"),
        ):
            with self.subTest(collection=collection):
                recipe, sources = self.fixture((1,))
                sources[("he", "synthetic")].remove(
                    sources[("he", "synthetic")].find(T + "standOff")
                )
                recipe["order"][0][collection] = [
                    {
                        "text": "Printed direction",
                        "type": "instruction",
                        "language": "he",
                        "witnesses": [],
                        attribute: URN + "/1",
                    }
                ]
                with self.assertRaisesRegex(ValueError, "requires witnesses"):
                    self.derive(recipe, sources)

    def test_partial_provider_stays_whole_and_rendition_keeps_source_semantics(self):
        recipe, sources = self.fixture()
        original = etree.tostring(sources[("he", "synthetic")])
        original_recipe = deepcopy(recipe)
        documents, derived, selected, records = self.derive(recipe, sources)
        self.assertEqual(etree.tostring(sources[("he", "synthetic")]), original)
        self.assertEqual(recipe, original_recipe)
        self.assertEqual(len(documents), 1)
        root = derived[("he", "synthetic_service_rows")]
        words = root.findall(".//" + T + "seg")
        self.assertEqual([node.text for node in words], ["Words 2", "Words 3"])
        self.assertEqual(
            [node.get("facs") for node in root.iter(T + "pb")],
            ["https://example.test/n2", "https://example.test/n3"],
        )
        self.assertEqual(
            root.find(".//" + T + "sourceDesc/" + T + "p").text,
            "Original source credits",
        )
        self.assertEqual(
            root.find(".//" + J + "endConditional").get("target"),
            "#documentary_row_condition",
        )
        self.assertEqual(
            root.find(T + "standOff/" + T + "note").get("target"),
            "#documentary_row_anchor",
        )
        self.assertEqual([r["members"] for r in records], [[URN + "/2"], [URN + "/3"]])
        self.assertEqual(len(selected["order"][0]["ranges"]), 2)

    def test_conditional_page_cannot_replace_unconditional_opening_context(self):
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                recipe, sources = self.fixture((1,))
                root = sources[("he", "synthetic")]
                root.remove(root.find(T + "standOff"))
                section = root.find(T + "text/" + T + "body/" + T + "div")
                paragraph = section.find(T + "p")
                page = paragraph.find(T + "pb")
                if duplicate:
                    section.insert(0, deepcopy(page))
                opener = etree.Element(J + "conditional")
                opener.set(XML + "id", "page_only")
                fs = etree.SubElement(opener, T + "fs", type="synthetic")
                etree.SubElement(
                    etree.SubElement(fs, T + "f", name="enabled"),
                    T + "binary",
                    value="true",
                )
                page.addprevious(opener)
                page.addnext(etree.Element(J + "endConditional", target="#page_only"))
                with self.assertRaisesRegex(
                    ValueError, "source page|outside source content"
                ):
                    self.derive(recipe, sources)

    def test_scope_split_without_an_enclosed_start_marker_is_rejected(self):
        for opening, closing in (
            ("conditional", "endConditional"),
            ("declare", "endDeclare"),
        ):
            with self.subTest(opening=opening):
                recipe, sources = self.fixture()
                root = sources[("he", "synthetic")]
                paragraphs = root.findall(".//" + T + "body/" + T + "div/" + T + "p")
                opener = etree.SubElement(paragraphs[1], J + opening)
                opener.set(XML + "id", "between_markers")
                etree.SubElement(opener, T + "fs", type="synthetic")
                paragraphs[2].insert(
                    0, etree.Element(J + closing, target="#between_markers")
                )
                with self.assertRaisesRegex(
                    ValueError, "split it across callable rows"
                ):
                    self.derive(recipe, sources)

    def test_body_sibling_source_content_is_not_outside_calls(self):
        for separate_div in (False, True):
            for content in ("words", "page", "note"):
                with self.subTest(separate_div=separate_div, content=content):
                    recipe, sources = self.fixture()
                    root = sources[("he", "synthetic")]
                    body = root.find(T + "text/" + T + "body")
                    parent = etree.SubElement(body, T + "div") if separate_div else body
                    paragraph = etree.SubElement(parent, T + "p")
                    if content == "words":
                        paragraph.text = "Printed outside words"
                    elif content == "page":
                        etree.SubElement(
                            paragraph, T + "pb", facs="https://example.test/outside"
                        )
                    else:
                        etree.SubElement(
                            paragraph, T + "note"
                        ).text = "Printed outside note"
                    with self.assertRaisesRegex(ValueError, "outside source content"):
                        self.derive(recipe, sources)

    def test_local_note_range_cannot_shorten_across_an_omitted_row(self):
        recipe, sources = self.fixture((1, 3))
        root = sources[("he", "synthetic")]
        notes = root.find(T + "standOff")
        for child in list(notes):
            notes.remove(child)
        paragraphs = root.findall(".//" + T + "body/" + T + "div/" + T + "p")
        for paragraph, identity in ((paragraphs[0], "start"), (paragraphs[2], "end")):
            etree.SubElement(paragraph.find(T + "seg"), T + "anchor").set(
                XML + "id", identity
            )
        etree.SubElement(
            notes, T + "note", target="#start", targetEnd="#end"
        ).text = "Complete source span"
        with self.assertRaisesRegex(ValueError, "crosses an omitted"):
            self.derive(recipe, sources)

    def test_part_note_includes_every_content_segment(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        notes = root.find(T + "standOff")
        etree.SubElement(
            notes, T + "note", target=URN + "/2"
        ).text = "Both source segments"
        paragraph = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1]
        paragraph.find(T + "seg").addnext(etree.Element(T + "seg", type="prayer"))
        paragraph.findall(T + "seg")[1].text = "Additional source words"
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        note = next(
            note
            for note in result.find(T + "standOff")
            if note.text == "Both source segments"
        )
        start, end = [
            result.xpath("//*[@xml:id=$identity]", identity=note.get(attribute)[1:])[0]
            for attribute in ("target", "targetEnd")
        ]
        events = list(result.iter())
        selected_words = " ".join(
            (node.text or "") + " " + (node.tail or "")
            for node in events[events.index(start) : events.index(end) + 1]
        )
        self.assertIn("Words 2", selected_words)
        self.assertIn("Additional source words", selected_words)

    def test_conditional_opening_page_cannot_cover_enclosing_element_tail(self):
        recipe, sources = self.fixture((1,))
        root = sources[("he", "synthetic")]
        root.remove(root.find(T + "standOff"))
        section = root.find(T + "text/" + T + "body/" + T + "div")
        paragraph = section.find(T + "p")
        page = paragraph.find(T + "pb")
        section.insert(0, deepcopy(page))
        paragraph.remove(page)
        content = paragraph.find(T + "seg")
        content.text = None
        inline = etree.SubElement(content, T + "hi")
        opener = etree.SubElement(inline, J + "conditional")
        opener.set(XML + "id", "nested_page")
        inline.append(page)
        etree.SubElement(inline, J + "endConditional", target="#nested_page")
        inline.tail = "Unconditional source words"
        with self.assertRaisesRegex(ValueError, "outside source content|source page"):
            self.derive(recipe, sources)

    def test_complete_part_note_includes_printed_final_tail(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        etree.SubElement(
            root.find(T + "standOff"), T + "note", target=URN + "/2"
        ).text = "Whole part"
        content = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1].find(
            T + "seg"
        )
        content.tail = " printed final punctuation."
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        note = next(n for n in result.find(T + "standOff") if n.text == "Whole part")
        end = result.xpath(
            "//*[@xml:id=$identity]", identity=note.get("targetEnd")[1:]
        )[0]
        self.assertEqual(end.getprevious().tail, " printed final punctuation.")

    def test_multiple_physical_fragments_do_not_acquire_spoken_role_analysis(self):
        recipe, sources = self.fixture()
        recipe["order"][0]["ranges"][0]["parts"][0]["role"] = (
            "urn:x-opensiddur:instruction:role/reader"
        )
        root = sources[("he", "synthetic")]
        content = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1].find(
            T + "seg"
        )
        extra = etree.Element(T + "seg", type="prayer")
        extra.text = "Continuation after page wrap"
        content.addnext(extra)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        self.assertFalse(result.xpath("//*[@ana]"))
        self.assertIn("Continuation after page wrap", " ".join(result.itertext()))

    def test_note_rejects_raw_words_outside_bounded_segment_extent(self):
        for where in ("prefix", "suffix"):
            with self.subTest(where=where):
                recipe, sources = self.fixture()
                root = sources[("he", "synthetic")]
                etree.SubElement(
                    root.find(T + "standOff"), T + "note", target=URN + "/2"
                ).text = "Whole bounded part"
                paragraph = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1]
                if where == "prefix":
                    paragraph.find(T + "pb").tail = "Unwrapped opening words"
                else:
                    extra = etree.Element(T + "pb", facs="https://example.test/next")
                    extra.tail = "Unwrapped closing words"
                    paragraph.find(T + "seg").addnext(extra)
                with self.assertRaisesRegex(
                    ValueError, "complete bounded content extent"
                ):
                    self.derive(recipe, sources)

    def test_branch_local_abbreviation_page_cannot_supply_expanded_words(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        paragraph = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1]
        page = paragraph.find(T + "pb")
        paragraph.remove(page)
        content = paragraph.find(T + "seg")
        content.text = None
        choice = etree.SubElement(content, T + "choice")
        abbreviation = etree.SubElement(choice, T + "abbr")
        abbreviation.append(page)
        page.tail = "Short reading"
        etree.SubElement(choice, T + "expan").text = "Expanded reading"
        with self.assertRaisesRegex(ValueError, "source page before source words"):
            self.derive(recipe, sources)

    def test_existing_role_tokens_are_omitted_only_in_the_derived_copy(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        content = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1].find(
            T + "seg"
        )
        content.set(
            "ana", "urn:x-opensiddur:instruction:role/reader urn:analysis:other"
        )
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        self.assertEqual(
            result.find(".//" + T + "seg").get("ana"), "urn:analysis:other"
        )
        self.assertEqual(before, etree.tostring(root))

    def test_literal_caption_keeps_an_unconditional_page_before_its_words(self):
        for conditional in (False, True):
            with self.subTest(conditional=conditional):
                recipe, sources = self.fixture((1,))
                root = sources[("he", "synthetic")]
                root.remove(root.find(T + "standOff"))
                part = recipe["order"][0]["ranges"][0]["parts"][0]
                part["instructions"] = [
                    {
                        "text": "Reader:",
                        "type": "description",
                        "language": "he",
                        "witnesses": ["he"],
                    }
                ]
                paragraph = root.find(".//" + T + "body/" + T + "div/" + T + "p")
                page, content = paragraph.find(T + "pb"), paragraph.find(T + "seg")
                paragraph.remove(page)
                page.tail, content.text = content.text, None
                if conditional:
                    opener = etree.SubElement(content, J + "conditional")
                    opener.set(XML + "id", "words_only")
                content.append(page)
                if conditional:
                    etree.SubElement(
                        content, J + "endConditional", target="#words_only"
                    )
                before = etree.tostring(root)
                with self.assertRaisesRegex(ValueError, "direct opening source page"):
                    self.derive(recipe, sources)
                self.assertEqual(before, etree.tostring(root))

    def test_repacking_rejects_a_referenced_source_container_before_losing_its_id(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        recipe, sources = self.fixture()
        unit = recipe["units"][0]
        for part in unit["languages"]["he"]:
            part["documentary_row"] = part["paragraph"]
        root = sources[("he", "synthetic")]
        paragraph = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1]
        paragraph.set(XML + "id", "source_paragraph")
        etree.SubElement(
            root.find(T + "standOff"), T + "note", target="#source_paragraph"
        ).text = "Whole source paragraph"
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "referenced source container"):
            documentary_views(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_repacking_rejects_referenced_enclosing_groups_before_loss(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        for tag in ("lg", "div"):
            with self.subTest(tag=tag):
                recipe, sources = self.fixture()
                unit = recipe["units"][0]
                for part in unit["languages"]["he"]:
                    part["documentary_row"] = part["paragraph"]
                root = sources[("he", "synthetic")]
                section = root.find(T + "text/" + T + "body/" + T + "div")
                paragraph = section.findall(T + "p")[1]
                group = etree.Element(T + tag)
                group.set(XML + "id", "source_group")
                paragraph.addprevious(group)
                group.append(paragraph)
                if tag == "lg":
                    paragraph.tag = T + "l"
                etree.SubElement(
                    root.find(T + "standOff"), T + "note", target="#source_group"
                ).text = "Complete source group"
                before = etree.tostring(root)
                with self.assertRaisesRegex(ValueError, "referenced source container"):
                    documentary_views(recipe, sources)
                self.assertEqual(before, etree.tostring(root))

    def test_opening_caption_cannot_interrupt_raw_prayer_prefix(self):
        recipe, sources = self.fixture((1,))
        root = sources[("he", "synthetic")]
        root.remove(root.find(T + "standOff"))
        paragraph = root.find(".//" + T + "body/" + T + "div/" + T + "p")
        paragraph.find(T + "pb").tail = "First "
        paragraph.find(T + "seg").text = "second."
        recipe["order"][0]["ranges"][0]["parts"][0]["instructions"] = [
            {
                "text": "Reader:",
                "type": "description",
                "language": "he",
                "witnesses": ["he"],
            }
        ]
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "complete bounded prayer-word extent"):
            self.derive(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_fully_called_caption_has_page_then_caption_then_one_prayer_copy(self):
        recipe, sources = self.fixture((1, 2, 3))
        recipe["units"][0].pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        recipe["order"][0]["ranges"][0]["parts"][0]["instructions"] = [
            {
                "text": "Reader:",
                "type": "description",
                "language": "he",
                "witnesses": ["he"],
            }
        ]
        before = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        result = derived[("he", "synthetic_service_rows")]
        caption = next(n for n in result.iter(T + "note") if n.text == "Reader:")
        paragraph = caption.getparent()
        self.assertLess(
            paragraph.index(paragraph.find(T + "pb")), paragraph.index(caption)
        )
        self.assertEqual(
            " ".join(" ".join(paragraph.itertext()).split()), "Reader: Words 1"
        )
        self.assertEqual(before, etree.tostring(root))

    def test_fully_called_caption_cannot_relabel_words_before_a_midrow_page_turn(self):
        recipe, sources = self.fixture((1, 2, 3))
        recipe["units"][0].pop("documentary_part_selection")
        root = sources[("he", "synthetic")]
        paragraph = root.find(".//" + T + "body/" + T + "div/" + T + "p")
        page, content = paragraph.find(T + "pb"), paragraph.find(T + "seg")
        paragraph.remove(page)
        content.text = "First page words. "
        page.tail = "Next page words."
        content.append(page)
        recipe["order"][0]["ranges"][0]["parts"][0]["instructions"] = [
            {
                "text": "Reader:",
                "type": "description",
                "language": "he",
                "witnesses": ["he"],
            }
        ]
        before = etree.tostring(root)
        with self.assertRaisesRegex(
            ValueError, "established source page before the original words"
        ):
            self.derive(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_whole_group_note_cannot_silently_narrow_after_pruning(self):
        recipe, sources = self.fixture((2,))
        root = sources[("he", "synthetic")]
        section = root.find(T + "text/" + T + "body/" + T + "div")
        group = etree.Element(T + "lg")
        group.set(XML + "id", "whole_group")
        section.insert(0, group)
        for paragraph in list(section.findall(T + "p")):
            paragraph.tag = T + "l"
            group.append(paragraph)
        etree.SubElement(
            root.find(T + "standOff"), T + "note", target="#whole_group"
        ).text = "All source lines"
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "whole-element note cannot narrow"):
            self.derive(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_repacking_preserves_analysis_scope_by_rejecting_unsupported_group_removal(
        self,
    ):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        recipe, sources = self.fixture()
        for part in recipe["units"][0]["languages"]["he"]:
            part["documentary_row"] = part["paragraph"]
        root = sources[("he", "synthetic")]
        section = root.find(T + "text/" + T + "body/" + T + "div")
        paragraph = section.findall(T + "p")[1]
        group = etree.Element(T + "lg", ana="urn:analysis:other")
        paragraph.addprevious(group)
        paragraph.tag = T + "l"
        group.append(paragraph)
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "group's analysis or provenance scope"):
            documentary_views(recipe, sources)
        self.assertEqual(before, etree.tostring(root))

    def test_default_still_rejects_uncalled_parts(self):
        recipe, sources = self.fixture()
        recipe["units"][0].pop("documentary_part_selection")
        with self.assertRaisesRegex(ValueError, "uncalled source parts"):
            self.derive(recipe, sources)

    def test_invalid_explicit_selections(self):
        for selection in ([URN + "/4"], [URN + "/3", URN + "/2"], [URN + "/2"] * 2, []):
            with self.subTest(selection=selection):
                recipe, sources = self.fixture()
                recipe["units"][0]["documentary_part_selection"]["he"] = selection
                with self.assertRaises(ValueError):
                    self.derive(recipe, sources)

    def test_missing_language_rejected(self):
        recipe, sources = self.fixture()
        recipe["units"][0]["documentary_part_selection"] = {}
        with self.assertRaisesRegex(ValueError, "every source language"):
            self.derive(recipe, sources)

    def test_call_outside_selection_duplicate_or_reordered_rejected(self):
        for calls in ((1, 2, 3), (2, 3, 3), (3, 2)):
            with self.subTest(calls=calls):
                recipe, sources = self.fixture(calls)
                recipe["units"][0]["documentary_part_selection"]["he"] = [
                    URN + "/2",
                    URN + "/3",
                ]
                with self.assertRaisesRegex(ValueError, "exactly match service calls"):
                    self.derive(recipe, sources)

    def test_selection_cannot_cut_one_physical_row(self):
        recipe, sources = self.fixture((2,))
        source = sources[("he", "synthetic")]
        paragraphs = source.findall(".//" + T + "body/" + T + "div/" + T + "p")
        for child in list(paragraphs[2]):
            paragraphs[1].append(child)
        paragraphs[2].getparent().remove(paragraphs[2])
        recipe["units"][0]["languages"]["he"][2]["paragraph"] = 2
        with self.assertRaisesRegex(ValueError, "every source part in order"):
            self.derive(recipe, sources)

    def test_removed_row_cannot_leave_dangling_condition_or_note(self):
        recipe, sources = self.fixture((3,))
        with self.assertRaisesRegex(ValueError, "unbounded reference"):
            self.derive(recipe, sources)

    def test_scope_opener_outside_removed_closer_rejected(self):
        recipe, sources = self.fixture((3,))
        root = sources[("he", "synthetic")]
        root.remove(root.find(T + "standOff"))
        opener = root.find(".//" + J + "conditional")
        paragraph = opener.getparent()
        paragraph.remove(opener)
        paragraph.addprevious(opener)
        with self.assertRaisesRegex(
            ValueError, "unbounded reference|outside source content"
        ):
            self.derive(recipe, sources)

    def test_removed_container_cannot_discard_unbounded_tail(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        root.find(".//" + T + "body/" + T + "div/" + T + "p").tail = "Unbounded words"
        with self.assertRaisesRegex(ValueError, "unbounded source words"):
            self.derive(recipe, sources)

    def test_discarded_scope_endpoints_cannot_uncondition_selected_middle(self):
        for opener_name, closer_name in (
            ("conditional", "endConditional"),
            ("declare", "endDeclare"),
        ):
            with self.subTest(opener=opener_name):
                recipe, sources = self.fixture((2,))
                root = sources[("he", "synthetic")]
                paragraphs = root.findall(".//" + T + "body/" + T + "div/" + T + "p")
                opener = etree.Element(J + opener_name)
                opener.set(XML + "id", "outer_scope")
                paragraphs[0].insert(0, opener)
                etree.SubElement(paragraphs[2], J + closer_name, target="#outer_scope")
                with self.assertRaisesRegex(ValueError, "active source setting"):
                    self.derive(recipe, sources)

    def test_whole_call_rejects_content_outside_callable_rows(self):
        for tag in ("pb", "note", "head"):
            with self.subTest(tag=tag):
                recipe, sources = self.fixture((1, 2, 3))
                root = sources[("he", "synthetic")]
                section = root.find(".//" + T + "body/" + T + "div")
                node = etree.Element(T + tag)
                if tag == "pb":
                    node.set("facs", "https://example.test/opening")
                else:
                    node.text = "Source wording outside rows"
                section.insert(0, node)
                with self.assertRaisesRegex(ValueError, "outside source content"):
                    self.derive(recipe, sources)

    def test_repacking_rejects_outside_pages_notes_and_tails_before_loss(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        for kind in ("pb", "note", "tail"):
            with self.subTest(kind=kind):
                recipe, sources = self.fixture()
                for segment in recipe["units"][0]["languages"]["he"]:
                    segment["documentary_row"] = segment["paragraph"]
                source = sources[("he", "synthetic")]
                section = source.find(".//" + T + "body/" + T + "div")
                if kind == "tail":
                    section[0].tail = "Outside source words"
                else:
                    node = etree.Element(T + kind)
                    node.text = "Outside note" if kind == "note" else None
                    section.insert(0, node)
                original = etree.tostring(source)
                with self.assertRaisesRegex(ValueError, "outside|unbounded"):
                    documentary_views(recipe, sources)
                self.assertEqual(etree.tostring(source), original)

    def test_cross_unit_references_use_only_retained_destination_rows(self):
        from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS

        recipe, sources = self.fixture()
        alpha = deepcopy(sources[("he", "synthetic")])
        alpha.remove(alpha.find(T + "standOff"))
        section = alpha.find(".//" + T + "body/" + T + "div")
        for child in list(section)[1:]:
            section.remove(child)
        section[0][0].set("corresp", URN + "/alpha")
        content = section[0].find(T + "seg")
        for number in (1, 2):
            etree.SubElement(
                content,
                T + "ref",
                target=f"{URN}/{number}@{PROJECTS['he']}",
            ).text = "Source reference"
        unit = {
            "stem": "alpha",
            "urn": URN + "/alpha",
            "languages": {"he": [{"paragraph": 1, "corresp": URN + "/alpha"}]},
        }
        part = {
            "target": URN + "/alpha",
            "witnesses": ["he"],
            "instructions": [
                {
                    "text": "Direction",
                    "language": "he",
                    "witnesses": ["he"],
                    "reference": URN + "/" + str(number),
                }
                for number in (1, 2)
            ],
        }
        recipe["units"].insert(0, unit)
        recipe["order"].insert(
            0,
            {
                "key": "alpha",
                "ranges": [{"witnesses": ["he"], "parts": [part]}],
            },
        )
        sources[("he", "alpha")] = alpha
        _, derived, _, _ = self.derive(recipe, sources)
        root = derived[("he", "alpha_service_rows")]
        targets = [node.get("target") for node in root.iter(T + "ref")]
        omitted = f"{URN}/1@{PROJECTS['he']}"
        retained = f"{URN}/service/rows/synthetic/row_2@{PROJECTS['he']}"
        self.assertEqual(targets.count(omitted), 2)
        self.assertEqual(targets.count(retained), 2)

    def test_identical_duplicate_opening_page_is_safe_context_not_new_content(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        section = root.find(".//" + T + "body/" + T + "div")
        page = section[0].find(T + "pb")
        section.insert(0, deepcopy(page))
        original = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        self.assertEqual(etree.tostring(root), original)
        rows = derived[("he", "synthetic_service_rows")]
        for number in (2, 3):
            wrappers = rows.xpath(
                "//*[@corresp=$urn]",
                urn=URN + "/service/rows/synthetic/row_" + str(number),
            )
            self.assertEqual(len(wrappers), 1)
            self.assertEqual(
                wrappers[0].find(".//" + T + "pb").get("facs"),
                "https://example.test/n" + str(number),
            )

    def test_partial_selection_requires_explicit_ranges_even_when_complete(self):
        for chosen in ((2, 3), (1, 2, 3)):
            with self.subTest(chosen=chosen):
                recipe, sources = self.fixture(chosen)
                recipe["order"][0].pop("ranges")
                with self.assertRaisesRegex(ValueError, "bounded part ranges"):
                    self.derive(recipe, sources)

    def test_unmarked_row_rejected_before_repacking_or_selection(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
            documentary_views,
        )

        for operation in (self.derive, documentary_views):
            with self.subTest(operation=operation):
                recipe, sources = self.fixture()
                for segment in recipe["units"][0]["languages"]["he"]:
                    segment["documentary_row"] = segment["paragraph"]
                root = sources[("he", "synthetic")]
                section = root.find(".//" + T + "body/" + T + "div")
                extra = etree.Element(T + "p")
                extra.text = "Unmapped words"
                etree.SubElement(extra, T + "pb", facs="https://example.test/extra")
                section.insert(1, extra)
                with self.assertRaisesRegex(ValueError, "unmarked source row"):
                    operation(recipe, sources)

    def test_selected_row_requires_page_before_its_opening_words(self):
        for late in (False, True):
            with self.subTest(late_page=late):
                recipe, sources = self.fixture()
                root = sources[("he", "synthetic")]
                paragraph = root.findall(".//" + T + "body/" + T + "div/" + T + "p")[1]
                page = paragraph.find(T + "pb")
                paragraph.remove(page)
                if late:
                    paragraph.append(page)
                with self.assertRaisesRegex(ValueError, "source page"):
                    self.derive(recipe, sources)

    def test_body_sibling_scopes_are_not_outside_callable_rows(self):
        for opening, closing in (
            ("conditional", "endConditional"),
            ("declare", "endDeclare"),
        ):
            with self.subTest(opening=opening):
                recipe, sources = self.fixture()
                root = sources[("he", "synthetic")]
                body = root.find(T + "text/" + T + "body")
                opener = etree.Element(J + opening)
                opener.set(XML + "id", "body_scope")
                body.insert(0, opener)
                etree.SubElement(body, J + closing, target="#body_scope")
                with self.assertRaisesRegex(ValueError, "outside source content"):
                    self.derive(recipe, sources)

    def test_retained_rows_cannot_share_one_setting_scope(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        paragraphs = root.findall(".//" + T + "body/" + T + "div/" + T + "p")
        opener = etree.Element(J + "declare")
        opener.set(XML + "id", "spanning")
        paragraphs[1].insert(0, opener)
        etree.SubElement(paragraphs[2], J + "endDeclare", target="#spanning")
        with self.assertRaisesRegex(ValueError, "active source setting"):
            self.derive(recipe, sources)

    def test_urn_targeted_notes_keep_exact_local_range_anchors(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        note = etree.SubElement(
            root.find(T + "standOff"),
            T + "note",
            target=URN + "/2",
            targetEnd=URN + "/3",
        )
        note.text = "Ranged commentary"
        original = etree.tostring(root)
        _, derived, _, _ = self.derive(recipe, sources)
        self.assertEqual(etree.tostring(root), original)
        copy = derived[("he", "synthetic_service_rows")]
        target = copy.find(T + "standOff").findall(T + "note")[1]
        for attr, word in (("target", "Words 2"), ("targetEnd", "Words 3")):
            pointer = target.get(attr)
            anchors = copy.xpath("//*[@xml:id=$id]", id=pointer[1:])
            self.assertEqual(len(anchors), 1)
            self.assertIn(word, "".join(anchors[0].getparent().itertext()))

    def test_note_cannot_cross_omitted_source_parts(self):
        recipe, sources = self.fixture()
        root = sources[("he", "synthetic")]
        etree.SubElement(
            root.find(T + "standOff"),
            T + "note",
            target=URN + "/1",
            targetEnd=URN + "/3",
        ).text = "Crossing commentary"
        with self.assertRaisesRegex(ValueError, "omitted source part"):
            self.derive(recipe, sources)
