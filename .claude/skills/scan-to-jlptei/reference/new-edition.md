# Run a new scanned edition

Use this workflow when the requested scan has no edition setup. Start with the scan the operator supplies. Deliver a reviewed transcription tied to the facsimile, reproducible JLPTEI, and checked outputs for the requested scope.

## 1. Identify the edition and set up the workspace

1. Open the supplied scan and its source record. Identify the work, edition and volume from the Internet Archive item metadata when available and from the book’s title and imprint pages. Verify the catalogue description against the printed evidence. Record the work and volume, edition or impression, author or compiler, translator, publisher, place and year, languages, stable scan identifier, and total physical leaves. If evidence conflicts, check the rest of the scan and its source record before asking the operator to resolve a material ambiguity. Record the licence or rights basis and credit the book contributors, imaging and digitization separately.
2. Use the requested scope and deliverables. For a bilingual prayer book, the usual outputs are a documentary Hebrew edition, a documentary parallel edition with the translation actually printed there, and an expanded recitation edition if the project calls for one. Record the scope, output profiles, and who will independently review the reading, encoding and exports. If the work is a single excerpt, specify the first and last lines as well as the scan range.
3. Use coordinated worktrees from the current default branches. Keep edition-specific importer code, the edition specification and registry changes in `opensiddur-processor`. Keep the transcription, page inventory and review evidence in the standalone `sourcetexts` worktree under `sources/<source-key>/`. Keep generated XML and output settings in the standalone `opensiddur-projects` worktree under `project/` and `settings/`. Cache images, renderings and temporary logs under the workspace’s `output/<source-key>/`. Use explicit paths so commands read the intended worktrees.
4. In a new processor worktree, run the setup below. The schema build uses Podman. Install Jing for Relax NG validation and the typesetter and fonts required by your output profiles.

   ```bash
   git submodule update --init
   uv sync --all-groups
   bash scripts/build-schema.sh
   ```

Read the repository instructions, scan rules and encoding references before choosing the data format for the edition. The first-day and second-day maḥzor files provide examples of edition-specific decisions. [Repository instructions](../../../../AGENTS.md) · [Scan digitization rules](../../../../specs/SCAN_DIGITIZATION_INSTRUCTIONS.md) · [JLPTEI guidelines](../../../../schema/JLPTEI-3.md) · [Authoritative schema (ODD)](../../../../schema/jlptei.odd.xml) · [Naming](../../../../specs/NAMING_SCHEME.md) · [URN scheme](../../../../specs/SIDDUR_URN_SCHEME.md)

## 2. Create the edition record and prepare the first batch

1. Create `sources/<source-key>/` and give it a README with the exact edition, scan and credit information, the paths of the build inputs, and the location of the current progress record. In the processor’s `specs/`, record the edition’s witness names, layout, language pairings, output profiles, and any encoding decisions particular to this edition.
2. For an Internet Archive scan, define an explicit `BookProfile` for the new item and reuse the shared scan and Archive utilities. The existing scan commands recognize specific books. Use a local PDF or image set directly when that is your source, and record its checksum and stable per-page facsimile references. Use the project’s configured contact email and, for agent requests, the actual agent model when fetching from the Archive. [Shared scan code](../../../../opensiddur/importer/scan/README.md) · [Example book profile](../../../../opensiddur/importer/marmorstein_rosh_hashanah_2/__init__.py) · [Example downloader](../../../../opensiddur/importer/marmorstein_rosh_hashanah_2/download.py)
3. Inventory every physical leaf, including covers, blanks, front matter and appendices. Identify leaves as `s1`, `s2`, and so on using one-based PDF scan numbers. Archive leaf numbering is zero-based, so `s1` is leaf `n0`. Track the printed label separately and leave it absent if unprinted. Check actual language, facing-page pairing and facsimile URLs against the images. Put verified corrections in a versioned input such as `page_corrections.json` and regenerate the map if the importer derives it.
4. Start with a coherent opening batch, such as the cover and title/imprint leaves. Name the exact scans and any partial-page limits in the batch record. Cache full-resolution images, check that they decode and match the inventory, and record image hashes. Inspect each full page, then prepare enlarged, overlapping crops where small print or faint marks require them. Ensure the first and last lines and the upper and lower marks are visible.

## 3. Transcribe and settle the reading

1. Read the page images in order. Record the printed words, Hebrew pointing and cantillation, abbreviations, punctuation, headings, rubrics, notes, and marginal material. Identify how the material is laid out and which lines continue across leaves. Save the primary reading before comparing it with a second reading. Use OCR to locate material and the scan to decide what was printed.
2. Give a second reader the same images and scope without showing the primary reading, OCR or suggested readings. Ask for a full independent transcription, including every mark in scope. Save the raw output, image hashes, scope, reader identity and, for an agent, the actual model and effort. If the requested reader is unavailable, use an independent fallback the operator has authorized. If no approved fallback is available, ask the operator to choose one and keep the review pending. Preserve any incomplete output and record the reason for reassignment and the exact pages or regions the fallback reads. Complete any missing portions before closing the review.
3. Compare the readings for words, marks, punctuation, order and coverage. Recheck disagreements against the images. For each unresolved source-reading question, send a neutral question and an enlarged, preflighted snippet to a dedicated independent agent reader. Save its answer, confidence and visible evidence. If a Hebrew pointing question still needs the human operator, show the numbered question immediately before the enlarged snippet. Include the whole word, all marks above and below it, and neighboring context. Save the answer with the scan, line or verse, and exact occurrence. Keep the original readings and the adjudication record.
4. For Jerusalem spellings with both vowels under lamed, read each occurrence from its scan. Encode the visible patah (`U+05B7`) or qamatz (`U+05B8`), followed by meteg (`U+05BD`), CGJ (`U+034F`) and hiriq (`U+05B4`). If a printed yod carries the hiriq, attach it to the yod and omit the CGJ for that case.

## 4. Establish the encoding and generate the XML

1. Choose a small representative passage for the first build. Define how the edition’s UTF-8 reading and layout records feed the importer, where they live, and how to regenerate the output. Adapt an existing importer and shared authoring utilities where they fit. For a new layout, write the edition-specific mapping from the source records to JLPTEI and document its exact build command. Keep corrections in the durable inputs so a rebuild carries them forward.
2. Name the documentary projects and establish their entry points, headers, bibliography and licence. Look up the prayers and biblical passages in the canonical registry and existing projects. Reuse established identities for the same works, distinguish the edition’s witness with edition-qualified identifiers, and register any genuinely new identities before publishing. Encode every source page break with its unique leaf URL in `tei:pb/@facs` and put the printed label in `@n` when present.
3. Encode what the edition prints. Give headings, rubrics, citations, notes, quotations and selectable prayer parts their appropriate markup. Record genuine print errors with `tei:choice`, retaining the printed form in `tei:sic` and the evidenced correction in `tei:corr`. Align translations at the actual corresponding passages and leave untranslated passages without a counterpart. Check reading direction for mixed scripts.
4. If expanded recitation is in scope, build a separate service sequence using canonical transclusions and the chosen witness priorities. Resolve printed page turns, skips, repeated passages and insertions against the scan. Preserve the ritual instructions and speaker roles that govern each passage. Verify the actual extent of transclusions and test each applicable condition when true, false and undecided.
5. Generate into staging first or use the importer’s `--check` and `--diff` where supported. Inspect the diff before writing changes to the project worktree. Have an independent reviewer check the generated XML against the approved reading, including the encoding guidelines, identities, range endpoints, bilingual alignment and recitation order. Fix findings in their source, regenerate, and review the affected output again. [Example edition pipeline](../../../../opensiddur/importer/marmorstein_rosh_hashanah_2/README.md)

## 5. Validate and review the actual exports

Run schema, naming, feature, registry and URN resolution checks for the changed projects. The commands below cover schema, reference indexing, reference resolution, and book profile checks. Run them from the processor worktree. Set the variables to your real paths, project identifier and settings name. Repeat the scoped checks for the other changed projects and applicable settings profiles. Use the project validation workflow and repository instructions for the remaining checks and any tests for shared code changes. [Project validation workflow](../../../../.github/workflows/validate-projects.yml) · [Repository instructions](../../../../AGENTS.md)

```bash
PROJECT_DIR=/path/to/opensiddur-projects/worktree/project
PROJECT_ID=your-project-id
PROFILE=your-project-id/documentary_hebrew
RUN_OUTPUT=/path/to/output/your-source-key/your-batch

uv run python -m opensiddur.exporter.validate_schema \
  --project-directory "$PROJECT_DIR" --project "$PROJECT_ID"
uv run python -m opensiddur.exporter.refdb --project-directory "$PROJECT_DIR"
uv run python -m opensiddur.exporter.validate_urn_references "$PROJECT_ID" \
  --project-directory "$PROJECT_DIR"
uv run python -m opensiddur.exporter.books --check \
  --project-directory "$PROJECT_DIR" "$PROFILE"
uv run python -m opensiddur.exporter.books \
  --project-directory "$PROJECT_DIR" --output-directory "$RUN_OUTPUT" "$PROFILE"
```

The last command builds the formats declared by the profile. Configure the profile with `requires_processor`, the book entry point, and the intended formats, witness priorities and parallel settings. Build the applicable documentary and expanded profiles. Open the PDF and HTML and check the text and punctuation, column pairings, Hebrew direction, translation gaps, notes, section order and credits. Click representative scan and internal page links, follow a nested Contents entry in HTML, and exercise any interactive conditions. Record the pages and routes you inspected and the scope of automated checks.

## 6. Accept the batch and finish the edition

1. Record the exact source pages and versions, the processor and project commits, input and settings hashes, and the hashes of the XML, PDF and HTML under review. Give the independent presentation reviewer those exact outputs and the completed check reports. After a correction, regenerate and renew the reviews affected by the change.
2. Mark the batch accepted once the reading, encoding, order, validation and presentation checks pass or have a documented reason for being inapplicable. Record any explicitly accepted uncertainty or presentation limitation and its scope. Keep unresolved disputes open. Count only complete accepted leaves toward full-page coverage and track accepted excerpts separately. Update the current progress record and commit the evidence, build inputs and generated files in the appropriate repositories. [Example batch acceptance checklist](../../../../specs/MARMORSTEIN_ROSH_HASHANAH_2_CHECKLIST.md)
3. Repeat through the agreed scope. For a complete volume, reconcile every leaf against the inventory, then review the full build for cross-batch joins, translation gaps, repeated passages, reference destinations, service order and bibliography. Save the exact reviewed artifacts and final progress record. If submitting linked PRs, use matching processor and project branch names when their changes depend on each other. Merge processor dependencies first and rerun project validation before merging the dependent PR. [Repository instructions](../../../../AGENTS.md)
