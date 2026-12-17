"""Marked stanza parts preserve continuous paragraphs and contextual captions."""

import hashlib
import unittest
from copy import deepcopy
from pathlib import Path

from lxml import etree

from opensiddur.importer.heidenheim_1965.factoring import (
    factor_marked_spans,
)

T = "http://www.tei-c.org/ns/1.0"
J = "http://jewishliturgy.org/ns/jlptei/2"
NS = {"tei": T, "j": J}
WORK = "urn:x-opensiddur:text:poem:example"
LOCAL = "urn:x-opensiddur:text:siddur:local"


def _digest(root):
    return hashlib.sha256(etree.tostring(root, method="c14n")).hexdigest()


class MarkedFactoringTests(unittest.TestCase):
    def fixture(self):
        provider = etree.fromstring(
            f'''<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="he">
            <tei:teiHeader><tei:fileDesc><tei:publicationStmt><tei:idno type="urn">{LOCAL}/printing@example-he</tei:idno></tei:publicationStmt></tei:fileDesc></tei:teiHeader>
            <tei:text><tei:body><tei:div corresp="{LOCAL}/printing"><tei:div corresp="{WORK}"><tei:lg>
            <tei:milestone unit="stanza" corresp="{WORK}/first"/>
            <tei:l><tei:milestone unit="prayer-part" corresp="{LOCAL}/one"/><j:conditional xml:id="caption"><tei:fs type="opensiddur:paratext"><tei:f name="performance-rubrics"><tei:binary value="true"/></tei:f></tei:fs></j:conditional><tei:note type="description" corresp="urn:x-opensiddur:instruction:role/reader">Reader</tei:note><j:endConditional target="#caption"/> <tei:pb facs="scan1"/><tei:seg type="prayer">One stanza.</tei:seg></tei:l>
            <tei:l><tei:milestone unit="stanza"/><tei:milestone unit="stanza" corresp="{WORK}/second"/><tei:milestone unit="prayer-part" corresp="{LOCAL}/two"/><tei:seg type="quotation" source="urn:x-opensiddur:text:bible:ruth/1/1"><tei:milestone unit="verse" corresp="{LOCAL}/quote"/>Two words<tei:milestone unit="verse"/></tei:seg> <tei:milestone unit="prayer-part" corresp="{LOCAL}/three"/><tei:pb facs="scan2"/><tei:seg type="prayer">Three words<tei:anchor xml:id="asterisk"/>.</tei:seg><tei:milestone unit="stanza"/><tei:milestone unit="prayer-part"/></tei:l>
            </tei:lg></tei:div></tei:div></tei:body></tei:text></tei:TEI>'''.encode()
        )
        caller = etree.fromstring(
            f'''<tei:TEI xmlns:tei="{T}" xmlns:j="{J}" xml:lang="he"><tei:standOff><tei:note target="{LOCAL}/one@example-he">Whole poem commentary</tei:note></tei:standOff><tei:text><tei:body><tei:div><j:declare xml:id="place"><tei:fs type="opensiddur:paratext"><tei:f name="performance-rubrics"><tei:binary value="true"/></tei:f></tei:fs></j:declare><tei:lg>
            <tei:l><j:transclude target="{LOCAL}/one@example-he"/></tei:l><tei:l><j:transclude target="{LOCAL}/two@example-he"/></tei:l><tei:l><j:transclude target="{LOCAL}/three@example-he"/></tei:l>
            </tei:lg><j:endDeclare target="#place"/></tei:div></tei:body></tei:text></tei:TEI>'''.encode()
        )
        note = caller.find(".//{" + T + "}note")
        spec = {
            "work": WORK,
            "groups": [
                {
                    "target": WORK + "/first",
                    "parts": [{"source": LOCAL + "/one", "target": WORK + "/first"}],
                },
                {
                    "target": WORK + "/second",
                    "parts": [
                        {"source": LOCAL + "/two", "target": WORK + "/second/two"},
                        {"source": LOCAL + "/three", "target": WORK + "/second/three"},
                    ],
                },
            ],
            "providers": {
                "he": {
                    "path": "example-he/words.xml",
                    "before_c14n_sha256": _digest(provider),
                    "printing_identity": LOCAL + "/printing",
                    "caption_prefixes": {
                        LOCAL + "/one": {
                            "role": "urn:x-opensiddur:instruction:role/reader",
                            "caption": "reader",
                        }
                    },
                    "unmap_quotation_contexts": [LOCAL + "/quote"],
                }
            },
            "callers": {
                "he": {
                    "path": "example-he/service.xml",
                    "before_c14n_sha256": _digest(caller),
                    "annotation_targets": [
                        {
                            "before": LOCAL + "/one@example-he",
                            "before_c14n_sha256": _digest(note),
                            "after": WORK + "/first@example-he",
                        }
                    ],
                }
            },
        }
        return [
            (Path("example-he/words.xml"), provider),
            (Path("example-he/service.xml"), caller),
        ], spec

    def test_preserves_continuous_blocks_quotes_pages_and_editorial_anchor(self):
        documents, spec = self.fixture()
        before = {path: etree.tostring(root) for path, root in documents}
        changed, receipt = factor_marked_spans(documents, spec)
        roots = {path.name: root for path, root in changed}
        self.assertEqual(receipt["witnesses"][0]["parts"], 3)
        self.assertEqual(receipt["witnesses"][0]["moved_captions"], 1)
        self.assertEqual(len(roots["words.xml"].xpath("//tei:l", namespaces=NS)), 2)
        self.assertEqual(len(roots["service.xml"].xpath("//tei:l", namespaces=NS)), 3)
        self.assertEqual(
            roots["words.xml"].xpath("//tei:pb/@facs", namespaces=NS),
            ["scan1", "scan2"],
        )
        self.assertEqual(
            roots["words.xml"].xpath(
                "//tei:seg[@type='quotation']/@source", namespaces=NS
            ),
            ["urn:x-opensiddur:text:bible:ruth/1/1"],
        )
        self.assertEqual(
            roots["words.xml"].xpath("//tei:anchor/@xml:id", namespaces=NS),
            ["asterisk"],
        )
        self.assertEqual(
            roots["service.xml"].xpath(
                "//tei:standOff/tei:note/@target", namespaces=NS
            ),
            [WORK + "/first@example-he"],
        )
        self.assertEqual(
            [
                etree.QName(n).localname
                for n in roots["service.xml"].xpath("//tei:l[1]/*", namespaces=NS)
            ],
            ["conditional", "note", "endConditional", "transclude"],
        )
        self.assertEqual(
            {path: etree.tostring(root) for path, root in documents}, before
        )

    def test_old_stanza_labels_can_be_replaced_without_losing_native_rows(self):
        documents, spec = self.fixture()
        source = documents[0][1]
        for group in spec["groups"]:
            marker = source.xpath("//*[@corresp=$value]", value=group["target"])[0]
            alias = LOCAL + "/stanza_" + group["target"].rsplit("/", 1)[1]
            marker.set("corresp", alias)
            group["source_stanza"] = alias
        spec["callers"]["he"]["attach_captions_to_calls"] = True
        changed, _ = factor_marked_spans(documents, spec)
        result = {path.name: root for path, root in changed}
        self.assertEqual(
            result["words.xml"].xpath(
                "//tei:milestone[@unit='stanza']/@corresp", namespaces=NS
            ),
            [group["target"] for group in spec["groups"]],
        )
        self.assertEqual(
            result["service.xml"].xpath(
                "//j:transclude/tei:standOff/tei:note/@target", namespaces=NS
            ),
            ["/example-he/words#caption"],
        )
        foreign = etree.Element("caller", target=spec["groups"][0]["source_stanza"])
        with self.assertRaisesRegex(ValueError, "incoming retired reference"):
            factor_marked_spans(
                [*documents, (Path("foreign/incoming.xml"), foreign)], spec
            )
        first = spec["groups"][0]
        marker = source.xpath("//*[@corresp=$value]", value=first["source_stanza"])[0]
        first["source_stanza"] += " " + LOCAL + "/other_alias"
        marker.set("corresp", first["source_stanza"])
        with self.assertRaises(ValueError):
            factor_marked_spans(documents, spec)

    def test_two_speakers_keep_a_single_bilingual_couplet_scope(self):
        documents, spec = self.fixture()
        provider, _ = (root for _, root in documents)
        line = provider.xpath("//tei:l", namespaces=NS)[0]
        second_caption = etree.fromstring(
            f'<tei:seg xmlns:tei="{T}" xmlns:j="{J}">'
            '<j:conditional xml:id="interior"><tei:fs type="opensiddur:paratext">'
            '<tei:f name="performance-rubrics"><tei:binary value="true"/></tei:f>'
            "</tei:fs></j:conditional>"
            '<tei:note type="description" corresp="urn:x-opensiddur:instruction:role/congregation">'
            'Congregation</tei:note><j:endConditional target="#interior"/>'
            "<tei:seg> Second line.</tei:seg></tei:seg>"
        )
        line.extend(list(second_caption))
        scope = {
            "guard_id": "interior",
            "role": "urn:x-opensiddur:instruction:role/congregation",
            "caption": "congregation",
        }
        spec["providers"]["he"]["interior_captions"] = {LOCAL + "/one": [scope]}
        spec["callers"]["he"]["attach_captions_to_calls"] = True
        changed, proof = factor_marked_spans(documents, spec)
        result = {path.name: root for path, root in changed}
        self.assertEqual(proof["witnesses"][0]["moved_captions"], 2)
        self.assertEqual(
            result["service.xml"].xpath(
                "//j:transclude[1]/tei:standOff/tei:note/@target", namespaces=NS
            ),
            ["/example-he/words#caption", "/example-he/words#interior"],
        )
        opening = result["words.xml"].xpath("//tei:l[1]", namespaces=NS)[0]
        self.assertEqual(
            "".join(opening.itertext()).strip(), "One stanza. Second line."
        )
        anchor = opening.xpath("tei:anchor[@xml:id='interior']", namespaces=NS)[0]
        self.assertEqual(anchor.getnext().text, " Second line.")
        spec["providers"]["he"]["interior_captions"] = {LOCAL + "/two": [scope]}
        with self.assertRaisesRegex(ValueError, "outside its bound source part"):
            factor_marked_spans(documents, spec)

    def test_rejects_stale_preimages_and_unknown_incoming_references_atomically(self):
        for corruption in (
            "stale",
            "incoming",
            "caption",
            "duplicate",
            "early_words",
            "unsupported_parts",
        ):
            with self.subTest(corruption=corruption):
                documents, spec = self.fixture()
                provider, caller = (root for _, root in documents)
                if corruption == "stale":
                    provider.xpath("//tei:div[@corresp=$id]", namespaces=NS, id=WORK)[
                        0
                    ].set("corresp", WORK + "_different")
                elif corruption == "incoming":
                    other = etree.fromstring(
                        f'<tei:TEI xmlns:tei="{T}"><tei:ref target="{LOCAL}/two@example-he"/></tei:TEI>'.encode()
                    )
                    documents.append((Path("other-he/other.xml"), other))
                elif corruption == "caption":
                    spec["providers"]["he"]["caption_prefixes"][LOCAL + "/one"][
                        "caption"
                    ] = "othercaption"
                elif corruption == "duplicate":
                    documents.append(
                        (Path("example-he/duplicate.xml"), deepcopy(provider))
                    )
                elif corruption == "early_words":
                    provider.xpath("//tei:l", namespaces=NS)[0].text = "Unclaimed words"
                    spec["providers"]["he"]["before_c14n_sha256"] = _digest(provider)
                else:
                    spec["groups"][1]["parts"].append(
                        deepcopy(spec["groups"][0]["parts"][0])
                    )
                before = [etree.tostring(root) for _, root in documents]
                with self.assertRaises(ValueError):
                    factor_marked_spans(documents, spec)
                self.assertEqual(
                    [etree.tostring(root) for _, root in documents], before
                )

    def test_reviewed_hash_does_not_authorize_unsafe_scope_or_caption_relocation(self):
        for corruption in (
            "empty_child",
            "duplicate_work",
            "caption_annotation",
            "delayed_caption",
            "outside_work",
            "early_close",
            "caption_reference",
        ):
            with self.subTest(corruption=corruption):
                documents, spec = self.fixture()
                provider, caller = (root for _, root in documents)
                if corruption == "empty_child":
                    quote = provider.xpath(
                        "//tei:seg[@type='quotation']", namespaces=NS
                    )[0]
                    for node in quote:
                        node.tail = None
                elif corruption == "duplicate_work":
                    duplicate = etree.fromstring(
                        f'<tei:TEI xmlns:tei="{T}"><tei:div corresp="{WORK}">Another witness in the same project</tei:div></tei:TEI>'.encode()
                    )
                    documents.append((Path("example-he/other.xml"), duplicate))
                elif corruption == "caption_annotation":
                    provider.xpath("//tei:note", namespaces=NS)[0].set(
                        "target", "#asterisk"
                    )
                elif corruption == "delayed_caption":
                    provider.xpath(
                        "//tei:milestone[@corresp=$s]", namespaces=NS, s=LOCAL + "/one"
                    )[0].tail = "Words before the role label "
                elif corruption == "outside_work":
                    wrapper = provider.xpath(
                        "//tei:div[@corresp=$s]", namespaces=NS, s=LOCAL + "/printing"
                    )[0]
                    etree.SubElement(wrapper, "{" + T + "}p").text = "Unrelated words"
                elif corruption == "early_close":
                    line = provider.xpath("//tei:l", namespaces=NS)[1]
                    line.insert(
                        4, etree.Element("{" + T + "}milestone", unit="prayer-part")
                    )
                else:
                    etree.SubElement(provider, "{" + T + "}ref", target="#caption")
                spec["providers"]["he"]["before_c14n_sha256"] = _digest(provider)
                spec["providers"]["he"]["caption_prefixes"][LOCAL + "/one"] = {
                    "role": "urn:x-opensiddur:instruction:role/reader",
                    "caption": "reader",
                }
                before = [etree.tostring(root) for _, root in documents]
                with self.assertRaises(ValueError):
                    factor_marked_spans(documents, spec)
                self.assertEqual(
                    [etree.tostring(root) for _, root in documents], before
                )
