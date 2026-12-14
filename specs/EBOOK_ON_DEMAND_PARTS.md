# Electronic books built in parts, on demand

Status: parts, the window, contents and links implemented (opensiddur-processor#423, step 4,
order of work 1–4), and measured by `measure.py`.

## Problem

A browser builds every element of a page before its scripts run. The expanded siddur of
release v20261201 has 1.1 million elements (77 MB) and a Kindle Fire HD 8 runs out of memory
building them. The Birnbaum siddur, 92,000 elements, opens. `content-visibility: auto` saves
layout, not the parse. The fix is to keep most of the book out of the DOM until it is read.

## Goal

One self-contained HTML file, as today, that opens on a low-memory device: offline, from
`file://`, `content://`, email or a USB stick. Its live DOM holds only a window of the book,
whatever the book's size. Conditions, the calendar, settings, contents and links work as now.

Out of scope here: a PWA (step 5, which reuses the parts), whole-book search (deferred by
Efraim, 2026-12-13), whole-book print (the PDF and the scripts-off book cover it).

## Two books from one build

`electronic.layout` in the settings file (new, `whole` by default):

- `whole`: today's book, unchanged. Reads with scripts off, prints whole.
- `parts`: the book in parts, below. Needs scripts; without them it shows its first part and
  a notice that the rest needs scripts (and where to get the whole book or the PDF).

A settings file can build either; `books.py` can build both from one settings file later if
wanted (`<book>-<variant>-parts-<tag>.html`). Efraim (2026-12-13): two versions, one with
scripts and one without, is acceptable.

## Parts

`html.py` renders the whole `main` as today, then cuts it into parts:

- A **part** is a run of top-level children of `main` (and, inside a large section, of that
  section), ending at a heading of level ≤ `contentsDepth` once the part has at least
  `PART_TARGET` elements (start: 5,000), never inside a row (`.par`), a table, a list or a
  poem. The heading that ends a part starts the next one.
- Each part keeps the ancestors it was cut from as a **frame**: the opening tags of the
  enclosing `section`s (with their classes, so condition classes still apply), so a part is
  well-formed HTML on its own and inserts where its frame says.
- **Repeated text is stored once.** The expanded siddur repeats 16 of its 33 MB of
  primary-column text, mostly Torah readings that repeat across occasions. Each occasion keeps
  its own section, heading, aliyot and rows (whose `r<n>` classes the condition rules use), so
  the repeats are not whole parts or whole rows but long runs of text between those. A run of
  at least 200 characters that an earlier part's stored text holds as plain text is stored as
  a reference, `U+E000part,start,lengthU+E001` (private-use characters; a book holding them is
  stored without references). Runs are found by the 64 characters at a tag's start, then
  extended both ways. A part refers to at most four earlier parts, those it takes the most
  from, since the device unpacks each to rebuild it. The full undated expanded siddur: parts
  12.3 MB packed before, 8.4 MB after; the file 20.0 MB, 16.1 MB.

## Storage in the file

```html
<script type="application/json" id="os-parts">{"parts": […], "outline": […], "ids": "…"}</script>
```

- `os-parts` (as built): one JSON object. `parts` is each part as its own gzip stream,
  base64-encoded, unpacked only when built (`DecompressionStream("gzip")`: Chrome 80,
  Firefox 113, Safari 16.4), so the device keeps the rest as compact text. `outline` is each
  part's element count and headings (level, text, id, `data-section`, and the classes of the
  heading and everything around it). `ids` is a packed map from every id and page label to
  the first part holding it, unpacked when a link first needs it. For the expanded siddur:
  12 MB of packed parts, 2.2 MB of outline, a 20 MB file against 77 MB.
- `os-book` stays as today (expressions, scopes, rows, sections, headings): it is indexed by
  row and section number, which the parts keep.

## The reader (`reader.js`, new `parts.js`)

- **Window.** The DOM holds the part at the reader's place and one on each side. An
  `IntersectionObserver` on sentinels at the window's edges loads the next part before the
  reader reaches it and removes a part two parts out of view. Removing keeps a placeholder of
  the measured height so the scroll position does not jump; the existing keep-in-place logic
  (`keepInPlace`, `holdNearRows`) settles it after layout.
- **Parts that show nothing.** On a given day most of the expanded siddur is hidden: whole
  runs of parts hold only other days' readings. Counting those toward the window let a run of
  them push the reader's own part out, leaving only the back matter (seen on 30 Kislev, the
  sixth day of Ḥanukkah, after the Kaddish after Hallel). A part that shows nothing is kept as
  an empty placeholder that does not count; a part near the screen (1.5 screens) is never
  removed; at most six parts showing text are held. Each part's outline entry lists `covers`,
  the condition classes around each of its blocks, so the device knows a part is hidden today
  without unpacking it. When the settings change, only the part on screen is kept, and the
  edges build its neighbours again.
- **Conditions** need no new code: they are CSS rules (`#os-cond-live`) over classes the part
  HTML already carries. `allRows` and other cached `querySelectorAll` results become per-part
  or are recomputed on insert.
- **Contents** come from `os-outline`, not the DOM. A heading is listed when its condition
  classes are shown under the current states (`OSCond`), as `getClientRects()` decides today,
  and `sectionsShown` still applies. Choosing one loads that part (and its neighbours) and
  scrolls to it.
- **Links and the start page.** A hash (`#urn:…`, `#note-…`, a page label) is looked up in the
  outline's id index, the part loaded, then scrolled to. "Today" (the calendar's start) works
  the same way, from the part holding the first shown passage of the current service.
- **Notes** (`popover`) and the scan viewer work inside a part as now.
- **Memory budget:** at most three parts, about 15,000 elements, in the DOM at once, plus the
  unpacked part strings (about 2 bytes per character of the 77 MB of HTML in the worst case,
  less after deduplication). Measure on the device; if the strings are too much, keep the
  gzip stream and unpack parts by index instead (split the stream into one gzip member per
  part).

## Tests

- Python: cutting is lossless (concatenating every part into its frame reproduces `main`
  byte for byte, modulo deduplicated fill-ins); no part is cut inside a row, table or list;
  deduplication round-trips; the outline indexes every id in `main`.
- JS under Node (as the agreement tests do): unpack and fill-in round-trip against Python's
  output.
- Browser (Playwright, skipped without it): a parts book loads with fewer than 20,000 live
  elements; contents, a `#urn` link and the calendar's start land on the right passage;
  scrolling through a part boundary loads the next part and keeps the reader's place.
- `measure.py` reports a book in parts without a flag: the page without its parts plus the
  heaviest run of three parts (MAX_BUILT), and of six (MAX_HELD); `--max-elements` applies to
  the heavier of loading and the three-part window. The full expanded siddur: 5,100 elements
  at load, 84 parts of at most 16,057, 47,465 with three built, at most 94,200 with six.

## Order of work

1. `electronic.layout: parts` and the cutter in `html.py`, writing parts and outline; reader
   loads every part at once (proves the format, no memory gain yet).
2. The window: load and unload around the reader's place.
3. Contents, links and the start page from the outline.
4. Deduplication of repeated parts.
5. Release: build the expanded siddur both ways; device check on the Kindle Fire.
