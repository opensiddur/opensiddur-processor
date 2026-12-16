"""Complete prayers move without changing their words or semantic controls."""

import hashlib
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.factoring import factor_whole_work

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": T, "j": J}
WORK = "urn:x-opensiddur:text:prayer:example"
LOCAL = "urn:x-opensiddur:text:siddur:example"
QUOTE = LOCAL + "/quotation/chapter"


def digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class WholeWorkTests(unittest.TestCase):
    def fixture(self):
        documents, spec = [], {"work": WORK, "providers": {}, "callers": {}}
        for lang in ("he", "en"):
            project = "example-" + lang
            root = etree.fromstring(
                f'''<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="{lang}"><tei:teiHeader><tei:fileDesc><tei:publicationStmt><tei:idno type="urn">{LOCAL}@{project}</tei:idno></tei:publicationStmt><tei:sourceDesc><tei:p>Source credit and licence</tei:p></tei:sourceDesc></tei:fileDesc></tei:teiHeader><tei:text><tei:body><tei:div corresp="{LOCAL}"><tei:div corresp="{WORK}" facs="scan"><tei:pb n="1" facs="scan"/><tei:p><tei:milestone unit="stanza" corresp="{LOCAL}/stanza_1"/><tei:milestone unit="prayer-part" corresp="{LOCAL}/1/part_1"/><j:conditional xml:id="sabbath"><tei:fs type="opensiddur:calendar"/></j:conditional>שַׁבָּת<j:endConditional target="#sabbath"/> <tei:seg type="adaptation" source="urn:x-opensiddur:text:bible:psalms/1/1"><tei:milestone unit="chapter" corresp="{QUOTE}" source="urn:x-opensiddur:text:bible:psalms/1"/>partial <j:divineName>Lord</j:divineName><tei:milestone unit="chapter"/></tei:seg><tei:choice><tei:sic>bad</tei:sic><tei:corr>good</tei:corr></tei:choice><tei:milestone unit="stanza"/><tei:milestone unit="prayer-part"/></tei:p></tei:div></tei:div></tei:body></tei:text></tei:TEI>'''.encode()
            )
            path = Path(project) / "occurrence.xml"
            documents.append((path, root))
            spec["providers"][lang] = {
                "path": project + "/example.xml",
                "must_be_absent": True,
            }
            spec["callers"][lang] = {
                "path": str(path),
                "before_c14n_sha256": digest(root),
                "structural_root": LOCAL,
                "source_group": LOCAL + "/stanza_1",
                "source_part": LOCAL + "/1/part_1",
                "quote_corresp": [QUOTE],
            }
        return documents, spec

    def test_words_controls_quotes_pages_and_headers_preserved(self):
        documents, spec = self.fixture()
        original = {p: etree.tostring(r) for p, r in documents}
        outputs, receipt = factor_whole_work(documents, spec)
        self.assertEqual(len(outputs), 4)
        self.assertEqual(len(receipt["witnesses"]), 2)
        for path, root in outputs:
            source = dict(documents)[path.parent / "occurrence.xml"]
            if path.name == "example.xml":
                self.assertEqual(
                    root.xpath(".//tei:body//text()", namespaces=NS),
                    source.xpath(".//tei:body//text()", namespaces=NS),
                )
                for expression in (
                    ".//j:conditional",
                    ".//j:endConditional",
                    ".//tei:choice",
                    ".//tei:pb",
                    ".//j:divineName",
                    ".//tei:sourceDesc",
                ):
                    self.assertEqual(
                        [
                            etree.tostring(x)
                            for x in root.xpath(expression, namespaces=NS)
                        ],
                        [
                            etree.tostring(x)
                            for x in source.xpath(expression, namespaces=NS)
                        ],
                    )
                self.assertEqual(
                    root.xpath(".//tei:milestone/@corresp", namespaces=NS), []
                )
                self.assertEqual(
                    root.xpath(".//tei:seg/@source", namespaces=NS),
                    ["urn:x-opensiddur:text:bible:psalms/1/1"],
                )
                self.assertEqual(
                    root.xpath(".//tei:milestone/@source", namespaces=NS),
                    ["urn:x-opensiddur:text:bible:psalms/1"],
                )
                self.assertEqual(
                    root.xpath(".//tei:idno/text()", namespaces=NS),
                    [WORK + "@" + path.parent.name],
                )
            else:
                self.assertEqual(root.xpath(".//tei:body//text()", namespaces=NS), [])
                self.assertEqual(
                    root.xpath(".//j:transclude/@target", namespaces=NS),
                    [WORK + "@" + path.parent.name],
                )
                self.assertEqual(
                    root.xpath(".//tei:milestone/@corresp", namespaces=NS),
                    [LOCAL + "/stanza_1", LOCAL + "/1/part_1"],
                )
        self.assertEqual(original, {p: etree.tostring(r) for p, r in documents})

    def test_fragment_forms_and_outside_words_are_rejected(self):
        for form in (
            LOCAL,
            LOCAL + "/stanza_1@example-he",
            "occurrence.xml",
            "/example-he/occurrence",
            LOCAL + "/1/part_1@example-he",
        ):
            with self.subTest(form=form):
                documents, spec = self.fixture()
                ref = etree.fromstring(
                    f'<tei:TEI xmlns:tei="{T}"><tei:ptr target="{form}#sabbath"/></tei:TEI>'
                )
                documents.append((Path("example-he/another.xml"), ref))
                with self.assertRaises(ValueError):
                    factor_whole_work(documents, spec)

        for case in ("outside_word", "outgoing_fragment"):
            with self.subTest(case=case):
                documents, spec = self.fixture()
                path, root = documents[0]
                body = root.find(".//{" + T + "}body")
                if case == "outside_word":
                    body.text = "Unselected source words"
                else:
                    body[0].set("{http://www.w3.org/XML/1998/namespace}id", "place")
                    etree.SubElement(
                        body[0][0][-1][2], "{" + T + "}ptr", target="#place"
                    )
                spec["callers"]["he"]["before_c14n_sha256"] = digest(root)
                with self.assertRaises(ValueError):
                    factor_whole_work(documents, spec)

    def test_occurrence_scope_can_differ_from_the_structural_publication(self):
        documents, spec = self.fixture()
        scope = LOCAL + "_performance"
        for path, root in documents:
            record = spec["callers"][path.parent.name.rsplit("-", 1)[-1]]
            record["source_scope"] = scope
            for field in ("source_group", "source_part"):
                before = record[field]
                node = root.xpath("//*[@corresp=$identity]", identity=before)[0]
                record[field] = scope + before[len(LOCAL) :]
                node.set("corresp", record[field])
        outputs, _ = factor_whole_work(documents, spec)
        self.assertEqual(len(outputs), 4)
        for path, root in outputs:
            if path.name == "occurrence.xml":
                self.assertEqual(
                    root.xpath("//tei:milestone/@corresp", namespaces=NS),
                    [scope + "/stanza_1", scope + "/1/part_1"],
                )

    def test_rejects_stale_collision_unknown_mapping_and_incomplete_scope(self):
        for case in (
            "stale",
            "collision",
            "unknown",
            "before",
            "after",
            "note",
            "language",
            "fragment",
        ):
            with self.subTest(case=case):
                documents, spec = self.fixture()
                path, root = documents[0]
                block = root.find(".//{" + T + "}body")[0][0][-1]
                if case == "stale":
                    root.find(".//{" + T + "}body")[0].set(
                        "corresp", "urn:x-opensiddur:text:siddur:another"
                    )
                elif case == "collision":
                    documents.append(
                        (Path(spec["providers"]["he"]["path"]), deepcopy(root))
                    )
                elif case == "unknown":
                    spec["callers"]["he"]["quote_corresp"] = []
                elif case == "before":
                    block.text = "unselected"
                elif case == "after":
                    block[-1].tail = "unselected"
                elif case == "note":
                    etree.SubElement(block, "{" + T + "}note").text = "note"
                elif case == "language":
                    root.set("{http://www.w3.org/XML/1998/namespace}lang", "fr")
                elif case == "fragment":
                    other = etree.fromstring(
                        f'<tei:TEI xmlns:tei="{T}"><tei:ptr target="/example-he/occurrence#sabbath"/></tei:TEI>'
                    )
                    documents.append((Path("other-he/call.xml"), other))
                if case != "stale":
                    spec["callers"]["he"]["before_c14n_sha256"] = digest(root)
                before = [etree.tostring(r) for _, r in documents]
                with self.assertRaises(ValueError):
                    factor_whole_work(documents, spec)
                self.assertEqual(before, [etree.tostring(r) for _, r in documents])
