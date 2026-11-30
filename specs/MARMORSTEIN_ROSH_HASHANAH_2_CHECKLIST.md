# Second-day maḥzor: working checklist

Use this checklist with [the implementation specification](MARMORSTEIN_ROSH_HASHANAH_2.md)
and [scan digitization instructions](SCAN_DIGITIZATION_INSTRUCTIONS.md).
The source repository's `sources/marmorstein_rosh_hashanah_2/progress.json` and
batch evidence determine current acceptance, not a historical checkpoint here.

## Volume setup

- [x] Create coordinated processor, source and project worktrees from updated defaults.
- [x] Initialize processor submodules, its own dependencies and compiled schema.
- [x] Identify the second-day scan, bibliography, licence and scan credits.
- [x] Inventory all 385 physical scans; retain OCR as unverified candidates.
- [x] Cache scans1–12 outside Git; verify unique scan identities and image hashes.
- [x] Survey opening printed labels/languages and record evidenced corrections.
- [x] Preserve first-day text/settings and release submodule pins; separately review
      the necessary volume-two bibliography additions to the edition indexes.
- [x] Open linked draft PRs: processor331, sources60 and projects110.
- [ ] Map the remaining services/appendices and choose substantial, coherent batches
      from actual page boundaries. Verify each newly encountered label and pairing.

## Every batch: complete these gates in order

Create a source batch record naming the exact scans, partial-page boundaries,
input hashes, evidence paths, outstanding questions and accepted scope.
Use `pending`, `passed` or an evidenced `not_applicable` for each gate.
An unchecked gate prevents acceptance; a reviewer must approve any exclusion.

1. [ ] **Scope and images:** account for every page/region, including blanks and
       paratext; cache full-resolution images and verify scan/facs identities.
2. [ ] **Primary reading:** transcribe images faithfully, including instructions,
       pointing, abbreviations, notes, marginal cues and reading order. Save it
       before consulting the independent transcription; identify every omission.
3. [ ] **Blind second reading:** record actual model, requested effort, session,
       image hashes and raw output. Require all marks in scope; a reading that
       explicitly omits cantillation cannot satisfy a pointing review.
4. [ ] **Comparison/adjudication:** compare words, marks, order and extent;
       settle disagreements against enlarged images. Ask numbered questions with
       each question immediately before its complete image snippet. Preserve
       answers by occurrence and keep uncertain critical readings explicit.
5. [ ] **JLPTEI:** encode exact documentary text, citations as notes, sic/corr for
       source mistakes, semantic rubrics, per-leaf paratext gates, complete main titles
       and responsibility statements, unique facs, independent milestone
       scopes and existing canonical identities. Preserve bibliography/credits.
6. [ ] **Translation alignment:** verify every shared boundary and actual extent;
       omit linkage words and absent translations without shifting neighbors.
7. [ ] **Recitation/conditions:** assemble canonical transclusions in order;
       expand turns/repetitions; keep ritual actions and speaker directions.
       Verify true/false/undecided settings, local scope and day/rite variants.
       For non-recited front matter, record why this gate is not applicable.
8. [ ] **Independent encoding/order audit:** review guideline adherence, identities,
       source extent, alignment, conditions and expanded order; resolve findings.
9. [ ] **Mechanical checks:** schema, naming, features, registry and reference
       resolution; relevant synthetic behavior tests. Prove that existing day-one
       witnesses and settings remain unchanged or separately review any change.
10. [ ] **Exports:** build the applicable documentary Hebrew/parallel and expanded
        PDF/HTML; inspect actual text, columns, note order, hierarchy, marginal
        page-change links and navigation destinations. Record visual sampling
        separately from mechanical all-page checks.
11. [ ] **Independent presentation review:** provide frozen artifacts/screenshots,
        completed reports and hashes. Resolve all blocking findings; record any
        accepted nonblocking limitation with its exact scope.
12. [ ] **Acceptance:** bind source, encoding, structure and export approvals to
        current hashes; require no unresolved reading disputes. Record explicit
        critical uncertainty rather than claiming an unreadable mark is certain.
        Update page counts only for complete accepted scans, commit/push evidence
        and generated projects, then start the next batch.

## Current batch A: scans1–4, cover and title/imprint leaves

Front matter is a coherent preliminary batch; larger prayer batches follow it.
The blind survey of scans5–12 does not make those pages part of this acceptance.

- [x] Scope: all four source leaves, including the emblem and calligraphic signature.
- [x] Cache images and save independent primary reading before comparison.
- [x] Save blind preliminary second reading and its explicit limitations.
- [x] Finish enlarged emblem/signature readings and resolve remaining differences (user860–861).
- [x] Complete the documentary encoding, including emblem lettering and monogram.
- [x] Independently verify title correspondence, missing counterparts and credits.
- [x] Record prayer alignment and recitation/expanded order as independently approved
      not applicable to this non-recited batch.
- [x] Obtain independent guideline/encoding review; resolve findingsR1–R3.
- [x] Current files pass schema, naming, feature and registry grammar checks;
      day-two URNs resolve in both projects. Synthetic tests:26 passed,14 subtests.
- [x] Generate and inspect both front-matter PDF/HTML variants and all four scan links;
      test paratext omission and prove preservation of original index content.
- [x] Obtain independent presentation review and close all blocking findings;
      preserve its explicitly accepted nonblocking presentation limitations.
- [x] Freeze source, layout, index, generated XML, PDF/HTML, screenshot and log hashes;
      mark scans1–4 accepted (4/385).

## Next and final work

- [x] Batch B scope: scans5–24, תפלה and full second-night Maariv through Aleinu;
      scan25 begins morning material. Twenty images and overlapping bands cached.
- [x] Finish primary reading/comparison of all20 source pages in batch B; preserve
      independent blind readings, dedicated reader evidence and user adjudications.
      The source gate is closed; encoding, service and export gates remain pending.
- [x] Close the independently reviewed project-separation equivalence record for
      the user-approved volume-two project pair. Historical four-scan source
      acceptance remains; migrated presentation approved after fixing counterpart
      discovery and rerunning all mechanical/browser checks (findingsF1–F3 closed).
- [ ] Repeat all twelve acceptance gates for each subsequent batch through scan385.
- [ ] Review cross-batch joins, duplicate/repeated units, reference destinations and
      full second-day recitation order; retain first-day paths and settings.
- [ ] Build full-volume documentary and expanded artifacts; refresh final evidence
      and independently review full-volume structure plus recorded visual scope.
- [ ] Confirm 385/385 complete scans accepted, no pending disputes or missing required
      recitation, and accurate licences/credits and documented critical uncertainty.
- [ ] Finish linked PRs and CI; merge processor dependencies first, rerun dependent
      project checks, merge and close out managed worktrees preserving needed outputs.

## Historical batch B checkpoint — 2026-11-26

- [x] Resolve questions931–976 with dedicated readers, returning only the
      unresolved973 host letter to the user; record the gimel adjudication.
- [x] Complete independent whole-source verification of scans12–13, including
      source extent, Jerusalem marks and printed paratext. Source approval
      is recorded separately from complete-scan acceptance.
- [x] Encode Emet veEmunah in both languages with six existing canonical parts,
      source paragraphs and three bounded scriptural quotations.
- [x] Close independent Emet source/encoding/code and configured PDF/HTML
      presentation review; preserve the rejected Divine Name markup finding
      and its corrected evidence. Integrate merged exporter PR341 from main.
- [x] Pass branch lint and 43 focused tests (19 subtests).
- [x] Close independent encoding review of the three scan12–13 scripture modules,
      including single-verse identity/provenance and earlier Shema provenance equivalence.
- [ ] Inspect and independently review the three scripture modules’ exports.
- [x] Encode and independently review Hashkivenu and half Kaddish text modules.
- [ ] Close their contextual service and complete-export gates with the rest of
      scans5–24.

Complete accepted scans remain **4/385**. Excerpt approval and complete source
readings do not change that count while service, encoding or presentation gates
for a complete scan remain open.

The complete source5–24 image audit, adjudication and application verification
are approved with no unresolved reading questions. User977 confirmed patah under
alef in the small scan16 rubric. The source ledger now records24 approved source
readings among scans1–24, separately from4/385 complete accepted scans. Remaining
encoding, service/conditional/expanded order and export gates remain open.

The complete evening draft now contains47 prayer modules (87 Hebrew/English
witnesses), documentary service spines and one shared expanded sequence. All
source inputs are hash-checked and every witness regenerates byte-identically
with schema validation.59 focused tests and19 subtests pass. Initial independent
reviews and closure records remain separate from final batch acceptance.

The compiled matrix passes communal/individual recitation, mourner presence,
optional Malkenu, Motzaei Shabbat true/false, two real evening dates and first-/
second-day selection. Final rubric/dependency closure and complete PDF/HTML
presentation review are still required; accepted coverage remains4/385.


## Implemented batch B architecture

- The complete entrance and second-night service use 47 prayer modules and 87
  witnesses, documentary wrappers and one shared expanded sequence.
- The second-night expanded profile selects its own entry. The accepted first-day
  entry and profile stay unchanged; borrowed Kaddish/Yigdal provenance is reviewed
  separately without changing their prayer words or canonical scopes.
- Final checks cover the actual shipped first-day profile, real evening dates,
  individual/communal recitation, mourners, optional Malkenu, exact compiled words,
  paired rubric direction and source-arrow hitboxes on every output page.
- Exporter corrections are isolated in PR 344, before processor PR 331 and the
  dependent projects PR 110. Source readings and review evidence are in PR 60.

The source batch checklist is the current gate status and acceptance record.
Historical counts and pending gates above describe their earlier checkpoints.


## Morning installment: scans25–45

- [x] Complete hash-bound primary and independent readings and adjudication.
- [x] Encode103 documentary witnesses across62 source units; preserve missing
      translations and legitimate source variants.
- [x] Reuse canonical identities through selected shared printings; preserve
      earlier Night gaps and apply the separately reviewed eight-mark amendment.
- [x] Build documentary and expanded morning sequences; verify27 combinations
      of rite, gender and Shabbat settings and correct German study-block order.
- [x] Validate current XML, names, features, registry and shipped profiles;
      independently review generators and actual compiled content.
- [x] Integrate merged exporter PR347 and retain its closeout evidence.

Final PDF/HTML and complete-scan acceptance are recorded in the source batch
checklist and hash-bound acceptance record, not inferred from generation or these
implementation milestones. Next material begins at scan46 after that gate closes.


## Pesuqei deZimrah installment: scans46–63

- [x] Cache and inventory the18 physical pages; verify the boundary before
      Yehi Khevod on scan64 (64–65 are preview pages, outside this batch).
- [x] Preserve three primary image-reading records and a canonical identity audit.
- [x] Complete blind independent reading. Claude completed46–51; its service
      blocked outputs52–63. The user selected GPT-6.2 Sol at medium effort,
      whose two frozen image-only readings cover52–63. Preserve both failed
      Claude attempts; localized uncertainties remain for source adjudication.
- [x] Reconcile wording, fine marks and paratext against enlarged images;
      use one neutral dedicated reader per unresolved question before the user.
- [x] Approve complete source readings and bind literal witness recipes to them.
- [x] Reuse existing prayer/Bible URNs, retaining earlier canonical providers and
      literal contextual quotations where a verse is printed again. Do not claim
      the Chronicles16:8–36 excerpt as a complete chapter witness.
- [x] Preserve the Hebrew-only Psalm91:16 repeat and absent English Psalm136:25;
      prove that new counterparts do not fill earlier untranslated occurrences.
- [x] Append documentary and shared expanded sequences inside Shacharit, with
      repeated canonical calls where recitation requires them and no fake heading.
- [x] Complete independent encoding/guideline/alignment/order/condition review.
- [x] Pass schema, naming, feature, registry, refdb and affected-code checks.
- [x] Freeze and independently approve documentary Hebrew, documentary parallel
      and expanded PDF/HTML, including all page links and cross-batch transitions.
- [x] Record complete-scan acceptance before advancing beyond scan63.

Source acceptance and exact artifact hashes are recorded in
`batches/pesuqei_s46_s63/acceptance.json`. The human confirms question1023's
printed maqaf, already present in the provisional text; all34 production XML
files and the reviewed exports remain byte-identical. All source, guideline,
alignment, order and presentation gates are closed. Accepted coverage is63/385,
with322 scans remaining; resume at scan64 (Yehi Khevod).

Exporter PR349 is merged, integrated and closed out. Its reviewed code and all
accepted artifacts are unchanged;94 focused tests and26 subtests pass. The
app-protected primary fix checkout remains clean at merged main. Remaining merge
order: processor331, then projects110. Earlier source proposals,
misframed screenshots and provisional manifests remain historical evidence.

## Closing Pesuqei deZimrah installment: scans64–81

- [x] Inventory18 physical pages through Nishmat, Shokhen Ad, Befi and Uvemaqhalot; identify both languages on scans80–81.
- [x] Complete primary and blind independent image readings, with the user-selected Sol/medium fallback.
- [x] Close human1024/1025 as printing blemishes; independently approve exact source and recipe hashes.
- [x] Preserve biblical citation notes, source alternatives and English translation gaps; reuse174 actual canonical correspondences.
- [x] Generate and validate43 production XML documents (40 witnesses and3 service spines); independently verify817 protected files.
- [x] Independently approve code, guidelines, alignment, recitation order and conditions; pass37 focused tests plus16 subtests.
- [x] Pass schema, names, features, registry and reference checks, plus27 server and27 browser settings cases.
- [x] Freeze and independently approve six PDFs and four HTML exports; check all290 PDF pages mechanically and376 source links, with contact overviews and targeted visual samples.
- [x] Close source-link, mixed-page provenance, Contents/bookmark and inherited bilingual-annotation checks without changing frozen exports.
- [x] Regenerate global inventory metadata and independently verify all385 rows, unchanged facsimile URLs and unchanged367 other rows.
- [x] Record complete-scan acceptance before advancing.

Current accepted coverage is81/385, with304 scans remaining. Resume at scan82
(Yishtabach). Exact approvals, review scopes, preserved presentation limitations
and artifact hashes live in `batches/pesuqei_close_s64_s81/acceptance.json` and
`qa/accepted_artifacts.json` in the source repository. Hebrew documentary output
retains its existing settings selecting citation annotations from both editions.
Night compiled XML remains byte-identical; PDF byte-identity is not claimed.
Exporter PR349 is merged and integrated; remaining merge order is processor331,
then projects110. No additional exporter fix is required for this batch.

## Yotzer and Shema installment (scans 82–103)

- [x] Complete the source and independent readings and settle all disputed marks.
- [x] Validate 64 production XML files (59 new witnesses and five service
      documents), including naming, feature, registry and reference checks.
- [x] Independently verify alignment, liturgical order, conditional Ofan wording
      and quorum, and confirm earlier morning and night material remains intact.
- [x] Integrate merged exporter PR 350 and verify scoped scan links.
- [x] Independently approve the final documentary Hebrew, documentary parallel
      and expanded PDF and HTML exports.
- [x] Record full acceptance, with exact source, XML and export hashes, in
      `batches/yotzer_s82_s103/acceptance.json` in the source repository.

Accepted coverage is 103 of 385 scans. The next batch starts at scan 104.

## Silent Amidah and opening repetition installment (scans 104–119)

- [x] Finish both source readings and adjudicate questions 1035–1038.
- [x] Reuse existing prayer and poem identities, including the displaced tenth
      stanza of Atiti. Preserve local ark and speaker instructions, including
      the congregation cue after the ark closure on scan 116.
- [x] Verify 38 bilingual witnesses and three structural files against the
      schema, name, feature, URN, alignment and reference checks.
- [x] Verify nine quorum/repetition combinations and standalone reuse without
      locally selected printed role cues. Earlier morning words and the
      accepted night compilations remain unchanged.
- [x] Independently approve the exact final Hebrew, parallel and expanded PDF
      and HTML files and account for all 40 in-scope PDF scan links.
- [x] Record full acceptance in
      `batches/amidah_repetition_s104_s119/acceptance.json` in the source
      repository.

Accepted coverage is 119 of 385 scans. The next batch starts at scan 120,
printed page 53, with the regional and Sunday alternatives.


## Day-two Qedushta and Silluq (scans 120–137)

- [x] Complete primary and blind independent readings and reconcile questions 1039–1042.
- [x] Verify uninterrupted Sunday and other-day sequences, local Frankfurt and
      Metz customs, the printed refrains, and the return to a shared Silluq.
- [x] Validate 43 XML documents, paired languages, canonical URNs and 18 routing cases.
- [x] Independently review the exact PDFs and HTML in all three profiles.
- [x] Record acceptance and immutable source and artifact hashes in
      `batches/qedushta_s120_s137/acceptance.json`.

Accepted coverage is 137 of 385. The next batch starts at scan 138.


## Melekh Elyon and Kol Shin’anei Shaḥaq (scans 138–147)

- [x] Transcribe ten physical leaves, independently collate all source readings, and close question 1043.
- [x] Preserve the unnumbered English leaf, genuine source lacuna, and original misprint with sic/corr.
- [x] Check bilingual stanza alignment, canonical identities, the Mainz order, and Ark rubrics.
- [x] Validate eleven updated XML files and review the exact three PDF and three HTML artifacts.
- [x] Bind the approvals and the separately tested PDF destination fix (#352) in the batch acceptance record.

Accepted coverage is 147 of 385. Begin the next batch at scan 148.


## Lael Orekh Din, Asher Mi Yaaseh and Qedushah (scans 148–162)

- [x] Complete and collate the 15 leaves, independently adjudicating fine marks.
- [x] Preserve the alternating acrostic, accurate quotation boundaries, Hebrew-only continuation, and true omissions.
- [x] Test Frankfurt and explicitly participating communities without equating all German customs.
- [x] Validate 13 individual XML documents and check all three exact PDF and HTML presentations independently.
- [x] Bind the exact approvals, readings, and artifacts to the source acceptance record.

Accepted coverage is 162 of 385. Begin the next batch at scan 163 with Uvekhen Tzaddiqim.


## Uvekhen Tzaddiqim through Haftarah (scans 163–189)

- [x] Review all 27 leaves and preserve the Hebrew-only Amidah close (163–165).
- [x] Complete 38 paired Avinu Malkenu petitions and encode the separately selectable Fürth order.
- [x] Preserve the Frankfurt omission, two threefold recitations, five aliyot, Maftir, and the reading of Jeremiah 31:2–20 (printed English verses 1–19).
- [x] Validate the source encoding and the exact final Hebrew documentary, parallel documentary, and expanded PDF and HTML.
- [x] Bind the independently approved artifacts and the source/encoding evidence to the acceptance record.

Accepted coverage is 189 of 385 scans. Start at scan 190 with Seder HaTeqiot.


## Seder HaTeqiot through the opening of the cantor’s Musaf (scans 190–223)

- [x] Read and reconcile all 34 leaves, including mixed-language scans 194–195.
- [x] Preserve the printed Shofar order and its Day 2 Shehecheyanu rule, return the Torah, and continue into private and communal Musaf.
- [x] Reuse Day 1 and Biblical identities, preserving the source’s different readings and untranslated spans.
- [x] Verify the exact final documentary Hebrew, documentary parallel, and expanded PDF and HTML.

Accepted coverage is 223 of 385 scans. Start at scan 224 with Gevurot in the cantor’s repetition.


## Musaf Gevurot through both Malkhuyot poem tracks (scans 224–263)

- [x] Read and independently reconcile 40 physical scans, including the facing-language reversal on 254–261.
- [x] Encode both canonical stanza tracks continuously and preserve actual translation gaps.
- [x] Resolve the printed page 67 references, regional omissions and offering formula, and the cantor’s quiet and audible Aleinu.
- [x] Verify canonical identity, schema, routes, and independently reviewed PDF and HTML outputs.

Accepted coverage is 263 of 385 scans. Resume shared Malkhuyot on scan 264.
