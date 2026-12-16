"""Identity migrations change reference metadata, never historical wording."""

import hashlib
import unittest

from lxml import etree

from opensiddur.importer.scan.amendments import remap_text_references

OLD = "urn:x-opensiddur:text:poem:example"
NEW = "urn:x-opensiddur:text:prayer:amidah/example"
TEI = "http://www.tei-c.org/ns/1.0"


class ReferenceAmendmentTests(unittest.TestCase):
    def test_descendants_conditions_and_qualifiers_keep_exact_suffixes(self):
        root = etree.Element("span")
        root.set("corresp", OLD + "/part@witness#anchor  " + OLD + "_other")
        root.set("targetEnd", OLD + "/last")
        root.set("ana", OLD.replace(":text:", ":condition:") + "/recite")
        root.text = OLD  # A printed URI is still source text, not metadata.
        root.tail = " unaltered tail "
        root.set("n", OLD)
        root.set("facs", "https://archive.org/" + OLD)
        count = remap_text_references(root, {OLD: NEW})
        self.assertEqual(count, 3)
        self.assertEqual(
            root.get("corresp"), NEW + "/part@witness#anchor  " + OLD + "_other"
        )
        self.assertEqual(root.get("targetEnd"), NEW + "/last")
        self.assertEqual(
            root.get("ana"), NEW.replace(":text:", ":condition:") + "/recite"
        )
        self.assertEqual(root.text, OLD)
        self.assertEqual(root.tail, " unaltered tail ")
        self.assertEqual(root.get("n"), OLD)
        self.assertEqual(root.get("facs"), "https://archive.org/" + OLD)
        self.assertEqual(remap_text_references(root, {OLD: NEW}), 0)

    def test_reference_fields_and_publication_identity_only(self):
        root = etree.Element("root")
        for attribute in ("target", "source", "ref"):
            child = etree.SubElement(root, "span", **{attribute: OLD})
            child.text = "unchanged"
        publication = etree.SubElement(root, "{" + TEI + "}idno", type="urn")
        publication.text = OLD + "@edition"
        other = etree.SubElement(root, "{" + TEI + "}idno", type="other")
        other.text = OLD
        self.assertEqual(remap_text_references(root, {OLD: NEW}), 4)
        for child in list(root)[:3]:
            self.assertEqual(next(iter(child.attrib.values())), NEW)
            self.assertEqual(child.text, "unchanged")
        self.assertEqual(publication.text, NEW + "@edition")
        self.assertEqual(other.text, OLD)

    def test_invalid_rules_reject_before_mutation(self):
        for mappings in (
            {OLD: NEW, OLD + "/part": NEW + "/part"},
            {OLD: NEW, NEW: "urn:x-opensiddur:text:prayer:other"},
            {OLD: NEW + "@edition"},
            {OLD: "urn:x-opensiddur:text:bible:psalms/1"},
            {OLD: NEW, None: "urn:x-opensiddur:text:prayer:other"},
        ):
            with self.subTest(mappings=mappings):
                root = etree.Element("span", corresp=OLD)
                before = etree.tostring(root)
                with self.assertRaises(ValueError):
                    remap_text_references(root, mappings)
                self.assertEqual(etree.tostring(root), before)

    def test_historical_snapshot_remains_hash_verified_and_words_stay_distinct(self):
        from opensiddur.importer.marmorstein_yom_kippur_day.printed_reprises import (
            normalized_snapshot,
        )

        old = "urn:x-opensiddur:text:poem:or_olam_beotzar_chayyim"
        new = "urn:x-opensiddur:text:prayer:or_olam_beotzar_chayyim"
        raw = (
            f'<TEI xmlns="{TEI}"><text><body><p>Accepted words'
            f'<ptr target="{old}@edition"/></p></body></text></TEI>'
        ).encode()
        digest = hashlib.sha256(raw).hexdigest()
        expected = raw.replace(old.encode(), new.encode())
        self.assertEqual(normalized_snapshot(raw), normalized_snapshot(expected))
        self.assertNotEqual(
            normalized_snapshot(raw),
            normalized_snapshot(expected.replace(b"Accepted", b"Altered")),
        )
        self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)

    def test_malformed_later_rule_does_not_partially_apply_earlier_rule(self):
        for bad in (
            "urn:x-opensiddur:text:prayer",
            "urn:x-opensiddur:text:prayer:bad//part",
            "urn:x-opensiddur:text:prayer:Bad",
            "urn:x-opensiddur:text:prayer:bad path",
            "urn:x-opensiddur:text:prayer:bad@",
            "urn:x-opensiddur:text:prayer:bad#",
            None,
        ):
            with self.subTest(bad=bad):
                root = etree.Element("span", target=OLD)
                before = etree.tostring(root)
                with self.assertRaises(ValueError):
                    remap_text_references(
                        root, {OLD: NEW, "urn:x-opensiddur:text:poem:later": bad}
                    )
                self.assertEqual(etree.tostring(root), before)


if __name__ == "__main__":
    unittest.main()


class ExactReferenceAmendmentTests(unittest.TestCase):
    def test_only_explicit_units_qualifiers_and_fragments_are_mapped(self):
        old = "urn:x-opensiddur:text:poem:example"
        new = "urn:x-opensiddur:text:poem:common"
        root = etree.Element(
            "span",
            corresp=f"{old}@edition#point {old}/1 {old}/1@other {old}/14 {old}_variant/1 {old}/1/unknown",
        )
        root.text = old + "/1"
        self.assertEqual(
            remap_text_references(root, {old: new, old + "/1": new + "/1"}, exact=True),
            1,
        )
        self.assertEqual(
            root.get("corresp"),
            f"{new}@edition#point {new}/1 {new}/1@other {old}/14 {old}_variant/1 {old}/1/unknown",
        )
        self.assertEqual(root.text, old + "/1")
        self.assertEqual(
            remap_text_references(root, {old: new, old + "/1": new + "/1"}, exact=True),
            0,
        )
