"""Structural spelling changes preserve source words and authenticated history."""

import hashlib
import unittest

from lxml import etree

from opensiddur.importer.scan.amendments import (
    amend_structural_references,
    remap_text_references,
)

T = "{http://www.tei-c.org/ns/1.0}"
OLD = "urn:x-opensiddur:text:siddur:example/maariv"
NEW = "urn:x-opensiddur:text:siddur:example/arvit"


def digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class StructuralAmendmentTests(unittest.TestCase):
    def fixture(self):
        root = etree.fromstring(
            f'<TEI xmlns="{T[1:-1]}"><teiHeader><publicationStmt>'
            f'<idno type="urn">{OLD}@edition</idno></publicationStmt></teiHeader>'
            f'<text><body><div corresp="{OLD}/unit" n="{OLD}" '
            f'facs="https://example.test/{OLD}"><p>Printed {OLD}'
            f'<ptr target="{OLD}/part@edition#anchor" '
            f'ana="{OLD.replace(":text:", ":condition:")}/option"/>'
            "</p></div></body></text></TEI>".encode()
        )
        after = etree.fromstring(etree.tostring(root))
        after.find(".//" + T + "idno").text = NEW + "@edition"
        after.find(".//" + T + "div").set("corresp", NEW + "/unit")
        after.find(".//" + T + "ptr").set("target", NEW + "/part@edition#anchor")
        return root, {
            "path": "one",
            "before_c14n_sha256": digest(root),
            "after_c14n_sha256": digest(after),
            "mappings": {OLD: NEW},
            "changed_fields": 3,
        }

    def test_structural_namespace_and_condition_policy_require_explicit_opt_in(self):
        root, _ = self.fixture()
        before = etree.tostring(root)
        for kwargs in ({}, {"namespaces": ("siddur",)}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                remap_text_references(root, {OLD: NEW}, **kwargs)
            self.assertEqual(etree.tostring(root), before)

    def test_only_reviewed_metadata_changes_and_inverse_is_exact(self):
        root, record = self.fixture()
        before = etree.tostring(root, method="c14n")
        words = "".join(root.find(".//" + T + "body").itertext())
        self.assertEqual(amend_structural_references([("one", root)], [record]), 3)
        self.assertEqual(digest(root), record["after_c14n_sha256"])
        self.assertEqual("".join(root.find(".//" + T + "body").itertext()), words)
        div, ptr = root.find(".//" + T + "div"), root.find(".//" + T + "ptr")
        self.assertEqual(div.get("n"), OLD)
        self.assertEqual(div.get("facs"), "https://example.test/" + OLD)
        self.assertEqual(
            ptr.get("ana"), OLD.replace(":text:", ":condition:") + "/option"
        )
        inverse = {
            **record,
            "before_c14n_sha256": record["after_c14n_sha256"],
            "after_c14n_sha256": record["before_c14n_sha256"],
            "mappings": {NEW: OLD},
        }
        self.assertEqual(amend_structural_references([("one", root)], [inverse]), 3)
        self.assertEqual(etree.tostring(root, method="c14n"), before)

    def test_stale_counts_results_or_rules_reject_without_mutation(self):
        for failure in ("preimage", "postimage", "count", "boolean", "namespace"):
            with self.subTest(failure=failure):
                root, record = self.fixture()
                before = etree.tostring(root)
                if failure == "preimage":
                    record["before_c14n_sha256"] = "stale"
                elif failure == "postimage":
                    record["after_c14n_sha256"] = "stale"
                elif failure == "count":
                    record["changed_fields"] = 2
                elif failure == "boolean":
                    record["changed_fields"] = True
                else:
                    record["mappings"] = {OLD: "urn:x-opensiddur:text:prayer:example"}
                with self.assertRaises(ValueError):
                    amend_structural_references([("one", root)], [record])
                self.assertEqual(etree.tostring(root), before)

    def test_later_stale_document_does_not_apply_first_document(self):
        first, record = self.fixture()
        second, later = self.fixture()
        later.update(path="two", before_c14n_sha256="stale")
        before = [etree.tostring(root) for root in (first, second)]
        with self.assertRaises(ValueError):
            amend_structural_references(
                [("one", first), ("two", second)], [record, later]
            )
        self.assertEqual([etree.tostring(r) for r in (first, second)], before)

    def test_body_publication_lookalike_is_source_text(self):
        root, record = self.fixture()
        etree.SubElement(root.find(".//" + T + "p"), T + "idno", type="urn").text = OLD
        record["before_c14n_sha256"] = digest(root)
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "literal text"):
            amend_structural_references([("one", root)], [record])
        self.assertEqual(etree.tostring(root), before)

    def test_duplicate_or_subtree_inputs_are_not_whole_document_transactions(self):
        root, record = self.fixture()
        with self.assertRaises(ValueError):
            amend_structural_references([("one", root), ("two", root)], [record])
        etree.SubElement(etree.Element("container"), "unrelated").append(root)
        with self.assertRaises(ValueError):
            amend_structural_references([("one", root)], [record])
