"""Documentary alignment retains parts and roles inside a complete paired row."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.exporter.cache import XMLCache
from opensiddur.exporter.external_compiler import ExternalCompilerProcessor
from opensiddur.exporter.linear import LinearData
from opensiddur.exporter.refdb import ReferenceDatabase
from opensiddur.exporter.urn import UrnResolver
from opensiddur.importer.marmorstein_yom_kippur_day import PROJECTS, ROOT_URN
from opensiddur.importer.marmorstein_yom_kippur_day.documentary_rows import (
    documentary_rows,
)
from opensiddur.importer.marmorstein_yom_kippur_day.musaf_continuation import (
    documentary_views,
    service_document,
    source_witness,
)
from opensiddur.importer.marmorstein_yom_kippur_day.shacharit_close import NS, T
from opensiddur.importer.util.validation import validate


class TestDocumentaryRows(unittest.TestCase):
    def fixture(self):
        unit = {
            "stem": "prayer",
            "urn": "urn:x-opensiddur:text:prayer:synthetic",
            "languages": {},
        }
        sources, parts = {}, []
        for lang, words in {"he": ["one", "two"], "en": ["translation"]}.items():
            segments = []
            root = etree.fromstring(
                f'<TEI xmlns="{T[1:-1]}" xml:lang="{lang}"><teiHeader><fileDesc><publicationStmt><idno type="urn">original</idno></publicationStmt></fileDesc></teiHeader><standOff type="notes"><note target="#anchor"><p>variant</p></note></standOff><text><body><div corresp="{unit["urn"]}"><div><p/></div></div></body></text></TEI>'
            )
            paragraph = root.find(
                T + "text/" + T + "body/" + T + "div/" + T + "div/" + T + "p"
            )
            for number, word in enumerate(words):
                target = unit["urn"] + f"/{lang}/part_{number}"
                etree.SubElement(
                    paragraph, T + "milestone", unit="prayer-part", corresp=target
                )
                etree.SubElement(paragraph, T + "pb", facs="https://example.org/page/1")
                etree.SubElement(paragraph, T + "seg", source=unit["urn"]).text = word
                segments.append({"paragraph": 1, "corresp": target})
                parts.append(
                    {
                        "target": target,
                        "witnesses": [lang],
                        "role": "urn:x-opensiddur:instruction:role/reader",
                    }
                )
            etree.SubElement(
                paragraph,
                T + "anchor",
                attrib={"{http://www.w3.org/XML/1998/namespace}id": "anchor"},
            )
            unit["languages"][lang] = segments
            sources[(lang, "prayer")] = root
        recipe = {
            "units": [unit],
            "order": [
                {
                    "key": "prayer",
                    "ranges": [
                        {
                            "target": parts[0]["target"],
                            "witnesses": ["he", "en"],
                            "parts": parts,
                        }
                    ],
                }
            ],
        }
        return recipe, sources

    def half_fixture(self):
        context = ROOT_URN + "/synthetic_documentary_halves"
        verse = "urn:x-opensiddur:text:bible:exodus/15/16"
        segments, order = [], []
        for number, suffix in enumerate(("a", "b"), 1):
            part = context + "/en/part_" + str(number)
            segments.append(
                {
                    "paragraph": number,
                    "documentary_row": number,
                    "corresp": part,
                    "reference_unit": "prayer-part",
                    "source": context,
                    "fragments": [
                        {
                            "scan": "s" + str(number),
                            "printed_page": str(number),
                            "text": "Before"
                            + suffix
                            + " Quote"
                            + suffix
                            + " After"
                            + suffix,
                            "quotations": [
                                {
                                    "text": "Quote" + suffix,
                                    "source_reference": verse,
                                    "source_reference_corresp": verse + "/" + suffix,
                                    "chapter_corresp": part + "/quotation/chapter",
                                }
                            ],
                            "acrostic_spans": [{"kind": "acrostic", "printed": "Q"}],
                        }
                    ],
                }
            )
            order.append(
                {
                    "key": "halves",
                    "witnesses": ["en"],
                    "ranges": [
                        {
                            "target": part,
                            "witnesses": ["en"],
                            "parts": [{"target": part, "witnesses": ["en"]}],
                        }
                    ],
                }
            )
        unit = {
            "stem": "halves",
            "urn": context,
            "publication_context": context,
            "map_root": False,
            "title": {"en": "Halves"},
            "documentary_mixed_rows": True,
            "languages": {"en": segments},
            "citations": {
                "en": [
                    {
                        "scan": "s1",
                        "target": segments[0]["corresp"],
                        "text": "Source annotation",
                        "language": "en",
                        "note_type": "commentary",
                    }
                ]
            },
        }
        recipe = {"title": {"en": "Fixture"}, "units": [unit], "order": order}
        source = source_witness(unit, "en")
        return recipe, {("en", "halves"): source}, verse

    def test_exact_halves_survive_actual_source_views_rows_and_private_compilation(
        self,
    ):
        recipe, sources, verse = self.half_fixture()
        before = {key: etree.tostring(root) for key, root in sources.items()}
        self.assertFalse(
            sources[("en", "halves")].xpath(
                "//tei:milestone[@unit='chapter' or @unit='verse'][@n]", namespaces=NS
            )
        )
        views_recipe, views = documentary_views(recipe, sources)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            docs, derived, row_order, _ = documentary_rows(
                views_recipe,
                views,
                directory,
                service_urn=ROOT_URN + "/synthetic_half_service",
            )
            row = derived[("en", "halves_service_rows")]
            half_markers = row.xpath(
                "//tei:milestone[@unit='half-verse'][@corresp]", namespaces=NS
            )
            self.assertEqual(len(half_markers), 2)
            local_halves = [m.get("corresp") for m in half_markers]
            self.assertTrue(local_halves[0].endswith("/a"))
            self.assertTrue(local_halves[1].endswith("/b"))
            self.assertNotEqual(
                local_halves[0].rsplit("/", 1)[0], local_halves[1].rsplit("/", 1)[0]
            )
            self.assertTrue(
                all(
                    identity.startswith(
                        ROOT_URN + "/synthetic_half_service/rows/halves/en/quotation_"
                    )
                    for identity in local_halves
                )
            )
            self.assertEqual(
                row.xpath("//tei:seg[@type='quotation']/@source", namespaces=NS),
                [verse + "/a", verse + "/b"],
            )
            self.assertEqual(
                row.xpath("//tei:seg[@type='quotation']//tei:pb/@facs", namespaces=NS),
                sources[("en", "halves")].xpath(
                    "//tei:seg[@type='quotation']//tei:pb/@facs", namespaces=NS
                ),
            )
            self.assertIn("Source annotation", "".join(row.itertext()))
            self.assertFalse(row.xpath("//*[@corresp=$verse]", verse=verse))
            self.assertFalse(
                row.xpath(
                    "//tei:milestone[@unit='chapter' or @unit='verse'][@n]",
                    namespaces=NS,
                )
            )
            service = service_document(
                row_order, "en", service_urn=ROOT_URN + "/synthetic_half_service"
            )
            # Exercise the actual RNG plus compiled Schematron, not just a
            # resolver: half-verse @n is a required semantic discriminator.
            for label, tree in (
                ("pure", sources[("en", "halves")]),
                ("derived", row),
                ("service", service),
            ):
                valid, errors = validate(etree.tostring(tree, encoding="unicode"))
                self.assertTrue(valid, (label, errors))
                self.assertEqual(
                    tree.xpath(
                        "//tei:milestone[@unit='half-verse'][@corresp]/@n",
                        namespaces=NS,
                    ),
                    ["a", "b"] if label != "service" else [],
                )
            project = PROJECTS["en"]
            docs += [
                (directory / project / "halves.xml", sources[("en", "halves")]),
                (directory / project / "service.xml", service),
            ]
            with ReferenceDatabase(directory / "private.sqlite") as database:
                for path, tree in docs:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(etree.tostring(tree))
                    database.index_file(path, path.parent.name, path.name)
                resolver = UrnResolver(database)
                self.assertEqual(resolver.resolve(verse + "@" + project), [])
                for i, suffix in enumerate(("a", "b")):
                    pure = resolver.resolve(verse + "/" + suffix + "@" + project)
                    self.assertEqual(len(pure), 1)
                    self.assertEqual(pure[0].file_name, "halves.xml")
                    row_target = row_order["order"][i]["ranges"][0]["target"]
                    for target, expected in (
                        (verse + "/" + suffix, "Quote" + suffix),
                        (
                            recipe["units"][0]["languages"]["en"][i]["corresp"],
                            "Before" + suffix + " Quote" + suffix + " After" + suffix,
                        ),
                        (local_halves[i], "Quote" + suffix),
                        (
                            row_target,
                            "Before" + suffix + " Quote" + suffix + " After" + suffix,
                        ),
                    ):
                        [mapping] = resolver.resolve(target + "@" + project)
                        state = LinearData(
                            xml_cache=XMLCache(directory),
                            project_priority=[project],
                            annotation_projects=[],
                        )
                        nodes = ExternalCompilerProcessor(
                            project,
                            mapping.file_name,
                            mapping.element_path,
                            mapping.end_element_path or mapping.element_path,
                            include_tail_after_end=mapping.end_includes_tail,
                            linear_data=state,
                            reference_database=database,
                        ).process()
                        output = etree.Element("output")
                        output.extend(nodes)
                        text = " ".join(
                            "".join(
                                output.xpath(
                                    ".//text()[not(ancestor::tei:note)]", namespaces=NS
                                )
                            ).split()
                        )
                        self.assertEqual(text, expected)
                        self.assertEqual(
                            len(
                                output.xpath(
                                    ".//tei:seg[@type='acrostic']", namespaces=NS
                                )
                            ),
                            1,
                        )
                        self.assertTrue(output.xpath(".//tei:pb[@facs]", namespaces=NS))
            self.assertEqual(
                before, {key: etree.tostring(root) for key, root in sources.items()}
            )

    def test_existing_qualified_half_parent_keeps_its_ordinary_context_mapping(self):
        recipe, sources, _ = self.half_fixture()
        views_recipe, views = documentary_views(recipe, sources)
        root = deepcopy(views[("en", "halves")])
        for number, quote in enumerate(
            root.xpath("//tei:seg[@type='quotation']", namespaces=NS), 1
        ):
            parent = ROOT_URN + "/synthetic_legacy/verse_" + str(number)
            quote.xpath("./tei:milestone[@unit='verse'][@corresp]", namespaces=NS)[
                0
            ].set("corresp", parent)
            marker = quote.xpath(
                "./tei:milestone[@unit='half-verse'][@corresp]", namespaces=NS
            )[0]
            marker.set(
                "corresp",
                parent
                + "/"
                + (marker.get("n") or marker.get("corresp").rsplit("/", 1)[-1]),
            )
        views[("en", "halves")] = root
        _, derived, _, _ = documentary_rows(
            views_recipe,
            views,
            Path("/synthetic"),
            service_urn=ROOT_URN + "/synthetic_half_service",
        )
        rendered = derived[("en", "halves_service_rows")]
        for quote in rendered.xpath("//tei:seg[@type='quotation']", namespaces=NS):
            parent = quote.xpath(
                "./tei:milestone[@unit='verse'][@corresp]/@corresp", namespaces=NS
            )[0]
            half = quote.xpath(
                "./tei:milestone[@unit='half-verse'][@corresp]", namespaces=NS
            )[0]
            self.assertEqual(
                half.get("corresp"),
                parent
                + "/"
                + (half.get("n") or half.get("corresp").rsplit("/", 1)[-1]),
            )
            self.assertEqual(
                len(
                    quote.xpath(
                        "./tei:milestone[@unit='verse'][@corresp]", namespaces=NS
                    )
                ),
                1,
            )

    def test_exact_half_cannot_reuse_a_closed_earlier_qualified_verse(self):
        for second_parent in ("missing", "closed", "wrong", "anonymous", "qualified"):
            with self.subTest(second_parent=second_parent):
                recipe, sources, verse = self.half_fixture()
                views_recipe, views = documentary_views(recipe, sources)
                source = deepcopy(views[("en", "halves")])
                first, second = source.xpath(
                    "//tei:seg[@type='quotation']", namespaces=NS
                )
                first.xpath("./tei:milestone[@unit='verse'][@corresp]", namespaces=NS)[
                    0
                ].set("corresp", verse)
                opener = second.xpath(
                    "./tei:milestone[@unit='verse'][@corresp]", namespaces=NS
                )[0]
                if second_parent == "missing":
                    second.remove(opener)
                elif second_parent == "closed":
                    opener.addnext(etree.Element(T + "milestone", unit="verse"))
                elif second_parent == "wrong":
                    opener.set("corresp", ROOT_URN + "/wrong_parent")
                    opener.set("source", "urn:x-opensiddur:text:bible:exodus/15/99")
                elif second_parent == "anonymous":
                    opener.attrib.pop("corresp")
                    opener.set("n", "16")
                elif second_parent == "qualified":
                    opener.set("corresp", verse)
                views[("en", "halves")] = source
                args = (views_recipe, views, Path("/synthetic"))
                if second_parent in ("missing", "closed", "wrong"):
                    with self.assertRaisesRegex(ValueError, "verse opener"):
                        documentary_rows(
                            *args, service_urn=ROOT_URN + "/synthetic_half_service"
                        )
                else:
                    _, derived, _, _ = documentary_rows(
                        *args, service_urn=ROOT_URN + "/synthetic_half_service"
                    )
                    halves = derived[("en", "halves_service_rows")].xpath(
                        "//tei:milestone[@unit='half-verse'][@corresp]/@corresp",
                        namespaces=NS,
                    )
                    self.assertEqual(len(halves), 2)
                    self.assertNotEqual(
                        halves[0].rsplit("/", 1)[0], halves[1].rsplit("/", 1)[0]
                    )

    def test_exact_documentary_half_rejects_missing_or_ambiguous_anonymous_parent(self):
        for broken in (
            "missing_first",
            "missing_second",
            "ambiguous",
            "wrong_number",
            "closed",
        ):
            with self.subTest(broken=broken):
                recipe, sources, _ = self.half_fixture()
                views_recipe, views = documentary_views(recipe, sources)
                source = deepcopy(views[("en", "halves")])
                quote = source.xpath("//tei:seg[@type='quotation']", namespaces=NS)[
                    1 if broken == "missing_second" else 0
                ]
                marker = quote.xpath(
                    "./tei:milestone[@unit='verse'][@corresp]", namespaces=NS
                )[0]
                if broken.startswith("missing"):
                    quote.remove(marker)
                elif broken == "ambiguous":
                    marker.addnext(deepcopy(marker))
                elif broken == "closed":
                    marker.addnext(etree.Element(T + "milestone", unit="verse"))
                else:
                    marker.set("n", "99")
                views[("en", "halves")] = source
                with self.assertRaisesRegex(ValueError, "verse"):
                    documentary_rows(
                        views_recipe,
                        views,
                        Path("/synthetic"),
                        service_urn=ROOT_URN + "/synthetic_half_service",
                    )

    def test_complete_parallel_row_keeps_words_anchors_and_sources_without_role_analysis(
        self,
    ):
        recipe, sources = self.fixture()
        before = {key: etree.tostring(root) for key, root in sources.items()}
        docs, derived, service, records = documentary_rows(
            recipe,
            sources,
            Path("/synthetic"),
            service_urn="urn:x-opensiddur:text:siddur:synthetic",
        )
        self.assertEqual(2, len(docs))
        self.assertEqual(
            before, {key: etree.tostring(root) for key, root in sources.items()}
        )
        target = service["order"][0]["ranges"][0]["target"]
        self.assertEqual(
            [{"target": target, "witnesses": ["he", "en"]}],
            service["order"][0]["ranges"][0]["parts"],
        )
        for lang, expected in [("he", ["one", "two"]), ("en", ["translation"])]:
            root = derived[(lang, "prayer_service_rows")]
            self.assertEqual(expected, root.xpath("//tei:seg/text()", namespaces=NS))
            self.assertEqual(
                [target],
                root.xpath(
                    "//tei:div[@corresp=$target]/@corresp", namespaces=NS, target=target
                ),
            )
            self.assertEqual(
                len(expected),
                len(root.xpath("//tei:seg[@source]", namespaces=NS)),
            )
            self.assertFalse(root.xpath("//*[@ana]"))
            self.assertEqual(
                ["#documentary_row_anchor"],
                root.xpath("//tei:note/@target", namespaces=NS),
            )
            self.assertEqual(
                ["documentary_row_anchor"],
                root.xpath("//tei:anchor/@xml:id", namespaces=NS),
            )
            self.assertNotIn(recipe["units"][0]["urn"], root.xpath("//@corresp"))
        self.assertEqual([2, 1], [len(record["members"]) for record in records])

    def test_reprise_points_to_the_displayed_row_and_keeps_literal_direction(self):
        recipe, sources = self.fixture()
        part = recipe["order"][0]["ranges"][0]["parts"][0]
        part["instructions"] = [
            {
                "text": "Repeat here",
                "language": "en",
                "witnesses": ["he"],
                "reference": part["target"],
            }
        ]
        _, derived, service, _ = documentary_rows(
            recipe,
            sources,
            Path("/synthetic"),
            service_urn="urn:x-opensiddur:text:siddur:synthetic",
        )
        refs = derived[("he", "prayer_service_rows")].xpath("//tei:ref", namespaces=NS)
        self.assertEqual("Repeat here", refs[0].text)
        self.assertTrue(
            refs[0]
            .get("target")
            .startswith(service["order"][0]["ranges"][0]["target"] + "@")
        )

    def test_rejects_a_row_that_skips_another_paragraph(self):
        recipe, sources = self.fixture()
        recipe["units"][0]["languages"]["he"][1]["paragraph"] = 2
        with self.assertRaisesRegex(ValueError, "complete source row"):
            documentary_rows(
                recipe,
                sources,
                Path("/synthetic"),
                service_urn="urn:x-opensiddur:text:siddur:synthetic",
            )

    def test_rejects_conflicting_roles_for_a_repeated_occurrence(self):
        recipe, sources = self.fixture()
        second = deepcopy(recipe["order"][0])
        second["ranges"][0]["parts"][0]["role"] = "other"
        recipe["order"].append(second)
        with self.assertRaisesRegex(ValueError, "separate occurrences"):
            documentary_rows(
                recipe,
                sources,
                Path("/synthetic"),
                service_urn="urn:x-opensiddur:text:siddur:synthetic",
            )

    def test_rejects_reversed_duplicated_or_missing_parts(self):
        for change in ("reverse", "duplicate", "missing"):
            with self.subTest(change=change):
                recipe, sources = self.fixture()
                parts = recipe["order"][0]["ranges"][0]["parts"]
                if change == "reverse":
                    parts[0], parts[1] = parts[1], parts[0]
                elif change == "duplicate":
                    parts.insert(0, deepcopy(parts[0]))
                else:
                    parts.pop(0)
                with self.assertRaisesRegex(ValueError, "every source part in order"):
                    documentary_rows(
                        recipe,
                        sources,
                        Path("/synthetic"),
                        service_urn="urn:x-opensiddur:text:siddur:synthetic",
                    )
