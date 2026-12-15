"""Module builder of readings.json, with invented units and recipes."""

import io
import json
import tempfile
import unicodedata
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from lxml import etree

from opensiddur.importer.heidenheim_1965 import units
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import VOLUME as DAY_ONE
from opensiddur.importer.marmorstein_rosh_hashanah_2 import BOOK, PROJECTS, modules
from opensiddur.importer.marmorstein_rosh_hashanah_2.modules import (
    check,
    documents,
    module_document,
    source_corrections,
)
from opensiddur.importer.scan.authoring import ROLE, normalized_xml, write_documents
from opensiddur.importer.scan.roundtrip import compare


def unit_document(unit, lang):
    """Render with day one's volume."""
    return units.unit_document(unit, lang, DAY_ONE)


NS = {
    "t": "http://www.tei-c.org/ns/1.0",
    "j": "http://jewishliturgy.org/ns/jlptei/2",
    "xml": "http://www.w3.org/XML/1998/namespace",
}
URN = "urn:x-opensiddur:text:prayer:invented"


def segment(paragraph, text, scan="s10", page="5", **fields):
    return {
        "paragraph": paragraph,
        "fragments": [{"scan": scan, "printed_page": page, "text": text}],
        **fields,
    }


def unit(*segments, lang="he", **fields):
    return {
        "stem": "invented",
        "urn": URN,
        "title": {"he": "בדיקה", "en": "Test"},
        "languages": {lang: list(segments)},
        **fields,
    }


def part(paragraph, name, text, **fields):
    return segment(
        paragraph,
        text,
        corresp=f"{URN}/{name}",
        reference_unit="prayer-part",
        end_reference=True,
        **fields,
    )


def quotation(paragraph, verse, text, *, chapter_corresp=URN + "/q/chapter", **fields):
    reference = "urn:x-opensiddur:text:bible:psalms/7/" + verse
    return segment(
        paragraph,
        text,
        **{
            "source": reference,
            "source_reference": reference,
            "chapter_corresp": chapter_corresp,
            "source_reference_corresp": chapter_corresp + "/" + verse,
            **fields,
        },
    )


def body(root):
    return root.find("t:text/t:body", NS)


def tags(parent):
    """Local names (and milestone units) of the element children of ``parent``."""
    names = []
    for child in parent:
        name = etree.QName(child).localname
        names.append(f"{name}:{child.get('unit')}" if child.get("unit") else name)
    return names


def hoisted(root):
    """The document as written: block milestones outside their blocks."""
    return etree.fromstring(normalized_xml(root).encode("utf-8"))


class PageConventionTests(unittest.TestCase):
    def test_every_unit_opens_with_its_page_and_repeats_it_after_each_reference(self):
        root = module_document(unit(part(1, "a", "אב"), part(2, "b", "גד")), "he")
        div = body(hoisted(root)).find("t:div", NS)
        # The opening page, then each whole-paragraph part outside its paragraph
        # with its page repeated first inside it.
        self.assertEqual(
            tags(div),
            [
                "pb",
                "milestone:prayer-part",
                "p",
                "milestone:prayer-part",
                "milestone:prayer-part",
                "p",
                "milestone:prayer-part",
            ],
        )
        for paragraph in div.findall("t:p", NS):
            self.assertEqual(tags(paragraph), ["pb"])
            self.assertEqual(paragraph[0].get("n"), "5")
            self.assertIn("/page/n9", paragraph[0].get("facs"))

    def test_repeated_page_is_not_inside_a_word(self):
        first = part(1, "a", "אב")
        first["fragments"][0]["join_next"] = True
        first["fragments"].append({"scan": "s11", "printed_page": "6", "text": "גד"})
        second = part(1, "b", "הו", scan="s11", page="6")
        root = module_document(unit(first, second), "he")
        pages = body(root).findall(".//t:pb", NS)
        self.assertEqual(
            [(page.get("n"), page.get("break")) for page in pages],
            [("5", None), ("5", None), ("6", "no"), ("6", None)],
        )

    def test_whole_chapter_leaves_its_page_to_its_first_verse(self):
        verse = segment(1, "אב", corresp="urn:x-opensiddur:text:bible:psalms/7/1")
        root = module_document(
            unit(verse, urn="urn:x-opensiddur:text:bible:psalms/7"), "he"
        )
        paragraph = body(root).find(".//t:p", NS)
        self.assertEqual(
            tags(paragraph)[:3], ["milestone:chapter", "milestone:verse", "pb"]
        )

    def test_consecutive_quotations_of_one_chapter_share_its_milestone(self):
        root = module_document(
            unit(quotation(1, "2", "אב"), quotation(2, "3", "גד")), "he"
        )
        chapters = body(root).xpath(".//t:milestone[@unit='chapter']", namespaces=NS)
        self.assertEqual(
            [chapter.get("corresp") for chapter in chapters], [URN + "/q/chapter", None]
        )
        # The page repeated after the removed opening stays, before the verse.
        second = body(root).findall(".//t:p", NS)[1]
        self.assertEqual(tags(second)[:3], ["pb", "milestone:verse", "pb"])

    def test_quotations_of_different_chapters_keep_their_own_milestones(self):
        root = module_document(
            unit(
                quotation(1, "2", "אב"),
                quotation(2, "3", "גד", chapter_corresp=URN + "/other/chapter"),
            ),
            "he",
        )
        chapters = body(root).xpath(".//t:milestone[@unit='chapter']", namespaces=NS)
        self.assertEqual(len(chapters), 4)


class SegmentConventionTests(unittest.TestCase):
    def role(self, text="ח׳"):
        return {
            "type": "description",
            "text": text,
            "corresp": "urn:x-opensiddur:instruction:role/reader",
        }

    def stanza(self, paragraph, name, **fields):
        result = segment(
            paragraph, "אב", corresp=f"{URN}/{name}", reference_unit="stanza", **fields
        )
        result["fragments"][0]["instructions"] = [self.role()]
        return result

    def test_notes_follow_the_reference_unless_the_segment_keeps_them_first(self):
        root = module_document(
            unit(self.stanza(1, "a"), self.stanza(2, "b", notes_before_reference=True)),
            "he",
            reference_first=True,
        )
        first, second = body(root).findall(".//t:p", NS)
        self.assertEqual(tags(first), ["milestone:stanza", "pb", "note"])
        self.assertEqual(
            tags(second), ["note", "milestone:stanza", "pb", "milestone:stanza"]
        )

    def test_role_notes_can_be_gated_on_performance_rubrics(self):
        root = module_document(
            unit(self.stanza(1, "a"), self.stanza(2, "b")), "he", role_gates=True
        )
        gates = body(root).findall(".//j:conditional", NS)
        self.assertEqual(
            [gate.get(f"{{{NS['xml']}}}id") for gate in gates],
            ["invented_source_role_1", "invented_source_role_2"],
        )
        self.assertEqual(
            gates[0].find("t:fs/t:f", NS).get("name"), "performance-rubrics"
        )
        note = gates[0].getnext()
        self.assertEqual(etree.QName(note).localname, "note")
        self.assertEqual(note.getnext().get("target"), "#invented_source_role_1")

    def test_instruction_only_unit_makes_each_paragraph_an_instruction(self):
        root = module_document(
            unit(segment(1, "תקיעה"), segment(2, "תרועה"), instruction_only=True), "he"
        )
        notes = body(root).xpath(".//t:p/t:note", namespaces=NS)
        self.assertEqual([note.get("type") for note in notes], ["instruction"] * 2)
        self.assertEqual([note.text for note in notes], ["תקיעה ", "תרועה "])

    def test_subverse_quotation_scope_wraps_its_milestones_and_words(self):
        quote = quotation(
            1,
            "2",
            "אב",
            source="urn:x-opensiddur:text:bible:psalms/7/2/a",
            source_reference_part={
                "unit": "half-verse",
                "n": "a",
                "corresp": URN + "/q/chapter/2/a",
            },
        )
        root = module_document(unit(quote), "he", subverse_scope=True)
        scope = body(root).find(".//t:seg[@type='quotation']", NS)
        self.assertEqual(
            scope.get("source"), "urn:x-opensiddur:text:bible:psalms/7/2/a"
        )
        self.assertEqual(
            [m.get("unit") for m in scope.findall("t:milestone", NS)],
            ["chapter", "verse", "half-verse", "half-verse", "verse", "chapter"],
        )
        self.assertEqual(scope.find("t:seg", NS).text, "אב")
        unscoped = module_document(unit(quote), "he")
        self.assertIsNone(body(unscoped).find(".//t:seg[@type='quotation']", NS))

    def test_exact_verse_part_names_the_part_and_takes_the_page(self):
        fragment = {
            "scan": "s10",
            "printed_page": "5",
            "text": "לפני אב גד אחרי",
            "quotations": [
                {
                    "text": "אב גד",
                    "inline_scope": True,
                    "source_reference": "urn:x-opensiddur:text:bible:psalms/7/2",
                    "chapter_corresp": URN + "/q",
                    "source_reference_corresp": URN + "/q/2",
                    "exact_verse_part": {
                        "unit": "verse-part",
                        "n": "named",
                        "corresp": URN + "/q/2/named",
                    },
                }
            ],
        }
        root = module_document(unit({"paragraph": 1, "fragments": [fragment]}), "he")
        scope = body(root).find(".//t:seg[@type='quotation']", NS)
        self.assertEqual(
            scope.get("source"), "urn:x-opensiddur:text:bible:psalms/7/2/named"
        )
        self.assertEqual(
            tags(scope),
            [
                "milestone:chapter",
                "pb",
                "milestone:verse",
                "milestone:verse-part",
                "pb",
                "milestone:verse-part",
                "milestone:verse",
                "milestone:chapter",
            ],
        )


class NoteTests(unittest.TestCase):
    def test_printed_variant_is_anchored_and_annotated(self):
        fragment = {
            "scan": "s10",
            "printed_page": "5",
            "text": "לפני משה (נ״א מנשה) אחרי",
            "alternatives": [
                {"printed": "משה (נ״א מנשה)", "readings": ["משה", "מנשה"]}
            ],
            "variant_note": {"siglum": "נ״א", "alternative": "מנשה"},
        }
        root = module_document(unit({"paragraph": 1, "fragments": [fragment]}), "he")
        choice = body(root).find(".//t:choice", NS)
        anchor = choice.getprevious()
        self.assertEqual(anchor.get(f"{{{NS['xml']}}}id"), "invented_printed_variant")
        note = root.find("t:standOff/t:note", NS)
        self.assertEqual(note.get("type"), "commentary")
        self.assertEqual(note.get("target"), "#invented_printed_variant")
        self.assertEqual(note.find("t:p/t:choice/t:expan", NS).text, "נוסח אחר")
        self.assertEqual(note.find("t:p/t:choice", NS).tail, " מנשה")

    def test_apparatus_glosses_and_variant_annotations(self):
        fragment = {
            "scan": "s10",
            "printed_page": "5",
            "text": "אב (נ״א הו) גד זה (נ״א חט.) יכ תשובה לם",
            "alternatives": [
                {"printed": "יכ", "readings": ["יכ", "כי"], "xml_id": "invented_v10"}
            ],
            "continuation_apparatus": ["(נ״א הו)", "הו", "נ״א"],
            "post_render_variants": [["זה (נ״א חט.)", "זה", "חט", "נ״א"]],
            "glosses": {"תשובה": "צום"},
        }
        annotations = [
            {
                "stem": "invented",
                "variant_id": "invented_v10",
                "language": "he",
                "siglum": "כ״א",
                "alternate": "כי",
                "scan": 10,
            }
        ]
        root = module_document(
            unit({"paragraph": 1, "fragments": [fragment]}),
            "he",
            variant_annotations=annotations,
        )
        paragraph = body(root).find(".//t:p", NS)
        self.assertEqual(
            "".join(paragraph.itertext()).replace("זהחט", "זה|חט"),
            "אב גד זה|חט יככי תשובה לם ",
        )
        notes = root.findall("t:standOff/t:note", NS)
        self.assertEqual(
            [note.get("target") for note in notes],
            [
                "#invented_variant_opening",
                "#invented_variant_extra_2",
                "#invented_gloss_3",
                "#invented_v10",
            ],
        )
        self.assertEqual({note.get("type") for note in notes}, {"annotation"})
        self.assertEqual(notes[2].find("t:p", NS).text, "צום")
        self.assertEqual(notes[3].find("t:p/t:choice/t:expan", NS).text, "כתיב אחר")
        self.assertIn("/page/n9", notes[0].get("facs"))
        extra = body(root).find(".//t:choice[@xml:id='invented_variant_extra_2']", NS)
        self.assertEqual([option.text for option in extra], ["זה", "חט"])

    def test_variant_annotation_needs_its_variant(self):
        annotations = [
            {
                "stem": "invented",
                "variant_id": "absent",
                "language": "he",
                "siglum": "נ״א",
                "alternate": "x",
                "scan": 10,
            }
        ]
        with self.assertRaisesRegex(ValueError, "no variant absent"):
            module_document(
                unit(segment(1, "אב")), "he", variant_annotations=annotations
            )

    def test_role_labels_follow_their_reference_milestone(self):
        labels = {
            "he": [
                {
                    "corresp": URN + "/a",
                    "text": "Reader:",
                    "language": "en",
                    "role": "reader",
                    "scan": "s10",
                }
            ]
        }
        root = hoisted(
            module_document(unit(part(1, "a", "אב"), role_labels=labels), "he")
        )
        paragraph = body(root).find(".//t:p", NS)
        note = paragraph[0]
        self.assertEqual(
            note.get("corresp"), "urn:x-opensiddur:instruction:role/reader"
        )
        self.assertIsNone(note.get("ana"))
        self.assertEqual(note.get(f"{{{NS['xml']}}}lang"), "he")
        self.assertEqual(note.find("t:foreign", NS).text, "Reader:")
        self.assertEqual(note.tail, " ")
        self.assertEqual(etree.QName(note.getnext()).localname, "pb")

    def test_inline_anchor_and_day_labels(self):
        root = module_document(
            unit(
                segment(1, "אב גד הו"),
                segment(2, "זח"),
                inline_anchors={"he": [{"id": "invented_anchor", "before": "אב גד"}]},
                draft_embedded_day_labels=[{"at": 1, "scan": 10, "text": "בשני"}],
            ),
            "he",
        )
        anchor = body(root).find(".//t:anchor", NS)
        self.assertEqual(anchor.get(f"{{{NS['xml']}}}id"), "invented_anchor")
        self.assertEqual(anchor.tail, " הו ")
        second = body(root).findall(".//t:p", NS)[1]
        self.assertEqual(second[0].get("type"), "description")
        self.assertEqual(second[0].text, "בשני")
        self.assertIsNone(second[0].get(f"{{{NS['xml']}}}lang"))

    def test_apparatus_note_follows_the_text(self):
        fragment = {
            "scan": "s10",
            "printed_page": "5",
            "text": "אב גד",
            "alternatives": [
                {"printed": "גד", "readings": ["גד", "דג"], "xml_id": "invented_v"}
            ],
        }
        root = module_document(
            unit(
                {"paragraph": 1, "fragments": [fragment]},
                apparatus_note={
                    "siglum": "נ״א",
                    "text": "דג",
                    "scan": 10,
                    "id": "invented_v",
                },
            ),
            "he",
        )
        self.assertEqual(etree.QName(root[-1]).localname, "standOff")
        self.assertEqual(root[-1].find("t:note", NS).get("target"), "#invented_v")

    def test_citation_can_carry_its_scan_and_language_spans(self):
        citation = {
            "scan": "s10",
            "text": "זאגט אב גד",
            "note_type": "commentary",
            "language": "de-Hebr",
            "facs": True,
            "target": URN + "/a",
            "language_spans": [{"text": "אב גד", "language": "he"}],
        }
        root = module_document(
            unit(part(1, "a", "אב"), citations={"he": [citation]}), "he"
        )
        note = root.find("t:standOff/t:note", NS)
        self.assertIn("/page/n9", note.get("facs"))
        self.assertEqual(note.find("t:p/t:foreign", NS).text, "אב גד")

    def test_citation_label_precedes_its_paragraph(self):
        citation = {"scan": "s10", "text": "ע״ס א״ב.", "label": "אופן."}
        root = module_document(
            unit(part(1, "a", "אב"), citations={"he": [citation]}), "he"
        )
        note = root.find("t:standOff/t:note", NS)
        self.assertEqual(note.text, "אופן. ")
        self.assertEqual(note.find("t:p", NS).text, "ע״ס א״ב.")

    def test_inline_speakers_stand_between_words(self):
        speakers = [
            {"before": "אב גד", "abbr": "ח׳", "expan": "חזן"},
            {"before": "הו", "label": "Reader:", "role": "reader", "language": "en"},
        ]
        root = module_document(
            unit(segment(1, "אב גד הו זח"), inline_speakers={"he": speakers}), "he"
        )
        paragraph = body(root).find(".//t:p", NS)
        first, second = paragraph.findall("t:note", NS)
        self.assertEqual(
            first.get("corresp"), "urn:x-opensiddur:instruction:role/reader"
        )
        self.assertEqual(first.find("t:choice/t:abbr", NS).text, "ח׳")
        self.assertEqual(first.get(f"{{{NS['xml']}}}lang"), "he")
        self.assertTrue(paragraph.text.endswith("אב גד "))
        self.assertEqual(first.tail, " הו ")
        self.assertEqual(second.text, "Reader:")
        self.assertEqual(second.get(f"{{{NS['xml']}}}lang"), "en")
        self.assertTrue(second.tail.startswith(" זח"))

    def test_inline_speaker_must_match_once_and_name_a_known_role(self):
        for speaker, message in [
            ({"before": "אב", "abbr": "ח׳", "expan": "חזן"}, "2 places"),
            ({"before": "גד", "abbr": "ש׳", "expan": "שמש"}, "Unknown speaker"),
            ({"before": "גד אב", "abbr": "ח׳", "expan": "חזן"}, "before more words"),
        ]:
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                module_document(
                    unit(segment(1, "אב גד אב"), inline_speakers={"he": [speaker]}),
                    "he",
                )


class CorrectionTests(unittest.TestCase):
    def test_scan_correction_names_the_one_module_that_prints_it(self):
        units = [unit(segment(1, "a misprit here", lang="en"), lang="en")]
        built = {f"{PROJECTS['en']}/invented.xml": None}
        [spec] = source_corrections(
            built, units, [{"scan": 10, "sic": "misprit", "corr": "misprint"}]
        )
        self.assertEqual(spec["file"], f"{PROJECTS['en']}/invented.xml")
        with self.assertRaisesRegex(ValueError, "must match one module"):
            source_corrections(
                built, units, [{"scan": 11, "sic": "misprit", "corr": "x"}]
            )


class UnicodeTests(unittest.TestCase):
    def test_every_module_is_written_normalized(self):
        unnormalized = "בְּ"  # dagesh before sheva
        self.assertNotEqual(unicodedata.normalize("NFKD", unnormalized), unnormalized)
        root = module_document(unit(segment(1, unnormalized)), "he")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "module.xml")
            write_documents([(path, root)], validator=lambda xml: (True, []))
            written = path.read_text(encoding="utf-8")
        self.assertNotIn(unnormalized, written)
        self.assertIn(unicodedata.normalize("NFKD", unnormalized), written)


def homed_readings():
    """An invented host with a canonical home, an overlay, a canonical printing
    and its pointer caller, as day one's canonical printings use them."""
    part_urn = URN + "/a"
    first = "urn:x-opensiddur:condition:prayer:invented/printing/main"
    second = "urn:x-opensiddur:condition:prayer:invented/printing/appendix"
    segment_ = segment(1, "אב גד הו זח", corresp=part_urn)
    segment_["fragments"][0]["page_start"] = True
    host = unit(
        segment_,
        canonical_home={
            "file": "invented_words",
            "urn": URN,
            "title": {"he": "בדיקה"},
            "map_root": False,
            "context_urn": "urn:x-opensiddur:text:siddur:invented/source",
        },
    )
    caller = {
        "stem": "invented_appendix",
        "urn": "urn:x-opensiddur:text:siddur:invented/appendix",
        "title": {"he": "נספח"},
        "wording_selection": [
            {"type": "opensiddur:variant", "features": {first: False, second: True}}
        ],
        "languages": {
            "he": [
                {
                    "canonical": part_urn,
                    "paragraph": 1,
                    "fragments": [
                        {
                            "scan": "s20",
                            "printed_page": "9",
                            "text": "אב גד",
                            "page_start": True,
                        },
                        {
                            "scan": "s21",
                            "printed_page": None,
                            "text": "הו זט",
                            "page_start": True,
                        },
                    ],
                }
            ]
        },
    }
    readings = {
        "units": [host, caller],
        "wording_variants": [
            {
                "id": "invented_printings",
                "host": "invented",
                "lang": "he",
                "identity": part_urn,
                "printed": "אב גד הו זח",
                "readings": [
                    {"text": "אב גד הו זח", "corresp": first},
                    {"text": "אב גד הו זט", "corresp": second},
                ],
            }
        ],
        "canonical_printings": [
            {
                "id": "invented_appendix_next",
                "host": "invented",
                "caller": "invented_appendix",
                "lang": "he",
                "identity": part_urn,
                "fragment": 1,
                "scan": "s21",
                "printed_page": None,
                "before": "הו זט",
            }
        ],
    }
    return readings


class SharedPipelineTests(unittest.TestCase):
    """Day two's modules run the shared unit pipeline over readings.json."""

    def build(self, readings):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        return documents(source, Path(directory.name) / "projects")

    def test_without_overlays_the_unit_is_rendered_as_before(self):
        [(_, root)] = self.build({"units": [unit(part(1, "a", "אב"))]})
        expected = module_document(unit(part(1, "a", "אב")), "he")
        self.assertEqual(normalized_xml(root), normalized_xml(expected))

    def test_module_conventions_are_named_by_stem(self):
        role = {"type": "description", "text": "ח׳", "corresp": ROLE + "reader"}
        segment_ = part(1, "a", "אב")
        segment_["fragments"][0]["instructions"] = [role]
        readings = {
            "units": [unit(segment_)],
            "module_conventions": {"gate_role_notes": ["invented"]},
        }
        [(_, gated)] = self.build(readings)
        [(_, plain)] = self.build({"units": [unit(segment_)]})
        self.assertTrue(gated.findall(".//j:conditional", NS))
        self.assertFalse(plain.findall(".//j:conditional", NS))

    def test_a_source_witness_is_presented_as_the_morning_witnesses(self):
        from unittest.mock import patch

        from opensiddur.importer.marmorstein_rosh_hashanah_2 import modules

        readings = {
            "units": [unit(part(1, "a", "אב"))],
            "module_conventions": {"source_witness": ["invented"]},
        }
        with (
            patch.object(
                modules, "witness_document", wraps=modules.witness_document
            ) as witness,
            patch.object(
                modules, "module_document", wraps=modules.module_document
            ) as module,
        ):
            [(_, root)] = self.build(readings)
        witness.assert_called_once()
        module.assert_not_called()
        expected = modules.witness_document(unit(part(1, "a", "אב")), "he")
        self.assertEqual(normalized_xml(root), normalized_xml(expected))

    def test_a_source_witness_takes_no_other_convention(self):
        readings = {
            "units": [unit(part(1, "a", "אב"))],
            "module_conventions": {
                "source_witness": ["invented"],
                "gate_role_notes": ["invented"],
            },
        }
        with self.assertRaisesRegex(ValueError, "cannot both name"):
            self.build(readings)

    def test_a_source_witness_refuses_features_it_would_ignore(self):
        readings = {
            "units": [dict(unit(part(1, "a", "אב")), apparatus_note={"he": "x"})],
            "module_conventions": {"source_witness": ["invented"]},
        }
        with self.assertRaisesRegex(ValueError, "source witness cannot use"):
            self.build(readings)
        readings["units"] = [unit(part(1, "a", "אב"))]
        readings["variant_annotations"] = [
            {"stem": "invented", "language": "he", "variant_id": "v"}
        ]
        with self.assertRaisesRegex(ValueError, "variant_annotations"):
            self.build(readings)

    def test_a_stem_must_be_a_safe_file_name_and_not_the_index(self):
        for stem in ["index", "Bad-Stem", "../escape"]:
            with self.subTest(stem=stem):
                readings = {"units": [dict(unit(part(1, "a", "אב")), stem=stem)]}
                with self.assertRaisesRegex(ValueError, "Unsafe module stem"):
                    self.build(readings)

    def test_a_module_cannot_overwrite_a_file_the_assembly_stage_writes(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        (source / "readings.json").write_text(
            json.dumps({"units": [unit(part(1, "a", "אב"))]}), encoding="utf-8"
        )
        (source / "assembly.json").write_text(
            json.dumps(
                {"spines": [{"file": "invented", "title": {"he": "x"}, "urn": "u"}]}
            ),
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "assembly stage writes"):
            documents(source, Path(directory.name) / "projects")

    def test_a_convention_must_name_a_unit_and_be_known(self):
        readings = {
            "units": [unit(part(1, "a", "אב"))],
            "module_conventions": {"gate_role_notes": ["renamed"]},
        }
        with self.assertRaisesRegex(ValueError, "names no unit"):
            self.build(readings)
        readings["module_conventions"] = {"invented_convention": ["invented"]}
        with self.assertRaisesRegex(ValueError, "Unknown module convention"):
            self.build(readings)

    def test_occurrences_are_checked(self):
        readings = {"units": [unit(part(1, "a", "אב")), unit(part(1, "a", "גד"))]}
        with self.assertRaisesRegex(ValueError, "Duplicate unit stem"):
            self.build(readings)

    OVERLAY = {
        "id": "invented_printings",
        "host": "invented",
        "lang": "he",
        "identity": URN + "/a",
        "printed": "אב גד",
        "readings": [
            {
                "text": "אב גד",
                "corresp": "urn:x-opensiddur:condition:prayer:invented/printing/first",
            },
            {
                "text": "אב דג",
                "corresp": "urn:x-opensiddur:condition:prayer:invented/printing/second",
            },
        ],
    }

    def test_a_wording_overlay_gives_each_printing_its_option(self):
        readings = {
            "units": [unit(part(1, "a", "אב גד"))],
            "wording_variants": [self.OVERLAY],
        }
        [(_, root)] = self.build(readings)
        self.assertEqual(
            [o.get("corresp") for o in root.findall(".//j:option", NS)],
            [r["corresp"] for r in self.OVERLAY["readings"]],
        )

    def test_an_overlay_host_transcluded_by_a_file_no_stage_builds_is_refused(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        readings = {
            "units": [unit(part(1, "a", "אב גד"))],
            "wording_variants": [self.OVERLAY],
        }
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        projects = Path(directory.name) / "projects"
        caller = projects / PROJECTS["he"] / "kept_by_hand.xml"
        caller.parent.mkdir(parents=True)
        caller.write_text(
            '<TEI xmlns:j="http://jewishliturgy.org/ns/jlptei/2">'
            f'<j:transclude target="{URN}/a@{PROJECTS["he"]}"/></TEI>',
            encoding="utf-8",
        )
        with self.assertRaisesRegex(ValueError, "kept_by_hand.xml"):
            documents(source, projects)
        caller.unlink()
        self.assertEqual(len(documents(source, projects)), 1)

    def homed(self):
        return homed_readings()

    def test_a_canonical_home_printing_and_caller_are_built_as_on_day_one(self):
        readings = self.homed()
        first = readings["wording_variants"][0]["readings"][0]["corresp"]
        second = readings["wording_variants"][0]["readings"][1]["corresp"]
        files = {path.stem: root for path, root in self.build(readings)}
        self.assertEqual(
            sorted(files), ["invented", "invented_appendix", "invented_words"]
        )
        words = files["invented_words"]
        self.assertEqual(len(words.findall(".//j:option", NS)), 2)
        markers = [
            pb
            for pb in words.iter("{%s}pb" % NS["t"])
            if pb.get("{%s}id" % NS["xml"]) == "printing_invented_appendix_next"
        ]
        self.assertEqual(len(markers), 1)
        self.assertEqual(markers[0].getparent().get("corresp"), second)
        # The home holds only the printing's page break: no module conventions.
        self.assertEqual(len(list(words.iter("{%s}pb" % NS["t"]))), 1)
        # The context module renders the unit by transcluding its home.
        context = files["invented"]
        self.assertEqual(
            context.find(".//t:body/t:div", NS).get("corresp"),
            "urn:x-opensiddur:text:siddur:invented/source",
        )
        self.assertEqual(
            [t.get("target") for t in context.iter("{%s}transclude" % NS["j"])],
            [f"{URN}/a@{PROJECTS['he']}"],
        )
        # The caller declares the appendix wording around its transclusion.
        caller = files["invented_appendix"]
        self.assertEqual(len(caller.findall(".//j:transclude", NS)), 1)
        self.assertEqual(
            {
                f.get("name"): f[0].get("value")
                for f in caller.find(".//j:declare", NS).iter("{%s}f" % NS["t"])
            },
            {first: "false", second: "true"},
        )

    def test_a_printing_needs_its_canonical_home(self):
        readings = self.homed()
        del readings["units"][0]["canonical_home"]
        with self.assertRaisesRegex(ValueError, "dedicated canonical home"):
            self.build(readings)

    def test_a_homed_unit_refuses_features_that_need_its_words(self):
        readings = self.homed()
        readings["units"][0]["role_labels"] = [{"role": "reader"}]
        with self.assertRaisesRegex(ValueError, "cannot use role_labels"):
            self.build(readings)

    def test_a_bound_correction_corrects_one_wording_of_the_home(self):
        readings = self.homed()
        # The appendix printing has a misprint of its own, after its page turn:
        # וך for וי.
        overlay = readings["wording_variants"][0]
        host = readings["units"][0]["languages"]["he"][0]["fragments"][0]
        host["text"] = overlay["printed"] = "אב גד הו זח וי"
        overlay["readings"][0]["text"] = "אב גד הו זח וי"
        overlay["readings"][1]["text"] = "אב גד הו זט וך"
        caller = readings["units"][1]["languages"]["he"][0]["fragments"][1]
        caller["text"] = "הו זט וך"
        appendix = overlay["readings"][1]["corresp"]
        readings["canonical_corrections"] = [
            {
                "id": "invented_misprint",
                "file": f"{PROJECTS['he']}/invented_words.xml",
                "identity": URN + "/a",
                "wording": appendix,
                "xpath": f'//j:option[@corresp="{appendix}"]',
                "scan": "s21",
                "sic": "וך",
                "corr": "וי",
                "before": "זט ",
                "after": "",
                "attestations": [{"unit": "invented_appendix", "scan": "s21"}],
                "evidence": "https://example.org/scan.jpg",
                "reason": "invented",
                "authority": "invented",
            }
        ]
        files = {path.stem: root for path, root in self.build(readings)}
        [option] = [
            o
            for o in files["invented_words"].iter("{%s}option" % NS["j"])
            if o.get("corresp") == appendix
        ]
        self.assertEqual(option.findtext(".//t:sic", namespaces=NS), "וך")
        self.assertEqual(option.findtext(".//t:corr", namespaces=NS), "וי")
        # The printed wording is untouched, and the printing's page break,
        # applied after the correction, is still in the appendix wording.
        [main] = [
            o
            for o in files["invented_words"].iter("{%s}option" % NS["j"])
            if o.get("corresp") != appendix
        ]
        self.assertIsNone(main.find(".//t:sic", NS))
        self.assertEqual(
            [pb.get("{%s}id" % NS["xml"]) for pb in option.iter("{%s}pb" % NS["t"])],
            ["printing_invented_appendix_next"],
        )

    def test_canonical_words_cannot_be_corrected_here(self):
        readings = self.homed()
        readings["corrections"] = [
            {
                "id": "c1",
                "file": f"{PROJECTS['he']}/invented_words.xml",
                "sic": "זח",
                "corr": "זט",
            }
        ]
        with self.assertRaisesRegex(ValueError, "correct its words in canonical"):
            self.build(readings)
        readings["corrections"] = []
        readings["source_corrections"] = [{"scan": 1, "sic": "זח", "corr": "זט"}]
        readings["units"][0]["languages"]["he"][0]["fragments"][0]["scan"] = "s1"
        with self.assertRaisesRegex(
            ValueError, "correct them in canonical_corrections"
        ):
            self.build(readings)


class CheckTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        self.source = base / "sources" / BOOK
        self.projects = base / "projects"
        self.source.mkdir(parents=True)
        readings = {"units": [unit(part(1, "a", "אב יְיָ גד"))]}
        (self.source / "readings.json").write_text(
            json.dumps(readings), encoding="utf-8"
        )
        [(self.path, root)] = documents(self.source, self.projects)
        self.path.parent.mkdir(parents=True)
        self.built = normalized_xml(root)
        self.path.write_text(self.built, encoding="utf-8")

    def run_check(self):
        with redirect_stdout(io.StringIO()):
            return check(self.source, self.projects)

    def test_check_reports_equal_divine_name_only_differing_and_missing(self):
        self.assertEqual(self.run_check(), {"equal": 1})
        self.path.write_text(
            self.built.replace("גד", "<j:divineName>גד</j:divineName>"),
            encoding="utf-8",
        )
        self.assertEqual(self.run_check(), {"divine-names": 1})
        self.path.write_text(self.built.replace("גד", "דג"), encoding="utf-8")
        self.assertEqual(self.run_check(), {"differs": 1})
        self.path.unlink()
        self.assertEqual(self.run_check(), {"missing": 1})

    def test_compare_treats_a_pretty_printed_space_between_names_as_a_space(self):
        committed = self.built.replace(
            "<j:divineName>יְיָ</j:divineName> גד",
            "<j:divineName>יְיָ</j:divineName>\n   <j:divineName>גד</j:divineName>",
        )
        self.assertNotEqual(committed, self.built)
        self.assertEqual(compare(self.built, committed), "divine-names")

    def test_main_check_exit_status(self):
        with (
            redirect_stdout(io.StringIO()),
        ):
            arguments = [
                "--source-root",
                str(self.source.parent),
                "--project-directory",
                str(self.projects),
                "--check",
            ]
            self.assertEqual(modules.main(arguments), 0)
            self.path.write_text(
                self.built.replace("גד", "<j:divineName>גד</j:divineName>"),
                encoding="utf-8",
            )
            self.assertEqual(modules.main(arguments), 1)
            self.path.write_text(self.built.replace("גד", "דג"), encoding="utf-8")
            self.assertEqual(modules.main(arguments), 1)


FIXTURE = Path(__file__).parent / "fixtures" / "marmorstein_day_one_unit"


class FirstDayUnchangedTests(unittest.TestCase):
    def test_first_day_output_is_unchanged_by_the_opt_in_keys(self):
        """A unit without the new keys builds exactly as day one built it before them.

        The expected serialization was made with day one's builder from before the
        keys were added, from the same invented unit.
        """
        recipe = json.loads((FIXTURE / "unit.json").read_text(encoding="utf-8"))
        root = unit_document(recipe, "he")
        self.assertEqual(
            etree.tostring(root, method="c14n2").decode("utf-8"),
            (FIXTURE / "expected.c14n.xml").read_text(encoding="utf-8").rstrip("\n"),
        )


class ReviewGuardTests(unittest.TestCase):
    def scoped(self, **fields):
        return quotation(
            1,
            "2",
            "אב",
            source="urn:x-opensiddur:text:bible:psalms/7/2/a",
            source_reference_part={
                "unit": "half-verse",
                "n": "a",
                "corresp": URN + "/q/chapter/2/a",
            },
            **fields,
        )

    def test_anchor_stays_before_the_words_of_a_quotation_scope(self):
        root = module_document(
            unit(self.scoped(anchor="x1")), "he", subverse_scope=True
        )
        scope = body(root).find(".//t:seg[@type='quotation']", NS)
        anchor = scope.find("t:anchor", NS)
        self.assertIsNotNone(anchor)
        self.assertLess(scope.index(anchor), scope.index(scope.find("t:seg", NS)))

    def test_quotation_scope_refuses_fragments_it_cannot_keep_inside(self):
        quote = self.scoped()
        quote["fragments"].append(
            {
                "scan": "s11",
                "printed_page": "6",
                "text": "גד",
                "instructions": [{"text": "x"}],
            }
        )
        with self.assertRaisesRegex(ValueError, "one fragment or one continuous"):
            module_document(unit(quote), "he", subverse_scope=True)

    def test_day_labels_follow_paragraph_numbers_not_positions(self):
        root = module_document(
            unit(
                segment(2, "אב"),
                segment(5, "גד"),
                draft_embedded_day_labels=[{"at": 1, "scan": 10, "text": "בשני"}],
            ),
            "he",
        )
        first, second = body(root).findall(".//t:p", NS)
        self.assertIsNone(first.find("t:note", NS))
        self.assertEqual(second[0].text, "בשני")

    def test_second_continuation_apparatus_is_refused(self):
        fragments = [
            {
                "scan": "s10",
                "printed_page": "5",
                "text": f"אב (נ״א {word}) גד",
                "continuation_apparatus": [f"(נ״א {word})", word, "נ״א"],
            }
            for word in ("הו", "זח")
        ]
        module_document(unit({"paragraph": 1, "fragments": fragments[:1]}), "he")
        with self.assertRaisesRegex(ValueError, "one continuation apparatus"):
            module_document(
                unit(
                    {"paragraph": 1, "fragments": fragments[:1]},
                    {"paragraph": 2, "fragments": fragments[1:]},
                ),
                "he",
            )

    def test_text_inside_a_longer_word_does_not_match(self):
        with self.assertRaisesRegex(ValueError, "0 places match"):
            module_document(
                unit(
                    segment(1, "אבגד הו"),
                    inline_anchors={"he": [{"id": "x", "before": "אב"}]},
                ),
                "he",
            )

    def test_role_labels_are_gated_with_the_other_role_notes(self):
        labels = {
            "he": [
                {
                    "corresp": URN + "/a",
                    "text": "חזן",
                    "language": "he",
                    "role": "reader",
                    "scan": "s10",
                }
            ]
        }
        root = module_document(
            unit(part(1, "a", "אב"), role_labels=labels), "he", role_gates=True
        )
        note = body(root).find(".//t:note[@corresp]", NS)
        self.assertEqual(etree.QName(note.getprevious()).localname, "conditional")


class WriteTests(CheckTests):
    def arguments(self, *extra):
        return [
            "--source-root",
            str(self.source.parent),
            "--project-directory",
            str(self.projects),
            *extra,
        ]

    def test_write_refuses_to_change_a_committed_module_without_overwrite(self):
        changed = self.built.replace("גד", "דג")
        self.path.write_text(changed, encoding="utf-8")
        with (
            patch.object(modules, "validate", return_value=(True, [])),
            redirect_stdout(io.StringIO()),
            patch("sys.stderr", new_callable=io.StringIO) as error,
        ):
            self.assertEqual(modules.main(self.arguments()), 1)
            self.assertIn("Nothing written", error.getvalue())
            self.assertEqual(self.path.read_text(encoding="utf-8"), changed)
            self.assertEqual(modules.main(self.arguments("--overwrite")), 0)
        self.assertEqual(
            compare(self.path.read_text(encoding="utf-8"), self.built), "equal"
        )


def verse(number, *fragments, **fields):
    reference = "urn:x-opensiddur:text:bible:psalms/7/" + number
    return {
        "paragraph": 1,
        "corresp": reference,
        "source": reference,
        "fragments": list(fragments),
        **fields,
    }


class ExcerptWitnessTests(unittest.TestCase):
    """The ``excerpt_witness`` convention: the presentation of scans 1–81."""

    def range_unit(self):
        return unit(
            verse(
                "2",
                {"scan": "s10", "printed_page": "5", "text": "אב"},
                {"scan": "s11", "printed_page": "6", "text": "גד"},
                continuous_source=True,
            ),
            verse(
                "3",
                {"scan": "s11", "printed_page": "6", "text": "הו", "join_next": True},
            ),
            urn="urn:x-opensiddur:text:bible:psalms/7/2-/7/3",
        )

    def test_header_pages_and_spans_take_the_excerpt_presentation(self):
        root = module_document(self.range_unit(), "he", excerpt=True)
        self.assertEqual(root.find(".//t:edition", NS).text, modules.EXCERPT_EDITION)
        div = body(root).find("t:div", NS)
        self.assertNotIn("facs", div.attrib)
        self.assertNotIn("corresp", div.attrib)
        pages = [page.get("facs") for page in div.iter(f"{{{NS['t']}}}pb")]
        self.assertEqual(len(pages), 2)
        self.assertTrue(all(page.endswith("_medium.jpg") for page in pages))
        first, second = body(root).findall(".//t:seg", NS)
        # Each span has the page it begins on, after its source.
        self.assertEqual(list(first.attrib), ["source", "facs"])
        self.assertEqual(first.get("facs"), pages[0])
        self.assertEqual(second.get("facs"), pages[1])
        milestone = body(root).find(".//t:milestone[@corresp]", NS)
        self.assertEqual(list(milestone.attrib), ["unit", "n", "corresp"])

    def test_no_repeated_page_context_or_joined_chapters(self):
        excerpt = module_document(self.range_unit(), "he", excerpt=True)
        plain = module_document(self.range_unit(), "he")
        count = len(list(body(plain).iter(f"{{{NS['t']}}}pb")))
        self.assertGreater(count, 2)
        self.assertEqual(len(list(body(excerpt).iter(f"{{{NS['t']}}}pb"))), 2)

    def test_a_typed_source_span_keeps_its_type_after_its_facsimile(self):
        root = module_document(
            unit(
                segment(
                    1,
                    "אב",
                    source="urn:x-opensiddur:text:bible:psalms/7/2",
                    source_type="adaptation",
                )
            ),
            "he",
            excerpt=True,
        )
        span = body(root).find(".//t:seg", NS)
        self.assertEqual(list(span.attrib), ["source", "facs", "type"])

    def test_the_convention_is_named_by_stem(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        readings = {
            "units": [self.range_unit()],
            "module_conventions": {"excerpt_witness": ["invented"]},
        }
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        [(_, root)] = documents(source, Path(directory.name) / "projects")
        self.assertEqual(root.find(".//t:edition", NS).text, modules.EXCERPT_EDITION)


class DocumentsTests(unittest.TestCase):
    def build(self, readings, later=frozenset()):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        projects = Path(directory.name) / "projects"
        with patch(
            "opensiddur.importer.marmorstein_rosh_hashanah_2.morning_shared.extended_paths",
            return_value={projects / path for path in later},
        ):
            return documents(source, projects)

    def two_units(self):
        """Two units that publish the same URN."""
        other = unit(part(1, "b", "גד"))
        other["stem"] = "other"
        return [unit(part(1, "a", "אב")), other]

    def test_a_file_that_morning_shared_completes_is_left_to_it(self):
        later = {f"{PROJECTS['he']}/invented.xml"}
        units_ = self.two_units()
        units_[1]["urn"] = URN + "_other"
        built = self.build({"units": units_}, later)
        self.assertEqual([path.stem for path, _ in built], ["other"])

    def test_two_modules_may_not_publish_one_urn(self):
        with self.assertRaisesRegex(ValueError, "Duplicate generated publication URN"):
            self.build({"units": self.two_units()})


class TranslationScopeTests(unittest.TestCase):
    """translation_guards and untranslated_targets of readings.json."""

    VERSE = "urn:x-opensiddur:text:bible:psalms/91/16"
    OTHER = "urn:x-opensiddur:text:bible:psalms/136/25"

    def module(self, *verses, tail=None):
        """An English module with each verse terminated by a same-unit milestone."""
        tei = "http://www.tei-c.org/ns/1.0"
        root = etree.Element(f"{{{tei}}}TEI", nsmap={"tei": tei, "j": NS["j"]})
        p = etree.SubElement(
            etree.SubElement(
                etree.SubElement(root, f"{{{tei}}}text"), f"{{{tei}}}body"
            ),
            f"{{{tei}}}p",
        )
        for verse in verses:
            etree.SubElement(
                p, f"{{{tei}}}milestone", unit="verse", corresp=verse
            ).tail = "With long life will I satisfy him. "
        etree.SubElement(p, f"{{{tei}}}milestone", unit=tail or "verse")
        return root

    def project(self, *, parallel=None):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        projects = base / "project"
        (projects / PROJECTS["en"]).mkdir(parents=True)
        for relative in (
            PROJECTS["he"] + "/documentary_parallel.yaml",
            modules.EXPANDED + "/second_day_morning.yaml",
        ):
            path = base / "settings" / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"parallel": {"projects": parallel or [PROJECTS["en"]]}})
            )
        return projects

    def built(self, projects, **documents):
        return {
            f"{PROJECTS['en']}/{stem}.xml": (
                projects / PROJECTS["en"] / f"{stem}.xml",
                root,
            )
            for stem, root in documents.items()
        }

    def test_a_guard_wraps_the_one_english_verse_and_keeps_its_words(self):
        projects = self.project()
        root = self.module(self.VERSE)
        modules.translation_scopes(
            self.built(projects, psalm=root),
            {"translation_guards": [self.VERSE]},
            projects,
        )
        scope = root.find(".//j:conditional", NS)
        self.assertEqual(
            scope.get("{" + NS["xml"] + "}id"), "second_day_psalms_91_16_translation"
        )
        self.assertIn(
            self.VERSE.replace(":text:", ":condition:")
            + "/second_day_repetition_translation",
            etree.tostring(scope, encoding="unicode"),
        )
        self.assertEqual(scope.tail, "With long life will I satisfy him. ")
        end = root.find(".//j:endConditional", NS)
        self.assertEqual(end.get("target"), "#second_day_psalms_91_16_translation")
        self.assertEqual(end.getnext().get("unit"), "verse")

    def test_a_guard_needs_exactly_one_english_verse_provider(self):
        projects = self.project()
        for providers in (
            {},
            {"a": self.module(self.VERSE), "b": self.module(self.VERSE)},
        ):
            with self.subTest(count=len(providers)):
                with self.assertRaisesRegex(ValueError, "exactly one guardable"):
                    modules.translation_scopes(
                        self.built(projects, **providers),
                        {"translation_guards": [self.VERSE]},
                        projects,
                    )

    def test_a_chapter_terminator_is_not_a_verse_endpoint(self):
        root = self.module(self.VERSE, tail="chapter")
        with self.assertRaisesRegex(ValueError, "same-unit endpoint"):
            modules.guard_translation(root, self.VERSE)

    def test_an_untranslated_verse_has_no_english_module(self):
        projects = self.project()
        with self.assertRaisesRegex(ValueError, "would translate"):
            modules.translation_scopes(
                self.built(projects, psalm=self.module(self.OTHER)),
                {"untranslated_targets": [self.OTHER]},
                projects,
            )

    def test_no_other_committed_english_file_may_provide_a_listed_verse(self):
        projects = self.project()
        (projects / PROJECTS["en"] / "older.xml").write_bytes(
            etree.tostring(self.module(self.OTHER))
        )
        with self.assertRaisesRegex(ValueError, "older.xml provides English"):
            modules.translation_scopes(
                self.built(projects, psalm=self.module(self.VERSE)),
                {
                    "translation_guards": [self.VERSE],
                    "untranslated_targets": [self.OTHER],
                },
                projects,
            )

    def test_the_parallel_profiles_take_only_this_volumes_english(self):
        projects = self.project(parallel=[PROJECTS["en"], "another-edition-en"])
        with self.assertRaisesRegex(ValueError, "English only from"):
            modules.translation_scopes(
                self.built(projects, psalm=self.module(self.VERSE)),
                {"translation_guards": [self.VERSE]},
                projects,
            )

    def test_a_listed_target_is_one_verse(self):
        projects = self.project()
        with self.assertRaisesRegex(ValueError, "single canonical verse"):
            modules.translation_scopes(
                {},
                {"untranslated_targets": ["urn:x-opensiddur:text:bible:psalms/91"]},
                projects,
            )


class WitnessProviderTests(unittest.TestCase):
    """A source witness provides only identities no other file of its project does."""

    def build(self, units_, committed=()):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        source = Path(directory.name) / "sources" / BOOK
        source.mkdir(parents=True)
        readings = {
            "units": units_,
            "module_conventions": {"source_witness": [u["stem"] for u in units_]},
        }
        (source / "readings.json").write_text(json.dumps(readings), encoding="utf-8")
        projects = Path(directory.name) / "projects"
        for lang, stem, root in committed:
            path = projects / PROJECTS[lang] / f"{stem}.xml"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(etree.tostring(root))
        return documents(source, projects)

    def witness(self, stem, name, *, lang="he", urn=URN):
        return dict(
            unit(part(1, name, "אב" if lang == "he" else "Ab"), lang=lang),
            stem=stem,
            urn=f"{urn}_{stem}",
        )

    def provider(self, corresp):
        tei = NS["t"]
        root = etree.Element(f"{{{tei}}}TEI", nsmap={"tei": tei})
        etree.SubElement(root, f"{{{tei}}}milestone", unit="verse", corresp=corresp)
        return root

    def test_distinct_witnesses_build(self):
        self.assertEqual(
            len(self.build([self.witness("first", "a"), self.witness("second", "b")])),
            2,
        )

    def test_two_witnesses_cannot_provide_one_identity(self):
        with self.assertRaisesRegex(ValueError, "Two source witnesses provide"):
            self.build([self.witness("first", "a"), self.witness("second", "a")])

    def test_a_witness_cannot_provide_what_another_file_provides(self):
        committed = [("he", "older", self.provider(URN + "/a"))]
        with self.assertRaisesRegex(ValueError, "which .*older.xml provides"):
            self.build([self.witness("first", "a")], committed)

    def test_english_cannot_translate_what_the_volume_prints_only_in_hebrew(self):
        committed = [("he", "older", self.provider(URN + "/a"))]
        with self.assertRaisesRegex(ValueError, "prints only in Hebrew"):
            self.build([self.witness("first", "a", lang="en")], committed)


class ResolvesElsewhereTests(unittest.TestCase):
    """An expanded file's unbound call resolves to another volume when every
    book compiling it lists no day-two project and lists one that publishes it."""

    TARGET = "urn:x-opensiddur:text:prayer:invented"

    def project(self, priorities, *, publisher="day-one-he", file_name="index.xml"):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        projects = base / "project"
        (projects / publisher).mkdir(parents=True)
        (projects / publisher / "text.xml").write_text(
            f'<TEI><div corresp="{self.TARGET}"/></TEI>', encoding="utf-8"
        )
        settings = base / "settings" / modules.EXPANDED
        settings.mkdir(parents=True)
        (settings / "book.yaml").write_text(
            json.dumps(
                {
                    "book": {"project": modules.EXPANDED, "file_name": file_name},
                    "priority": {"transclusion": priorities},
                }
            ),
            encoding="utf-8",
        )
        return projects / modules.EXPANDED / "index.xml", projects

    def test_a_book_of_other_volumes_that_publish_it_resolves_elsewhere(self):
        path, projects = self.project([modules.EXPANDED, "day-one-he"])
        self.assertTrue(modules.resolves_elsewhere(path, self.TARGET, projects))

    def test_a_book_listing_this_volume_does_not(self):
        path, projects = self.project(["day-one-he", PROJECTS["he"]])
        self.assertFalse(modules.resolves_elsewhere(path, self.TARGET, projects))

    def test_a_book_whose_projects_do_not_publish_it_does_not(self):
        path, projects = self.project(["day-one-he"], publisher="unlisted-he")
        self.assertFalse(modules.resolves_elsewhere(path, self.TARGET, projects))

    def test_one_book_listing_this_volume_is_enough_to_count(self):
        path, projects = self.project([modules.EXPANDED, "day-one-he"])
        (projects.parent / "settings" / modules.EXPANDED / "second.yaml").write_text(
            json.dumps(
                {
                    "book": {"project": modules.EXPANDED, "file_name": "index.xml"},
                    "priority": {"transclusion": [PROJECTS["he"], "day-one-he"]},
                }
            ),
            encoding="utf-8",
        )
        self.assertFalse(modules.resolves_elsewhere(path, self.TARGET, projects))

    def test_a_file_no_book_compiles_does_not(self):
        path, projects = self.project(["day-one-he"], file_name="other.xml")
        self.assertFalse(modules.resolves_elsewhere(path, self.TARGET, projects))


if __name__ == "__main__":
    unittest.main()
