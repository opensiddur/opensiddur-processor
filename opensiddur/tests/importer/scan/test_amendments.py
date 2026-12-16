"""Final source amendments fail atomically on stale or unsafe evidence."""

import hashlib
import unittest
from pathlib import Path

from lxml import etree

from opensiddur.importer.scan.amendments import amend_identity_sources
from opensiddur.importer.scan.authoring import TEI


class AmendmentTests(unittest.TestCase):
    source = "urn:x-opensiddur:text:prayer:example"

    def document(self, words="Words", source=None, kind="prayer"):
        return etree.fromstring(
            f'<TEI xmlns="{TEI}"><text><body><p><seg type="{kind}" '
            f'source="{source or self.source}">{words}</seg></p></body></text></TEI>'
        )

    def record(self, path, root):
        index = next(i for i, e in enumerate(root.iter()) if e.get("source"))
        return {
            "path": path,
            "before_c14n_sha256": hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest(),
            "bindings": [{"element": index, "source": self.source}],
        }

    def test_selected_source_removed_but_words_and_other_document_untouched(self):
        root, other = self.document(), self.document("Other")
        untouched = etree.tostring(other)
        record = self.record("project/a.xml", root)
        self.assertEqual(
            amend_identity_sources(
                [(Path("project/a.xml"), root), (Path("project/b.xml"), other)],
                [record],
            ),
            1,
        )
        self.assertEqual("".join(root.itertext()), "Words")
        self.assertFalse(root.xpath("//*[@source]"))
        self.assertEqual(etree.tostring(other), untouched)

    def test_changed_words_reject_all_documents_before_mutation(self):
        a, b = self.document(), self.document("Before")
        records = [self.record("a", a), self.record("b", b)]
        next(b.iter(f"{{{TEI}}}seg")).text = "After"
        before = [etree.tostring(a), etree.tostring(b)]
        with self.assertRaisesRegex(ValueError, "Stale"):
            amend_identity_sources([("a", a), ("b", b)], records)
        self.assertEqual([etree.tostring(a), etree.tostring(b)], before)

    def test_protected_later_source_rejects_all_documents(self):
        a, b = self.document(), self.document(kind="quotation")
        records = [self.record("a", a), self.record("b", b)]
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            amend_identity_sources([("a", a), ("b", b)], records)
        self.assertTrue(a.xpath("//*[@source]"))

    def test_missing_duplicate_and_invalid_bindings_fail(self):
        root = self.document()
        record = self.record("a", root)
        for documents, records, message in [
            ([], [record], "Missing"),
            ([("a", root), ("b", root)], [record], "Duplicate amendment root"),
            ([("a", root), ("a", root)], [record], "Duplicate amendment document"),
            ([("a", root)], [record, record], "Duplicate amendment record"),
        ]:
            with (
                self.subTest(message=message),
                self.assertRaisesRegex(ValueError, message),
            ):
                amend_identity_sources(documents, records)
        for index in [-1, 100, True]:
            with self.subTest(index=index):
                invalid = {
                    **record,
                    "bindings": [{"element": index, "source": self.source}],
                }
                with self.assertRaisesRegex(ValueError, "ordinal"):
                    amend_identity_sources([("a", root)], [invalid])
        bad = {
            **record,
            "bindings": [
                {
                    "element": record["bindings"][0]["element"],
                    "source": self.source + "/wrong",
                }
            ],
        }
        with self.assertRaisesRegex(ValueError, "stale"):
            amend_identity_sources([("a", root)], [bad])

    def test_restore_replays_association_metadata_and_rejects_other_changes(self):
        root = self.document()
        before = etree.tostring(root, method="c14n")
        record = self.record("a", root)
        amend_identity_sources([("a", root)], [record])
        record["after_c14n_sha256"] = hashlib.sha256(
            etree.tostring(root, method="c14n")
        ).hexdigest()
        self.assertEqual(
            amend_identity_sources([("a", root)], [record], restore=True), 1
        )
        self.assertEqual(etree.tostring(root, method="c14n"), before)
        self.assertEqual(amend_identity_sources([("a", root)], [record]), 1)
        next(root.iter(f"{{{TEI}}}seg")).text = "Unreviewed"
        with self.assertRaisesRegex(ValueError, "Stale"):
            amend_identity_sources([("a", root)], [record], restore=True)

    def test_wrong_expected_result_rejects_forward_and_restore_atomically(self):
        a, b = self.document(), self.document("Second")
        records = [self.record("a", a), self.record("b", b)]
        records[1]["after_c14n_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "reviewed result"):
            amend_identity_sources([("a", a), ("b", b)], records)
        self.assertTrue(a.xpath("//*[@source]"))
        records[1].pop("after_c14n_sha256")
        amend_identity_sources([("a", a), ("b", b)], records)
        for record, root in zip(records, [a, b]):
            record["after_c14n_sha256"] = hashlib.sha256(
                etree.tostring(root, method="c14n")
            ).hexdigest()
        records[1]["before_c14n_sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "Restoration differs"):
            amend_identity_sources([("a", a), ("b", b)], records, restore=True)
        self.assertFalse(a.xpath("//*[@source]"))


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
                    "attribute": "corresp",
                    "before": note.get("corresp"),
                    "after": "urn:x-opensiddur:instruction:role/reader",
                },
                {
                    "element": ordinal,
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

    def test_wrong_late_binding_or_postimage_rejects_atomically(self):
        from opensiddur.importer.scan.amendments import amend_caption_attributes

        for kind in (
            "preimage",
            "postimage",
            "stale_attribute",
            "removal",
            "spoken_words",
            "duplicate",
        ):
            with self.subTest(kind=kind):
                root, record = self.fixture()
                before = etree.tostring(root)
                if kind == "preimage":
                    record["before_c14n_sha256"] = "wrong"
                elif kind == "postimage":
                    record["after_c14n_sha256"] = "wrong"
                elif kind == "stale_attribute":
                    record["bindings"][1]["before"] = "description"
                elif kind == "removal":
                    record["bindings"][0]["after"] = None
                elif kind == "spoken_words":
                    record["bindings"][0]["element"] -= 1
                else:
                    record["bindings"].append(dict(record["bindings"][0]))
                with self.assertRaises(ValueError):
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
