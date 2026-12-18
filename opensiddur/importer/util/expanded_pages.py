"""An expanded book carries no edition's page breaks (#453).

An expanded book (``siddur_expanded``, ``machzor_expanded``) may set any edition's words, by
its transclusion priorities, so a page break of one edition in its own files would link that
edition's scan beside another's words. Its pages come only from the texts it transcludes:
each text's own file holds a break per printing, and where a transcluded text begins on a
page its range holds no break of, the compiler sets the page in force there (``p:opening``).
"""

from lxml import etree

_PB = "{http://www.tei-c.org/ns/1.0}pb"


def drop_page_breaks(root: etree._Element) -> int:
    """Remove every ``tei:pb`` in ``root``, keeping the text after each; return how many."""
    removed = 0
    for pb in list(root.iter(_PB)):
        parent, tail = pb.getparent(), pb.tail
        if tail:
            previous = pb.getprevious()
            if previous is not None:
                previous.tail = (previous.tail or "") + tail
            else:
                parent.text = (parent.text or "") + tail
        parent.remove(pb)
        removed += 1
    return removed
