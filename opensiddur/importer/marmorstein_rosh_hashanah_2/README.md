# Heidenheim–Marmorstein: second day of Rosh ha-Shanah

Read `specs/SCAN_DIGITIZATION_INSTRUCTIONS.md` and
`specs/MARMORSTEIN_ROSH_HASHANAH_2.md` before continuing.

The importer inventories all 385 scans and keeps images outside Git. The
transcription is finished: the stages below build the TEI from the transcribed
readings and recipes in sourcetexts alone. The review, approval and adjudication
records kept beside them are history of how the transcription was made; no stage
checks them, and the hashes recorded in recipes and review records are not
compared with anything. Scans 25–45 add the opening morning service, with
canonical shared printings and documentary and expanded order.

**The stages cover the whole volume.** The `modules` stage writes the evening
excerpts of scans 5–24 and the modules of scans 82–312, the other stages for scans
1–81 write theirs, the `rows` stage writes the modules of scans 313–385; the
`assembly` stage writes every file shared between them: the service spines, both
indexes, the heading modules, the expanded entries and the day-two settings.

The `modules` stage builds the ~640 modules of the volume's `readings.json`, which
uses the first-day readings schema, as day one's does: the evening excerpts of
scans 5–24 and the modules of scans 82–312. It holds what were the production
recipes of the scans 82–312 batches and of the retired `draft_prayers` stage: the
units in book order, the corrections, and the `module_conventions` (each a list of
the stems it applies to; see `modules.MODULE_CONVENTIONS`). The services the
`assembly` stage arranges are in `services`, with the rubrics they draw on in
`service_rubrics`. Each batch's own review metadata (status, scans, registry,
provenance and so on) is kept under `history`. The yotzer's units (scans 82–103)
were merged from that batch's drafts and deltas; `history.yotzer_s82_s103.provenance`
says how. Every unit goes through the shared unit pipeline
(`opensiddur.importer.heidenheim_1965`, day two's `Volume`), then gets this volume's
page conventions (a page break opening every module and repeated after every
reference milestone) and its module conventions. It writes modules only, never a
spine, index, expanded entry or settings file.

A unit may carry wording overlays (`wording_variants`, as in day one's readings): a
`tei:choice` of the printings, each a `j:option` named by its condition. Every
caller must decide them. The `assembly` stage's spines declare the printed wording
of every overlay host they transclude, through the same shared validation as day
one's callers. A committed file that transcludes an overlay host but that neither
stage writes (a `rows`-stage or scans 1–81 file, or one kept by hand) is refused,
since nothing would declare the wording there.

As on day one, a unit may keep its words in a canonical home (`canonical_home`): the
stage writes a context module (with this volume's module conventions) and the home
file, rendered as day one renders it, which holds only the page breaks its
canonical printings declare. A caller (a unit whose segment is `canonical`) and
canonical printings work as on day one. So that the volume's page comes with the
words, a caller of a homed unit transcludes its context URN
(`canonical_home.context_urn`), as day one's callers do, rather than its parts.
A homed unit cannot use the post-processors that find their places in its words
(`HOMELESS_FEATURES`). Its home's words are corrected only in `canonical_corrections`,
bound to a wording and its attesting callers, as day one's `corrections.json` does. The `assembly` stage
reads the canonical printings' guards from the committed homes, so run `modules`
before it.

A home may guard one language's words with `canonical_home.language_conditions`
(`{lang: [feature structures]}`): a translation that not every printing carries. The
home's words in that language are set only where the conditions hold; a caller decides
the guard's features in its `wording_selection` (a caller of guarded words must), and the host's context declares them
met, since the host prints those words. A call from the expanded mahzor is a caller
only if a book compiling it could resolve it to this volume: one that lists no day-two
project but lists a project publishing the target resolves elsewhere.

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.modules \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project \
  --check [--diff]
```

The `rows` stage builds the modules of scans 313–356 (Minchah and Shabbat
Shuvah) from `batches/minchah_and_shabbat_teshuvah_s313_s356/production_recipe.json`.
Its staging scripts used their own builders rather than the first-day schema,
so the recipe follows them: `row_modules` (rows of printed items per language),
`lessons` (Torah readings and haftarot), `block_modules` (the Shema) and
`remapped_modules` (first-day modules reprinted in this volume, built by the
first-day importer and moved onto this volume's pages). It writes modules only.

The appendices (scans 357–385) are a reprint of the first day's (scans 327–355,
same typesetting), so `batches/appendices_s357_s385/production_recipe.json` lists
only `remapped_modules`: each appendix module is the first-day module as the
first-day importer builds it now. A correction to a first-day appendix module
therefore reaches this volume when the stage is run again. A transclusion pinned to
a URN that a reprinted module defines points at the reprint; one pinned to a
first-day canonical printing stays pinned there. Two appendix modules are not
reprints but units of `readings.json`, built by the `modules` stage as canonical
printings of this volume's own texts, as day one builds its own:
`kohanim_appendix_yehi_ratzon` prints the יהי רצון (its home `kohanim_yehi_ratzon_words`,
with the appendix wording, page and correction), and `kohanim_appendix_modim` prints the
Maariv מודים (its home `amidah_hodaah_words`, with the appendix wording and page). Their
pages would otherwise be marked only in first-day canonical printings.

The Maariv הודאה (`amidah_hodaah`) keeps its words in a home with a literal context, as
day one's `rh_hodaah` does: a page of this volume turns inside its מודים, and only a
literal context can carry a wording overlay across a page turn. The context module
keeps the printed text and pages, quoting the home's parts; it is published as
`siddur:rosh_hashanah/minchah_maariv/amidah/hodaah`, which the Maariv spines and the
expanded second night transclude.

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.rows \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project \
  --check [--diff]
```

Its `--check` also lists modules that differ only in form: `unicode` (the
committed file is not NFKD-normalized) and `whitespace` (indentation inside
mixed content). Both still fail the check.

`--check` writes nothing: it compares every generated module with the committed
file after canonicalization, prints those that differ, and exits non-zero if any
does. Every module is written through the shared divine-name marker
(`opensiddur.importer.util.divine_names`, issue #391), and the comparison includes
its marks. A module that differs only in them is listed as `divine-names` and fails
the check: either the committed file or the marker is wrong. Correct the marker's
rules or exceptions, not the recipes, and regenerate.

The `assembly` stage builds the shared files from `assembly.json` beside the
batches: for each file, its URN, title, header overrides and *sections*. A section
is a service recipe, either one of `readings.json`'s `services` (in the service
language described in `assembly.py`) or one read back once from the
committed spine and kept in `assembly/<name>.json`; it opens the file or is
appended to a group an earlier section made. Settings are kept verbatim in
`assembly/settings/`. The scans 1–81 stages still compute the spines they used to
write, but drop every file the manifest names before writing (so `build`, whose only
files are the two indexes, writes nothing). Without `assembly.json` (a sourcetexts
checkout older than the manifest) nothing is owned and those stages write the
spines again, as they did before.

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.assembly \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project \
  --check [--diff]
```

Every stage takes `--check [--diff]`, shared through
`opensiddur.importer.scan.roundtrip`: it builds in memory, compares each file it
would write with the committed one, prints those that differ (with the statuses
above, plus `missing` and `obsolete`) and exits non-zero if any does.

Later stages also extend modules that earlier ones wrote (`morning_shared` adds
the morning printing to night excerpts, building them from its own recipe).
`modules` leaves those files to `morning_shared`, writing and checking them not
at all.
Every stage refuses, writing nothing,
when it would change or remove an existing file, so that a change to the committed
projects is always a deliberate `--overwrite`. Files that are already equivalent
XML (differing only in the declaration, attribute order or indentation) are left
exactly as they are. No stage writes a first-day file: the first-day texts the
second night uses without printing them (Yigdal, the Kaddish) get their page
markers from the first-day importer's recipe.

Use explicit roots for the coordinated standalone source/project worktrees:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.download \
  --source-root /path/to/sourcetexts/sources \
  --output-root /path/to/output \
  --pages s1 s2 s3 s4 s5 s6 s7 s8 s9 s10 s11 s12

uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.build \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

The downloader requires the configured reachable contact address and agent model
(`OPENSIDDUR_CONTACT_EMAIL`, `OPENSIDDUR_AGENT_MODEL`, or their CLI options).
It reuses the existing book-profile-based downloader and shared scan/client
operations. OCR and machine labels never become accepted readings automatically.

The builder reads the resolved front matter and explicit title layouts.
It validates both documents before writing `index.xml` in the separate `prayerbook_for_the_new_year_second_day` Hebrew
and English projects. Each entry point contains the volume-two bibliography. It never writes
first-day projects or supplies absent English from the first volume. The
`assembly` stage writes both index files.

The evening excerpts of scans 5–24 (47 units) are units of `readings.json`, ahead
of the scans 82–312 units in the evening sequence's order; each recipe of the
retired `draft_prayers` stage (`batches/maariv_s5_s24/*_units.json`,
`*_ranges.json`) keeps its review metadata under `history.<recipe>`. They are
listed under the `excerpt_witness` module convention, which presents them as that
stage did (`modules.excerpt_presentation`): the excerpt edition statement,
medium-sized page images, no facsimile on the module's division, the facsimile of
its page on every source span, and none of this volume's repeated page context or
joined chapters. Their encoding uses these opt-in keys of the shared renderer
(`heidenheim_1965.units`):

- a fragment quotation's `exact_unit: true`: the quoted words are exactly the verse,
  half-verse or named verse-part `source_reference` names, with a context chapter
  milestone and that unit's own milestone;
- a segment's `continuous_source: true`: one source span across its fragments and
  the page breaks between them (a verse that runs over a page);
- an optional span's `marked_variant_id`: a printed variant with its own identity,
  scoped by its one feature structure.

A verse range is a segment per verse (`corresp` and `source` the verse), with
`map_root` where the division's correspondence differs from the default; prayer
parts are segments with their `corresp`; printed citations are `citations`. A page
break between words is a fragment boundary: the space before it ends the fragment
(`join_next` absent), and `join_source_fragments` lets a fragment that begins with
the space own it.

The complete evening recipe is `batches/maariv_s5_s24/evening_sequence.json`.
The `evening` stage reads its sequence and the `excerpt_witness` units of
`readings.json` (its `prayer_recipes` list is history), then assembles the
documentary indexes and shared expanded entry:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.evening \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

The service recipe owns roles, condition labels, directives and local settings.
Missing counterparts produce neither empty prayer files nor empty scopes. The
expanded entry supplies the unprinted Hebrew Kaddish/Yigdal dependencies and
records their first-day bibliography. An exact Titqabbal source span is exposed
in the expanded project without editing the first-day file. The stage also adds
a dependency marker to the first-day files the sequence recipe names (Kaddish,
Yigdal). The three settings files select documentary Hebrew, documentary parallel
and expanded second-night output.
The expanded first-day index/profile remain unchanged; the second-night profile
selects its own entry in that project. Documentary `maariv_service.xml` is a shared
structural boundary after the untranslated entrance, keeping facing headings and
speaker descriptions beside their proper section.

Generate the morning installment after `modules` and the evening generation stages above:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.morning_shared \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

The morning witnesses of scans 25–45 (55 units, 90 modules) are units of
`readings.json`, built by the `modules` stage; the recipe of the retired
`morning_witnesses` stage (`batches/morning_s25_s45/morning_units.json`) keeps its
review metadata under `history.morning_units`. They are listed under the
`source_witness` module convention, which presents them as that stage did
(`modules.witness_document`): an opening page, and the page a selectable range
begins on after its milestone, without this volume's repeated page context or
joined chapters. `morning_witnesses` only re-exports these names for #366.

`morning_shared` selects shared
printings without replacing canonical identities or filling earlier translation
gaps. Its texts move one by one into `readings.json` as canonical homes. Where the
night, morning and other printings differ in their words, the home holds them as
wording options, keeping its condition URNs (`…/second_day_night_printing` and so on),
which the `assembly` spines declare. Where they agree, the home holds the words once:
each caller already records its own page, and options that agree would select nothing
(the pipeline refuses wording options with the same words).
Barukh Shem has moved: the night unit `barukh_shem` is the host and its home
`barukh_shem_words` holds its words, printed the same at night, in the morning and in
the qorbanot. The night unit and the callers `morning_barukh_shem` and
`qorbanot_barukh_shem` are in-place occurrences (`"in_place": true`): a printing of
another text is that text, so they have no module and no `siddur:` URN of their own.
The spines that print them name them by stem, and the `assembly` stage places their
content there: a page break where it starts a new page, the declarations of their
wording, and a transclusion of `prayer:shema/barukh_shem` under its own URN. Their
image readings are still checked against the home. The qorbanot printing has no
English, so the English home is guarded (`canonical_home.language_conditions`) on
`…/barukh_shem/second_day_printed_translation`, which a caller decides and the host's
occurrence declares met.

Shema Yisrael has moved the same way: the night unit `shema_yisrael` is the host of
its home `shema_yisrael` (`prayer:shema/shema_yisrael`), and it and the caller
`morning_shema_yisrael` are in-place occurrences. The Hebrew printings differ
(the night prints Deuteronomy 6:4 with its accents, `יְהוָה` and its large ע and ד;
the morning without), so the Hebrew home holds them as wording options, the large
letters on the night's own reading (`enlarged_letters` on a reading); the English
printings agree, so the English home holds its words once. The night prints a
citation, which the home holds under the night printing's condition
(`canonical_home.citations`): a note is set at every occurrence of what it
annotates, so it must say which printing it belongs to. Placed content that is
only a paragraph transcluding a text is placed as an external transclusion of that
text, which keeps its structure, its large letters and its notes.

The verses on entering the synagogue (`prayer:entering_synagogue`, home
`entrance_verses`) and Mah Tovu (`prayer:mah_tovu`, home `mah_tovu`) have moved too.
Only the morning printing has English, so the morning units (`morning_entrance_verses`,
`morning_mah_tovu`) are the hosts and the night units (`entrance_verses`, `mah_tovu`) are
Hebrew-only callers, all in-place. The English homes are guarded on
`…/day_two/morning_translations`, which the night spines declare false. The entrance
verses' Hebrew printings agree; Mah Tovu's differ in four of its five parts, which are
wording options under `prayer:mah_tovu/second_day_{night,morning}_printing`. Every part
of the home is identified: the prayer parts `prayer:mah_tovu/mah_tovu` and `/varani`
(which runs to the end), and within them each quoted verse (`source_reference`, which
nests in the open part), the adaptation of Psalms 95:6 as
`prayer:mah_tovu/varani/vaani_eshtachaveh` (with `source_type`, a property of the words
that a home may carry).

An in-place occurrence's page break lives in its home, not in the spine that prints it
(#453). Its reading names the `siddur:` section it is printed in (`"printing"`, such as
`rosh_hashanah/day_two/shacharit/morning_blessings`), and `modules` gives the home one
break per printing, `ed="1965 <section>"`, at the start of the text, under the wording
option of that printing where the home holds the printings' words apart. A printing
that turns a page between the texts it prints gives its home a break of that page too,
at the start of the text the page opens with (`printing_<stem>_2`, and so on). The `assembly`
stage checks that the spine places the occurrence inside that section and places no
break of its own, so the documentary book and the expanded books, which name their
sections with the same URNs, link the same page. Each expanded file keeps its own root
URN (`siddur:machzor_expanded/rosh_hashanah/day_two/…`, the spine's `urn`) around the
shared service division its recipe opens, so that a parallel compile pairs its
transclusions, not the whole file with the documentary English spine.

`morning_shared` reads the batch's `working/readings.json`. The retired `morning` stage built
the morning spines, the expanded morning entry, both indexes and the book settings,
which are now the `assembly` stage's; its order recipe
(`batches/morning_s25_s45/morning_order.json`) is history, and `morning` keeps only
`conditional`, which #366 imports. In the expanded entry, the five-unit Torah-study
block moves with the German-rite setting, and the Shabbat offering remains
conditional.


Pesuqei deZimrah (scans 46–63) and its closing (scans 64–81) are units of
`readings.json` too (15 and 21 units, 29 and 40 modules), built by the `modules`
stage under the `source_witness` convention, after the morning witnesses. The
retired `pesuqei` and `pesuqei_close` stages' recipes (each batch's
`working/readings.json` and `pesuqei_units.json`) keep their review metadata under
`history.pesuqei_s46_s63` and `history.pesuqei_close_s64_s81`; their spines are the
`assembly` stage's.

What those stages enforced is kept in `modules`. Every source witness provides only
text identities no other file of its project provides: two source witnesses may not
provide one, nor may a source witness provide one another module or committed file
provides, and an English source witness may not translate one the volume prints only
in Hebrew (`witness_providers`). Two lists of `readings.json` add the verses those
stages singled out (`translation_scopes`):

- `translation_guards`: verses the book prints a second time in Hebrew only (the
  ends of Psalms 91 and 150). Each has exactly one English provider among the
  modules, which `modules` wraps in a guard on the verse's
  `…/second_day_repetition_translation` feature, so that the expanded entry's
  repetition does not say the English again.
- `untranslated_targets`: verses the book leaves without English (Psalm 136:25,
  Exodus 15:19). No English module may provide them.

No other committed English file of the volume may provide a verse on either list.
The parallel profiles must select only this volume's translator, so that these gaps
are not filled from another edition. The checks that tied each stage's order to its
spines went with the spines to the `assembly` stage.
