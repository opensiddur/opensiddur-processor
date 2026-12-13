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

**The stages cover the whole volume.** The stages for scans 1–81 write their
modules; the `modules` and `rows` stages write the modules of all later scans; the
`assembly` stage writes every file shared between them: the service spines, both
indexes, the heading modules, the expanded entries and the day-two settings.

The `modules` stage builds the ~560 modules of scans 82–312 from the volume's
`readings.json`, which uses the first-day readings schema, as day one's does. It
holds what were the production recipes of the scans 82–312 batches: the units in
book order, the corrections, and the `module_conventions` (each a list of the
stems it applies to; see `modules.MODULE_CONVENTIONS`). The services the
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
first-day canonical printing stays pinned there. `kohanim_appendix_yehi_ratzon` is not
a reprint but a unit of `readings.json`, built by the `modules` stage as a canonical
printing of this volume's own יהי רצון (its home `kohanim_yehi_ratzon_words`, with the
appendix wording, page and correction), as day one builds its own. One appendix module
is not yet reprinted and stays as committed: `kohanim_appendix_modim`, whose day-two
pages would otherwise be marked only in first-day canonical printings.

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
`draft_prayers` leaves those files to `morning_shared`, writing and checking them
not at all and listing them as `completed by morning_shared`.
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
evening and morning stages rewrite the index with the services they add.

Prayer excerpts are generated per recipe:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.draft_prayers \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

The default recipe is `batches/maariv_s5_s24/draft_units.json` (the module and
recipe keep their historical "draft" names). This command writes only named
excerpt modules, never index.xml; it removes a previously generated counterpart
if its recipe now records an absent translation, after all current documents
validate. Excerpt modules do not add words to the documentary/expanded service.

Complete ranges within a biblical chapter use a separate recipe:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.draft_prayers \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project \
  --recipe batches/maariv_s5_s24/scripture_ranges.json
```

Each witness supplies its actual verse identities and page breaks. A page break
can occur inside different verses in the two languages; its surrounding text
controls spacing, including a Hebrew maqaf join. A missing translated verse stays
absent. Range documents expose exact verse milestones, retain initial facsimile
provenance, and do not advertise a complete chapter or fabricate printed citations.

The recipe `batches/maariv_s5_s24/shema_remaining_ranges.json` covers the
remaining two Shema paragraphs. Printed citations become
notes targeting the first verse actually present in each witness. Source evidence
keeps the original citation spelling and parentheses; display references use a
chapter:verse separator without enclosing parentheses.

Liturgical modules use `--recipe batches/maariv_s5_s24/emet_veemunah_units.json`.
A witness supplies `parts`: each canonical `urn` starts a prayer-part milestone;
`new_paragraph: true` preserves a printed paragraph boundary independently. A
continuation may omit `urn` to keep the current part across paragraphs. Bounded
`quotation` content supplies `urn`, `chapter`, `verse` and `content`, with explicit
chapter/verse terminators and current-page provenance. Contextual role and ritual
instructions belong in the service spine. Recipes must mark actual Divine Name
words; matching two adjacent yods inside an ordinary word is not sufficient.

The `hashkivenu_kaddish_units.json` recipe keeps Hashkivenu in one printed
paragraph while exposing its opening and existing `hapores_sukkat_shalom`
variant root as reusable ranges. The service spine must use that root or the
whole prayer; this witness does not supply the deeper `/text` identity.
Kaddish uses `text_language: arc` on its witness, which annotates only its
paragraphs and preserves the Hebrew publication language. Contextual role,
calendar and quorum selection belong to the service spine.

The complete evening recipe is `batches/maariv_s5_s24/evening_sequence.json`.
Its `prayer_recipes` list is the ownership manifest for all 47 modules. Generate
each listed recipe with `draft_prayers`, then assemble the documentary indexes
and shared expanded entry:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.evening \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

`paragraphs` witnesses expose a whole prayer without inventing child identities.
`quotation.subverse` selects a registered `half-verse` or `verse-part` unit;
repeated/adapted `source_span` content keeps attribution without duplicating the
canonical verse. `marked_variant` uses an existing named optional wording.
Recipe-level `corrections` reuse the shared exact-locator sic/corr helper.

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

Generate the morning installment after the evening generation stages above:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.morning_witnesses \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.morning_shared \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.morning \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

The first stage writes literal units; the second selects shared
printings without replacing canonical identities or filling earlier translation
gaps; the final stage restores the complete documentary indexes and release
profiles after evening regeneration, and builds the expanded morning entry.
The five-unit Torah-study block moves with the German-rite setting, and the
Shabbat offering remains conditional. The source preserves both printed page
directions; the expanded entry inserts the prayers in recitation order.
The morning stages read the batch's `working/readings.json`.


The scans 46–63 continuation has its own recipe. Append it below Shacharit:

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.pesuqei \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```

This stage follows `morning`; rerun it after regenerating the earlier service.
It preserves earlier canonical providers and literal repeated quotations, and
keeps the Hebrew-only Psalm 91 ending separate from its first bilingual recitation.
The repeated canonical call has a dedicated translation-availability setting.
The parallel profiles must select only this volume's translator, preserving the
missing English Psalm 136:25 and earlier translation gaps.

The stage also computes the spines it extends (`morning_prayers_service.xml` in
each project and the expanded `second_day_morning.xml`) from the recipe's
`spine_templates`, but no longer writes them: they belong to the `assembly` stage.
The project files listed in `protected_files` are never written.

The scans 64–81 closing continuation follows in the same way (its
`pesuqei_service.xml` spines and expanded entry are likewise the `assembly`
stage's):

```bash
uv run python -m opensiddur.importer.marmorstein_rosh_hashanah_2.pesuqei_close \
  --source-root /path/to/sourcetexts/sources \
  --project-directory /path/to/opensiddur-projects/project
```
