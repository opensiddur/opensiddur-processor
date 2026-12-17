"""Final source amendments fail atomically on stale or unsafe evidence."""

import hashlib
import unittest

from lxml import etree

from opensiddur.importer.scan.amendments import amend_identity_sources
from opensiddur.importer.scan.authoring import TEI
from opensiddur.tests.importer.scan.metadata_fixtures import metadata_binding


class AmendmentTests(unittest.TestCase):
    source = "urn:x-opensiddur:text:prayer:example"

    def document(self, words="Words", source=None, kind="prayer"):
        return etree.fromstring(
            f'<TEI xmlns="{TEI}"><text><body><p><seg type="{kind}" source="{source or self.source}">{words}</seg></p></body></text></TEI>'
        )

    def record(self, path, root):
        node = root.find(f".//{{{TEI}}}seg")
        return {
            "path": path,
            "bindings": [
                {
                    "source": self.source,
                    **metadata_binding(root, list(root.iter()).index(node)),
                }
            ],
        }

    def test_selected_source_removed_but_words_and_other_document_untouched(self):
        root, other = self.document(), self.document("Other")
        untouched = etree.tostring(other)
        record = self.record("a", root)
        self.assertEqual(
            amend_identity_sources([("a", root), ("b", other)], [record]), 1
        )
        self.assertEqual("".join(root.itertext()), "Words")
        self.assertFalse(root.xpath("//*[@source]"))
        self.assertEqual(etree.tostring(other), untouched)

    def test_changed_words_and_stale_receipts_do_not_block_source_decision(self):
        root = self.document()
        record = self.record("a", root)
        record.update(before_c14n_sha256="stale", after_c14n_sha256="wrong")
        root.find(f".//{{{TEI}}}seg").text = "Current corrected words"
        self.assertEqual(amend_identity_sources([("a", root)], [record]), 1)
        self.assertEqual("".join(root.itertext()), "Current corrected words")

    def test_protected_later_source_rejects_all_documents(self):
        a, b = self.document(), self.document(kind="quotation")
        records = [self.record("a", a), self.record("b", b)]
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            amend_identity_sources([("a", a), ("b", b)], records)
        self.assertTrue(a.xpath("//*[@source]"))

    def test_missing_duplicate_ambiguous_and_wrong_source_bindings_fail_atomically(
        self,
    ):
        root = self.document()
        record = self.record("a", root)
        for documents, records in [
            ([], [record]),
            ([("a", root), ("b", root)], [record]),
            ([("a", root)], [record, record]),
            (
                [("a", root)],
                [
                    {
                        **record,
                        "bindings": [
                            {
                                "xpath": "/tei:TEI/tei:text/tei:body//tei:missing",
                                "source": self.source,
                            }
                        ],
                    }
                ],
            ),
            (
                [("a", root)],
                [
                    {
                        **record,
                        "bindings": [
                            {**record["bindings"][0], "source": self.source + "/wrong"}
                        ],
                    }
                ],
            ),
        ]:
            with self.subTest(records=records), self.assertRaises(ValueError):
                amend_identity_sources(documents, records)
            self.assertTrue(root.xpath("//*[@source]"))

    def test_ordinal_only_binding_is_not_a_semantic_selector(self):
        root = self.document()
        with self.assertRaisesRegex(ValueError, "XPath"):
            amend_identity_sources(
                [("a", root)],
                [{"path": "a", "bindings": [{"element": 4, "source": self.source}]}],
            )


class SpeakerCaptionAmendmentTests(unittest.TestCase):
    def fixture(self):
        root = etree.fromstring(
            b'<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><p>'
            b'<note type="instruction" corresp="urn:x-opensiddur:instruction:role/reader_and_congregation" facs="scan"><choice><abbr>R.</abbr><expan>Reader</expan></choice></note>'
            b" unchanged prayer words</p></body></text></TEI>"
        )
        note = root.find(".//{http://www.tei-c.org/ns/1.0}note")
        ordinal = list(root.iter()).index(note)
        record = {
            "path": "one",
            "before_c14n_sha256": hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest(),
            "bindings": [
                {
                    "element": ordinal,
                    **metadata_binding(root, ordinal),
                    "attribute": "corresp",
                    "before": note.get("corresp"),
                    "after": "urn:x-opensiddur:instruction:role/reader",
                },
                {
                    "element": ordinal,
                    **metadata_binding(root, ordinal),
                    "attribute": "type",
                    "before": "instruction",
                    "after": "description",
                },
            ],
        }
        probe = etree.fromstring(etree.tostring(root))
        selected = list(probe.iter())[ordinal]
        for binding in record["bindings"]:
            selected.set(binding["attribute"], binding["after"])
        record["after_c14n_sha256"] = hashlib.sha256(
            etree.tostring(probe, method="c14n")
        ).hexdigest()
        return root, record

    def test_caption_remains_reusable_and_words_choices_facs_unchanged(self):
        from opensiddur.importer.scan.amendments import amend_caption_attributes

        root, record = self.fixture()
        before = etree.tostring(root)
        self.assertEqual(amend_caption_attributes([("one", root)], [record]), 2)
        note = root.find(".//{http://www.tei-c.org/ns/1.0}note")
        self.assertEqual(
            note.get("corresp"), "urn:x-opensiddur:instruction:role/reader"
        )
        self.assertEqual(note.get("type"), "description")
        note.set("corresp", record["bindings"][0]["before"])
        note.set("type", "instruction")
        self.assertEqual(etree.tostring(root), before)

    def test_reusable_composite_role_keeps_its_delivery_meaning(self):
        from opensiddur.importer.scan.amendments import amend_caption_attributes

        root, record = self.fixture()
        record["bindings"][0]["after"] = (
            "urn:x-opensiddur:instruction:role/reader/aloud"
        )
        probe = etree.fromstring(etree.tostring(root))
        note = list(probe.iter())[record["bindings"][0]["element"]]
        note.set("corresp", record["bindings"][0]["after"])
        note.set("type", "description")
        record["after_c14n_sha256"] = hashlib.sha256(
            etree.tostring(probe, method="c14n")
        ).hexdigest()
        self.assertEqual(amend_caption_attributes([("one", root)], [record]), 2)
        self.assertEqual(
            root.find(".//{http://www.tei-c.org/ns/1.0}note").get("corresp"),
            record["bindings"][0]["after"],
        )

    def test_wrong_late_semantic_binding_rejects_atomically(self):
        from opensiddur.importer.scan.amendments import amend_caption_attributes

        for kind in (
            "caption",
            "xpath",
            "stale_attribute",
            "removal",
            "spoken_words",
            "duplicate",
        ):
            root, record = self.fixture()
            before = etree.tostring(root)
            if kind == "caption":
                record["bindings"][1]["caption"] = "congregation"
            elif kind == "xpath":
                record["bindings"][1]["xpath"] += "/tei:missing"
            elif kind == "stale_attribute":
                record["bindings"][1]["before"] = "description"
            elif kind == "removal":
                record["bindings"][0]["after"] = None
            elif kind == "spoken_words":
                record["bindings"][0]["xpath"] = "/tei:TEI/tei:text/tei:body/tei:p"
            else:
                record["bindings"] *= 2
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                amend_caption_attributes([("one", root)], [record])
            self.assertEqual(etree.tostring(root), before)

    def test_block_or_active_transclusion_is_not_a_pure_speaker_caption(self):
        from opensiddur.importer.scan.amendments import amend_caption_attributes

        for tag in (
            "{http://www.tei-c.org/ns/1.0}p",
            "{http://jewishliturgy.org/ns/jlptei/2}transclude",
            "{http://jewishliturgy.org/ns/jlptei/2}conditional",
        ):
            root, record = self.fixture()
            note = root.find(".//{http://www.tei-c.org/ns/1.0}note")
            etree.SubElement(note, tag).text = "additional material"
            record["before_c14n_sha256"] = hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest()
            before = etree.tostring(root)
            with self.assertRaises(ValueError):
                amend_caption_attributes([("one", root)], [record])
            self.assertEqual(etree.tostring(root), before)


class ScriptureOwnershipAmendmentTests(unittest.TestCase):
    def fixture(self):
        uri = "urn:x-opensiddur:text:bible:psalms/1"
        root = etree.fromstring(
            f'<TEI xmlns="http://www.tei-c.org/ns/1.0" xmlns:j="http://jewishliturgy.org/ns/jlptei/2"><teiHeader><sourceDesc>Book credits</sourceDesc></teiHeader><text><body><div><p><milestone unit="chapter" source="{uri}"/><milestone unit="verse" corresp="{uri}/1"/><seg type="quotation" source="{uri}/1">First <j:divineName>Lord</j:divineName></seg><milestone unit="verse"/><milestone unit="chapter"/></p></div></body></text></TEI>'.encode()
        )
        nodes = list(root.iter())
        owner = root.find('.//{http://www.tei-c.org/ns/1.0}milestone[@unit="verse"]')
        guard = {
            "element": nodes.index(owner),
            **metadata_binding(root, nodes.index(owner)),
            "corresp": uri + "/1",
            "unit": "verse",
            "scope_text_sha256": hashlib.sha256(b"First Lord").hexdigest(),
        }
        bindings = []
        for node in root.xpath("//*[@source]"):
            bindings.append(
                {
                    "element": nodes.index(node),
                    **metadata_binding(root, nodes.index(node)),
                    "source": node.get("source"),
                    "type_before": node.get("type"),
                    "node_c14n_sha256": hashlib.sha256(
                        etree.tostring(node, method="c14n")
                    ).hexdigest(),
                    "owners": [dict(guard)],
                }
            )
        record = {
            "path": "one",
            "before_c14n_sha256": hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest(),
            "bindings": bindings,
        }
        probe = etree.fromstring(etree.tostring(root))
        for node in probe.xpath("//*[@source]"):
            del node.attrib["source"]
            if node.get("type") == "quotation":
                del node.attrib["type"]
        record["after_c14n_sha256"] = hashlib.sha256(
            etree.tostring(probe, method="c14n")
        ).hexdigest()
        return root, record

    def test_only_own_attributes_removed_existing_verse_and_words_stay(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        root, record = self.fixture()
        before = etree.tostring(root, method="c14n")
        words = "".join(root.itertext())
        refs = root.xpath("//@corresp")
        self.assertEqual(amend_scripture_ownership([("one", root)], [record]), 2)
        self.assertEqual("".join(root.itertext()), words)
        self.assertEqual(root.xpath("//@corresp"), refs)
        self.assertEqual(len(root.xpath('//*[local-name()="seg"]')), 1)
        self.assertFalse(root.xpath("//*[@source]"))
        self.assertFalse(root.xpath('//*[@type="quotation"]'))
        for binding in record["bindings"]:
            node = list(root.iter())[binding["element"]]
            node.set("source", binding["source"])
            if binding["type_before"] is not None:
                node.set("type", binding["type_before"])
        self.assertEqual(etree.tostring(root, method="c14n"), before)

    def test_exact_subverse_scope_cannot_cross_a_verse_endpoint(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        t = "{http://www.tei-c.org/ns/1.0}"
        for inside in (False, True):
            root, rec = self.fixture()
            boundaries = root.xpath("//*[local-name()='milestone' and @unit='verse']")
            opener, closer = boundaries[:2]
            part = "urn:x-opensiddur:text:bible:psalms/1/1/a"
            first = root.xpath("//*[@source and local-name()='seg']")[0]
            first.set("source", part)
            owner = etree.Element(t + "milestone", unit="half-verse", corresp=part)
            opener.addnext(owner)
            if inside:
                first.insert(0, closer)
                closer.tail = "Following verse words"
            nodes = list(root.iter())
            record = {
                "path": rec["path"],
                "bindings": [
                    {
                        **metadata_binding(root, nodes.index(first)),
                        "source": part,
                        "type_before": "quotation",
                        "owners": [
                            {
                                **metadata_binding(root, nodes.index(owner)),
                                "corresp": part,
                                "unit": "half-verse",
                            }
                        ],
                    }
                ],
            }
            if inside:
                with self.assertRaisesRegex(ValueError, "does not cover"):
                    amend_scripture_ownership([("one", root)], [record])
                self.assertEqual(first.get("source"), part)
            else:
                self.assertEqual(
                    amend_scripture_ownership([("one", root)], [record]), 1
                )
                self.assertIsNone(first.get("source"))
                self.assertEqual(owner.get("corresp"), part)

    def test_bad_semantic_ownership_rejects_every_input_unchanged(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        for kind in (
            "missing_owner",
            "wrong_uri",
            "wrong_selector",
            "wrong_type",
            "duplicate",
        ):
            root, record = self.fixture()
            before = etree.tostring(root)
            if kind == "missing_owner":
                record["bindings"][1]["owners"] = []
            elif kind == "wrong_uri":
                record["bindings"][1]["owners"][0]["corresp"] = (
                    "urn:x-opensiddur:text:bible:psalms/2/1"
                )
            elif kind == "wrong_selector":
                record["bindings"][1]["owners"][0]["xpath"] += "/tei:missing"
            elif kind == "wrong_type":
                record["bindings"][1]["type_before"] = "adaptation"
            else:
                record["bindings"] *= 2
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                amend_scripture_ownership([("one", root)], [record])
            self.assertEqual(etree.tostring(root), before)

    def test_genuine_quote_inside_prayer_remains_protected(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        root, record = self.fixture()
        root.find(".//{http://www.tei-c.org/ns/1.0}div").set(
            "corresp", "urn:x-opensiddur:text:prayer:example"
        )
        record["before_c14n_sha256"] = hashlib.sha256(
            etree.tostring(root, method="c14n")
        ).hexdigest()
        before = etree.tostring(root)
        with self.assertRaises(ValueError):
            amend_scripture_ownership([("one", root)], [record])
        self.assertEqual(etree.tostring(root), before)

    def test_small_nested_owner_cannot_authorize_unowned_words_around_it(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        uri = "urn:x-opensiddur:text:bible:psalms/1/1"
        root = etree.fromstring(
            f'<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div><p><seg type="quotation" source="{uri}">Unowned intro <seg corresp="{uri}">First</seg> unowned end</seg></p></div></body></text></TEI>'.encode()
        )
        node = root.find(".//{http://www.tei-c.org/ns/1.0}seg")
        owner = node[0]
        nodes = list(root.iter())
        before = etree.tostring(root)
        probe = etree.fromstring(before)
        selected = probe.find(".//{http://www.tei-c.org/ns/1.0}seg")
        del selected.attrib["source"]
        del selected.attrib["type"]
        record = {
            "path": "one",
            "before_c14n_sha256": hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest(),
            "after_c14n_sha256": hashlib.sha256(
                etree.tostring(probe, method="c14n")
            ).hexdigest(),
            "bindings": [
                {
                    "element": nodes.index(node),
                    **metadata_binding(root, nodes.index(node)),
                    "source": uri,
                    "type_before": "quotation",
                    "node_c14n_sha256": hashlib.sha256(
                        etree.tostring(node, method="c14n")
                    ).hexdigest(),
                    "owners": [
                        {
                            "element": nodes.index(owner),
                            **metadata_binding(root, nodes.index(owner)),
                            "corresp": uri,
                            "unit": "seg",
                            "scope_text_sha256": hashlib.sha256(b"First").hexdigest(),
                        }
                    ],
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "uncovered"):
            amend_scripture_ownership([("one", root)], [record])
        self.assertEqual(etree.tostring(root), before)

    def test_annotation_milestone_cannot_own_surrounding_recitation(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        for container, attributes in (
            ("note", {}),
            ("head", {}),
            ("seg", {"type": "adaptation"}),
        ):
            with self.subTest(container=container):
                root, record = self.fixture()
                t = "{http://www.tei-c.org/ns/1.0}"
                owner = root.find(".//" + t + 'milestone[@unit="verse"]')
                parent = owner.getparent()
                wrapper = etree.Element(t + container, **attributes)
                parent.replace(owner, wrapper)
                wrapper.append(owner)
                nodes = list(root.iter())
                record["before_c14n_sha256"] = hashlib.sha256(
                    etree.tostring(root, method="c14n")
                ).hexdigest()
                for binding, node in zip(
                    record["bindings"], root.xpath("//*[@source]")
                ):
                    binding["element"] = nodes.index(node)
                    binding["node_c14n_sha256"] = hashlib.sha256(
                        etree.tostring(node, method="c14n")
                    ).hexdigest()
                    binding["owners"][0]["element"] = nodes.index(owner)
                before = etree.tostring(root)
                with self.assertRaisesRegex(ValueError, "owner differs"):
                    amend_scripture_ownership([("one", root)], [record])
                self.assertEqual(etree.tostring(root), before)

    def test_symbolic_call_does_not_count_as_proven_literal_ownership(self):
        from opensiddur.importer.scan.amendments import amend_scripture_ownership

        root, record = self.fixture()
        seg = root.find(".//{http://www.tei-c.org/ns/1.0}seg")
        etree.SubElement(
            seg,
            "{http://jewishliturgy.org/ns/jlptei/2}transclude",
            target="urn:x-opensiddur:text:prayer:example",
        )
        record["before_c14n_sha256"] = hashlib.sha256(
            etree.tostring(root, method="c14n")
        ).hexdigest()
        for binding in record["bindings"]:
            node = list(root.iter())[binding["element"]]
            binding["node_c14n_sha256"] = hashlib.sha256(
                etree.tostring(node, method="c14n")
            ).hexdigest()
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "transcluded"):
            amend_scripture_ownership([("one", root)], [record])
        self.assertEqual(etree.tostring(root), before)
