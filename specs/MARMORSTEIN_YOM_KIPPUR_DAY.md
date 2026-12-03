# Heidenheim–Marmorstein: Day of Atonement

Digitize Volume IV, *Prayerbook for the Day of Atonement* (Basle, 1965),
from https://archive.org/details/mahzor-lyom-kipur-jenny-marmorstein-1965
and source record https://opensiddur.org/?p=68922.
Read SCAN_DIGITIZATION_INSTRUCTIONS.md and schema/JLPTEI-3.md before each batch.

Use separate projects `prayerbook_for_the_day_of_atonement-heidenheim-1965-he`
and `prayerbook_for_the_day_of_atonement-marmorstein-1965-en`.
The edition structural root is `urn:x-opensiddur:text:siddur:yom_kippur/daytime`.
Reuse existing canonical prayer/poem/Scripture URNs, with publication-qualified
transclusions for the documentary sequence. This volume does not replace Eve.

Inventory all 703 physical scans, including front matter and appendices.
Communicate one-based scan numbers; facs uses zero-based Archive leaves.
Keep printed labels and actual language/facing pairs independently evidenced.
Keep images outside Git. OCR is unverified discovery material.
Credit Heidenheim (arranger), Marmorstein (translator), and Varady (digital
imaging/document preparation) separately from digitization. The source record
supplies a CC0 dedication; do not import its first-volume preface as source text.

## Batch checklist

Current authoritative state: `sources/marmorstein_yom_kippur_day/progress.json`
and per-batch checklists; no historical plan grants acceptance.

- [x] Create coordinated worktrees on feat/marmorstein-yom-kippur-day.
- [x] Initialize processor submodules, own dependencies and compiled schema.
- [x] Inventory all 703 scans with shared scan/Archive utilities.
- [x] Cache scans1–28 and preflight images outside Git.
- [x] Accept front matter scans1–4 as coherent preliminary unit.
- [x] Accept opening morning preparation scans5–25, before Barukh Sheamar.
- [ ] Survey subsequent large coherent batches from their actual page boundaries.

For every batch, complete and record:
1. Exact scope/image hashes and primary full-page reading.
2. Blind independent second reading (Claude Opus5.5 medium; authorized GPT6.2
   Astra fallback). Preserve actual model/effort, raw output and failures.
3. Compare every word/point, layout, rubric, omission, repetition; adjudicate.
   Each unresolved question gets its own neutral enlarged-image agent before
   asking the user, and every user pointing question precedes its inline image.
4. Faithful JLPTEI with chapter/verse milestones, citations as notes, true source
   typos in sic/corr, local instructions/conditions, and reused canonical URNs.
5. Independent guideline, identity, translation-alignment and recitation review.
6. Schema, names, feature, registry, refdb and relevant behavior checks.
7. Build documentary Hebrew and parallel PDF/HTML; add expanded routes only for
   complete reviewed sequences. Inspect links, provenance, notes, direction,
   columns, hierarchy and true/false/undecided conditions.
8. Independent review of frozen PDFs/HTML, screenshots and complete QA reports.
9. Bind approvals to current artifact/input hashes, resolve blocking findings,
   update accepted scan count, commit and push linked PRs after acceptance.

Do not count partial excerpts or drafts as accepted scans. Do not fill translation
gaps from other witnesses. Merge processor dependencies before companion projects.
Keep exporter fixes in separate focused PRs and release submodule pins unchanged.

Current accepted coverage: physical scans1–25 of703; next scan26 begins Barukh
Sheamar. Morning source review includes the exact human-confirmed attribution
“תפלת רבי נחוניא בן הקנה.” Final presentation fixes retain complete stanza
alignment and supply place-level paragraphs around Eizehu/Middot range calls.
Scans20–25 remain Hebrew-only; missing English is not filled. Source typography
includes the printed spaces before the periods on scans11 and13.
Acceptance evidence and all gates are in batches/morning_s5_s25; final proofs
depend on isolated exporter PR365 (commit7dd9499). Complete/expanded Shacharit
remains outside this opening batch's accepted scope.
