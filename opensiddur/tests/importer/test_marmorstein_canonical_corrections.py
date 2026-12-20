"""Shared corrections require exact literal attestations and unchanged source words."""

import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from opensiddur.importer.heidenheim_1965 import units
from opensiddur.importer.heidenheim_1965.canonical_corrections import (
    apply_bound_corrections,
    bind_corrections,
)
from opensiddur.importer.heidenheim_1965.realizations import (
    prepare_documents,
    prepare_unit,
    same_words,
    validate_generated,
)
from opensiddur.importer.heidenheim_1965.units import transclude_unit
from opensiddur.importer.marmorstein_rosh_hashanah_1 import PROJECTS
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import VOLUME as DAY_ONE
from opensiddur.importer.marmorstein_rosh_hashanah_1.build import document
from opensiddur.importer.scan.authoring import apply_corrections


def unit_document(unit, lang):
    """Render with day one's volume."""
    return units.unit_document(unit, lang, DAY_ONE)


P = "urn:x-opensiddur:text:prayer:example"
NS = {"t": "http://www.tei-c.org/ns/1.0"}


def fixture():
    fragment = dict(
        scan="s2", printed_page="1", text="Thou has created it.", page_start=True
    )
    host = dict(
        stem="old",
        urn=P,
        title={"en": "Example"},
        languages={
            "en": [dict(paragraph=1, corresp=P + "/part", fragments=[fragment])]
        },
        canonical_home=dict(
            file="home",
            urn=P,
            title={"en": "Example"},
            map_root=False,
            context_urn="urn:x-opensiddur:text:siddur:example/old",
        ),
    )
    caller = dict(
        stem="new",
        urn="urn:x-opensiddur:text:siddur:example/new",
        title={"en": "Example"},
        languages={
            "en": [
                dict(
                    paragraph=1,
                    canonical=P + "/part",
                    fragments=[dict(fragment, scan="s4")],
                )
            ]
        },
    )
    correction = dict(
        id="has_hast",
        file=PROJECTS["en"] + "/home.xml",
        identity=P + "/part",
        sic="has",
        corr="hast",
        before="Thou ",
        after=" created",
        attestations=[dict(unit="old", scan="s2"), dict(unit="new", scan="s4")],
    )
    return dict(units=[host, caller]), [correction]


def documents(readings):
    context, home = prepare_documents(readings["units"][0], readings)
    project = Path("/projects") / PROJECTS["en"]
    return [
        (project / "old.xml", unit_document(context, "en")),
        (project / "home.xml", unit_document(home, "en")),
        (
            project / "new.xml",
            unit_document(prepare_unit(readings["units"][1], readings), "en"),
        ),
    ]


class CanonicalCorrectionTest(unittest.TestCase):
    def test_bound_correction_keeps_sic_and_changes_only_corr(self):
        readings, items = fixture()
        original = deepcopy(readings)
        docs = documents(readings)
        apply_bound_corrections(docs, readings, items, DAY_ONE)
        root = docs[1][1]
        self.assertEqual(root.xpath("//t:sic/text()", namespaces=NS), ["has"])
        self.assertEqual(root.xpath("//t:corr/text()", namespaces=NS), ["hast"])
        self.assertEqual(readings, original)
        validate_generated(docs, readings, DAY_ONE)
        self.assertFalse(root.xpath("//t:pb", namespaces=NS))
        self.assertEqual(
            docs[0][1].xpath("//t:body/t:div/@corresp", namespaces=NS),
            ["urn:x-opensiddur:text:siddur:example/old"],
        )

    def test_documentary_caller_selects_its_context_while_expanded_uses_the_prayer(
        self,
    ):
        r, _ = fixture()
        root, body = document("en", PROJECTS["en"], "Example", P + "/spine")
        transclude_unit(
            body, r["units"][0], r, project=PROJECTS["en"], documentary=True
        )
        transclude_unit(body, r["units"][0], r)
        ns = {"j": "http://jewishliturgy.org/ns/jlptei/2"}
        self.assertEqual(
            root.xpath("//j:transclude/@target", namespaces=ns),
            ["urn:x-opensiddur:text:siddur:example/old@" + PROJECTS["en"], P],
        )

    def test_missing_extra_wrong_file_or_unprinted_attestation_fails(self):
        for mutation in [
            "missing",
            "extra",
            "duplicate",
            "context",
            "wrong_source",
            "wrong_scan",
            "wrong_identity",
        ]:
            with self.subTest(mutation=mutation):
                r, c = fixture()
                if mutation == "missing":
                    c[0]["attestations"].pop()
                elif mutation == "extra":
                    c[0]["attestations"].append(dict(unit="other", scan="s9"))
                elif mutation == "duplicate":
                    c[0]["attestations"] *= 2
                elif mutation == "context":
                    c[0]["file"] = PROJECTS["en"] + "/old.xml"
                elif mutation == "wrong_source":
                    r["units"][1]["languages"]["en"][0]["fragments"][0]["text"] = (
                        "Thou hast created it."
                    )
                elif mutation == "wrong_scan":
                    c[0]["attestations"][1]["scan"] = "s9"
                else:
                    c[0]["identity"] = P + "/other"
                with self.assertRaises(ValueError):
                    bind_corrections(r, c, DAY_ONE)

    def test_overlay_overlap_fails(self):
        r, c = fixture()
        r["wording_variants"] = [
            dict(
                id="word",
                host="old",
                lang="en",
                identity=P + "/part",
                printed="has",
                readings=[
                    dict(
                        text="has",
                        corresp="urn:x-opensiddur:condition:prayer:example/has",
                    ),
                    dict(
                        text="hath",
                        corresp="urn:x-opensiddur:condition:prayer:example/hath",
                    ),
                ],
            )
        ]
        with self.assertRaisesRegex(ValueError, "overlap"):
            bind_corrections(r, c, DAY_ONE)

    def test_projection_guard_catches_an_unrelated_word_change(self):
        r, c = fixture()
        docs = documents(r)

        def corrupt(documents, items):
            apply_corrections(documents, items)
            root = documents[items[0]["file"]]
            root.xpath("//t:body", namespaces=NS)[0].text = "unrelated drift"

        with patch(
            "opensiddur.importer.heidenheim_1965.canonical_corrections.apply_corrections",
            corrupt,
        ):
            with self.assertRaisesRegex(ValueError, "source-printed projection"):
                apply_bound_corrections(docs, r, c, DAY_ONE)

    def test_missing_or_ambiguous_generated_locator_fails(self):
        r, c = fixture()
        docs = documents(r)
        # The raw source still attests has, but the generated home was corrupted.
        text = docs[1][1].xpath("//t:p", namespaces=NS)[-1]
        text.text = "missing context"
        for child in list(text):
            text.remove(child)
        with self.assertRaisesRegex(ValueError, "Correction has_hast: 0 places match"):
            apply_bound_corrections(docs, r, c, DAY_ONE)

    def test_generated_home_context_and_publication_guards(self):
        from lxml import etree

        T = NS["t"]
        tag = lambda name: "{" + T + "}" + name
        for mutation in [
            "home_pb",
            "context_identity",
            "context_other_identity",
            "missing_idno",
            "duplicate_idno",
            "duplicate_publication",
        ]:
            with self.subTest(mutation=mutation):
                r, _ = fixture()
                docs = documents(r)
                if mutation == "home_pb":
                    etree.SubElement(
                        docs[1][1].xpath("//t:body//t:p", namespaces=NS)[0],
                        tag("pb"),
                        n="2",
                    )
                elif mutation == "context_identity":
                    docs[0][1].xpath("//t:body/t:div", namespaces=NS)[0].set(
                        "corresp", P
                    )
                elif mutation == "context_other_identity":
                    docs[0][1].xpath("//t:body/t:div", namespaces=NS)[0].set(
                        "corresp", P + "/part"
                    )
                elif mutation in ["missing_idno", "duplicate_idno"]:
                    node = docs[1][1].xpath(
                        "//t:publicationStmt/t:idno", namespaces=NS
                    )[0]
                    if mutation == "missing_idno":
                        node.getparent().remove(node)
                    else:
                        node.getparent().append(deepcopy(node))
                else:
                    node = docs[0][1].xpath(
                        "//t:publicationStmt/t:idno", namespaces=NS
                    )[0]
                    docs[2][1].xpath("//t:publicationStmt/t:idno", namespaces=NS)[
                        0
                    ].text = node.text
                with self.assertRaises(ValueError):
                    validate_generated(docs, r, DAY_ONE)

    def test_literal_context_page_positions_are_checked_against_raw_fragments(self):
        r, _ = fixture()
        host = r["units"][0]
        old = deepcopy(host["languages"]["en"][0]["fragments"][0])
        host["languages"]["en"][0]["fragments"] = [
            dict(old, text="prefix"),
            dict(old, scan="s3", printed_page="2"),
        ]
        host["canonical_home"]["context"] = "literal"
        r["units"][1]["languages"]["en"][0]["fragments"][0]["text"] = (
            "prefix Thou has created it."
        )
        validate_generated(documents(r), r, DAY_ONE)
        for mutation in ["remove", "inject", "move"]:
            with self.subTest(mutation=mutation):
                docs = documents(r)
                root = docs[0][1]
                pbs = root.xpath("//t:pb", namespaces=NS)
                if mutation == "remove":
                    pbs[-1].getparent().remove(pbs[-1])
                elif mutation == "inject":
                    pbs[0].getparent().append(deepcopy(pbs[0]))
                else:
                    node = pbs[-1]
                    parent = node.getparent()
                    previous = node.getprevious()
                    if previous is not None:
                        previous.tail = (previous.tail or "") + (node.tail or "")
                    else:
                        parent.text = (parent.text or "") + (node.tail or "")
                    node.tail = None
                    parent.remove(node)
                    parent.append(node)
                with self.assertRaisesRegex(ValueError, "raw source page breaks"):
                    validate_generated(docs, r, DAY_ONE)

    def test_literal_context_pages_may_link_another_image_size(self):
        # Day two's evening excerpts link medium page images; the check is of
        # the page, not of the size of its image.
        r, _ = fixture()
        host = r["units"][0]
        old = deepcopy(host["languages"]["en"][0]["fragments"][0])
        host["languages"]["en"][0]["fragments"] = [
            dict(old, text="prefix"),
            dict(old, scan="s3", printed_page="2"),
        ]
        host["canonical_home"]["context"] = "literal"
        r["units"][1]["languages"]["en"][0]["fragments"][0]["text"] = (
            "prefix Thou has created it."
        )
        docs = documents(r)
        for pb in docs[0][1].xpath("//t:pb", namespaces=NS):
            pb.set("facs", pb.get("facs").replace(".jpg", "_medium.jpg"))
        validate_generated(docs, r, DAY_ONE)
        pb = docs[0][1].xpath("//t:pb", namespaces=NS)[-1]
        pb.set("facs", pb.get("facs").replace("/n2_medium.jpg", "/n3_medium.jpg"))
        with self.assertRaisesRegex(ValueError, "raw source page breaks"):
            validate_generated(docs, r, DAY_ONE)

    def test_context_overlaps_with_either_kind_of_wording_are_rejected(self):
        for optional in [False, True]:
            for side in ["before", "after"]:
                with self.subTest(optional=optional, side=side):
                    r, c = fixture()
                    text = "(Thou) has (created)"
                    r["units"][0]["languages"]["en"][0]["fragments"][0]["text"] = text
                    r["units"][1]["languages"]["en"][0]["fragments"][0]["text"] = text
                    c[0]["before"] = "(Thou) "
                    c[0]["after"] = " (created)"
                    word = "(Thou)" if side == "before" else "(created)"
                    overlay = dict(
                        id="other",
                        host="old",
                        lang="en",
                        identity=P + "/part",
                        printed=word,
                    )
                    if optional:
                        overlay.update(
                            kind="optional",
                            text=word[1:-1],
                            condition="urn:x-opensiddur:condition:prayer:example/optional",
                        )
                    else:
                        overlay["readings"] = [
                            dict(
                                text=word,
                                corresp="urn:x-opensiddur:condition:prayer:example/one",
                            ),
                            dict(
                                text="other",
                                corresp="urn:x-opensiddur:condition:prayer:example/two",
                            ),
                        ]
                    r["wording_variants"] = [overlay]
                    with self.assertRaisesRegex(ValueError, "overlap"):
                        bind_corrections(r, c, DAY_ONE)

    def test_literal_unbound_correction_remains_independent_and_cannot_redeclare_home(
        self,
    ):
        r, c = fixture()
        third = dict(
            stem="literal",
            urn="urn:x-opensiddur:text:siddur:example/literal",
            title={"en": "Literal"},
            languages={
                "en": [
                    dict(
                        fragments=[
                            dict(
                                scan="s6", printed_page="3", text="Thou has created it."
                            )
                        ]
                    )
                ]
            },
        )
        r["units"].append(third)
        docs = documents(r)
        file = Path("/projects") / PROJECTS["en"] / "literal.xml"
        docs.append((file, unit_document(third, "en")))
        ordinary = dict(
            c[0], id="literal_has", file=PROJECTS["en"] + "/literal.xml", scan="s6"
        )
        ordinary.pop("identity")
        ordinary.pop("attestations")
        c.append(ordinary)
        self.assertEqual(len(bind_corrections(r, c, DAY_ONE)), 1)
        apply_bound_corrections(docs, r, c, DAY_ONE)
        validate_generated(docs, r, DAY_ONE)
        self.assertEqual(docs[-1][1].xpath("//t:corr/text()", namespaces=NS), ["hast"])
        from lxml import etree

        etree.SubElement(
            docs[-1][1].xpath("//t:p", namespaces=NS)[-1],
            "{" + NS["t"] + "}milestone",
            unit="prayer-part",
            corresp=P + "/part",
        )
        with self.assertRaisesRegex(ValueError, "one generated home"):
            validate_generated(docs, r, DAY_ONE)

    def test_ambiguous_generated_locator_is_rejected_before_projection(self):
        from lxml import etree

        r, c = fixture()
        docs = documents(r)
        etree.SubElement(
            docs[1][1].xpath("//t:body/t:div", namespaces=NS)[0], "{" + NS["t"] + "}p"
        ).text = "Thou has created it."
        with self.assertRaisesRegex(ValueError, "Correction has_hast: 2 places match"):
            apply_bound_corrections(docs, r, c, DAY_ONE)

    def test_corrected_spine_references_name_an_attester(self):
        r, c = fixture()
        r["expanded_order"] = [{"reference": {"target": P + "/part"}}]
        with self.assertRaisesRegex(ValueError, "source witness"):
            bind_corrections(r, c, DAY_ONE)
        r["expanded_order"][0]["source_witness"] = "new"
        self.assertEqual(len(bind_corrections(r, c, DAY_ONE)), 1)
        for key in ["repeat", "transclude"]:
            altered = deepcopy(r)
            altered["units"][1]["languages"]["en"][0][key] = P + "/part"
            with self.assertRaisesRegex(ValueError, "attested canonical"):
                bind_corrections(altered, c, DAY_ONE)

    def test_compact_range_cannot_bypass_source_witness_binding(self):
        r, c = fixture()
        host = r["units"][0]
        host["languages"]["en"].insert(
            0,
            dict(
                corresp=P + "/before",
                paragraph=1,
                fragments=[
                    dict(
                        scan="s2",
                        printed_page="1",
                        text="Introduction.",
                        page_start=False,
                    )
                ],
            ),
        )
        r["expanded_order"] = [{"reference": {"target": P + "/before-/part"}}]
        with self.assertRaisesRegex(ValueError, "source witness"):
            bind_corrections(r, c, DAY_ONE)
        r["expanded_order"][0]["source_witness"] = "old"
        self.assertEqual(len(bind_corrections(r, c, DAY_ONE)), 1)


GUARD = "urn:x-opensiddur:condition:prayer:example/printed_translation"


def guarded():
    """The fixture with its home's English guarded on GUARD."""
    readings, _ = fixture()
    readings["units"][0]["canonical_home"]["language_conditions"] = {
        "en": [{"type": "opensiddur:variant", "features": {GUARD: True}}]
    }
    return readings


class LanguageConditionTest(unittest.TestCase):
    """A canonical home may guard one language's words (language_conditions)."""

    def test_the_home_is_guarded_and_its_context_meets_the_guard(self):
        context, home, _ = (d for _, d in documents(guarded()))
        scope = home.find(".//{http://jewishliturgy.org/ns/jlptei/2}conditional")
        self.assertIsNotNone(scope)
        self.assertIn(GUARD, etree_text(scope))
        declared = context.find(".//{http://jewishliturgy.org/ns/jlptei/2}declare")
        self.assertIn(GUARD, etree_text(declared))

    def test_an_unguarded_home_has_no_condition(self):
        _, home, _ = (d for _, d in documents(fixture()[0]))
        self.assertIsNone(
            home.find(".//{http://jewishliturgy.org/ns/jlptei/2}conditional")
        )

    def test_a_guard_names_a_language_of_the_home(self):
        readings = guarded()
        config = readings["units"][0]["canonical_home"]
        config["language_conditions"]["he"] = config["language_conditions"].pop("en")
        with self.assertRaisesRegex(ValueError, "language the home lacks"):
            prepare_documents(readings["units"][0], readings)

    def test_a_caller_may_decide_the_guard_but_no_other_feature(self):
        from opensiddur.importer.heidenheim_1965.realizations import (
            validate_occurrences,
        )

        readings = guarded()
        caller = readings["units"][1]
        caller["wording_selection"] = [
            {"type": "opensiddur:variant", "features": {GUARD: True}}
        ]
        validate_occurrences(readings)
        caller["wording_selection"][0]["features"][GUARD + "_other"] = True
        with self.assertRaisesRegex(ValueError, "unused or nonboolean"):
            validate_occurrences(readings)


class LanguageConditionWithOverlaysTest(unittest.TestCase):
    """The guard joins a host's printed wording, as Barukh Shem's does."""

    A = "urn:x-opensiddur:condition:prayer:example/first_printing"
    B = "urn:x-opensiddur:condition:prayer:example/second_printing"

    def readings(self):
        readings = guarded()
        text = readings["units"][0]["languages"]["en"][0]["fragments"][0]["text"]
        readings["wording_variants"] = [
            {
                "id": "printings",
                "host": "old",
                "lang": "en",
                "identity": P + "/part",
                "printed": text,
                "readings": [
                    {"text": text, "corresp": self.A},
                    {"text": "Thou hast created it.", "corresp": self.B},
                ],
            }
        ]
        return readings

    def test_the_context_declares_its_printing_and_the_guard(self):
        context, _ = prepare_documents(self.readings()["units"][0], self.readings())
        [selection] = context["wording_selection"]
        self.assertEqual(
            selection["features"], {self.A: True, self.B: False, GUARD: True}
        )

    def test_a_guard_cannot_also_be_a_wording_option(self):
        readings = self.readings()
        readings["units"][0]["canonical_home"]["language_conditions"]["en"][0][
            "features"
        ] = {self.A: True}
        with self.assertRaisesRegex(ValueError, "also a wording option"):
            prepare_documents(readings["units"][0], readings)

    def test_a_caller_of_guarded_words_must_decide_the_guard(self):
        from opensiddur.importer.heidenheim_1965.realizations import (
            validate_occurrences,
        )

        readings = self.readings()
        readings["units"][1]["wording_selection"] = [
            {"type": "opensiddur:variant", "features": {self.A: True, self.B: False}}
        ]
        with self.assertRaisesRegex(ValueError, "must decide"):
            validate_occurrences(readings)
        readings["units"][1]["wording_selection"][0]["features"][GUARD] = True
        validate_occurrences(readings)


class PoetryHomeTest(unittest.TestCase):
    """A canonical home sets its words as verse per language (poetry)."""

    TEI = "{http://www.tei-c.org/ns/1.0}"

    def readings(self, poetry):
        readings, _ = fixture()
        readings["units"][0]["canonical_home"]["poetry"] = poetry
        return readings

    def test_a_home_of_verse_sets_lines(self):
        _, home, _ = (d for _, d in documents(self.readings({"en": True})))
        self.assertIsNotNone(home.find(f".//{self.TEI}l"))
        self.assertIsNone(home.find(f".//{self.TEI}body//{self.TEI}p"))

    def test_a_home_of_prose_sets_paragraphs(self):
        _, home, _ = (d for _, d in documents(fixture()[0]))
        self.assertIsNone(home.find(f".//{self.TEI}l"))

    def test_poetry_names_a_language_of_the_home(self):
        readings = self.readings({"he": True})
        with self.assertRaisesRegex(ValueError, "poetry names its languages"):
            prepare_documents(readings["units"][0], readings)

    def test_poetry_is_true_or_false(self):
        readings = self.readings({"en": "yes"})
        with self.assertRaisesRegex(ValueError, "poetry names its languages"):
            prepare_documents(readings["units"][0], readings)


def etree_text(node):
    from lxml import etree

    return etree.tostring(node, encoding="unicode")


class AgreeingPrintingsTest(unittest.TestCase):
    """Wording options exist only where the printings' words differ."""

    def variants(self, *texts):
        r, _ = fixture()
        r["wording_variants"] = [
            dict(
                id="word",
                host="old",
                lang="en",
                identity=P + "/part",
                printed="has",
                readings=[
                    dict(
                        text=text,
                        corresp=f"urn:x-opensiddur:condition:prayer:example/p{i}",
                    )
                    for i, text in enumerate(texts)
                ],
            )
        ]
        return r

    def test_options_with_the_same_words_are_rejected(self):
        for texts in [
            ("has", "has"),
            ("has", "hath", "has"),
            ("has", "hath", "hath"),
            # Canonically equivalent: the same words in another mark order.
            ("has", "hat\u00e9", "hate\u0301"),
        ]:
            with self.subTest(texts=texts):
                r = self.variants(*texts)
                with self.assertRaisesRegex(ValueError, "must differ in their words"):
                    prepare_unit(r["units"][0], r)

    def test_words_compare_under_canonical_equivalence(self):
        # Dagesh before qamats and qamats before dagesh are the same word.
        self.assertEqual(
            same_words("\u05d1\u05bc\u05b8 x"), same_words("\u05d1\u05b8\u05bc  x")
        )
        self.assertNotEqual(same_words("\u05d1\u05b8"), same_words("\u05d1\u05b7"))

    def test_options_that_differ_are_kept(self):
        r = self.variants("has", "hath")
        unit = prepare_unit(r["units"][0], r)
        self.assertEqual(
            [
                v["text"]
                for v in unit["languages"]["en"][0]["fragments"][0]["alternatives"][0][
                    "readings"
                ]
            ],
            ["has", "hath"],
        )


class EnlargedOptionTest(unittest.TestCase):
    """A printing's own large letters belong to its option."""

    def test_an_option_prints_its_large_letters(self):
        r, _ = fixture()
        r["wording_variants"] = [
            dict(
                id="word",
                host="old",
                lang="en",
                identity=P + "/part",
                printed="has",
                readings=[
                    dict(
                        text="has",
                        corresp="urn:x-opensiddur:condition:prayer:example/p0",
                        enlarged_letters=["h"],
                    ),
                    dict(
                        text="hath",
                        corresp="urn:x-opensiddur:condition:prayer:example/p1",
                    ),
                ],
            )
        ]
        root = unit_document(prepare_unit(r["units"][0], r), "en")
        J = "{http://jewishliturgy.org/ns/jlptei/2}"
        options = list(root.iter(J + "option"))
        self.assertEqual(
            [
                [(c.text, c.get("rend")) for c in o.iter(f"{{{NS['t']}}}c")]
                for o in options
            ],
            [[("h", "large")], []],
        )
        self.assertEqual("".join(options[0].itertext()), "has")

    def test_each_large_letter_is_one_printed_character(self):
        r, _ = fixture()
        r["wording_variants"] = [
            dict(
                id="word",
                host="old",
                lang="en",
                identity=P + "/part",
                printed="has",
                readings=[
                    dict(
                        text="has",
                        corresp="urn:x-opensiddur:condition:prayer:example/p0",
                        enlarged_letters=["x"],
                    ),
                    dict(
                        text="hath",
                        corresp="urn:x-opensiddur:condition:prayer:example/p1",
                    ),
                ],
            )
        ]
        with self.assertRaisesRegex(ValueError, "one source character"):
            unit_document(prepare_unit(r["units"][0], r), "en")


class EnlargedOptionOverlapTest(unittest.TestCase):
    def test_large_letters_do_not_hide_other_readings_of_the_words(self):
        r, _ = fixture()
        r["wording_variants"] = [
            dict(
                id="word",
                host="old",
                lang="en",
                identity=P + "/part",
                printed="has",
                readings=[
                    dict(
                        text="has",
                        corresp="urn:x-opensiddur:condition:prayer:example/p0",
                        enlarged_letters=["h"],
                        abbreviations=[dict(abbr="as", expan="ASX")],
                    ),
                    dict(
                        text="hath",
                        corresp="urn:x-opensiddur:condition:prayer:example/p1",
                    ),
                ],
            )
        ]
        with self.assertRaisesRegex(ValueError, "large letters cannot be combined"):
            unit_document(prepare_unit(r["units"][0], r), "en")
