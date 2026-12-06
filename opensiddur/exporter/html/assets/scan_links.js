/* Source links follow the currently visible page sequence, independently per edition. */
(function (root) {
  "use strict";
  function refresh(doc) {
    var view = doc.defaultView;
    if (!view || !view.getComputedStyle) return;
    doc.documentElement.setAttribute("data-scan-live", "true");
    var links = Array.from(doc.querySelectorAll(".scan-link[data-scan-lane]"));
    // Restore candidates before checking visibility: a previously repeated page may now
    // be the first visible occurrence after a conditional passage was hidden.
    links.forEach(function (link) { link.classList.remove("scan-link-repeat"); });
    var hidden = new WeakMap();
    function isHidden(node) {
      if (!node || node.nodeType !== 1) return false;
      if (hidden.has(node)) return hidden.get(node);
      var style = view.getComputedStyle(node);
      var value = style.display === "none" || style.visibility === "hidden" ||
        style.visibility === "collapse" || isHidden(node.parentElement);
      hidden.set(node, value);
      return value;
    }
    var pages = new Map();
    links.forEach(function (link) {
      if (isHidden(link)) return;
      var lane = link.getAttribute("data-scan-lane"), page = link.getAttribute("href");
      if (pages.get(lane) === page) link.classList.add("scan-link-repeat");
      pages.set(lane, page);
    });
  }
  var api = {refresh: refresh};
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.OSScanLinks = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
