"""Rich canonical units remain independent of documentary row layout."""

import unittest
from copy import deepcopy

from lxml import etree

from opensiddur.exporter.refdb import find_end_of_mapping
from opensiddur.importer.heidenheim_1965.factoring import (
    JT,
    NS,
    T,
    _bind_authored_groups,
    _check_retired_references,
    _composition_signature,
    _intrinsic_guard,
    _mapped_events,
    _name_reviewed_source_markers,
    _review_documentary_frames,
    factor_complete_container,
)

WORK = "urn:x-opensiddur:text:poem:complete_example"
SOURCE = "urn:x-opensiddur:text:siddur:source_example"
CALLER = "urn:x-opensiddur:text:siddur:documentary_example"


class CompleteContainerTests(unittest.TestCase):
    def test_releasing_a_source_root_preserves_live_alignment_children_only(self):
        carrier = etree.Element(T + "div", corresp=SOURCE + "/alignment/opening")
        docs = {"example-he/service.xml": carrier}
        _check_retired_references(docs, {}, set(), released={SOURCE})
        self.assertRaisesRegex(
            ValueError,
            "Unreviewed incoming retired reference",
            _check_retired_references,
            docs,
            {},
            {SOURCE},
        )
        etree.SubElement(carrier, JT + "transclude", target=SOURCE + "@example-he")
        with self.assertRaisesRegex(
            ValueError, "Unreviewed incoming retired reference"
        ):
            _check_retired_references(docs, {}, set(), released={SOURCE})

    def test_exact_provider_frame_keeps_service_copy_and_rejects_unowned_spans(self):
        def body(xml):
            return etree.fromstring(
                '<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0"><tei:text>'
                f"<tei:body>{xml}</tei:body></tei:text></tei:TEI>"
            )

        source = body(
            f'<tei:div corresp="{SOURCE}"><tei:p><tei:seg>Invocation.</tei:seg></tei:p>'
            f'<tei:div corresp="{WORK}"><tei:p>Poem.</tei:p></tei:div></tei:div>'
        )
        caller = body(
            f'<tei:div corresp="{CALLER}"><tei:div corresp="{CALLER}/invocation">'
            "<tei:p><tei:seg>Invocation.</tei:seg></tei:p></tei:div></tei:div>"
        )
        parent = "/tei:TEI/tei:text/tei:body/tei:div"
        binding = dict(
            provider_block=parent + "/tei:p",
            service_row=parent + "/tei:div",
            service_block=parent + "/tei:div/tei:p",
            row=CALLER + "/invocation",
            words="Invocation.",
        )
        work = source.xpath(parent + "/tei:div", namespaces=NS)[0]
        rows = _review_documentary_frames(source, work, caller, [binding], SOURCE)
        self.assertEqual(rows[0].get("corresp"), binding["row"])
        text = rows[0].find(f"{T}p/{T}seg")
        text.set("source", "urn:x-opensiddur:text:bible:isaiah/56/7")
        with self.assertRaisesRegex(ValueError, "differs from the retained service"):
            _review_documentary_frames(source, work, caller, [binding], SOURCE)
        del text.attrib["source"]
        work.tail = "Unbound words."
        with self.assertRaisesRegex(ValueError, "unbound material"):
            _review_documentary_frames(source, work, caller, [binding], SOURCE)

    def test_reviewed_stanza_keeps_line_and_each_exact_response(self):
        root = etree.Element(T + "TEI")
        poem = etree.SubElement(root, T + "lg", corresp=WORK)
        stanza = etree.SubElement(poem, T + "l")
        first = etree.SubElement(
            stanza, T + "milestone", unit="prayer-part", corresp=SOURCE + "/cue"
        )
        first.tail = "Call "
        interior = etree.SubElement(
            stanza, T + "milestone", unit="prayer-part", corresp=SOURCE + "/turn_page"
        )
        etree.SubElement(stanza, T + "pb", facs="scan2").tail = "continues "
        second = etree.SubElement(
            stanza, T + "milestone", unit="prayer-part", corresp=SOURCE + "/reply"
        )
        second.tail = "response"
        stanza_id = WORK + "/opening"
        rule = {
            "block": {"xpath": "/tei:TEI/tei:lg/tei:l"},
            "target": stanza_id,
            "parts": [
                {
                    "source": SOURCE + "/cue",
                    "interior_sources": [SOURCE + "/turn_page"],
                    "target": stanza_id + "/call",
                },
                {"source": SOURCE + "/reply", "target": stanza_id + "/response"},
            ],
        }
        retired = set()
        _bind_authored_groups(root, poem, WORK, [rule], retired)
        self.assertEqual(
            retired, {SOURCE + "/cue", SOURCE + "/turn_page", SOURCE + "/reply"}
        )
        self.assertEqual(poem[0].get("corresp"), stanza_id)
        self.assertIs(poem[1], stanza)
        self.assertEqual("".join(stanza.itertext()), "Call continues response")
        self.assertEqual((first.tail, second.tail), ("Call ", "response"))
        self.assertIsNone(interior.getparent())
        self.assertEqual(stanza.find(T + "pb").get("facs"), "scan2")
        self.assertEqual(stanza[-1].get("unit"), "prayer-part")
        self.assertEqual(poem[-1].get("unit"), "stanza")

    def test_retiring_reviewed_layout_marker_keeps_word_tail(self):
        poem = etree.Element(T + "lg", corresp=WORK)
        line = etree.SubElement(poem, T + "l")
        line.text = "Keep "
        seam = etree.SubElement(
            line, T + "milestone", unit="prayer-part", corresp=SOURCE + "/layout"
        )
        seam.tail = "this continuation."
        retired = set()
        _name_reviewed_source_markers(
            poem, WORK, [{"source": SOURCE + "/layout", "target": None}], retired
        )
        self.assertEqual(retired, {SOURCE + "/layout"})
        self.assertEqual(line.text, "Keep this continuation.")
        self.assertEqual(len(line), 0)

    def test_intrinsic_guard_rejects_shifted_phrase_or_different_setting(self):
        parent = etree.Element(T + "seg")
        start = etree.SubElement(parent, JT + "conditional", type="marked")
        start.set("{http://www.w3.org/XML/1998/namespace}id", "condition_a")
        operator = etree.SubElement(start, JT + "all")
        fs = etree.SubElement(operator, T + "fs", type="opensiddur:variant")
        feature = etree.SubElement(fs, T + "f", name="include_phrase")
        binary = etree.SubElement(feature, T + "binary", value="true")
        start.tail = " optional phrase"
        end = etree.SubElement(parent, JT + "endConditional", target="#condition_a")
        end.tail = " required phrase"
        binding = {
            "source_start": "condition_a",
            "type": "marked",
            "operator": "all",
            "fs_type": "opensiddur:variant",
            "feature": "include_phrase",
            "value": "true",
            "exact_text": "optional phrase",
        }
        self.assertEqual(
            _intrinsic_guard(parent, binding, "source_start"), (start, end)
        )
        binary.set("value", "false")
        with self.assertRaisesRegex(ValueError, "differs in markup, setting or text"):
            _intrinsic_guard(parent, binding, "source_start")
        binary.set("value", "true")
        start.tail += end.tail
        with self.assertRaisesRegex(ValueError, "differs in markup, setting or text"):
            _intrinsic_guard(parent, binding, "source_start")

    def fixture(self):
        def document(body, identity):
            return etree.fromstring(
                f'<tei:TEI xmlns:tei="http://www.tei-c.org/ns/1.0" '
                f'xmlns:j="http://jewishliturgy.org/ns/jlptei/2" xml:lang="he">'
                f"<tei:teiHeader><tei:fileDesc><tei:publicationStmt>"
                f'<tei:idno type="urn">{identity}@example-he</tei:idno>'
                f"</tei:publicationStmt></tei:fileDesc></tei:teiHeader>"
                f"<tei:text><tei:body>{body}</tei:body></tei:text></tei:TEI>"
            )

        lines, rows = [], []
        for n, name in enumerate(("first", "second"), 1):
            words = f"<j:divineName>{name.title()}</j:divineName> words "
            response = "response" if n == 1 else "echo"
            frame = (
                f'<tei:milestone unit="prayer-part" corresp="{WORK}/response"/>'
                if n == 1
                else ""
            )
            lines.append(
                f'<tei:l><tei:milestone unit="stanza" corresp="{WORK}/{name}"/>'
                f'<tei:milestone unit="prayer-part" corresp="{SOURCE}/part_{n}"/>'
                f'<tei:pb facs="scan{n}"/><tei:seg>{words}</tei:seg></tei:l>'
                f'{frame}<tei:l><tei:pb facs="scan{n}"/><tei:seg>{response}</tei:seg>'
                '<tei:milestone unit="stanza"/></tei:l> '
            )
            rows.append(
                f'<tei:lg corresp="{CALLER}/row_{n}"><tei:l><tei:pb facs="scan{n}"/>'
                '<tei:note type="description" corresp="urn:x-opensiddur:instruction:role/reader">Reader:</tei:note>'
                f'<tei:seg>{words}</tei:seg><tei:pb facs="scan{n}"/><tei:seg>{response}</tei:seg>'
                "</tei:l></tei:lg>"
            )
        source = document(
            f'<tei:div corresp="{SOURCE}"><tei:div corresp="{WORK}"><tei:lg>{"".join(lines)}</tei:lg></tei:div></tei:div>',
            SOURCE,
        )
        caller = document(
            f'<tei:div corresp="{CALLER}">{"".join(rows)}</tei:div>', CALLER
        )
        documents = {"example-he/words.xml": source, "example-he/rows.xml": caller}
        specification = {
            "contract": "complete-container",
            "work": WORK,
            "providers": {
                "he": {
                    "path": "example-he/complete_example.xml",
                    "source_path": "example-he/words.xml",
                    "must_be_absent": True,
                    "structural_root": SOURCE,
                    "container_xpath": "/tei:TEI/tei:text/tei:body/tei:div/tei:div",
                }
            },
            "callers": {
                "he": {
                    "path": "example-he/rows.xml",
                    "structural_root": CALLER,
                    "units": [
                        {
                            "target": WORK + "/" + name,
                            "holder_xpath": f"/tei:TEI/tei:text/tei:body/tei:div/tei:lg[{i}]/tei:l",
                        }
                        for i, name in enumerate(("first", "second"), 1)
                    ],
                }
            },
        }
        return documents, specification

    def test_whole_source_lineation_and_authored_rows_survive(self):
        documents, spec = self.fixture()
        before = {path: etree.tostring(root) for path, root in documents.items()}
        outputs, receipt = factor_complete_container(documents.items(), spec)
        result = {str(path): root for path, root in outputs}
        source, caller = (
            result["example-he/complete_example.xml"],
            result["example-he/rows.xml"],
        )
        self.assertEqual(len(source.xpath("//tei:l", namespaces=NS)), 4)
        self.assertEqual(len(caller.xpath("//tei:l", namespaces=NS)), 2)
        self.assertEqual(
            caller.xpath("//j:transclude/@target", namespaces=NS),
            [WORK + "/first@example-he", WORK + "/second@example-he"],
        )
        self.assertEqual(
            caller.xpath("//tei:note/text()", namespaces=NS), ["Reader:", "Reader:"]
        )
        self.assertFalse(
            source.xpath(
                "//*[@corresp=$source or starts-with(@corresp,concat($source,'/'))]",
                source=SOURCE,
            )
        )
        self.assertEqual(receipt["witnesses"][0]["units"], 2)
        self.assertEqual(
            result["example-he/words.xml"].xpath(
                "//j:transclude/@target", namespaces=NS
            ),
            [WORK + "@example-he"],
        )
        self.assertEqual(
            before, {path: etree.tostring(root) for path, root in documents.items()}
        )

    def test_interior_caption_and_suffix_stay_with_the_documentary_call(self):
        documents, spec = self.fixture()
        source = documents["example-he/words.xml"]
        rows = documents["example-he/rows.xml"]
        block = rows.xpath("//tei:l", namespaces=NS)[0]
        second_piece = block.xpath("./tei:seg", namespaces=NS)[-1]
        role = "urn:x-opensiddur:instruction:role/congregation"
        caption = etree.Element(
            T + "note", type="description", corresp=role, facs="scan1"
        )
        caption.text = "Congregation:"
        second_piece.addprevious(caption)
        cue = etree.SubElement(block, T + "note", type="instruction")
        target = "urn:x-opensiddur:text:prayer:example"
        etree.SubElement(cue, T + "ref", target=target).text = "Repeat the prayer."
        provider_page = source.xpath("//tei:l[2]/tei:pb", namespaces=NS)[0]
        bindings = [
            {
                "xpath": rows.getroottree().getpath(caption),
                "position": "interior",
                "caption": "Congregation:",
                "type": "description",
                "facs": "scan1",
                "role": role,
                "offset": len("First words"),
                "references": [],
                "provider_page": {
                    "xpath": source.getroottree().getpath(provider_page),
                    "facs": "scan1",
                },
                "anchor": "local_response_caption",
            },
            {
                "xpath": rows.getroottree().getpath(cue),
                "position": "suffix",
                "caption": "Repeat the prayer.",
                "type": "instruction",
                "facs": None,
                "role": None,
                "offset": len("First words response"),
                "references": [target],
            },
        ]
        spec["callers"]["he"]["units"][0]["local_notes"] = bindings
        output, _ = factor_complete_container(documents.items(), spec)
        roots = {str(path): root for path, root in output}
        provider = roots["example-he/complete_example.xml"]
        self.assertFalse(provider.xpath("//tei:note", namespaces=NS))
        (anchor,) = provider.xpath("//tei:anchor", namespaces=NS)
        self.assertEqual(anchor.getprevious().get("facs"), "scan1")
        row = roots["example-he/rows.xml"].xpath("//tei:l", namespaces=NS)[0]
        (call,) = row.findall(JT + "transclude")
        (attached,) = call.xpath("./tei:standOff/tei:note", namespaces=NS)
        self.assertEqual(
            attached.get("target"),
            "/example-he/complete_example#local_response_caption",
        )
        self.assertEqual(attached.get("corresp"), role)
        self.assertEqual(call.getnext().find(T + "ref").get("target"), target)
        bindings[0]["provider_page"]["facs"] = "wrong_scan"
        with self.assertRaisesRegex(ValueError, "no exact reviewed source attachment"):
            factor_complete_container(documents.items(), spec)

    def test_existing_stanza_reuse_keeps_exactly_one_note_at_its_anchor(self):
        documents, spec = self.fixture()
        spec["providers"]["he"].update(
            path="example-he/words.xml", must_be_absent=False, reuse_existing=True
        )
        spec["callers"]["he"]["variant_notes"] = [
            {"source": "work_variant", "row": "row_variant"}
        ]
        for root, name in zip(documents.values(), ("work_variant", "row_variant")):
            span = root.xpath("//tei:seg[j:divineName]", namespaces=NS)[1]
            anchor = etree.Element(
                T + "anchor", {"{http://www.w3.org/XML/1998/namespace}id": name}
            )
            span[0].addnext(anchor)
            anchor.tail, span[0].tail = span[0].tail, None
            notes = etree.Element(T + "standOff", type="notes")
            root.find(T + "text").addprevious(notes)
            note = etree.SubElement(
                notes,
                T + "note",
                type="commentary",
                target="#" + name,
                facs="scan2",
            )
            note.set("{http://www.w3.org/XML/1998/namespace}lang", "he")
            paragraph = etree.SubElement(note, T + "p")
            etree.SubElement(paragraph, T + "seg", type="variant").text = "Variant"

        outputs, _ = factor_complete_container(documents.items(), spec)
        source, rows = (
            dict((str(p), r) for p, r in outputs)[file] for file in documents
        )
        self.assertEqual(
            source.xpath("//tei:note/@target", namespaces=NS), ["#work_variant"]
        )
        self.assertEqual(source.xpath("//tei:note/@facs", namespaces=NS), ["scan2"])
        self.assertEqual(
            [
                kind
                for kind, node, _ in _mapped_events(source, WORK + "/second")
                if node.tag == T + "anchor" and kind != "tail"
            ],
            ["open", "close"],
        )
        self.assertFalse(rows.xpath("//tei:standOff|//tei:anchor", namespaces=NS))
        self.assertEqual(
            rows.xpath("//tei:note/text()", namespaces=NS), ["Reader:", "Reader:"]
        )

        caller = documents["example-he/rows.xml"]
        duplicate = caller.find(".//" + T + "seg[@type='variant']")
        duplicate.text = "Different wording"
        with self.assertRaisesRegex(ValueError, "not the same printed note"):
            factor_complete_container(documents.items(), spec)
        duplicate.text = "Variant"
        note = caller.find(".//" + T + "standOff/" + T + "note")
        note.set("facs", "other_scan")
        with self.assertRaisesRegex(ValueError, "not the same printed note"):
            factor_complete_container(documents.items(), spec)
        note.set("facs", "scan2")
        linked = deepcopy(caller)
        etree.SubElement(
            linked.find(".//" + T + "body"),
            T + "ref",
            target="/example-he/rows#row_variant",
        )
        documents["other-he/example.xml"] = linked
        with self.assertRaisesRegex(ValueError, "another fragment reference"):
            factor_complete_container(documents.items(), spec)

    def test_whole_doc_row_keeps_its_identity_around_unflattened_source_blocks(self):
        documents, spec = self.fixture()
        provider = spec["providers"]["he"]
        provider.update(
            path="example-he/words.xml",
            reuse_existing=True,
            retain_occurrence_identity=True,
        )
        rows = documents["example-he/rows.xml"]
        outer = rows.find(".//" + T + "body")[0]
        outer[:] = []
        identity = CALLER + "/row_1"
        row = etree.SubElement(outer, T + "div", corresp=identity)
        holder = etree.SubElement(row, T + "div", type="documentary-row")
        (original,) = documents["example-he/words.xml"].xpath(
            ".//tei:div[@corresp=$work]/tei:lg", namespaces=NS, work=WORK
        )
        holder.append(deepcopy(original))
        for node in holder.iter(T + "milestone"):
            node.attrib.pop("corresp", None)
        for node in list(holder.iter(T + "milestone")):
            if node.get("unit") == "stanza":
                node.getparent().remove(node)
        unit = {
            "target": WORK,
            "layout": "source",
            "retain_row_scope": identity,
            "holder_xpath": "/tei:TEI/tei:text/tei:body/tei:div/tei:div/tei:div",
        }
        spec["callers"]["he"]["units"] = [unit]
        result, _ = factor_complete_container(documents.items(), spec)
        output = next(r for p, r in result if p.name == "rows.xml")
        events = _mapped_events(output, identity)
        self.assertEqual(
            [
                node.get("target")
                for kind, node, _ in events
                if kind == "open" and node.tag == JT + "transclude"
            ],
            [WORK + "@example-he"],
        )
        self.assertEqual(
            output.xpath("//j:transclude[@type='flow']", namespaces=NS), []
        )
        unit["retain_row_scope"] = CALLER + "/row_2"
        with self.assertRaisesRegex(ValueError, "unbound structural scope"):
            factor_complete_container(documents.items(), spec)

    def test_anonymous_marker_still_terminates_the_refrain(self):
        documents, spec = self.fixture()
        outputs, _ = factor_complete_container(documents.items(), spec)
        source = dict(outputs)[
            next(path for path, _ in outputs if path.name == "complete_example.xml")
        ]
        marker = source.xpath("//*[@corresp=$identity]", identity=WORK + "/response")[0]
        end_path, include_tail = find_end_of_mapping(marker)
        end = source.xpath(end_path, namespaces=NS)[0]
        self.assertNotIn("Second", "".join(end.itertext()))
        self.assertTrue(include_tail)
        self.assertEqual(
            _composition_signature(_mapped_events(source, WORK + "/response"))[0],
            "response",
        )

    def test_extraction_preserves_an_explicitly_bound_quoted_verse(self):
        documents, spec = self.fixture()
        verse = "urn:x-opensiddur:text:bible:psalms/1/1"
        source, caller = documents.values()
        for root in (source, caller):
            span = root.xpath("//tei:l/tei:seg[j:divineName]", namespaces=NS)[0]
            span.set("type", "quotation")
            span.set("source", verse)
        quoted = source.xpath("//tei:seg[@source]", namespaces=NS)[0]
        quoted.insert(0, etree.Element(T + "milestone", unit="verse", corresp=verse))
        quoted.append(etree.Element(T + "milestone", unit="verse"))
        with self.assertRaisesRegex(ValueError, "quotation bindings"):
            factor_complete_container(documents.items(), spec)
        spec["providers"]["he"]["retained_quote_verses"] = [verse]
        outputs, _ = factor_complete_container(documents.items(), spec)
        result = {str(path): root for path, root in outputs}
        self.assertEqual(
            etree.tostring(
                result["example-he/complete_example.xml"].xpath(
                    "//tei:seg[@source=$verse]", namespaces=NS, verse=verse
                )[0]
            ),
            etree.tostring(quoted),
        )
        self.assertFalse(result["example-he/rows.xml"].xpath("//*[@source]"))
        quoted.remove(quoted[-1])
        with self.assertRaisesRegex(ValueError, "unconfigured foreign text scope"):
            factor_complete_container(documents.items(), spec)

    def test_scope_cannot_hide_words_or_semantics_outside_its_container(self):
        for kind in (
            "outer_tail",
            "front",
            "outer_source",
            "inherited_quote",
            "incomplete",
            "duplicate",
        ):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                source = documents["example-he/words.xml"]
                outer = source.find(".//" + T + "body")[0]
                if kind == "outer_tail":
                    outer.tail = "Outside words"
                elif kind == "front":
                    etree.SubElement(
                        source.find(T + "text"), T + "front"
                    ).text = "Other words"
                elif kind == "outer_source":
                    outer.set("source", "urn:x-opensiddur:text:bible:ruth/1/1")
                elif kind == "inherited_quote":
                    source.find(".//" + T + "l").set(
                        "source", "urn:x-opensiddur:text:bible:ruth/1/1"
                    )
                elif kind == "incomplete":
                    spec["callers"]["he"]["units"].pop()
                else:
                    documents["example-he/duplicate.xml"] = deepcopy(source)
                with self.assertRaises(ValueError):
                    factor_complete_container(documents.items(), spec)

    def test_genuine_quotation_stays_in_the_canonical_words(self):
        documents, spec = self.fixture()
        for root in documents.values():
            segment = root.find(".//" + T + "seg")
            segment.set("source", "urn:x-opensiddur:text:bible:ruth/1/1")
            segment.set("type", "quotation")
        outputs, _ = factor_complete_container(documents.items(), spec)
        provider = next(
            root for path, root in outputs if path.name == "complete_example.xml"
        )
        quotation = provider.xpath("//tei:seg[@source]", namespaces=NS)
        self.assertEqual(len(quotation), 1)
        self.assertEqual(
            quotation[0].get("source"), "urn:x-opensiddur:text:bible:ruth/1/1"
        )

    def test_tail_words_before_the_stanza_terminator_are_compared(self):
        for matched in (False, True):
            with self.subTest(matched=matched):
                documents, spec = self.fixture()
                source = documents["example-he/words.xml"]
                source.xpath("//tei:l[2]/tei:seg", namespaces=NS)[
                    0
                ].tail = " inside tail"
                if matched:
                    caller = documents["example-he/rows.xml"]
                    caller.xpath("//tei:l/tei:seg[2]", namespaces=NS)[
                        0
                    ].tail = " inside tail"
                    factor_complete_container(documents.items(), spec)
                else:
                    with self.assertRaises(ValueError):
                        factor_complete_container(documents.items(), spec)

    def test_inline_languages_links_and_binding_spaces_cannot_disappear(self):
        for kind in ("language", "link", "binding_space"):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                segment = documents["example-he/rows.xml"].find(".//" + T + "seg")
                if kind == "language":
                    segment.set("{http://www.w3.org/XML/1998/namespace}lang", "ar")
                elif kind == "link":
                    segment.tag = T + "ref"
                    segment.set("target", "https://example.com/source")
                else:
                    name = segment.find(JT + "divineName")
                    name.tail = name.tail.replace(" ", "\u00a0", 1)
                with self.assertRaises(ValueError):
                    factor_complete_container(documents.items(), spec)

    def test_identical_words_do_not_cover_a_different_canonical_stanza(self):
        documents, spec = self.fixture()
        source, caller = (
            documents["example-he/words.xml"],
            documents["example-he/rows.xml"],
        )
        for root in (source, caller):
            root.xpath("//j:divineName", namespaces=NS)[1].text = "First"
            root.xpath("//tei:pb", namespaces=NS)[-2].set("facs", "scan1")
            root.xpath("//tei:pb", namespaces=NS)[-1].set("facs", "scan1")
            root.xpath("//tei:seg[text()='echo']", namespaces=NS)[0].text = "response"
        spec["callers"]["he"]["units"][1]["target"] = WORK + "/first"
        with self.assertRaisesRegex(
            ValueError, "cover the complete composition in order"
        ):
            factor_complete_container(documents.items(), spec)

    def test_duplicate_canonical_caller_marker_is_rejected(self):
        documents, spec = self.fixture()
        caller = documents["example-he/rows.xml"]
        caller.find(".//" + T + "l").insert(
            0, etree.Element(T + "milestone", unit="stanza", corresp=WORK + "/first")
        )
        with self.assertRaisesRegex(ValueError, "retains a canonical text definition"):
            factor_complete_container(documents.items(), spec)

    def test_documentary_holders_cannot_be_reordered(self):
        documents, spec = self.fixture()
        units = spec["callers"]["he"]["units"]
        units[0]["holder_xpath"], units[1]["holder_xpath"] = (
            units[1]["holder_xpath"],
            units[0]["holder_xpath"],
        )
        with self.assertRaisesRegex(ValueError, "in their bound root and in order"):
            factor_complete_container(documents.items(), spec)

    def test_extracting_whole_work_cannot_extend_uncalled_refrain(self):
        documents, spec = self.fixture()
        source, caller = (
            documents["example-he/words.xml"],
            documents["example-he/rows.xml"],
        )
        terminator = source.xpath("//tei:l[2]/tei:milestone", namespaces=NS)[0]
        terminator.set("corresp", SOURCE + "/layout_boundary")
        terminator.tail = " EXTRA "
        holders = caller.findall(".//" + T + "l")
        holders[0][-1].tail = " EXTRA "
        for child in list(holders[1]):
            if child.tag != T + "note":
                holders[0].append(child)
        unused = holders[1].getparent()
        unused.getparent().remove(unused)
        units = spec["callers"]["he"]["units"]
        units[0]["target"] = WORK
        del units[1:]
        with self.assertRaisesRegex(
            ValueError, "Extraction changes the canonical scope"
        ):
            factor_complete_container(documents.items(), spec)

    def test_meaningful_occurrence_root_and_alignment_descendants_stay_live(self):
        documents, spec = self.fixture()
        other = etree.Element(T + "div", corresp=SOURCE + "/alignment/row_1")
        etree.SubElement(other, JT + "transclude", target=SOURCE + "@example-he")
        documents["example-he/service.xml"] = other
        before = etree.tostring(other)
        outputs, _ = factor_complete_container(documents.items(), spec)
        self.assertNotIn("example-he/service.xml", {str(path) for path, _ in outputs})
        self.assertEqual(etree.tostring(other), before)

    def test_retired_reference_in_new_provider_prevents_extraction(self):
        documents, spec = self.fixture()
        for root in documents.values():
            segment = root.find(".//" + T + "seg")
            segment.tag = T + "ref"
            segment.set("target", SOURCE + "/part_1@example-he")
        with self.assertRaisesRegex(
            ValueError, "incoming retired reference: example-he/complete_example.xml"
        ):
            factor_complete_container(documents.items(), spec)

    def test_mismatch_unknown_content_or_incoming_alias_fails_atomically(self):
        for kind in (
            "words",
            "page",
            "name",
            "outside",
            "inside_note",
            "incoming",
            "publication",
            "condition",
        ):
            with self.subTest(kind=kind):
                documents, spec = self.fixture()
                source, caller = (
                    documents["example-he/words.xml"],
                    documents["example-he/rows.xml"],
                )
                if kind == "words":
                    caller.find(".//" + T + "seg").text = "Different words"
                elif kind == "page":
                    caller.find(".//" + T + "pb").set("facs", "wrong")
                elif kind == "name":
                    caller.find(".//" + JT + "divineName").tag = T + "seg"
                elif kind == "outside":
                    etree.SubElement(
                        caller.find(".//" + T + "body"), T + "p"
                    ).text = "Unowned recitation"
                elif kind == "inside_note":
                    etree.SubElement(
                        caller.find(".//" + T + "l"), T + "note", type="instruction"
                    ).text = "Interior action"
                elif kind == "incoming":
                    extra = deepcopy(source)
                    extra.set("target", SOURCE + "/part_1@example-he")
                    documents["foreign/incoming.xml"] = extra
                elif kind == "publication":
                    caller.find(".//" + T + "idno").text = CALLER + "@wrong"
                else:
                    etree.SubElement(source.find(".//" + T + "lg"), JT + "conditional")
                before = {p: etree.tostring(r) for p, r in documents.items()}
                with self.assertRaises(ValueError):
                    factor_complete_container(documents.items(), spec)
                self.assertEqual(
                    before, {p: etree.tostring(r) for p, r in documents.items()}
                )


if __name__ == "__main__":
    unittest.main()
