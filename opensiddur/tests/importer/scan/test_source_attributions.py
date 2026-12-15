"""Explicit attribution amendments preserve quotations and reject stale bindings."""

import unittest

from lxml import etree

from opensiddur.importer.scan.authoring import TEI, J, remove_identity_source_attributes


class SourceAttributionTests(unittest.TestCase):
    def document(self, body):
        return etree.fromstring(
            f'<TEI xmlns="{TEI}" xmlns:j="{J}"><text><body>{body}</body></text></TEI>'
        )

    def test_only_classified_identity_metadata_changes(self):
        source = "urn:x-opensiddur:text:prayer:example"
        root = self.document(
            f'<p><milestone unit="prayer-part" corresp="{source}"/>'
            f'<seg type="prayer" source="{source}">Before '
            "<j:divineName>God</j:divineName> after</seg>!"
            '<milestone unit="prayer-part"/></p>'
        )
        node = next(root.iter(f"{{{TEI}}}seg"))
        words = "".join(root.itertext())
        markers = [dict(e.attrib) for e in root.iter(f"{{{TEI}}}milestone")]
        self.assertEqual(remove_identity_source_attributes(root, [(node, source)]), 1)
        self.assertEqual("".join(root.itertext()), words)
        self.assertEqual(
            [dict(e.attrib) for e in root.iter(f"{{{TEI}}}milestone")], markers
        )
        self.assertEqual(remove_identity_source_attributes(root), 0)

    def test_unclassified_sources_are_preserved_even_with_matching_corresp(self):
        source = "urn:x-opensiddur:text:prayer:example"
        root = self.document(
            f'<p corresp="{source}"><milestone unit="part" source="{source}"/>'
            f'<seg type="prayer" source="{source}">Words</seg></p>'
        )
        before = etree.tostring(root)
        self.assertEqual(remove_identity_source_attributes(root), 0)
        self.assertEqual(etree.tostring(root), before)

    def test_quotes_adaptations_scripture_and_multiple_sources_are_protected(self):
        for attributes in [
            'type="quotation" source="urn:x-opensiddur:text:prayer:example"',
            'type="adaptation" source="urn:x-opensiddur:text:siddur:chol"',
            'source="urn:x-opensiddur:text:bible:psalms/1/1"',
            'source="urn:x-opensiddur:text:prayer:example https://example.org"',
            'source="https://example.org/witness"',
        ]:
            with self.subTest(attributes=attributes):
                root = self.document(f"<p><seg {attributes}>Words</seg></p>")
                node = next(root.iter(f"{{{TEI}}}seg"))
                before = etree.tostring(root)
                with self.assertRaisesRegex(ValueError, "Unsafe"):
                    remove_identity_source_attributes(
                        root, [(node, node.get("source"))]
                    )
                self.assertEqual(etree.tostring(root), before)

    def test_stale_binding_rejects_whole_amendment_before_any_mutation(self):
        source = "urn:x-opensiddur:text:prayer:example"
        root = self.document(
            f'<p><seg source="{source}">A</seg><seg source="{source}">B</seg></p>'
        )
        nodes = list(root.iter(f"{{{TEI}}}seg"))
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "stale"):
            remove_identity_source_attributes(
                root, [(nodes[0], source), (nodes[1], source + "/other")]
            )
        self.assertEqual(etree.tostring(root), before)

    def test_foreign_header_and_duplicate_bindings_are_rejected(self):
        source = "urn:x-opensiddur:text:prayer:example"
        root = self.document(f'<p source="{source}">Words</p>')
        foreign = self.document(f'<p source="{source}">Other</p>')
        node = next(root.iter(f"{{{TEI}}}p"))
        outsider = next(foreign.iter(f"{{{TEI}}}p"))
        with self.assertRaisesRegex(ValueError, "another document"):
            remove_identity_source_attributes(root, [(outsider, source)])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            remove_identity_source_attributes(root, [(node, source), (node, source)])
        header = etree.SubElement(root, f"{{{TEI}}}teiHeader", source=source)
        with self.assertRaisesRegex(ValueError, "document text"):
            remove_identity_source_attributes(root, [(header, source)])

    def test_nested_identity_span_does_not_override_genuine_quote_provenance(self):
        source = "urn:x-opensiddur:text:prayer:example"
        root = self.document(
            f'<p><seg type="adaptation" source="{source}">'
            f'<seg type="prayer" source="{source}">Words</seg></seg></p>'
        )
        node = list(root.iter(f"{{{TEI}}}seg"))[1]
        before = etree.tostring(root)
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            remove_identity_source_attributes(root, [(node, source)])
        self.assertEqual(etree.tostring(root), before)
