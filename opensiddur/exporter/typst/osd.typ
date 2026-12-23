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
// line_numbers.unit: page restarts the count on each page; section counts on through the
// book, each window continuing from the last (lnL: the first text's series, lnR: the
// second column's).
#let ln-scope = if get("ln_unit", "page") == "section" { "document" } else { "page" }
#let ln-off = (L: int(sys.inputs.at("lnL", default: "0")), R: int(sys.inputs.at("lnR", default: "0")))
// line_numbers.enabled: false prints no number (the lines are still counted).
#let ln-shown(n) = get("ln_enabled", true) and n >= ln-first and calc.rem(n - ln-first, ln-inc) == 0
#let start-page = int(sys.inputs.at("page", default: "1"))
#let start-fn = int(sys.inputs.at("fn", default: "0"))
#let carried = json(bytes(sys.inputs.at("carry", default: "{}")))

// fonts.<script>: the face chain, and the first face's normal_size (a face's own normal
// size scales it as LuaLaTeX does: \\normalsize text in it is set at normal_size points,
// so every size is multiplied by normal_size / the class's normal size). Typst takes one size
// for a whole fallback chain, so the fallbacks cannot each get their own.
#let chain(key, d) = { let c = get(key + "_fonts", none); if c == none { d } else { c.map(e => e.at(0)) } }
#let scale-of(key) = { let c = get(key + "_fonts", none); if c == none or c.at(0).at(1) == none { 1 } else { c.at(0).at(1) / (get("base_size", 10.91) * 72.27 / 72) } }
#let hebrew = chain("hebrew", ("Frank Ruehl CLM", "Ezra SIL", "SBL Hebrew", "FreeSerif"))
#let latin = chain("latin", ("Linux Libertine O", "TeX Gyre Pagella", "FreeSerif"))
#let sans = ("FreeSans", "DejaVu Sans", "Liberation Sans")
#let he-scale = scale-of("hebrew")
#let en-scale = scale-of("latin")
#let base = get("base_size", 10.91) * 1pt
// The book class sets its text block nearer the binding: the inner margin is the narrow one.
// Baseline to baseline: the book class's \baselineskip at 11pt (13.6pt / 10.95pt), times
// typography.paragraphs.line_spacing (see setup).
#let baseline = get("baseline_em", 13.6 / 10.95) * 1em
// The named sizes (typography NamedSize) as fractions of the normal size, from the book
// class's ladder for page.base_font_size.
#let size-em = get("size_em", (:))
#let named-size(name, d) = size-em.at(name, default: d) * 1em
#let leading = baseline * get("line_spacing", 1.0) - 0.8em
#let margins = get("margins_pt", (top: 95.0, bottom: 142.6, inside: 73.4, outside: 110.2))

// typography.styles: each role sets only what it names (config.role_styles), and keeps the
// look of the text around it otherwise. A named size is relative to the normal size.
#let styles = get("styles", (:))
#let style-of(role) = styles.at(role, default: (:))
#let text-args(s) = {
  let a = (:)
  if "font" in s { a.insert("font", s.font + latin + hebrew) }
  if "size_pt" in s { a.insert("size", s.size_pt * 1pt) }
  else if "font_normal_pt" in s { a.insert("size", s.at("size_em", default: 1) * s.font_normal_pt * 1pt) }
  else if "size_em" in s { a.insert("size", s.size_em * 1em) }
  if "weight" in s { a.insert("weight", s.weight) }
  if "style" in s { a.insert("style", s.style) }
  a
}
#let styled(role, body) = {
  let s = style-of(role)
  let b = if s.at("smallcaps", default: false) { smallcaps(body) } else { body }
  let a = text-args(s)
  if a.len() == 0 { b } else { text(..a, b) }
}
#let align-of(role, d) = {
  let a = style-of(role).at("align", default: none)
  if a == none { d } else { (left: left, right: right, center: center, justify: start).at(a) }
}
// A role set on lines of its own: aligned, with its space above and below.
#let styled-block(role, body, d-align: start, above: 0.3em, below: 0.3em, sticky: false) = {
  let s = style-of(role)
  block(width: 100%, sticky: sticky, above: s.at("space_before", default: 0) * 1pt + above,
    below: s.at("space_after", default: 0) * 1pt + below, {
      set par(justify: s.at("align", default: none) == "justify", first-line-indent: 0pt)
      align(align-of(role, d-align), styled(role, body))
    })
}
// Raised text (tei:hi sup and the like): always raised, and reduced unless
// styles.highlight_superscript names a size.
#let raised(body) = if "size_em" in style-of("highlight_superscript") or "size_pt" in style-of("highlight_superscript") {
  text(baseline: -0.35em, styled("highlight_superscript", body))
} else { super(styled("highlight_superscript", body)) }

// typography.paragraphs.alignment: justified text keeps to its script's side; left, right
// and center are physical, whatever the script.
#let par-align = get("par_align", "justify")
#let text-side(d) = if par-align == "justify" { d } else { (left: left, right: right, center: center).at(par-align) }
#let he(body) = align(text-side(right), { set text(font: hebrew + latin, lang: "he", dir: rtl, size: he-scale * 1em); body })
#let en-i(body) = { set text(font: latin + hebrew, lang: "en", dir: ltr); body }
#let en(body) = align(text-side(left), { set text(font: latin + hebrew, lang: "en", dir: ltr, size: en-scale * 1em); body })

#let page-he(n) = numbering("א", n)
// Headings of the second text of a pair carry <head-R>; everything else is the first text's.
#let is-alt(h) = h.has("label") and (h.label == <head-R> or h.label == <head-T>)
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
// Facing pages are set as two documents, one per side ("L": versos, "R": rectos), whose
// pages are interleaved afterwards; page n of a side is spread n.
#let fside = sys.inputs.at("fside", default: "")
#let pageno() = if fside != "" { start-page + 2 * (here().page() - 1) + (if fside == "R" { 1 } else { 0 }) } else { here().page() - (if calc.even(start-page) { 1 } else { 0 }) + start-page - 1 }

// Front matter's folio: roman, counted again from i after each title page, as the book
// class's titlepage environment does.
#let front-folio() = {
  let ts = query(<osd-title>).map(m => m.location().page()).filter(p => p < here().page())
  if ts.len() > 0 { here().page() - ts.last() } else { here().page() }
}
#let code-value(c) = {
  if c == "page" { str(pageno()) }
  else if c == "page-roman" { numbering("i", front-folio()) }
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
// Page references and links. A label's page comes from this document when the label is in
// it, otherwise from the map the build made of the whole book (`labels`: label -> page).
// Links point at "osd-label:<label>"; the build turns them into named destinations.
#let labels-map = get("labels", (:))
#let anchor-label(l) = context [#metadata((l, pageno(), here().page(), here().position().y.pt()))<osd-anchor>]
#let page-ref(l) = context {
  let found = query(<osd-anchor>).filter(m => m.value.at(0) == l)
  let n = if found.len() > 0 { found.first().value.at(1) } else { labels-map.at(l, default: none) }
  // Digits in reading order even inside a Hebrew rubric.
  link("osd-label:" + l, en-i(if n == none { "??" } else { str(n) }))
}
#let ref-link(l, body) = link("osd-label:" + l, body)
// A bookmark: the build makes the PDF outline of the whole book from these.
#let bm(level, t) = context [#metadata((level, t, here().page(), here().position().y.pt(), pageno()))<osd-bm>]
// The table of contents, from the build's list of the book's headings (`toc`: level, title,
// page, bookmark number). It is set as its own front-matter document, so its length moves
// no page of the book. Each line runs left to right: title, leaders, page number.
#let osd-toc() = {
  let depth = get("toc_depth", 4)
  // Set outside the lines' blocks: a block takes its direction from where it is made.
  set text(dir: ltr)
  set align(left)
  align(center, text(weight: "bold", size: 1.44em, en-i[Contents]))
  v(1em)
  for (lv, t, pg, n) in get("toc", ()) {
    if lv > depth { continue }
    link("osd-label:osd-bm-" + str(n), block(below: 0.4em, {
      set text(dir: ltr, font: latin + hebrew)
      set par(justify: false)
      h((lv - 1) * 1.5em)
      // Left-to-right marks keep a Hebrew title from carrying the leaders and the number
      // into its right-to-left run.
      if lv == 1 { strong(t) } else { t }
      "\u{200E}"
      box(width: 1fr, repeat(gap: 0.3em)[.])
      "\u{200E}" + str(pg)
    }))
  }
}
// A heading of the first text (L), of the second in its own place (R), or of the second
// set under the first's as its translation (T, in styles.heading_translation).
#let sidehead(side, level, body) = if side == "R" [#heading(level: level, outlined: false, body) <head-R>] else if side == "T" [#heading(level: level, outlined: false, body) <head-T>] else [#heading(level: level, body)]
// line_numbers.numerals, in styles.line_number.
// Hebrew numerals are letters, read right to left wherever they are set.
#let ln-label(n) = styled("line_number", if get("ln_numerals", "arabic") == "hebrew" { text(dir: rtl, lang: "he", font: hebrew + latin, numbering("א", n)) } else { str(n) })
// The lines pass records each line of the first text: (page, y, x, n, kind), kind "c" for
// a column (placed where it fell) or "s" for text across the measure (placed in the margin
// line_numbers.margin names). n is this window's count; the window's offset is added
// where the number is printed.
#let ln-record(n) = context [#metadata((here().page(), here().position().y.pt(), here().position().x.pt(), n, "c"))<ln>#if ln-shown(n + ln-off.L) { ln-label(n + ln-off.L) }]
#let ln-record-s(n) = context [#metadata((here().page(), here().position().y.pt(), here().position().x.pt(), n, "s"))<ln>]
#let ln-native(n) = {
  if ln-scope == "document" { context [#metadata((here().page(), n))<lnr>] }
  if ln-shown(n + ln-off.R) { ln-label(n + ln-off.R) }
}

// The left and right margins of the page in hand, in points (a two-sided book's inside
// margin is at the binding).
#let page-lr() = {
  let m = margins
  if fside != "" {
    let even = calc.even(start-page + (if fside == "R" { 1 } else { 0 }))
    let bind-left = (get("binding", "right") == "right") == even
    if bind-left { (m.inside, m.outside) } else { (m.outside, m.inside) }
  } else if get("one_sided", false) { (m.inside, m.outside) }
  else {
    let recto = calc.odd(pageno())
    if (get("binding", "right") == "right") == recto { (m.outside, m.inside) } else { (m.inside, m.outside) }
  }
}

// typography.notes.mark: the series a note's mark is drawn from. The symbols are the
// traditional six, doubled, tripled... past the sixth, as the stylesheet sets them.
#let note-symbols = ("∗", "†", "‡", "§", "‖", "¶")
#let note-numbering = {
  let m = get("note_mark_series", "numeric")
  if m == "alpha" { "a" } else if m == "roman" { "i" }
  else if m == "symbol" { n => note-symbols.at(calc.rem(n - 1, 6)) * (calc.quo(n - 1, 6) + 1) }
  else { "1" }
}
// typography.notes.anchor: the mark in the text. interlinear: raised above the line and
// taking no width, so the text it marks is not respaced; superscript; inline, on the
// baseline at the mark's own size. In styles.note_mark, in a sans face unless it names a
// font.
#let anchor-mark(body) = {
  let m = en-i(text(font: sans + latin, styled("note_mark", body)))
  let how = get("note_anchor", "interlinear")
  // A word joiner keeps the mark on its word's line: a break may otherwise fall before it.
  if how == "interlinear" { sym.wj + box(width: 0pt, place(center + bottom, dy: -0.75em, m)) }
  else if how == "superscript" { sym.wj + text(baseline: -0.35em, m) }
  else { sym.wj + m }
}
// notes.placement: endnote. The mark in the text, numbered by the converter; the notes are
// printed after the text (endnotes), before the metadata appendix.
#let endmark(n) = anchor-mark(numbering(note-numbering, n))
#let endnotes-head() = block(above: 1.4em, below: 0.7em, en-i(text(weight: "bold", size: named-size("x-large", 14.4 / 10.95), "Notes")))
#let endnote(n, is-rtl, body) = block(width: 100%, above: 0.5em, below: 0.5em, {
  set text(size: named-size("small", 10 / 10.95))
  set par(first-line-indent: 0pt)
  let mark = en-i(text(font: sans + latin, styled("note_mark", numbering(note-numbering, n))))
  if is-rtl { align(right, { set text(font: hebrew + latin, lang: "he", dir: rtl); mark + h(0.3em) + styled("note", body) }) }
  else { align(left, { set text(font: latin + hebrew, lang: "en", dir: ltr); mark + h(0.3em) + styled("note", body) }) }
})

#let setup(body) = {
  set document(title: get("title", ""))
  let size = get("page_size", none)
  set page(
    ..if size == none { (paper: get("paper", "us-letter")) } else { (width: size.at(0) * 1pt, height: size.at(1) * 1pt) },
    binding: if get("binding", "right") == "right" { right } else { left },
    // The book class's letterpaper 11pt text block, as the LuaLaTeX backend sets it.
    margin: {
      let m = margins
      if fside == "" and get("one_sided", false) { (left: m.inside * 1pt, right: m.outside * 1pt, top: m.top * 1pt, bottom: m.bottom * 1pt) }
      else if fside == "" { (inside: m.inside * 1pt, outside: m.outside * 1pt, top: m.top * 1pt, bottom: m.bottom * 1pt) }
      else {
        // Every page of a side document is a verso (L) or a recto (R) of the book.
        let even = calc.even(start-page + (if fside == "R" { 1 } else { 0 }))
        let bind-left = (get("binding", "right") == "right") == even
        let (l, r) = if bind-left { (m.inside, m.outside) } else { (m.outside, m.inside) }
        (left: l * 1pt, right: r * 1pt, top: m.top * 1pt, bottom: m.bottom * 1pt)
      }
    },
    header: context {
      if here().page() == 1 and start-page == 1 and fside == "" { return }
      // A page with nothing on it (the blank before a spread) has no running head.
      let p = here().page()
      if get("layout", "pairs") == "pages" and fside == "" and query(<inked>).all(m => m.location().page() != p) and query(heading).all(h => h.location().page() != p) { return }
      running(get("header", (:)))
    },
    footer: context {
      let p = here().page()
      if get("layout", "pairs") == "pages" and fside == "" and query(<inked>).all(m => m.location().page() != p) and query(heading).all(h => h.location().page() != p) { return }
      running(get("footer", (all: (center: (lang: "en", parts: (("code", "page"),))))))
    },
    foreground: context {
      if ln-pass != "final" { return }
      let rows = ln-data.at(str(here().page()), default: ())
      let (lm, rm) = page-lr()
      let sep = get("ln_separation_pt", 10.9) * 1pt
      let where = get("ln_margin", "outer")
      // Text across the measure takes line_numbers.margin: inner and outer by the page's
      // binding, left and right as they are.
      let to-left = if where == "left" { true } else if where == "right" { false }
        else if where == "outer" { lm == margins.outside } else { lm == margins.inside }
      for (y, x, n, kind) in rows {
        let m = n + ln-off.L
        if not ln-shown(m) { continue }
        let label = text(size: 0.8em, ln-label(m))
        if kind == "c" { place(top + left, dx: x * 1pt, dy: y * 1pt, label) }
        else if to-left { place(top + left, dx: lm * 1pt - sep - measure(label).width, dy: y * 1pt, label) }
        else { place(top + left, dx: page.width - rm * 1pt + sep, dy: y * 1pt, label) }
      }
    },
  )
  // A line is 0.8em tall whatever its glyphs, and lines are `baseline` apart, times
  // typography.paragraphs.line_spacing, as \linespread multiplies TeX's
  // \baselineskip; a line that holds taller glyphs (pointed Hebrew) does not move its
  // neighbours, as TeX's fixed baselineskip does not.
  // No widow control: Typst 0.15 moves a paragraph's next-to-last line over the page to
  // avoid a widow after it has placed that line's footnotes, leaving a note on the page
  // before its mark (test_engine_flow).
  set text(size: base, font: hebrew + latin, lang: "he", top-edge: 0.8em, bottom-edge: 0pt, costs: (widow: 0%))
  // TeX's \parskip is added to the line spacing; Typst's spacing replaces it, so a
  // paragraph's spacing is the leading plus typography.paragraphs.spacing.
  // typography.paragraphs.indent: every paragraph's first line, as TeX's \parindent.
  set par(first-line-indent: (amount: get("par_indent_pt", 0) * 1pt, all: true))
  set par(justify: par-align == "justify", spacing: leading + { let e = get("par_spacing_em", none); if e == none { 0.5em } else { e * 1em } }, leading: leading)
  // typography.notes.anchor: the mark in the text. interlinear: raised above the line and
  // taking no width, so the text it marks is not respaced; superscript; inline, on the
  // baseline at the mark's own size. Set in a sans face, as editorial apparatus.
  set footnote(numbering: note-numbering)
  show footnote: it => anchor-mark(context counter(footnote).display(it.numbering))
  // Text across the measure is numbered in the lines pass and its numbers placed in the
  // final pass (see the foreground); headings are not numbered.
  set par.line(numbering: if ln-pass == "L" { ln-record-s } else { none }, number-margin: left,
    numbering-scope: ln-scope, number-clearance: get("ln_separation_pt", 10.9) * 1pt)
  show heading: set par.line(numbering: none)
  show footnote.entry: set par.line(numbering: none)
  show footnote.entry: it => {
    let e = styled("note", it)
    if it.note.has("label") and it.note.label == <en-note> { set text(dir: ltr, lang: "en"); e } else { e }
  }
  set footnote.entry(separator: line(length: 30%, stroke: 0.4pt))
  // styles.heading1-4; a translated title (the second text's heading, under the first
  // text's in the interleaved layout) in styles.heading_translation.
  show heading: it => {
    let role = if it.has("label") and it.label == <head-T> { "heading_translation" } else { "heading" + str(calc.min(it.level, 4)) }
    block(width: 100%, below: 0.6em, sticky: true, context {
      // Typst sets a heading larger and bold itself; undone, so that only the role's
      // size and weight count (a named size is the script's normal size times its ratio).
      set text(size: base * (if text.lang == "he" { he-scale } else { en-scale }), weight: "regular")
      set par(justify: style-of(role).at("align", default: none) == "justify", first-line-indent: 0pt)
      align(align-of(role, start), styled(role, it.body))
    })
  }
  if fside == "" and calc.even(start-page) { page(header: none, footer: none)[] }
  counter(footnote).update(start-fn)
  body
}

// A column's own line numbers: the left column is numbered in the lines pass, the right
// one in the final pass; both in their own outer margin.
#let col(side, body) = {
  if side == "L" and ln-pass == "L" { set par.line(numbering: ln-record, number-margin: left); body }
  else if side == "R" and ln-pass == "final" { set par.line(numbering: ln-native, number-margin: right); body }
  else { set par.line(numbering: none); body }
}
#let colw = { let c = get("column_width", "43%"); if type(c) == str { float(c.trim("%")) * 1% } else { c } }
// parallel.layout: interleaved — each translation block after its block, smaller and
// indented on both sides, numbered in one series in one margin (primary only by default).
// parallel.interleaved.translation_size: a named size is relative to the body's size.
#let il-size = { let s = get("il_size", (em: 0.913)); if "pt" in s { s.pt * 1pt } else { s.em * 1em } }
#let interleave(l, r) = {
  let num = if ln-pass == "L" { ln-record-s } else { none }
  let both = get("il_line_numbers", "primary") == "both"
  // The indent is in the body's em, not the smaller translation's.
  let ind = get("il_indent_em", 1) * base
  // Not wrapped in a block: a block made in a right-to-left context sets its lines short.
  { set par.line(numbering: num, number-margin: left); l }
  v(get("il_spacing_em", 0.25) * 1em)
  { set par.line(numbering: if both { num } else { none }, number-margin: left)
    set text(size: il-size)
    pad(left: ind, right: ind, r) }
}
#let pair-cols(l, r) = context {
  let w = colw
  // As the LuaLaTeX output sets them: the primary text in the left column, the parallel
  // text in the right, whatever the book's direction (the grid is laid out left to right).
  set text(dir: ltr)
  // parallel.column_position: the width the columns leave is shared out as reledpar
  // shares it (measured): left 0 : 2/3 : 1/3, center 1/4 : 1/2 : 1/4, right 1/3 : 2/3 : 0.
  let (a, c) = (left: (0fr, 1fr), center: (1fr, 1fr), right: (1fr, 0fr)).at(get("column_position", "center"))
  grid(columns: (a, w, 2fr, w, c), [], [#col("L", l)], [], [#col("R", r)], [])
}
// Rubrics ending a pair, set as a row of their own that stays with the next block.
// The interleaved layout, block by block: a primary block, then a translation block.
#let ilp(body) = { set par.line(numbering: if ln-pass == "L" { ln-record-s } else { none }, number-margin: left); body }
#let ilt(body) = {
  set par.line(numbering: if get("il_line_numbers", "primary") == "both" and ln-pass == "L" { ln-record-s } else { none }, number-margin: left)
  let ind = get("il_indent_em", 1) * base
  // Set off from its original above, and from the next block below as paragraphs are.
  block(above: leading + get("il_spacing_em", 0.25) * 1em, below: 1.7em,
    { set text(size: il-size); pad(left: ind, right: ind, body) })
}
#let pair(l, r) = if get("layout", "pairs") == "interleaved" { interleave(l, r) } else { pair-cols(l, r) }
#let pair-sticky(l, r) = block(sticky: true, pair(l, r))
#let full(body) = body
// markers.verse_numbers / chapter_numbers: hidden prints nothing.
#let vno(n) = if get("verse_numbers", true) [#super(en-i(styled("verse_number", [#n])))#h(0.15em)]
#let chmark(n) = [#metadata(n)<osd-chapter>]
#let chno(n) = [#chmark(n)#if get("chapter_numbers", true) { styled("chapter_number", en-i[#n]) + h(0.2em) }]
#let aliyah(t) = styled("aliyah", [\[#t\]]) + h(0.2em)
// A parsha's name, run in at the head of the text it opens.
#let parsha(t) = styled("parsha", t) + h(1em)
// A reading's source, on a line of its own.
#let citation(t) = styled-block("citation", t, above: 0.6em, below: 0.6em, sticky: true)
// markers.section_separator, between unheaded sections.
#let sectionsep() = { let t = get("section_separator", "* * * *"); styled-block("section_separator", t, above: 0.8em, below: 0.8em) }
#let rubric(t) = styled("instruction", t)
// Labelled lists: the label on a line of its own, kept with its item (styles.list_label);
// the item's paragraphs indented on both sides by lists.item_indent (styles.list_item).
#let listlabel(t) = styled-block("list_label", t, above: 0.5em, below: 0.2em, sticky: true)
#let listitem(body) = { let i = get("list_indent_pt", 21.8) * 1pt; pad(left: i, right: i, styled("list_item", body)) }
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
// Where each long block (one longer than a page) ends on each side, from the measuring
// pass: key "<i>" -> {"L": [pages, y], "R": [pages, y]} (pages after its first; y below the top).
#let lf-data = if "lf-file" in sys.inputs { json(sys.inputs.at("lf-file")) } else { (:) }
// Units that must start a spread: where the build found a spread that overflowed its page.
#let fbreaks = json(bytes(sys.inputs.at("fbreaks", default: "[]")))
#let later(a, b) = if a.at(0) > b.at(0) or (a.at(0) == b.at(0) and a.at(1) > b.at(1)) { a } else { b }
// One run of aligned pairs on facing pages: the first text on versos, the second on rectos.
// Each pair starts level on both pages; a page holds as many pairs as fit with their notes.
// A block longer than a page starts a spread and flows over as many as it needs; the side
// that ends first is padded to where the other ends, so the next block starts level.
#let facing(pairs) = context {
  let m = margins
  let w = page.width - (m.inside + m.outside) * 1pt
  let avail = page.height - (m.top + m.bottom) * 1pt
  let gap = facing-gap.to-absolute()
  let note-h(c) = {
    let ns = notes-of(c)
    if ns.len() == 0 { 0pt } else {
      // As footnote entries are set: smaller, indented, numbered, with a gap between.
      measure(block(width: w - 1em, { set text(size: 0.85em); for n in ns { par([#super[00] #n]) } })).height + ns.len() * 0.6em.to-absolute()
    }
  }
  let sep = 1.5em.to-absolute()
  // A spread: a list of items (l, r, h, notes-l, notes-r, sticky, long-key).
  let spreads = ((),)
  let (ul, ur, nl, nr) = (0pt, 0pt, 0pt, 0pt)
  for p in pairs {
    let (l, r) = (p.at(0), p.at(1))
    // A sticky pair (rubrics introducing what follows) does not end a spread.
    let sticky = p.len() > 2 and p.at(2)
    let idx = if p.len() > 3 { p.at(3) } else { none }
    let hl = measure(block(width: w, l)).height
    let hr = measure(block(width: w, r)).height
    let h = calc.max(hl, hr)
    let (dl, dr) = (note-h(l), note-h(r))
    if h > avail and idx != none and fside != "" {
      if spreads.last().len() > 0 { spreads.push(()) }
      let d = lf-data.at(str(idx), default: none)
      spreads.last().push((l, r, h, 0pt, 0pt, false, str(idx), idx, p.at(4, default: ())))
      if d == none { spreads.push(()); (ul, ur, nl, nr) = (0pt, 0pt, 0pt, 0pt); continue }
      let t = later(d.L, d.R)
      // The spreads it fills after its first are already on the pages; the last one holds
      // what follows from where the longer side ends.
      for _ in range(t.at(0)) { spreads.push(()) }
      ul = t.at(1) * 1pt + gap; ur = ul; nl = 0pt; nr = 0pt
      continue
    }
    let need-l = ul + h + nl + dl + (if nl + dl > 0pt { sep } else { 0pt })
    let need-r = ur + h + nr + dr + (if nr + dr > 0pt { sep } else { 0pt })
    let forced = idx != none and fbreaks.contains(idx)
    if (forced or need-l > avail or need-r > avail) and spreads.last().len() > 0 {
      let carried = ()
      while spreads.last().len() > 1 and spreads.last().last().at(5) {
        carried.insert(0, spreads.last().pop())
      }
      spreads.push(carried); (ul, ur, nl, nr) = (0pt, 0pt, 0pt, 0pt)
      for c in carried { ul += c.at(2) + gap; ur += c.at(2) + gap; nl += c.at(3); nr += c.at(4) }
    }
    spreads.last().push((l, r, h, dl, dr, sticky, none, idx, p.at(4, default: ())))
    ul += h + gap; ur += h + gap; nl += dl; nr += dr
  }
  if spreads.last().len() == 0 { let _ = spreads.pop() }
  if fside != "" {
    // One side of every spread, a page each.
    let first = fside == "L"
    set par.line(numbering: ln-native, number-margin: if first { left } else { right })
    set text(dir: if get(if first { "first_dir" } else { "second_dir" }, if first { "rtl" } else { "ltr" }) == "ltr" { ltr } else { rtl })
    // Spreads that a long block fills after its first are already on its pages.
    let skip = 0
    for (k, s) in spreads.enumerate() {
      if skip > 0 { skip -= 1 } else if k > 0 { pagebreak() }
      if s.len() == 0 { continue }
      context [#metadata((k, here().page(), s.map(it => it.at(7, default: none)).filter(x => x != none)))<spread>]
      for (l, r, h, dl, dr, sticky, key, idx, heads) in s {
        // The other side's headings, invisible, so that this side's running heads know them.
        for (sd, lv, t) in heads {
          if sd != fside {
            place(hide(if sd == "R" [#heading(level: lv, outlined: false, bookmarked: false, t) <head-R>] else { heading(level: lv, outlined: false, bookmarked: false, t) }))
          }
        }
        let body = if first { l } else { r }
        if key == none { block(height: h, below: gap, body); continue }
        // A long block, set in the flow so that it breaks across pages like any text.
        block(height: 0pt, above: 0pt, below: 0pt, context [#metadata((key, fside, "start", here().page(), here().position().y.pt()))<lf>])
        block(breakable: true, above: 0pt, below: 0pt, body)
        block(height: 0pt, above: 0pt, below: 0pt, context [#metadata((key, fside, "end", here().page(), here().position().y.pt()))<lf>])
        let d = lf-data.at(key, default: none)
        if d != none {
          let mine = d.at(fside)
          let t = later(d.L, d.R)
          if t.at(0) > mine.at(0) {
            for _ in range(t.at(0) - mine.at(0)) { pagebreak() }
            v(t.at(1) * 1pt)
          } else { v(t.at(1) * 1pt - mine.at(1) * 1pt) }
          skip = t.at(0)
        }
        v(gap)
      }
    }
    return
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

// One part of a title page, in its typography.styles role.
#let tp(role, body) = styled-block(role, body)
// A title page: its own page, with no running head or folio, its lines centred.
#let titlepage(lang, body) = page(header: none, footer: none, {
  context [#metadata(here().page())<osd-title>]
  v(1fr)
  align(center, {
    if lang.starts-with("he") or lang.starts-with("arc") { set text(font: hebrew + latin, lang: "he", dir: rtl, size: he-scale * 1em); body }
    else { set text(font: latin + hebrew, lang: "en", dir: ltr, size: en-scale * 1em); body }
  })
  v(1fr)
})

// A link to the scan of a page (typography.markers.scan_links): an arrow in the line, or
// out in the margin beside it. In the margin it goes to the page's outer side, or for a
// column of a pair to that column's outer side, past its line numbers.
#let scan-arrow(url) = link(url, text(font: ("FreeSerif",) + latin, styled("scan_link", get("scan_link_symbol", "↗"))))
// typography.markers.skip_link: after the rubric that announces an undecided passage, a
// link past it (to the label after its closing marker), in the Latin family.
#let skiplink(l) = [#h(0.25em, weak: false)#box(ref-link(l, text(font: ("FreeSerif",) + latin, dir: ltr, get("skip_link_symbol", "↓"))))]
#let scan-link(url, side) = {
  let how = get("scan_links", "inline")
  if how == "none" { return }
  if how == "inline" { return scan-arrow(url) }
  box(width: 0pt, context {
    let m = margins
    let recto = calc.odd(pageno())
    let bind-right = get("binding", "right") == "right"
    let left-m = if fside != "" or bind-right == recto { m.outside } else { m.inside }
    let right-m = if fside != "" or bind-right == recto { m.inside } else { m.outside }
    if fside != "" {
      // A side document sets its own left and right margins (see setup).
      let even = calc.even(start-page + (if fside == "R" { 1 } else { 0 }))
      let bind-left = bind-right == even
      (left-m, right-m) = if bind-left { (m.inside, m.outside) } else { (m.outside, m.inside) }
    }
    let width = page.width.pt()
    let to-left = if side == "L" and get("layout", "pairs") == "pairs" { true }
      else if side == "R" and get("layout", "pairs") == "pairs" { false }
      else { left-m == m.outside }
    let numbered = side != "" and get("layout", "pairs") == "pairs" and get("ln_enabled", true)
    let gap = 4 + (if numbered { 24 } else { 0 })
    let arrow-w = 8
    let x = if to-left { left-m - gap - arrow-w } else { width - right-m + gap }
    let dx = x * 1pt - here().position().x
    place(bottom + left, dx: dx, scan-arrow(url))
  })
}

// The rule set around a conditional passage of whole blocks (markers.conditional.block).
// markers.conditional: rule_width and rule_thickness; inline_open and inline_close
// around a conditional run inside a paragraph.
#let condrule() = block(width: 100%, above: 0.9em, below: 0.9em,
  align(center, line(length: get("cond_rule_width", 25) * 1%, stroke: get("cond_rule_thickness", 0.4) * 1pt)))
#let condopen() = strong(get("cond_open", "["))
#let condclose() = strong(get("cond_close", "]"))

// A notice line, as notices.py divides it: text, emphasis, URLs, and links to a section of
// the metadata appendix (backmatter), with its page for a reader on paper.
#let notice-line(runs) = runs.map(((kind, words)) => {
  if kind == "text" { words }
  else if kind == "emphasis" { emph(words) }
  else if kind == "url" { link(words) }
  else { ref-link("os-" + kind, words) + [ (page~#page-ref("os-" + kind))] }
}).join()
// The distribution notice (distribution.notice): a page of its own, no running head or
// folio, on the verso of the title page.
#let distnotice() = {
  let n = get("dist_notice", none)
  if n == none { return }
  page(header: none, footer: none, {
    set text(font: latin + hebrew, lang: "en", dir: ltr)
    set par(justify: style-of("distribution_notice").at("align", default: none) == "justify")
    if n.position != "top" { v(1fr) }
    align(align-of("distribution_notice", start), styled("distribution_notice", {
      if n.logo != none {
        let w = n.logo_width
        image(n.logo, width: if w.ends-with("in") { float(w.slice(0, -2)) * 1in } else if w.ends-with("pt") { float(w.slice(0, -2)) * 1pt } else { 1.25in })
        v(1em)
      }
      for l in n.text { notice-line(l); linebreak() }
    }))
    if n.position != "bottom" { v(1fr) }
  })
}
// After the text: the metadata appendix (licences, credits, sources), then the back notice
// on a page of its own, at its foot.
#let backmatter() = {
  set text(font: latin + hebrew, lang: "en", dir: ltr)
  set par(justify: false)
  let c = get("colophon", none)
  let sect(name, t) = block(above: 1.4em, below: 0.7em, text(weight: "bold", size: 14.4em / 10.95, anchor-label("os-" + name) + t))
  let sub(t) = block(above: 1em, below: 0.5em, text(weight: "bold", size: 12em / 10.95, t))
  if c != none {
    line(length: 100%, stroke: 0.4pt)
    block(below: 1em, text(weight: "bold", size: 17.28em / 10.95, "Metadata"))
    if c.licenses.len() > 0 {
      sect("licenses", "Licenses")
      [This document includes copyrighted texts licensed under the following licenses. The full text of the licenses can be found at the given URLs:]
      list(..c.licenses.map(((name, url)) => [#name (#link(url))]))
    }
    if c.credits.len() > 0 {
      sect("contributors", "Contributors")
      for (heading, groups) in c.credits {
        sub(heading)
        for (ns, names) in groups {
          if ns != "" { block(above: 0.6em, below: 0.3em, emph("From " + ns)) }
          list(..names.map(x => [#x]))
        }
      }
    }
    if c.sources.len() > 0 {
      sect("sources", "Sources")
      for x in c.sources { block(above: 0.5em, x) }
    }
  }
  let items = get("back_notice", ())
  if items != none and items.len() > 0 {
    page(header: none, footer: none, {
      v(1fr)
      styled-block("back_notice", list(..items.map(x => notice-line(x))), above: 0pt)
    })
  }
}
