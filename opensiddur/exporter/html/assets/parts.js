/*
 * An electronic book laid out in parts (electronic.layout: parts; opensiddur-processor#423).
 *
 * The text is not in the page: each part is a gzip stream, base64-encoded, in
 * <script id="os-parts">, and only the parts around the reader's place are built. The first
 * part is written into the page, so that the book shows something without scripts. As the
 * reader nears either end of what is built, the next part is unpacked and added, and the part
 * farthest away is removed, keeping MAX_BUILT parts that show text in the page. The reader's
 * place is kept where it is on the screen when a part is added or removed above it.
 *
 * On a given day most of the expanded siddur is hidden: a part may hold only other days'
 * readings, and show nothing. Such a part is kept as an empty placeholder, which neither holds
 * elements nor counts toward MAX_BUILT; the outline says which parts are hidden on a day
 * (covers), so most are never unpacked. When the settings change, only the part on screen is
 * kept, and its neighbours are built again as the reader reads. A part
 * near the screen is never removed, however many are built, so that a run of parts showing
 * little cannot push the reader's own part out; at most MAX_HELD parts are held, though.
 *
 * Nothing here decides what shows: the parts carry the classes the condition rules
 * (#os-cond-live) hide and show by, as the whole book does.
 *
 * window.OSParts is null for a book that is not in parts.
 */
(function () {
  "use strict";

  var source = document.getElementById("os-parts");
  if (!source) {
    window.OSParts = null;
    return;
  }
  var data = JSON.parse(source.textContent);
  var main = document.querySelector("main.os-book");
  var MAX_BUILT = 3;  // parts showing text, as the reader reads on
  var MAX_HELD = 6;   // parts showing text, however little each shows
  var NEAR = 1.5;     // screens: a part this near the screen is not removed
  var count = data.parts.length;
  var low = 0, high = 0;  // the parts built: low..high, in order
  var busy = Promise.resolve();
  var ids = null;  // id -> part, unpacked when a link first needs it
  // Unpacked parts, as stored, the most recently used last, so that scrolling back and forth
  // over a boundary, or rebuilding parts that refer to the same earlier part, does not unpack
  // the same part again and again.
  var cache = [];
  var CACHE_SIZE = 5;

  function bytes(base64) {
    var binary = atob(base64);
    var array = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i++) array[i] = binary.charCodeAt(i);
    return array;
  }

  function unpackText(base64) {
    var stream = new Blob([bytes(base64)]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).text();
  }

  // A part's stored text, unpacked.
  function stored(number) {
    var hit = cache.find(function (entry) { return entry.number === number; });
    if (hit) {
      cache.splice(cache.indexOf(hit), 1);
      cache.push(hit);
      return Promise.resolve(hit.text);
    }
    return unpackText(data.parts[number]).then(function (text) {
      cache.push({ number: number, text: text });
      if (cache.length > CACHE_SIZE) cache.shift();
      return text;
    });
  }

  // A run of text an earlier part holds is stored as a reference to it (parts.py,
  // store_repeats): U+E000 part,start,length U+E001, into that part's stored text.
  var REFERENCE = /\uE000(\d+),(\d+),(\d+)\uE001/g;

  // A part's text, rebuilt from its stored text and the parts it refers to.
  function unpack(number) {
    return stored(number).then(function (text) {
      var sources = {};
      text.replace(REFERENCE, function (match, part) { sources[part] = null; return match; });
      var names = Object.keys(sources);
      if (!names.length) return text;
      return Promise.all(names.map(function (part) { return stored(Number(part)); }))
        .then(function (texts) {
          names.forEach(function (part, i) { sources[part] = texts[i]; });
          return text.replace(REFERENCE, function (match, part, start, length) {
            start = Number(start);
            return sources[part].slice(start, start + Number(length));
          });
        });
    });
  }

  function container(number) {
    return main.querySelector(':scope > .os-part[data-part="' + number + '"]');
  }

  function build(number, html) {
    var element = document.createElement("div");
    element.className = "os-part";
    element.dataset.part = String(number);
    element.innerHTML = html;
    return element;
  }

  // The first passage on screen, to keep in place while parts above it change.
  function screenAnchor() {
    var parts = main.querySelectorAll(":scope > .os-part");
    for (var i = 0; i < parts.length; i++) {
      var box = parts[i].getBoundingClientRect();
      if (box.bottom > 0) {
        var x = box.left + box.width / 2;
        var hit = document.elementFromPoint(x, Math.max(1, box.top + 1));
        var element = hit && main.contains(hit) ? hit : parts[i];
        return { element: element, top: element.getBoundingClientRect().top };
      }
    }
    return null;
  }

  function keeping(change) {
    var held = screenAnchor();
    change();
    if (held && held.element.isConnected) {
      var moved = held.element.getBoundingClientRect().top - held.top;
      if (Math.abs(moved) > 0.5) window.scrollBy(0, moved);
    }
  }

  function changed() {
    document.dispatchEvent(new CustomEvent("os-parts-change", { detail: { low: low, high: high } }));
  }

  function serially(task) {
    busy = busy.then(task, task);
    return busy;
  }

  // The classes hidden now, by the rules in force (as reader.js reads them for the contents).
  var hiddenSet = null;
  function hidden() {
    if (hiddenSet) return hiddenSet;
    var live = document.getElementById("os-cond-live");
    var fallback = document.getElementById("os-cond-default");
    var css = fallback && !fallback.disabled ? fallback.textContent : (live ? live.textContent : "");
    hiddenSet = new Set();
    css.split("}").forEach(function (rule) {
      var at = rule.indexOf("{");
      if (at < 0 || !/display\s*:\s*none/.test(rule.slice(at))) return;
      rule.slice(0, at).split(",").forEach(function (selector) {
        selector = selector.trim();
        if (/^\.[\w-]+$/.test(selector)) hiddenSet.add(selector.slice(1));
      });
    });
    return hiddenSet;
  }

  // A part known from its outline to show nothing today (parts.py, covers): it is not unpacked.
  function knownEmpty(number) {
    var covers = data.outline[number].covers;
    if (!covers || !covers.length) return false;
    var classes = hidden();
    return covers.every(function (cover) {
      return cover.some(function (name) { return classes.has(name); });
    });
  }

  function placeholder(number) {
    var element = build(number, "");
    element.setAttribute("data-empty", "");
    return element;
  }

  // A part's text, or null for a part known to show nothing.
  function textOf(number) {
    return knownEmpty(number) ? Promise.resolve(null) : unpack(number);
  }

  function emptyPart(element) {
    return element.hasAttribute("data-empty");
  }

  // A part whose every passage is hidden today is emptied, to be filled again when the
  // settings change (refill).
  function settle(element) {
    if (element.offsetHeight === 0 && element.firstChild) {
      element.textContent = "";
      element.setAttribute("data-empty", "");
    }
  }

  function showing() {
    var n = 0;
    for (var i = low; i <= high; i++) {
      var element = container(i);
      if (element && !emptyPart(element)) n++;
    }
    return n;
  }

  function nearScreen(element) {
    var box = element.getBoundingClientRect();
    var screen = window.innerHeight;
    return box.bottom > -NEAR * screen && box.top < (1 + NEAR) * screen;
  }

  // Remove parts from one end while more than MAX_BUILT show text, stopping at one near the
  // screen. Empty placeholders at that end go with them.
  function trim(fromTop) {
    while (low < high) {
      var end = container(fromTop ? low : high);
      if (!emptyPart(end) && (showing() <= MAX_BUILT || nearScreen(end))) return;
      if (fromTop) {
        keeping(function () { end.remove(); });
        low++;
      } else {
        end.remove();
        high--;
      }
    }
  }

  var queued = { forward: false, backward: false };

  function forward() {
    if (queued.forward) return busy;
    queued.forward = true;
    return serially(function () {
      queued.forward = false;
      if (high + 1 >= count) return null;
      trim(true);
      if (showing() >= MAX_HELD) return null;
      var number = high + 1;
      return textOf(number).then(function (html) {
        if (number !== high + 1) return;
        var element = html === null ? placeholder(number) : build(number, html);
        main.appendChild(element);
        settle(element);
        high = number;
        trim(true);
        observe();
        changed();
      });
    });
  }

  function backward() {
    if (queued.backward) return busy;
    queued.backward = true;
    return serially(function () {
      queued.backward = false;
      if (low <= 0) return null;
      trim(false);
      if (showing() >= MAX_HELD) return null;
      var number = low - 1;
      return textOf(number).then(function (html) {
        if (number !== low - 1) return;
        var first = container(low);
        var element = html === null ? placeholder(number) : build(number, html);
        keeping(function () {
          main.insertBefore(element, first);
          settle(element);
        });
        low = number;
        trim(false);
        observe();
        changed();
      });
    });
  }

  // Build the parts around one part, and nothing else: the reader goes there.
  function goTo(number) {
    number = Math.max(0, Math.min(count - 1, number));
    var here = container(number);
    if (number >= low && number <= high && here && !emptyPart(here)) return busy;
    return serially(function () {
      return unpack(number).then(function (html) {
        Array.prototype.slice.call(main.querySelectorAll(":scope > .os-part"))
          .forEach(function (part) { part.remove(); });
        main.appendChild(build(number, html));
        low = high = number;
        observe();
        changed();
      });
    });
  }

  // The settings changed what shows: keep only the part on screen, filled again if it was
  // empty, and let the edges build its neighbours as they do while reading, so that a change
  // that shows much more cannot build every placeholder at once.
  function refill() {
    return serially(function () {
      var held = screenAnchor();
      var element = held && held.element.closest(".os-part");
      var number = element && main.contains(element) ? Number(element.dataset.part) : low;
      var keep = container(number);
      if (!keep) return null;
      keeping(function () {
        Array.prototype.slice.call(main.querySelectorAll(":scope > .os-part"))
          .forEach(function (part) { if (part !== keep) part.remove(); });
      });
      low = high = number;
      var filled = emptyPart(keep) && !knownEmpty(number)
        ? unpack(number).then(function (html) {
            keeping(function () {
              keep.removeAttribute("data-empty");
              keep.innerHTML = html;
            });
          })
        : Promise.resolve();
      return filled.then(function () {
        keeping(function () { settle(keep); });
        observe();
        changed();
      });
    });
  }

  var liveStyle = document.getElementById("os-cond-live");
  if (liveStyle && "MutationObserver" in window) {
    new MutationObserver(function () {
      hiddenSet = null;
      refill();
    })
      .observe(liveStyle, { childList: true, characterData: true, subtree: true });
  }

  // Watch the ends of what is built: a part is added before the reader reaches an end.
  var observer = "IntersectionObserver" in window
    ? new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          if (!entry.isIntersecting) return;
          if (entry.target === bottom) forward();
          else if (entry.target === top) backward();
        });
      }, { rootMargin: "150% 0px 150% 0px" })
    : null;
  var top = document.createElement("div"), bottom = document.createElement("div");
  top.className = bottom.className = "os-part-edge";
  function observe() {
    main.insertBefore(top, main.firstChild);
    main.appendChild(bottom);
    if (!observer) return;
    // Observed afresh, so that an edge still on screen after a change reports again.
    observer.unobserve(top);
    observer.unobserve(bottom);
    observer.observe(top);
    observer.observe(bottom);
  }

  // An edge that stays on screen reports once; when a part was not added then (MAX_HELD), the
  // reader's scrolling asks again.
  var checking = false;
  window.addEventListener("scroll", function () {
    if (checking) return;
    checking = true;
    window.requestAnimationFrame(function () {
      checking = false;
      var screen = window.innerHeight;
      if (bottom.getBoundingClientRect().top < (1 + NEAR) * screen) forward();
      if (top.getBoundingClientRect().bottom > -NEAR * screen) backward();
    });
  }, { passive: true });

  function partOf(id) {
    var ready = ids ? Promise.resolve(ids) : unpackText(data.ids).then(function (text) {
      ids = JSON.parse(text);
      return ids;
    });
    return ready.then(function (map) {
      return Object.prototype.hasOwnProperty.call(map, id) ? map[id] : null;
    });
  }

  // The first part is in the page already, written there for a reader without scripts.
  // Without it, nothing is built yet, and the first edge on screen builds it.
  if (!container(0)) high = -1;
  observe();

  window.OSParts = {
    count: count,
    outline: data.outline,
    goTo: goTo,
    partOf: partOf,
    built: function () { return { low: low, high: high }; },
  };
})();
