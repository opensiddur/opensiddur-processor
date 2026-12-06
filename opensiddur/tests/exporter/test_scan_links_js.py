"""Visible source-page transitions are restored when the reader changes a route."""

import unittest

from opensiddur.tests.exporter.js_engine import require_node, run_js


class TestLiveSourceLinks(unittest.TestCase):
    def test_optional_route_and_hidden_column_are_reversible(self):
        node = require_node(self)
        result = run_js(
            node,
            r"""
          function element(parent, display) {
            return {nodeType: 1, parentElement: parent, display: display || "block"};
          }
          const body = element(null), optional = element(body), english = element(body);
          function link(parent, lane, page) {
            const classes = new Set();
            return Object.assign(element(parent), {
              getAttribute: n => n === "href" ? page : lane,
              classList: {add: x => classes.add(x), remove: x => classes.delete(x)},
              repeat: () => classes.has("scan-link-repeat")
            });
          }
          const links = [link(body, "he", "298"), link(optional, "he", "300"),
            link(body, "he", "300"), link(english, "en", "300"),
            link(body, "he", "298")];
          const doc = {documentElement: {setAttribute: () => {}}, querySelectorAll: () => links,
            defaultView: {getComputedStyle: n => ({display: n.display, visibility: "visible"})}};
          const states = [];
          function capture() { OSScanLinks.refresh(doc); states.push(links.map(l => l.repeat())); }
          capture();
          optional.display = "none"; english.display = "none"; capture();
          optional.display = "block"; english.display = "block"; capture();
          return states;
        """,
            scripts=("scan_links.js",),
        )
        self.assertEqual(
            result,
            [
                [False, False, True, False, False],
                [False, False, False, False, False],
                [False, False, True, False, False],
            ],
        )


class TestNoScriptSourceLinks(unittest.TestCase):
    def test_default_route_and_settled_condition_rubric(self):
        from lxml import etree

        from opensiddur.exporter.html.html import default_scan_links

        link = lambda page: (
            '<a class="scan-link" data-scan-lane="he" href="' + page + '"></a>'
        )
        main = (
            link("298")
            + '<div class="c0">'
            + link("300")
            + "</div>"
            + '<div class="m1"><span class="rubric">'
            + link("302")
            + "</span></div>"
            + link("300")
        )
        for css, repeat in [
            (".c0,.m0{display:none}\n.m1 > .rubric{display:none}\n", False),
            (".m1 > .rubric{display:none}\n", True),
        ]:
            with self.subTest(css=css):
                result = etree.HTML(default_scan_links(main, css))
                links = result.xpath("//a")
                self.assertEqual(
                    links[-1].get("data-scan-default-repeat") == "true", repeat
                )
                self.assertEqual(
                    [n.get("href") for n in links], ["298", "300", "302", "300"]
                )
