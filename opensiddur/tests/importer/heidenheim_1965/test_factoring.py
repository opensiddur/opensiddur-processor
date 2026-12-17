"""Shared parts retain words/provenance while documentary rows only call them."""

import hashlib
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.factoring import factor_whole_blocks

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": T, "j": J}
WORK = "urn:x-opensiddur:text:poem:example"
LOCAL = "urn:x-opensiddur:text:siddur:local"


def digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class FactoringTests(unittest.TestCase):
    def fixture(self):
        documents = []
        specification = {
            "work": WORK,
            "unit": "stanza",
            "parts": [],
            "providers": {},
            "callers": {},
        }
        for number, name in enumerate(("first", "second"), 1):
            specification["parts"].append(
                {
                    "source": LOCAL + f"/{number}/part_1",
                    "source_group": LOCAL + f"/stanza_{number}",
                    "target": WORK + "/" + name,
                }
            )
        for language in ("he", "en"):
            project = "example-" + language
            provider = etree.fromstring(
                f'''<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="{language}">
              <tei:standOff type="notes"><tei:note target="#word">A textual note</tei:note></tei:standOff>
              <tei:text><tei:body><tei:div corresp="{WORK}"><tei:lg>
                <tei:milestone unit="stanza" corresp="{LOCAL}/stanza_1"/>
                <tei:l><tei:milestone unit="prayer-part" corresp="{LOCAL}/1/part_1"/><tei:pb facs="scan1"/>First <tei:seg type="quotation" source="urn:x-opensiddur:text:bible:ruth/1/1"><tei:anchor xml:id="word"/>quoted words</tei:seg></tei:l>
                <tei:l><tei:milestone unit="stanza"/><tei:milestone unit="stanza" corresp="{LOCAL}/stanza_2"/><tei:milestone unit="prayer-part" corresp="{LOCAL}/2/part_1"/>Second <tei:pb facs="scan2"/>continuous stanza<tei:milestone unit="stanza"/><tei:milestone unit="prayer-part"/></tei:l>
              </tei:lg></tei:div></tei:body></tei:text>
            </tei:TEI>'''.encode()
            )
            caller = etree.fromstring(
                f'''<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="{language}">
              <tei:text><tei:body><tei:div corresp="urn:x-opensiddur:text:siddur:service"><tei:lg>
                <tei:milestone unit="row" corresp="urn:x-opensiddur:text:siddur:alignment/first"/>
                <tei:l><j:transclude target="{LOCAL}/1/part_1@{project}"/></tei:l>
                <tei:milestone unit="row" corresp="urn:x-opensiddur:text:siddur:alignment/second"/>
                <tei:l><j:transclude target="{LOCAL}/2/part_1@{project}"/></tei:l>
              </tei:lg></tei:div></tei:body></tei:text>
            </tei:TEI>'''.encode()
            )
            for field, stem, root in (
                ("providers", "words.xml", provider),
                ("callers", "service.xml", caller),
            ):
                path = Path(project) / stem
                documents.append((path, root))
                specification[field][language] = {
                    "path": str(path),
                    "before_c14n_sha256": digest(root),
                }
        return documents, specification

    def test_bilingual_coherent_blocks_keep_pages_quotes_and_note_anchors(self):
        documents, specification = self.fixture()
        originals = {path: etree.tostring(root) for path, root in documents}
        changed, receipt = factor_whole_blocks(documents, specification)
        self.assertEqual(len(changed), 4)
        self.assertEqual(len(receipt["witnesses"]), 2)
        for path, root in changed:
            prior = dict(documents)[path]
            if path.name == "words.xml":
                self.assertEqual(
                    [
                        etree.tostring(node)
                        for node in root.xpath(
                            ".//tei:seg|.//tei:standOff", namespaces=NS
                        )
                    ],
                    [
                        etree.tostring(node)
                        for node in prior.xpath(
                            ".//tei:seg|.//tei:standOff", namespaces=NS
                        )
                    ],
                )
                self.assertEqual(
                    root.xpath(".//tei:pb/@facs", namespaces=NS), ["scan1", "scan2"]
                )
                self.assertEqual(
                    root.xpath(
                        ".//tei:milestone[@unit='stanza']/@corresp", namespaces=NS
                    ),
                    [WORK + "/first", WORK + "/second"],
                )
                self.assertTrue(
                    all(
                        node.getparent().tag == "{" + T + "}lg"
                        for node in root.xpath(
                            ".//tei:milestone[@unit='stanza']", namespaces=NS
                        )
                    )
                )
            else:
                self.assertEqual(
                    root.xpath(".//j:transclude/@target", namespaces=NS),
                    [
                        WORK + "/first@" + path.parent.name,
                        WORK + "/second@" + path.parent.name,
                    ],
                )
                self.assertEqual(len(root.xpath(".//tei:l", namespaces=NS)), 0)
                self.assertFalse(root.xpath(".//tei:lg", namespaces=NS))
                self.assertEqual(
                    root.xpath(".//tei:milestone[@unit='row']/@corresp", namespaces=NS),
                    prior.xpath(
                        ".//tei:milestone[@unit='row']/@corresp", namespaces=NS
                    ),
                )
        self.assertEqual(
            {path: etree.tostring(root) for path, root in documents}, originals
        )

    def test_unknown_incoming_reference_rejects_without_input_mutation(self):
        for attribute in (
            "target",
            "sameAs",
            "copyOf",
            "spanTo",
            "prev",
            "next",
            "resp",
        ):
            documents, specification = self.fixture()
            other = etree.fromstring(
                f'<tei:ptr xmlns:tei="{T}" {attribute}="{LOCAL}/1/part_1@example-he"/>'.encode()
            )
            documents.append((Path("other/nested/unknown.xml"), other))
            before = [etree.tostring(root) for _, root in documents]
            with (
                self.subTest(attribute=attribute),
                self.assertRaisesRegex(ValueError, "incoming retired reference"),
            ):
                factor_whole_blocks(documents, specification)
            self.assertEqual([etree.tostring(root) for _, root in documents], before)

    def test_reordered_binding_and_late_stale_language_fail_atomically(self):
        documents, specification = self.fixture()
        for change in ("order", "hash"):
            current = deepcopy(specification)
            if change == "order":
                current["parts"].reverse()
            else:
                current["callers"]["en"]["path"] = "example-en/missing.xml"
            before = [etree.tostring(root) for _, root in documents]
            with self.subTest(change=change), self.assertRaises(ValueError):
                factor_whole_blocks(documents, current)
            self.assertEqual([etree.tostring(root) for _, root in documents], before)

    def test_current_owned_wording_correction_does_not_need_old_input_hash(self):
        documents, specification = self.fixture()
        provider = documents[0][1]
        provider.find(".//{" + T + "}pb").tail = "Corrected first "
        specification["providers"]["he"]["before_c14n_sha256"] = "obsolete receipt"
        before = [etree.tostring(root) for _, root in documents]
        changed, _ = factor_whole_blocks(documents, specification)
        self.assertTrue(
            any("Corrected first" in "".join(root.itertext()) for _, root in changed)
        )
        self.assertEqual([etree.tostring(root) for _, root in documents], before)

    def test_contextual_instruction_requires_explicit_relocation(self):
        documents, specification = self.fixture()
        root = documents[0][1]
        block = root.find(".//{" + T + "}l")
        etree.SubElement(block, "{" + T + "}note", type="instruction").text = "Reader:"
        specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
        with self.assertRaisesRegex(ValueError, "Contextual content"):
            factor_whole_blocks(documents, specification)

    def test_occurrence_notes_and_transparent_segments_survive_block_unwrapping(self):
        documents, specification = self.fixture()
        for path, caller in documents:
            if path.name != "service.xml":
                continue
            lines = caller.xpath(".//tei:l", namespaces=NS)
            note = etree.Element("{" + T + "}note", type="instruction")
            note.text = "Close the ark."
            lines[0].insert(0, note)
            call = lines[-1][0]
            lines[-1].remove(call)
            segment = etree.SubElement(lines[-1], "{" + T + "}seg")
            segment.append(call)
            specification["callers"][
                caller.get("{http://www.w3.org/XML/1998/namespace}lang")
            ]["before_c14n_sha256"] = digest(caller)
        changed, _ = factor_whole_blocks(documents, specification)
        for path, root in changed:
            if path.name == "service.xml":
                self.assertEqual(
                    root.xpath(".//tei:note/text()", namespaces=NS), ["Close the ark."]
                )
                self.assertFalse(root.xpath(".//tei:l|.//tei:seg", namespaces=NS))
                self.assertEqual(len(root.xpath(".//j:transclude", namespaces=NS)), 2)

    def test_meaningful_segment_semantics_are_not_discarded(self):
        documents, specification = self.fixture()
        path, caller = documents[1]
        line = caller.xpath(".//tei:l", namespaces=NS)[0]
        call = line[0]
        line.remove(call)
        segment = etree.SubElement(line, "{" + T + "}seg", type="quotation")
        segment.append(call)
        specification["callers"]["he"]["before_c14n_sha256"] = digest(caller)
        before = etree.tostring(caller)
        with self.assertRaisesRegex(ValueError, "meaningful inline semantics"):
            factor_whole_blocks(documents, specification)
        self.assertEqual(etree.tostring(caller), before)

    def test_mid_block_terminator_and_displaced_group_reject_atomically(self):
        for fault in (
            "terminator",
            "stanza",
            "nested",
            "nested_tail",
            "deep_tail",
            "element",
            "nested_element",
            "group",
        ):
            documents, specification = self.fixture()
            root = documents[0][1]
            blocks = root.xpath(".//tei:l", namespaces=NS)
            if fault != "group":
                parent = blocks[0]
                if fault.startswith("nested") or fault == "deep_tail":
                    parent = etree.SubElement(parent, "{" + T + "}seg", type="prayer")
                outer = parent
                if fault == "deep_tail":
                    parent = etree.SubElement(parent, "{" + T + "}seg")
                end = etree.SubElement(
                    parent,
                    "{" + T + "}milestone",
                    unit="stanza" if fault == "stanza" else "prayer-part",
                )
                if fault in {"element", "nested_element"}:
                    etree.SubElement(
                        blocks[0], "{" + T + "}seg"
                    ).text = "unrelated words"
                elif fault in {"nested_tail", "deep_tail"}:
                    outer.tail = "unrelated words"
                else:
                    end.tail = "unrelated words"
            else:
                groups = root.xpath(
                    ".//tei:milestone[@unit='stanza'][@corresp]", namespaces=NS
                )
                left, right = groups[0].get("corresp"), groups[1].get("corresp")
                groups[0].set("corresp", right)
                groups[1].set("corresp", left)
            specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
            before = [etree.tostring(tree) for _, tree in documents]
            message = (
                "Source group" if fault == "group" else "follow the part terminator"
            )
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError, message):
                factor_whole_blocks(documents, specification)
            self.assertEqual([etree.tostring(tree) for _, tree in documents], before)

    def test_stanza_across_whole_block_couplets_retains_shared_children(self):
        documents, specification = self.fixture()
        members = []
        for part in specification["parts"]:
            part["target"] = WORK + "/closing/" + part["target"].rsplit("/", 1)[1]
            part["unit"] = "prayer-part"
            members.append(part["target"])
        specification["containers"] = [
            {"target": WORK + "/closing", "unit": "stanza", "members": members}
        ]
        changed, _ = factor_whole_blocks(documents, specification)
        for path, root in changed:
            if path.name == "words.xml":
                group = root.find(".//{" + T + "}lg")
                self.assertEqual(group[0].get("corresp"), WORK + "/closing")
                self.assertEqual(group[-1].attrib, {"unit": "stanza"})
                self.assertEqual(
                    root.xpath(
                        ".//tei:milestone[@unit='prayer-part']/@corresp", namespaces=NS
                    ),
                    members,
                )

    def test_scaffolding_unwrap_preserves_page_offsets_and_genuine_quote(self):
        documents, specification = self.fixture()
        specification["unwrap_prayer_scaffolding"] = True
        root = documents[0][1]
        block = root.xpath(".//tei:l", namespaces=NS)[1]
        block.text = None
        block[-1].tail = " "
        first = etree.SubElement(block, "{" + T + "}seg", type="prayer")
        first.text = "continued "
        etree.SubElement(block, "{" + T + "}pb", facs="scan3")
        last = etree.SubElement(block, "{" + T + "}seg", type="prayer")
        last.text = "words"
        # Both source scopes must close after all words.
        marker = block.xpath(
            "./tei:milestone[@unit='prayer-part'][@corresp]", namespaces=NS
        )[0]
        for terminal in block.xpath("./tei:milestone[not(@corresp)]", namespaces=NS):
            if block.index(terminal) < block.index(marker):
                continue
            block.remove(terminal)
            block.append(terminal)
        inner_page = etree.SubElement(last, "{" + T + "}pb", facs="scan4")
        inner_page.tail = " after nested page"
        specification["providers"]["he"]["before_c14n_sha256"] = digest(root)

        def pages(tree):
            result, offset = [], 0

            def visit(node):
                nonlocal offset
                if node.tag == "{" + T + "}pb":
                    result.append((dict(node.attrib), offset))
                offset += len(node.text or "")
                for child in node:
                    visit(child)
                    offset += len(child.tail or "")

            visit(tree)
            return result

        before_text = "".join(root.itertext())
        before_pages = pages(root)
        changed, _ = factor_whole_blocks(documents, specification)
        result = dict(changed)[documents[0][0]]
        self.assertEqual("".join(result.itertext()), before_text)
        self.assertEqual(pages(result), before_pages)
        self.assertFalse(result.xpath(".//tei:seg[@type='prayer']", namespaces=NS))
        self.assertEqual(
            len(result.xpath(".//tei:seg[@type='quotation']", namespaces=NS)), 1
        )

    def test_attributed_lg_is_not_silently_renamed(self):
        documents, specification = self.fixture()
        caller = documents[1][1]
        caller.find(".//{" + T + "}lg").set("type", "authored")
        specification["callers"]["he"]["before_c14n_sha256"] = digest(caller)
        with self.assertRaisesRegex(ValueError, "Verse wrapper attributes"):
            factor_whole_blocks(documents, specification)

    def test_documentary_verse_rows_can_keep_layout_without_owning_prayer_words(self):
        documents, specification = self.fixture()
        specification["preserve_caller_verse_rows"] = True
        changed, _ = factor_whole_blocks(documents, specification)
        for path, root in changed:
            if path.name != "service.xml":
                continue
            rows = root.xpath(".//tei:lg/tei:l", namespaces=NS)
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(not "".join(row.itertext()).strip() for row in rows))
            self.assertEqual(
                [row[0].get("target") for row in rows],
                [
                    part["target"] + "@" + path.parent.name
                    for part in specification["parts"]
                ],
            )

    def test_preserved_rows_keep_notes_unwrap_segments_and_leave_prose_as_prose(self):
        documents, specification = self.fixture()
        specification["preserve_caller_verse_rows"] = True
        for path, caller in documents:
            if path.name != "service.xml":
                continue
            language = caller.get("{http://www.w3.org/XML/1998/namespace}lang")
            group = caller.find(".//{" + T + "}lg")
            rows = group.findall("{" + T + "}l")
            if language == "he":
                note = etree.Element("{" + T + "}note", type="instruction")
                note.text = "Close the ark."
                rows[0].insert(0, note)
                call = rows[-1][0]
                rows[-1].remove(call)
                etree.SubElement(rows[-1], "{" + T + "}seg").append(call)
            else:
                group.tag = "{" + T + "}div"
                rows[0].tag, rows[1].tag = "{" + T + "}p", "{" + T + "}ab"
            specification["callers"][language]["before_c14n_sha256"] = digest(caller)
        before = [etree.tostring(root) for _, root in documents]
        changed, receipt = factor_whole_blocks(documents, specification)
        callers = {
            path.parent.name: root
            for path, root in changed
            if path.name == "service.xml"
        }
        hebrew, english = callers["example-he"], callers["example-en"]
        self.assertEqual(len(hebrew.xpath(".//tei:lg/tei:l", namespaces=NS)), 2)
        self.assertEqual(
            hebrew.xpath(".//tei:note/text()", namespaces=NS), ["Close the ark."]
        )
        self.assertFalse(hebrew.xpath(".//tei:seg", namespaces=NS))
        self.assertFalse(
            english.xpath(".//tei:p|.//tei:ab|.//tei:lg|.//tei:l", namespaces=NS)
        )
        self.assertEqual(
            {
                r["language"]: r["preserved_caller_verse_rows"]
                for r in receipt["witnesses"]
            },
            {"he": 2, "en": 0},
        )
        self.assertEqual([etree.tostring(root) for _, root in documents], before)

    def test_flags_require_real_booleans_and_unknown_leading_units_reject(self):
        for option in ("preserve_caller_verse_rows", "unwrap_prayer_scaffolding"):
            documents, specification = self.fixture()
            specification[option] = "false"
            with (
                self.subTest(option=option),
                self.assertRaisesRegex(ValueError, "strict bool"),
            ):
                factor_whole_blocks(documents, specification)
        documents, specification = self.fixture()
        root = documents[0][1]
        root.find(".//{" + T + "}l").insert(
            0, etree.Element("{" + T + "}milestone", unit="unknown")
        )
        specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
        with self.assertRaisesRegex(ValueError, "Part starts after"):
            factor_whole_blocks(documents, specification)

    def test_notes_and_late_pages_between_blocks_need_explicit_ownership(self):
        for tag in ("note", "pb"):
            documents, specification = self.fixture()
            root = documents[0][1]
            block = root.find(".//{" + T + "}l")
            block.addnext(etree.Element("{" + T + "}" + tag))
            specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
            before = [etree.tostring(tree) for _, tree in documents]
            with (
                self.subTest(tag=tag),
                self.assertRaisesRegex(ValueError, "Content outside blocks"),
            ):
                factor_whole_blocks(documents, specification)
            self.assertEqual([etree.tostring(tree) for _, tree in documents], before)

    def test_group_closed_before_part_rejects_both_leading_marker_shapes(self):
        for placement in ("outside", "inside"):
            documents, specification = self.fixture()
            root = documents[0][1]
            block = root.find(".//{" + T + "}l")
            if placement == "inside":
                group = block.getprevious()
                group.getparent().remove(group)
                block.insert(0, group)
            else:
                group = None
            terminal = etree.Element("{" + T + "}milestone", unit="stanza")
            block.insert(1 if group is not None else 0, terminal)
            specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
            before = [etree.tostring(tree) for _, tree in documents]
            with (
                self.subTest(placement=placement),
                self.assertRaisesRegex(ValueError, "group closes before"),
            ):
                factor_whole_blocks(documents, specification)
            self.assertEqual([etree.tostring(tree) for _, tree in documents], before)

    def test_incomplete_coverage_outside_words_and_duplicate_provider_reject(self):
        for fault, message in (
            ("block", "cover the complete work"),
            ("words", "Source words lie outside"),
            ("duplicate", "already has a provider"),
            ("comment", "Source words lie outside"),
        ):
            documents, specification = self.fixture()
            root = documents[0][1]
            whole = root.find(".//{" + T + "}div")
            if fault == "block":
                etree.SubElement(whole, "{" + T + "}p").text = "Unreviewed stanza"
            elif fault == "words":
                whole.text = "Unreviewed introduction"
            elif fault == "comment":
                comment = etree.Comment("Not prayer words")
                whole.insert(0, comment)
                comment.tail = "Unreviewed introduction after a comment"
            else:
                documents.append(
                    (
                        Path("example-he/duplicate.xml"),
                        etree.fromstring(f'<div corresp="{WORK}/first"/>'.encode()),
                    )
                )
            specification["providers"]["he"]["before_c14n_sha256"] = digest(root)
            before = [etree.tostring(tree) for _, tree in documents]
            with self.subTest(fault=fault), self.assertRaisesRegex(ValueError, message):
                factor_whole_blocks(documents, specification)
            self.assertEqual([etree.tostring(tree) for _, tree in documents], before)


if __name__ == "__main__":
    unittest.main()
