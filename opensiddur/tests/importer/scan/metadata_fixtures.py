"""Explicit semantic selectors for synthetic metadata fixtures."""

from lxml import etree

from opensiddur.importer.scan.amendments import caption_key


def metadata_binding(root, index):
    node = list(root.iter())[index]
    original = node
    parts = []
    while node is not None:
        qname = etree.QName(node)
        prefix = "tei" if qname.namespace == "http://www.tei-c.org/ns/1.0" else "j"
        piece = prefix + ":" + qname.localname
        parent = node.getparent()
        if parent is not None:
            siblings = [n for n in parent if n.tag == node.tag]
            if len(siblings) > 1:
                piece += "[" + str(siblings.index(node) + 1) + "]"
        parts.append(piece)
        node = parent
    return {
        "xpath": "/" + "/".join(reversed(parts)),
        "caption": caption_key("".join(original.itertext())),
    }
