---
name: scan-to-jlptei
description: Set up new scanned editions and convert scanned books to JLPTEI using page images, independent transcription and encoding reviews, and verified PDF and HTML exports. Load scan-specific conventions for the identified edition.
---

# Reading scans into JLPTEI

The page image is the source. OCR and existing transcriptions are proofreading
checks, never substitutes for reading the print. Preserve edition-specific text,
pointing, rubrics, poetry, and apparatus; do not silently import a familiar wording.

## Dynamically loaded scan subsections

Identify the edition and volume from the supplied scan, including Internet Archive
metadata when available and the book’s title and imprint pages. Verify the catalogue
description against the printed evidence. Apply only the identified edition’s
subsection. Load another edition for an explicit comparison.

| Scan / names | Archive identifier | Subsection |
|---|---|---|
| Birnbaum, ha-Siddur ha-Shalem, Daily Prayer Book, 1949 | `PhilipBirnbaumHaSiddurHaShalemTheDailyPrayerBook1949` | [Birnbaum 1949](reference/scans/birnbaum-1949.md) |
| Asher, Selichoth / Selichot / Slichot, 1912 reprint | `selichothdavidasher1912` | [Asher 1912](reference/scans/asher-1912.md) |

For a new source without an edition setup, follow [the new-edition workflow](reference/new-edition.md)
from intake through acceptance. Establish its conventions from its images and
record them in the edition specification. Add a scan subsection and routing row
when the edition has reusable scan-specific guidance for later runs.

## Shared workflow

1. Read the [repository instructions](../../../AGENTS.md),
   [scan digitization rules](../../../specs/SCAN_DIGITIZATION_INSTRUCTIONS.md),
   and the selected scan subsection or new-edition workflow.
2. Fetch metadata and derive a leaf map. Separate scan identity, printed labels,
   language, and verified translation pairing. Unknown labels stay unknown; no
   parity-based language or pairing guesses. Record image corrections separately.
3. Cache full-resolution images outside git. Read whole pages for structure, then
   overlapping bands and targeted crops for ambiguous pointing and punctuation.
4. Write a scan-first reading before opening OCR or another transcription. Keep
   poem structure distinct from prose wrapping. Commit readings and provenance.
5. Obtain a blind independent reading from images of the same scope, including
   all pointing and other marks. Follow the operator’s model and effort choices.
   If the requested reviewer is unavailable, use an authorized independent fallback
   or ask the operator to choose one. Keep the review pending while no approved
   reader is available. Preserve both readings, their scope, the actual reader
   identity, model and effort where applicable, and the raw response. Use OCR
   separately as a check.
6. Adjudicate differences from the images. Give each unresolved source-reading
   question to a dedicated reader with a neutral question and a preflighted crop.
   Save the answer, confidence and visible evidence. For any remaining Hebrew
   pointing question, put the enlarged snippet immediately after the numbered
   question and show the whole word with all marks above and below it. For
   Jerusalem spellings with both vowels under lamed, read each occurrence and
   encode the printed patah or qamatz, then U+05BD, U+034F and U+05B4.
7. Author JLPTEI with source-page links and registered URNs. Preserve the printed
   forms of abbreviations in `tei:choice/tei:abbr`; put verified editorial
   expansions in `tei:expan`. Document expansion and transclusion decisions.
   When an expanded view supplies the requested text, omit the instructions that
   requested that expansion. Retain instructions whose requested text is absent.
8. Obtain independent encoding, alignment and order review. Validate and resolve
   references. Reverse-check the **printed** XML branch against the readings in
   source-page order. Audit editorial additions separately.
9. Build the intended PDF and HTML views. Use
   [PDF measurement methods](reference/measuring-the-pdf.md) to verify alignment,
   text presence, apparatus and direction with glyph positions. Confirm checks
   reject deliberately broken controls. In HTML, follow the Contents and source
   links and exercise applicable reader settings. Obtain independent presentation
   review and tie acceptance to the exact artifacts reviewed.

## Authoring and operation

- `schema/jlptei.odd.xml` and validation are authoritative; consult
  `schema/JLPTEI-3.md` for alignment, milestone scope, contributors, and transclusion.
- Give divisions a semantic identity or a real grouping purpose. Use distinct
  instruction URNs for distinct rubric texts. Page breaks may occur inside prose.
- Build the final book from reusable text modules from the outset. Put each
  independent piyyut or prayer in its own file, named for its established common
  name or distinctive incipit. Use source-independent canonical URNs (for example,
  `urn:x-opensiddur:text:prayer:ashrei`); the edition belongs in the publication
  URN's `@project` suffix and source metadata. Do not put a scan name, experimental
  phase such as “pilot”, or a service position into a reusable text's identity.
  Name the project, its files and its URNs by `specs/NAMING_SCHEME.md`, and check
  them with `python -m opensiddur.common.validate_names <project>`.
  Reuse existing registry identities for common prayers and their parts; do not
  identify a single petition as an entire longer prayer. Keep service-order files
  as assemblies of URN transclusions and printed rubrics. `index.xml` is the book
  entrypoint; incomplete coverage belongs in edition metadata and documentation,
  rather than in text identities. Verify references, source order, alignment and
  both rendered views after splitting modules.
- Keep grouping files only for real, useful book or service divisions supported
  by the source. Do not create files for temporary reading batches or editorial
  positions such as “before the piyyut”, especially when they contain piyyutim.
  A service should directly transclude its independent texts and retain its
  printed rubrics. Put the conditional replacement for a printed cue alongside
  that cue, so expanded settings can use the same service assembly. Remove
  redundant view-specific assemblies and their obsolete URNs; update the importer
  so regeneration does not recreate deleted scaffolding.
- Alignment needs exact shared URNs, at the granularity the translation supports.
  Reusing a correspondence within one document can silently break alignment.
- Readings, verse structure, headings, rubrics, and notes are different evidence
  streams: compare like with like and check all streams for omissions.
- Encode poetry and verse litanies with `tei:lg`/`tei:l`, including when the scan
  packs multiple poetic lines into a prose-shaped block. Mark repeated inline
  responses with `tei:seg type="refrain"`. Establish semantic line boundaries
  from the scan's wording, parallelism, acrostics and punctuation; physical
  wrapping and page breaks alone do not establish verse boundaries. Keep a
  verse crossing a page in the same `tei:l` with an internal `tei:pb`. Preserve
  a prose translation as prose. Audit line and refrain structure separately
  from word equality, and inspect the rendered lineation.
- The book’s author/translator belongs in source metadata. Register contributor
  URNs for the people responsible for this transcription, not check-source editors.
- Refresh the reference database for the project directory being built. Run builds
  and tests serially because both use it. Keep images, TeX, XML, and PDFs in output/.
- **Gate every occasion's section in the running order.** A section said only on some days
  (the weekday or Sabbath services, Hallel, a festival's service, Ḥanukkah) is conditioned
  where the index transcludes it: the outermost point, so that one condition governs the
  whole section. Build the condition from what the calendar derives (`opensiddur:holiday`,
  `holiday-aggregate`, `hebrew-date`, `service-time`) with `opensiddur/importer/util/occasion.py`,
  which also declares inside the gate whatever the condition fixes to one value. A book left
  ungated shows its Sabbath services to a reader who set a Monday. See *Conditions on a
  running order* in `schema/JLPTEI-3.md`.
- **A gate says nothing to the reader.** It is a direction to the processor: no instruction
  note, and not `type="marked"`, so an edition with no date prints the section bare. Keep
  `opensiddur:override` out of a gate; it counts as false when undefined, and the section
  would vanish from every edition that names no occasion.
- **Gate everything that is not prayer and not commentary, always.** A dedication, preface,
  acknowledgements, introduction, epilogue or afterword — any prose of the book's about the
  book — goes behind `opensiddur:paratext/include`, and every transcribed `tei:titlePage`
  (a copyright verso too) behind `opensiddur:paratext/title-page`. One `j:conditional` per
  section, around its `j:transclude` or the title page itself, wherever it falls: front,
  back or mid-book. Like an occasion's gate it has no note and is not marked; keep a title
  leaf's `tei:pb` outside the gate so the foliation survives without it (a
  section's own page breaks go with it). Rubrics and the
  apparatus are neither. Use `paratext()` / `title_page()` from
  `opensiddur/importer/util/occasion.py`, and compile once with each feature declared
  `false`. See `opensiddur:paratext` in `schema/JLPTEI-3.md`.
- **How an undecided passage looks follows the book.** Put `type="marked"` on a conditional
  whose passage the book itself sets off (brackets, parentheses, a line): the markers then
  stand for those marks, and the edition reproduces them. Give it an instruction note only
  where the book prints a rubric. A conditional with neither prints with no delimiters.
- Exercise conditional passages with settings making them both true and false.
  Schema validity alone cannot establish correct rendered content.
