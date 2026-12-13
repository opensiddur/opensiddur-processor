/*
 * An electronic book laid out in parts (electronic.layout: parts; opensiddur-processor#423).
 *
 * The text is not in the page: each part is a gzip stream, base64-encoded, in
 * <script id="os-parts">, and only the parts around the reader's place are built. The first
 * part is written into the page, so that the book shows something without scripts. As the
 * reader nears either end of what is built, the next part is unpacked and added, and the part
 * farthest away is removed, keeping at most MAX_BUILT parts in the page. The reader's place is
 * kept where it is on the screen when a part is added or removed above it.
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
  var MAX_BUILT = 3;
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

  function forward() {
    return serially(function () {
      if (high + 1 >= count) return null;
      var number = high + 1;
      return unpack(number).then(function (html) {
        if (number !== high + 1) return;
        main.appendChild(build(number, html));
        high = number;
        if (high - low + 1 > MAX_BUILT) {
          var first = container(low);
          keeping(function () { first.remove(); });
          low++;
        }
        observe();
        changed();
      });
    });
  }

  function backward() {
    return serially(function () {
      if (low <= 0) return null;
      var number = low - 1;
      return unpack(number).then(function (html) {
        if (number !== low - 1) return;
        var first = container(low);
        keeping(function () { main.insertBefore(build(number, html), first); });
        low = number;
        if (high - low + 1 > MAX_BUILT) {
          container(high).remove();
          high--;
        }
        observe();
        changed();
      });
    });
  }

  // Build the parts around one part, and nothing else: the reader goes there.
  function goTo(number) {
    number = Math.max(0, Math.min(count - 1, number));
    if (number >= low && number <= high) return busy;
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
