// Typst spike for opensiddur-processor#86: the layout library a converted book imports.
// Everything a book sets is read from `cfg`, built by emit.py from the settings file.

#let cfg = json(bytes(sys.inputs.at("cfg", default: "{}")))
#let get(k, d) = { let v = cfg.at(k, default: d); if v == none { d } else { v } }

// Per-column line numbers: the "lines" pass numbers one side natively and records where each
// number fell; the final pass numbers the right side natively and places the left side's
// numbers from the recorded positions (see README).
#let ln-pass = sys.inputs.at("ln-pass", default: "final")   // "L" | "final"
#let ln-data = if "ln-file" in sys.inputs { json(sys.inputs.at("ln-file")) } else { (:) }
#let ln-first = get("ln_first", 5)
#let ln-inc = get("ln_increment", 5)
#let ln-shown(n) = n >= ln-first and calc.rem(n - ln-first, ln-inc) == 0
#let start-page = int(sys.inputs.at("page", default: "1"))
#let start-fn = int(sys.inputs.at("fn", default: "0"))
#let carried = json(bytes(sys.inputs.at("carry", default: "{}")))

// fonts.<script>: the face chain, and the first face's normal_size (a face's own normal
// size scales it as LuaLaTeX does: set at base × 11 / normal_size). Typst takes one size
// for a whole fallback chain, so the fallbacks cannot each get their own.
#let chain(key, d) = { let c = get(key + "_fonts", none); if c == none { d } else { c.map(e => e.at(0)) } }
#let scale-of(key) = { let c = get(key + "_fonts", none); if c == none or c.at(0).at(1) == none { 1 } else { 11 / c.at(0).at(1) } }
#let hebrew = chain("hebrew", ("Frank Ruehl CLM", "Ezra SIL", "SBL Hebrew", "FreeSerif"))
#let latin = chain("latin", ("Linux Libertine O", "TeX Gyre Pagella", "FreeSerif"))
#let he-scale = scale-of("hebrew")
#let en-scale = scale-of("latin")
#let base = get("base_size", 10.91) * 1pt
#let margins = get("margins_pt", (top: 95.0, bottom: 142.6, inside: 110.2, outside: 73.4))

#let he(body) = align(right, { set text(font: hebrew + latin, lang: "he", dir: rtl, size: he-scale * 1em); body })
#let en-i(body) = { set text(font: latin + hebrew, lang: "en", dir: ltr); body }
#let en(body) = align(left, { set text(font: latin + hebrew, lang: "en", dir: ltr, size: en-scale * 1em); body })

#let page-he(n) = numbering("א", n)
// Headings of the second text of a pair carry <head-R>; everything else is the first text's.
#let is-alt(h) = h.has("label") and h.label == <head-R>
#let heads-before(alt) = query(heading).filter(h => h.location().page() <= here().page() and is-alt(h) == alt)
#let head-at(level) = {
  let hs = heads-before(false).filter(h => h.level == level)
  if hs.len() > 0 { hs.last().body } else { carried.at("head" + str(level), default: "") }
}
#let section-title(alt) = {
  let hs = heads-before(alt)
  if hs.len() > 0 { hs.last().body } else { carried.at(if alt { "section-alt" } else { "section" }, default: "") }
}
// The printed page number: the physical page in this window, shifted to where the window
// starts in the book (less the parity blank a window may open with).
#let pageno() = here().page() - (if calc.even(start-page) { 1 } else { 0 }) + start-page - 1

#let code-value(c) = {
  if c == "page" { str(pageno()) }
  else if c == "page-hebrew" { page-he(pageno()) }
  else if c.starts-with("head") and c.len() == 5 { head-at(int(c.slice(4))) }
  else if c == "section-title" { section-title(false) }
  else if c == "section-title-alt" { section-title(true) }
  else { "" }
}
#let slot(spec) = {
  if spec == none { return [] }
  let body = spec.parts.map(((kind, v)) => if kind == "code" { code-value(v) } else { v }).join()
  if spec.at("lang", default: "he") == "en" { en-i(body) } else { text(font: hebrew + latin, lang: "he", dir: rtl, body) }
}
// A running head or foot: `all`, or `odd`/`even` (odd = recto), each with left/center/right.
#let running(spec) = {
  let side = if spec.keys().contains("all") { spec.all } else if calc.odd(pageno()) { spec.at("odd", default: (:)) } else { spec.at("even", default: (:)) }
  set text(size: 0.9em)
  set text(dir: ltr)
  grid(columns: (1fr, auto, 1fr), column-gutter: 1em, align: (left, center, right),
    slot(side.at("left", default: none)), slot(side.at("center", default: none)), slot(side.at("right", default: none)))
}
#let sidehead(side, level, body) = if side == "R" [#heading(level: level, outlined: false, body) <head-R>] else [#heading(level: level, body)]
#let ln-record(n) = context [#metadata((here().page(), here().position().y.pt(), here().position().x.pt(), n))<ln>#if ln-shown(n) { str(n) }]
#let ln-native(n) = if ln-shown(n) { str(n) }

#let setup(body) = {
  set document(title: get("title", ""))
  set page(
    paper: get("paper", "us-letter"),
    binding: if get("binding", "right") == "right" { right } else { left },
    // The book class's letterpaper 11pt text block, as the LuaLaTeX backend sets it.
    margin: { let m = margins; (inside: m.inside * 1pt, outside: m.outside * 1pt, top: m.top * 1pt, bottom: m.bottom * 1pt) },
    header: context {
      if here().page() == 1 and start-page == 1 { return }
      // A page with nothing on it (the blank before a spread) has no running head.
      let p = here().page()
      if get("layout", "pairs") == "pages" and query(<inked>).all(m => m.location().page() != p) and query(heading).all(h => h.location().page() != p) { return }
      running(get("header", (:)))
    },
    footer: context {
      let p = here().page()
      if get("layout", "pairs") == "pages" and query(<inked>).all(m => m.location().page() != p) and query(heading).all(h => h.location().page() != p) { return }
      running(get("footer", (all: (center: (lang: "en", parts: (("code", "page"),))))))
    },
    foreground: context {
      if ln-pass != "final" { return }
      let rows = ln-data.at(str(here().page()), default: ())
      for (y, x, n) in rows {
        if ln-shown(n) { place(top + left, dx: x * 1pt, dy: y * 1pt, text(size: 0.8em, str(n))) }
      }
    },
  )
  set text(size: base, font: hebrew + latin, lang: "he")
  set par(justify: true, spacing: { let e = get("par_spacing_em", none); if e == none { 0.5em } else { e * 1em } }, leading: get("leading", 0.6em))
  set par.line(numbering: none, numbering-scope: "page", number-clearance: 1em)
  show footnote.entry: set par.line(numbering: none)
  show footnote.entry: it => {
    if it.note.has("label") and it.note.label == <en-note> { set text(dir: ltr, lang: "en"); it } else { it }
  }
  set footnote.entry(separator: line(length: 30%, stroke: 0.4pt))
  show heading: it => block(width: 100%, below: 0.6em, align(center, text(weight: "bold",
    size: (1.73em, 1.44em, 1.2em, 1em).at(calc.min(it.level, 4) - 1), it.body)))
  if calc.even(start-page) { page(header: none, footer: none)[] }
  counter(footnote).update(start-fn)
  body
}

// A column's own line numbers: the left column is numbered in the lines pass, the right
// one in the final pass; both in their own outer margin.
#let col(side, body) = {
  if side == "L" and ln-pass == "L" { set par.line(numbering: ln-record, number-margin: left); body }
  else if side == "R" and ln-pass == "final" { set par.line(numbering: ln-native, number-margin: right); body }
  else { body }
}
#let colw = { let c = get("column_width", "43%"); if type(c) == str { float(c.trim("%")) * 1% } else { c } }
// parallel.layout: interleaved — each translation block after its block, smaller and
// indented on both sides, numbered in one series in one margin (primary only by default).
#let interleave(l, r) = {
  let num = if ln-pass == "final" { ln-native } else { none }
  let both = get("il_line_numbers", "primary") == "both"
  let ind = get("il_indent_em", 1) * 1em
  { set par.line(numbering: num, number-margin: left); block(below: get("il_spacing_em", 0.25) * 1em, l) }
  { set par.line(numbering: if both { num } else { none }, number-margin: left)
    set text(size: 0.913em)
    block(pad(left: ind, right: ind, r)) }
}
#let pair-cols(l, r) = context {
  let w = colw
  // As the LuaLaTeX output sets them: the primary text in the left column, the parallel
  // text in the right, whatever the book's direction (the grid is laid out left to right).
  set text(dir: ltr)
  grid(columns: (w, 1fr, w), [#col("L", l)], [], [#col("R", r)])
}
// Rubrics ending a pair, set as a row of their own that stays with the next block.
#let pair(l, r) = if get("layout", "pairs") == "interleaved" { interleave(l, r) } else { pair-cols(l, r) }
#let pair-sticky(l, r) = block(sticky: true, pair(l, r))
#let full(body) = body
#let vno(n) = [#super(en-i[#n])#h(0.15em)]
#let chno(n) = text(size: 1.2em, weight: "bold", en-i[#n]) + h(0.2em)
#let aliyah(t) = [*\[#t\]*#h(0.2em)]
#let rubric(t) = text(weight: "bold", t)
#let blk(i) = [#metadata(i)<blk>]
#let blkpos(i) = context [#metadata((i, here().page(), here().position().y.pt()))<blk>]

// ---- Facing pages (parallel.layout: pages) ------------------------------------------------
// The footnotes a piece of content holds, so their space can be reserved when packing.
#let notes-of(c) = {
  if type(c) != content { return () }
  if c.func() == footnote { return (c.body,) }
  let found = ()
  for (k, v) in c.fields() {
    if type(v) == content { found += notes-of(v) }
    else if type(v) == array { for x in v { found += notes-of(x) } }
  }
  found
}
#let facing-gap = 0.5em
// One run of aligned pairs on facing pages: the first text on versos, the second on rectos.
// Each pair starts level on both pages; a page holds as many pairs as fit with their notes.
#let facing(pairs) = context {
  let m = margins
  let w = page.width - (m.inside + m.outside) * 1pt
  let avail = page.height - (m.top + m.bottom) * 1pt
  let gap = facing-gap.to-absolute()
  let note-h(c) = {
    let ns = notes-of(c)
    if ns.len() == 0 { 0pt } else {
      measure(block(width: w, { set text(size: 0.8em); for n in ns { par(n) } })).height + ns.len() * 0.5em.to-absolute()
    }
  }
  let sep = 1.5em.to-absolute()
  let spreads = ((),)
  let (ul, ur, nl, nr) = (0pt, 0pt, 0pt, 0pt)
  for p in pairs {
    let (l, r) = (p.at(0), p.at(1))
    // A sticky pair (rubrics introducing what follows) does not end a spread.
    let sticky = p.len() > 2 and p.at(2)
    let hl = measure(block(width: w, l)).height
    let hr = measure(block(width: w, r)).height
    let h = calc.max(hl, hr)
    let (dl, dr) = (note-h(l), note-h(r))
    let need-l = ul + h + nl + dl + (if nl + dl > 0pt { sep } else { 0pt })
    let need-r = ur + h + nr + dr + (if nr + dr > 0pt { sep } else { 0pt })
    if (need-l > avail or need-r > avail) and spreads.last().len() > 0 {
      let carried = ()
      while spreads.last().len() > 1 and spreads.last().last().at(5) {
        carried.insert(0, spreads.last().pop())
      }
      spreads.push(carried); (ul, ur, nl, nr) = (0pt, 0pt, 0pt, 0pt)
      for c in carried { ul += c.at(2) + gap; ur += c.at(2) + gap; nl += c.at(3); nr += c.at(4) }
    }
    spreads.last().push((l, r, h, dl, dr, sticky))
    ul += h + gap; ur += h + gap; nl += dl; nr += dr
  }
  // As in the LuaLaTeX output, the first text is on the even page, the left of the spread,
  // numbered at its left; the second on the odd page, numbered at its right.
  pagebreak(to: "even", weak: true)
  for (k, s) in spreads.enumerate() {
    if k > 0 { pagebreak() }
    { set par.line(numbering: ln-native, number-margin: left)
      [#metadata(none)<inked>]
      set text(dir: if get("first_dir", "rtl") == "ltr" { ltr } else { rtl })
      for (l, r, h, ..rest) in s { block(height: h, below: gap, l) } }
    pagebreak()
    { set par.line(numbering: ln-native, number-margin: right)
      [#metadata(none)<inked>]
      // A block's alignment follows the direction in force where the block is made, not
      // the direction set inside it, so the side's direction is set outside its blocks.
      set text(dir: if get("second_dir", "ltr") == "ltr" { ltr } else { rtl })
      for (l, r, h, ..rest) in s { block(height: h, below: gap, r) } }
  }
  pagebreak()
}
