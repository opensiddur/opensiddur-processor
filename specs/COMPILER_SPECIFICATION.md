# JLPTEI Compiler Specification

## Overview

The JLPTEI compiler transforms valid JLPTEI XML files with transclusions and annotations into a single, linear intermediate XML file suitable for export. The compiler handles:

1. Internal and external transclusions
2. ID remapping for uniqueness after transclusion
3. Conditional text (`j:conditional`): resolved true/false inclusion, or undefined/maybe with retained markers and instructions
4. Out-of-line annotations (commentaries and editorial notes)
5. Instructional note replacement based on priority
6. Header information inclusion

## Architecture

### Processor Types

The compiler has three processor classes, each handling different transclusion scenarios:

1. **CompilerProcessor**: Base processor for full document compilation
2. **ExternalCompilerProcessor**: Handles external transclusions (preserves element structure)
3. **InlineCompilerProcessor**: Handles inline transclusions (extracts text content)

### Key Components

- **LinearData**: Singleton holding shared state (processing context stack, conditional settings stack, conditional scope stack, project priorities, XML cache)
- **ReferenceDatabase**: SQLite database mapping URNs to file locations and element paths
- **UrnResolver**: Resolves URN references to actual file locations using the reference database

## Processing Context State Machine

### Context Structure

The `processing_context` is a stack (list) of `_ProcessingContext` dictionaries, with each entry representing one level of processing scope:

```python
_ProcessingContext = {
    project: str,                    # Current project name
    file_name: str,                  # Current file name
    element_path: Optional[str],      # XPath to current element (set during processing)
    from_start: Optional[str],       # Start URN for range processing
    to_end: Optional[str],           # End URN for range processing
    before_start: bool,              # True if before start element in range
    after_end: bool,                 # True if after end element in range
    include_tail_after_end: bool,    # Include tail text after end element
    inside_deepest_common_ancestor: bool,  # Inside DCA for external transclusions
    command: _ProcessingCommand      # Current processing command
}
```

### Processing Commands

The `command` field determines how an element is processed:

- **COPY_AND_RECURSE**: Copy element with text content, process children
- **COPY_ELEMENT_AND_RECURSE**: Copy element without text content, process children
- **RECURSE**: Process children without copying element
- **SKIP**: Skip element and all children
- **COPY_TEXT_AND_RECURSE**: Extract text content, process children (inline mode)

### Context Lifecycle

1. **Push**: When `process()` is called, a new context is pushed onto the stack
2. **Update Before**: `_update_processing_context_before()` sets `element_path` and determines `command`
3. **Update After**: `_update_processing_context_after()` clears `element_path` and updates state flags
4. **Pop**: When `process()` completes, the context is popped from the stack

### State Transitions

#### CompilerProcessor (Base)

- Initial state: `before_start=False`, `after_end=False`, `command=COPY_AND_RECURSE`
- Context updated before/after each element to track `element_path`
- No range-based state transitions

#### ExternalCompilerProcessor

State machine tracks position relative to transclusion range:

1. **Before Start**: `before_start=True`, `command=RECURSE` (traverse, emit nothing)
   - When reaching deepest common ancestor: `inside_deepest_common_ancestor=True`, `command=COPY_ELEMENT_AND_RECURSE`
   - Inside the DCA, an **ancestor of the start element**: `command=COPY_ELEMENT_AND_RECURSE`
   - Inside the DCA, anything else: `command=RECURSE`. Skeleton copies exist only to
     rebuild the structure the start element sits in; copying every element that merely
     precedes the start leaves empty shells of them in the output (#51). `RECURSE` rather
     than `SKIP` so that `j:declare` / `j:conditional` scopes opened before the range are
     still evaluated.
   - When reaching start element: `before_start=False`, `command=COPY_AND_RECURSE`

2. **Between Start and End**: `before_start=False`, `after_end=False`, `command=COPY_AND_RECURSE`
   - Normal processing of transcluded content

3. **After End**: `after_end=True`, `command=SKIP`
   - All subsequent elements skipped
   - `include_tail_after_end` flag controls tail text inclusion

#### InlineCompilerProcessor

Simpler state machine for text extraction:

1. **Before Start**: `before_start=True`, `command=RECURSE` (skip content)
   - Transclusions and annotations are not resolved, as for the external processor. That
     includes the start's own ancestors: an inline range is a fragment of their text, and
     a note on the paragraph around it addresses the paragraph, not the fragment.
2. **Between Start and End**: `before_start=False`, `after_end=False`, `command=COPY_TEXT_AND_RECURSE`
3. **After End**: `after_end=True`, `command=SKIP`

## Hierarchical Processing Algorithm

### Main Process Flow

The `process()` method orchestrates the compilation:

1. **Initialize**: Set root language, push processing context
2. **Process Root**: Call `_process_element()` on root element
3. **Mark Source**: Add `p:file_name` and `p:project` attributes if needed
4. **Cleanup**: Pop processing context

### Element Processing (`_process_element`)

For each element, the processor:

1. **Update Context Before**: Determine processing command based on current state
2. **Conditional content skip**: If any open `j:conditional` scope evaluated false, skip liturgical/content elements until the matching `j:endConditional` (control elements are exempt; see [Conditional text](#conditional-text))
3. **Settings / condition markers**: Handle `j:declare`, `j:endDeclare`, `j:conditional`, `j:endConditional`
4. **Check Transclusion**: If element is `j:transclude`, process transclusion
5. **Check Annotations**: Gather annotations for this element
6. **Handle Replacement**: If annotation command is REPLACE, return replacement element
7. **Copy Element**: Create new element with same tag and attributes
8. **Process Children**: Recursively process all children
9. **Handle Insertions**: Insert annotations if command is INSERT (placement
   resolved against the target's completed content)
10. **Rewrite IDs**: Update `xml:id`, `target`, and `targetEnd` attributes with path hash. Each
    output element is rewritten once, by the call that produces it: under `RECURSE` the element
    itself is not copied and its children's output is already rewritten, so nothing is rewritten
    again
11. **Update Context After**: Update state flags (especially `after_end`)
12. **Return**: Return processed element(s)

### ID Rewriting

To ensure uniqueness after transclusion, IDs are rewritten using a hash of the processing path:

- Path includes `project/file_name:element_path` for each *outer* context level (the element through which
  the range was entered). The *current* level contributes `project/file_name@from_start-to_end` instead, the
  bounds of the range being compiled. These are fixed for the whole range, so an `xml:id` and a pointer to it
  hash alike wherever they sit in it. The element's own path is added only for ids that must differ per element
  (the parallel compiler's marker ids).
- Hash: SHA256 of full path, truncated to 8 hex characters for ids. A parallel marker id is
  unique across the whole book rather than one range, and takes 16.
- Rewritten IDs: `{original_id}_{hash}`
- Target references: `#ref` becomes `#ref_{hash}`
- A standoff note is compiled by a processor of its own, which rewrites its ids. Its pointers
  (`@target`, `@targetEnd`) point into the text it annotates, so they are then set again from
  the source note, rewritten with the hash of the context the note is inserted in: the hash
  its anchor's id gets. The note is not rewritten again where it is inserted, so a note and
  its anchor pair.
- Within one processing context the hash does not depend on the element, so an id and a
  pointer to it pair at any depth. An id carries exactly one hash per context it was compiled in.

## Conditional settings and conditional text

### Settings stack (`j:declare`)

Feature-structure settings are pushed onto `linear_data.conditional_settings` by YAML `declarations` at compile init and by `j:declare` / `j:endDeclare` in source XML. The active value for a feature is the latest matching entry on the stack. `j:declare` markers are always stripped from output.

Each `process()` call runs inside a checkpoint that saves `conditional_settings` and `conditional_scope_stack` on entry and restores both on exit, so transcluded file compilations cannot leak declarations or scopes into the parent. The stack is restored whole, not cut back to its old length: recalculating derived settings removes entries from anywhere in the stack and appends their new values, so the old length does not mark where the file's own entries begin.

When a value that was derived no longer holds, it is withdrawn: when the derivation cannot run, or when one of its inputs is declared undefined. A static default (such as `opensiddur:reading-cycle/annual`) then takes its place again.

A `j:declare` holds one or more `tei:fs`, each with `@type` and at least one `tei:f`, and declares values only (`tei:vAlt` and `tei:vNot` belong in conditions). The compiler rejects one that declares nothing where it stands, rather than at its `j:endDeclare`. `tei:binary/@value` takes the xsd:boolean forms `true`, `false`, `1` and `0`; `tei:numeric/@value` may be an integer, a decimal or a fraction such as `1/2`.

### Conditional text (`j:conditional`)

Scoped liturgical content lies between a `j:conditional` element and its matching `j:endConditional` (siblings in document order, same pattern as `j:declare`). When the opening marker is encountered:

1. The condition (feature structures and `j:all` / `j:any` / `j:none` / `j:one` combinators) is evaluated against active settings.
2. A `ConditionalScope` entry is pushed onto `linear_data.conditional_scope_stack`.
3. Sibling content until `j:endConditional` is included or skipped based on the result.

| Evaluation | Scoped content | Instruction note in `j:conditional` | Markers in output |
| --- | --- | --- | --- |
| **true** | Include | Exclude (it says when the passage is said, which is now known) | Strip |
| **false** | Exclude | Exclude | Strip |
| **undefined** | Include | Include | Retain |

A `tei:note type="description"` placed inside the scope (see *Kinds of rubric* in JLPTEI-3) is
scoped content like any other: it is printed with the passage when the condition is true or
undefined, and excluded with it when false.

**Undefined features:** if a condition references a feature with no active setting, the active value is treated as undefined (`tei:default` / YAML `null` semantics). Comparing a concrete condition to an undefined active value yields **undefined**.

**Nested conditionals:** content is skipped if *any* open scope on the stack is false.

**Page breaks in skipped content** (#412): a page of a scanned edition can begin inside a
passage a compile leaves out, often in a module other books transclude whole. The skipped
content is searched, through its transclusions, for `tei:pb[@facs]` outside notes and
`j:option`s; the last break of each `@ed` value is set, empty and marked `p:omitted="true"`,
where the outermost false scope ends (`omitted_page_breaks.py`). The text after the passage
then links the page it is on. In the scan links such a break is never the context for another,
and it links only when its edition is the one its column last linked, on another page (see
`scan_links.py`). A scope cut short because its text could not be compiled keeps none, nor
does any false scope whose condition reads `opensiddur:variant` (a printing or wording the book
does not set, like a `j:option`); inline
output keeps no page breaks at all.

**The page a transclusion begins on** (#453): an external or flow transclusion whose range
begins inside a file of another project than the one calling it sets, before its first
output, the last `tei:pb[@facs]` of each `@ed` value that precedes the range start in the
document order of that file (outside notes, `j:option`s, the `tei:standOff` and the header),
empty and marked `p:opening="true"` (`omitted_page_breaks.page_in_force`). A project setting
its own text gets none, so documentary books are unchanged. Expanded books carry no page
breaks of their own (`importer/util/expanded_pages.py`); these breaks give them the page each
text they set begins on. In the scan links they are chosen like omitted breaks.

**Control elements exempt from conditional skip** (always processed, always stripped except when undefined markers are retained):

- `j:declare` / `j:endDeclare` — settings stack is updated even inside a false conditional; liturgical content between them is still excluded.
- `j:conditional` / `j:endConditional` — scopes are pushed/popped to keep the stack consistent across nesting.

Evaluation uses tristate logic with truth tables from JLPTEI-3 (`condition_eval.py`). Undefined evaluation is compile-time “include all possibilities”: one linear output that includes the text, the reader instruction, and the conditional markers for downstream resolution.

### Conditional scopes at a range's bounds

A range transcluded from the middle of a file, by an external or an inline transclusion, can
start or end inside a scope. The range carries the markers of exactly the scopes that overlap it:

- a scope that opens and closes before the start contributes nothing;
- a scope still open at the start opens at the start: its marker is emitted in front of the
  start element's output;
- a scope the range ends inside is closed where the range ends, by a synthesized
  `j:endConditional` after the end element and its tail, innermost scope first, since its own
  closer lies past the end and is never visited.

An inline range's output is the text of a `p:transcludeInline`, so its markers sit among that
text: an opener at the start goes in front of the start's text, and a synthesized closer goes
after the end element's tail.

The bookkeeping (`_place_conditional_marker` and its helpers) lives in `CompilerProcessor`
and is shared by `ExternalCompilerProcessor` and `InlineCompilerProcessor`.

Every retained scope therefore reaches the compiled document as one opener and one closer, in
that order, in the same column. `conditional_markers.check_pairing` verifies this, and the
compiler warns about any marker that does not pair.

### Derived settings (feature defaulting)

Many JLPTEI feature structures are **derived** from other settings (e.g. `opensiddur:hebrew-date` from `opensiddur:gregorian-date` and `opensiddur:location`; `opensiddur:holiday` from dates, times, and location). The derivations and the inputs each needs are listed in `DERIVATION_SPECS` (`opensiddur/exporter/derivation_graph.py`), which also orders them; `schema/JLPTEI-3.md` describes what each derived feature means. Every type and feature, derived or not, and the kind of value each takes are in the settings registry (`opensiddur/exporter/features.yaml`), against which the compiler checks every `j:declare`, `j:conditional` and `j:condition` it reads and refuses one that breaks it.

A feature structure may also derive one of its own features: `opensiddur:location/timezone` is derived from the latitude and longitude of the same structure. `opensiddur:time` is read as a wall clock reading in that zone.

Derived entries use `source="derived"` on the settings stack, with a `contributors` set recording the `declare_id` of each input feature’s winning entry. Derived entry IDs are deterministic: `__derived__:{fs_type}:{feature_name}`.

**Explicit beats derived:** if the winning stack entry for a feature is `init` or `declared`, derivation for that feature is skipped (last explicit setting prevails).

**Recalculation triggers:** `recalculate_derived_settings()` runs on YAML init (`SettingChangeTrigger.INIT`), each `j:declare` (`DECLARE`), and each `j:endDeclare` (`END_DECLARE`).

**Scope rollback:** when a contributor declare scope ends, derived entries listing that `declare_id` in `contributors` are removed, then derivations are recomputed from the remaining stack (restored init or outer declares may supply inputs again).

**Override defaults:** `opensiddur:override` features are never auto-calculated; on init they default to `false` unless explicitly declared.

Note: `tei:default` in **conditions** means undefined/any-value for tristate evaluation — not derived feature defaulting.

#### Three defaulting strategies (design comparison)

| | **(1) Lazy at conditional** | **(2) Eager on declare** | **(3) Eager at init + update** |
|---|---|---|---|
| When derived values appear | First lookup during condition evaluation | Each INIT / DECLARE; removed/rebuilt on END_DECLARE | Same as (2), plus static defaults at INIT |
| Spec alignment | Weak — JLPTEI-3 recalc at setting change point | **Strong** — matches spec and existing hooks | Strong; (3) is (2) + init-time static defaults |
| Stack / contributor model | Ad-hoc cache + invalidation | **Reuses** `contributors` on each derived entry | Same as (2) |
| Correctness across document order | OK if cache invalidated on every declare | **Deterministic** before every element | Same as (2) |

**Chosen approach:** (2) eager on declare/init/endDeclare, with the static-default slice of (3): static defaults (`STATIC_DEFAULTS` in `derived_settings.py`) are pushed at INIT, and pushed again whenever a derived value of the same feature is withdrawn. Implementation: `derived_settings.py`, `derivation_graph.py`, `calendar/`.

## Transclusion Processing

### Transclusion Types

1. **External** (`type="external"`): Preserves element structure
   - Creates `p:transclude` wrapper element
   - Uses `ExternalCompilerProcessor` to extract range
   - Children are appended to wrapper

2. **Inline** (`type="inline"`): Extracts text content
   - Creates a `p:transclude[@type='inline']` wrapper; the `InlineCompilerProcessor`'s own result is a
     `p:transcludeInline`, whose text and children are moved into that wrapper
   - Text is concatenated exactly as in the source, so a word divided by markup stays one word
   - Of a `tei:choice`, only the `j:read` (or the first `j:option`) is read

`type` defaults to `external`.

Before compiling a range, the compiler checks:
- **Cycles.** The range is not already being transcluded (`LinearData.transclusion_chain`). A cycle raises
  and names the chain.
- **Order.** The end does not precede the start.
- **One file.** Both ends are in one file. A range whose ends are in different files raises, saying so,
  rather than reporting a URN as not found.

A target with an `@project` suffix is taken from that project, whatever the priority list says.

### Range Resolution

Transclusions reference ranges via URNs:

1. **Resolve URNs**: Use `UrnResolver.resolve_range()` to find start/end elements
2. **Prioritize**: Select highest priority project from `project_priority`
3. **Find Elements**: Locate elements via XPath using `@corresp` or `@xml:id`
4. **Handle Milestones**: If end is milestone, find actual end element
5. **Deepest Common Ancestor**: For external transclusions, find DCA of start/end

### Deepest Common Ancestor (DCA)

For external transclusions, the DCA is the lowest element containing both start and end:

- If start and end are siblings, return start element
- Otherwise, walk up ancestor chain from start until end is found in descendants
- DCA determines what structure to preserve around the transcluded range

## Parallel Compilation

When `parallel.projects` is configured, the compiler looks up matching content by `corresp` URN
and emits `p:parallel` blocks, each holding exactly two `p:parallelItem` children
(`@role="primary"` and `@role="parallel"`). The TeX stage feeds these to `reledpar`.

### Invariants

These hold at every depth of the compiled output. Violating them mis-renders the document
rather than failing loudly, so they are asserted in the parallel test suites.

1. **A `p:parallel` never has a `p:parallel` ancestor.** Parallel blocks do not nest.

2. **A `p:parallelItem` never contains a block-bearing external `p:transclude`.** A parallel
   block ends at an ordinary external call. A flow transclusion is inline
   within its authored row: its source blocks are transparent spans, and it cannot open a
   nested parallel block.

3. **An external `p:transclude` may contain `p:parallel` blocks.** The wrapper is a display
   no-op carrying provenance (`p:project` / `p:file_name`); the TeX stage flattens it away. The
   hierarchy inside it is *independent of*, not nested within, any enclosing one — which is
   precisely what makes (1) and (2) hold simultaneously.

4. **A `p:parallel` never has a `tei:div` (or any other structural) ancestor.** Only
   `p:transclude` wrappers may stand between it and `tei:body`, because those are the only
   thing the TeX stage flattens. Enclosing structure is not discarded to achieve this: it is
   reproduced *inside* each `p:parallelItem`, stamped `p:part="first|middle|last"` when one
   source element spans several rows. Both halves matter — the flat outside is what lets
   `reledmac.xslt` find the blocks and emit `\begin{pairs}`, and the copy inside each column
   is what keeps `ancestor::tei:div[@type='book']` true so chapter numbers still render.

5. **Both columns of a `p:parallel` are cut at one identical key set.** A row boundary is a
   `tei:milestone/@corresp` URN *both* streams mark (`_shared_split_points`); anything else
   stays in the row of the nearest preceding shared division, or in the opening preamble row.
   Two editions need not divide alike — the Hebrew divides at its accents and a translation
   cannot, one edition marks the parshiyot where the other marks only chapters — and where
   they share no division at all they are set as a single row. This is what makes every row
   carry both its columns, which in turn is what `reledpar` pairing the Nth chunk on each
   side depends on. Splitting each side at its *own* divisions instead put one edition's
   finer divisions in rows facing empty cells: the translation printed below the original
   rather than beside it.

So the shape is a flat alternation at each level, recursively:

```
tei:body
├── p:parallel                          ← primary/parallel items
├── p:transclude[@type='external']      ← boundary; block ended
│   ├── p:parallel
│   ├── p:transclude[@type='external']  ← nested boundary; same rule applies
│   │   └── p:parallel
│   └── p:parallel
└── p:parallel
```

### Enforcement

Three mechanisms, all required:

- `LinearData.parallel_compilation_depth` is incremented for the duration of any parallel
  sub-compilation (`ExternalCompilerProcessor._parallel_sub_compilation`). While it is non-zero,
  the parallel triggers in `CompilerProcessor._transclude` and `ExternalCompilerProcessor.process`
  are suppressed, so nothing compiled underneath a parallel block opens one of its own. This is
  ambient on `LinearData` rather than per-processor because nested processors are constructed in
  several places, none of which would forward a per-instance flag.

- `_assemble_parallel_streams` splits each flat stream at `p:transclude` before building any
  row, and recurses into the boundary transclude with the same split. `make_rows` is therefore
  the only producer of `p:parallel`, and receives segments from which block-bearing
  transclusions have been removed — so invariants (1) and (2) hold by construction.

- **Marker mode is document-wide whenever `parallel.projects` is configured**, switched on for
  the root processor in `ExternalCompilerProcessor.process` and propagated to ordinary nested
  external calls. Flow ranges compile as rich trees before their blocks become spans.
  Structural elements then compile to `p:start`/`p:end` marker pairs everywhere, and
  `_process_element_as_marker` brackets each block-bearing external call with `p:suspend`/`p:resume`
  for every open frame — which is what leaves the transclusion, and so the `p:parallel` inside
  it, a *sibling* of the enclosing element's segments rather than a child. `marker_reconstruct`
  then rebuilds the nesting: `reconstruct_container` runs over each `p:parallelItem` and over
  the surrounding flow (`tei:body` and the `p:transclude` wrappers), deepest first and sharing
  one `pid_state`, and `normalize_segment_parts` prunes empty segments and assigns `p:part`.
  This is what invariant (4) rests on.

- A flow call's block carries its canonical target as an alignment hint on the owning
  structural opener, before its leading directions. Existing shared occurrence keys take
  precedence; a unique common canonical target also pairs it with another edition's literal
  unit. Repeated targets keep their separate occurrence boundaries. The hint is compiled
  metadata; it does not create another `@corresp` provider.

  Enabling marker mode only inside `_transclude_parallel` is not enough, and was the bug: every
  container *above* the first parallel-triggering transclusion stayed an ordinary nested
  element, so a real book compiled to
  `body/div/transclude/div[book]/transclude/div/transclude/p:parallel`. `reledmac.xslt` groups
  on `p:parallel` among the top-level nodes of the transclude-flattened body and never matched
  one, emitted no `\begin{pairs}` at all, and ran both columns together into a single numbered
  stream.

## Annotation Processing

### Annotation Types

1. **Instructional Notes** (`tei:note[@type="instruction"]`):
   - Look up alternative instructions by URN
   - Prioritize by `instruction_priority`
   - If higher priority found: REPLACE current instruction
   - Otherwise: KEEP current instruction

2. **Commentary/Editorial Notes** (standoff annotations):
   - Look up references by `@corresp` or `@xml:id`
   - Filter by `annotation_projects`
   - Prioritize by project priority
   - INSERT at the target's first substantive text slot: the position immediately
     before the first non-whitespace character of the target's own body text. The
     search walks the target's compiled content in document order, skips a
     `tei:head` whole, does not descend into a `tei:milestone` (whose children may
     be apparatus parked for the milestone pass) but does consider its tail, stops
     in front of any other note, and gives up at a transclusion or a `p:suspend`
     carrier. Anchoring behind the first `tei:milestone[@corresp]` is what keeps a
     note and its words in the same parallel row.
   - A target with no substantive text of its own — an empty or heading-only
     element, or one whose whole content is transcluded — keeps the older
     placement, so an apparatus is never lost: first children in the base
     compiler; before ordinary elements in the external compiler's output
     sequence; just inside the opening marker in marker mode
   - Instruction notes are rubrics, which are blocks in their own right: they are
     never relocated, and a commentary note that reaches one is anchored in front
     of it

### Parallel annotation lifecycle

Annotations are resolved once per eligible source occurrence, before structural
elements become markers. Range, conditional, and settings checks still apply.
Notes precede the first words of the target's text, inside whatever paragraph,
line or verse segment holds them, so that a note and the words it annotates land
in the same parallel row. They retain their language and provenance, and are not
repeated on suspend/resume markers or reconstructed fragments.
Intentional repeated transclusions each retain their own apparatus, unless
`print_once` is enabled for the note's type (see below).

The successfully selected parallel column receives its own project's apparatus
only when enabled in `annotations`. The primary column receives the remaining
enabled projects, including third-party apparatus. Compile the counterpart first
so a missing or failed counterpart does not remove notes from primary fallback.
Both annotation selection and processing contexts are restored on failure.
An empty `annotations` list disables standoff annotations in both columns.

Row assembly and marker reconstruction preserve already compiled notes; they do
not perform reference lookup or a second annotation pass. A correspondence URN
may identify different element kinds in each column (for example, a Hebrew `seg`
and an English `p`), so both structural and ordinary paths must support it.

### Conditional annotations

A standoff note whose first child is `j:condition` is selected only where its
condition holds. The condition is evaluated in `_annotate`, against the settings in
scope at the opening of the annotated element: every `j:declare` before it along the
whole transclusion chain, but not a `j:declare` inside the annotated element itself.
FALSE omits the note, so nothing of it reaches placement, markers or output; TRUE
and UNDEFINED keep it. The `j:condition` element is stripped when the note is
compiled.

This is separate from `j:conditional` scopes inside the note's body. Those are
processed as the note's text is compiled, against the same settings, and remove
only the words they govern; the note is still set. In a parallel compile the
condition is evaluated in the column that receives the note's project.

### Print-once annotations

The `print_once` settings block names the note types (`commentary`, `editorial`)
that are set only at the first occurrence of their target in compile order. The
note's `@type` (as stored in the reference database) selects which flag applies;
notes of other types, including instructions and citations, are set at every
occurrence. `LinearData.printed_annotations` records each printed print-once note
by (project, file name, element path). The record is book-global and is not
restored by settings checkpoints.

- A note is recorded only when it is set. An occurrence whose condition is false
  does not use up the note, which is then set at the first occurrence where its
  condition holds.
- A parallel counterpart compilation that fails is discarded, and the notes it
  recorded are forgotten, so that the primary fallback still sets them.

### Annotation Commands

- **INSERT**: Insert annotations at the target's first substantive text slot, per
  the placement rule above, falling back to the start of the target's content or
  output sequence when it has no text of its own
- **REPLACE**: Replace element with annotation
- **KEEP**: Keep element as-is (for instructions without alternatives)
- **NONE**: No annotation action needed

### Language Handling

Annotations may have different languages than their context:

- Compare `xml:lang` of annotation vs. insertion context
- If different, add `xml:lang` attribute to annotation element
- Language determined by first processed element's `xml:lang` or ancestor's `xml:lang`

## File Source Marking

Elements are marked with their source file when processing context changes:

- Attributes: `p:file_name` and `p:project` (in processing namespace)
- Only added when the element's source differs from the file it is set in (the enclosing file), or
  when it is set in no file at all (the compiled root). A range transcluded from the same file
  is not marked; consumers take the source from the nearest marked ancestor.
- Applied to: transcluded elements, annotations, and root elements

## Special Cases

### Exclusive End

When end URN is a milestone, the actual end is exclusive:

- Find next milestone at same or higher level
- If found: end at the nearest preceding sibling of that milestone, or -- when the
  milestone is the first element in its parent -- the nearest preceding sibling of its
  closest ancestor that has one. The end element is always the node whose *tail* is the
  last text before the milestone, so `include_tail_after_end` picks that text up. Ending
  at the deepest preceding element instead would land inside a subtree and drop the text
  between that subtree's close and the milestone.
- If not found: run to the end of the milestone's outermost `tei:div`, or of its section of the text
  (`tei:body`, `tei:front`, `tei:back`) if it is in no division. The end element is that container's last
  child, unless that child holds the milestone, in which case it is that child's last child, and so on down.
  The end is therefore never an ancestor of the milestone, and is taken whole with its tail. A terminating
  milestone outside the container does not end the scope. See JLPTEI-3.md, "URN scope", for the full rule.

### Tail Text Handling

Tail text (text after element's closing tag) is preserved:

- For `COPY_AND_RECURSE`: Tail attached to last processed child
- For inline mode: Tail concatenated to text content
- `include_tail_after_end` flag controls inclusion after end element

### Nested Transclusions

Transclusions can contain other transclusions:

- Each creates its own processing context
- IDs rewritten with nested path hashes
- File source marking reflects deepest level

## Output Format

The compiled output:

- Is valid XML (not necessarily valid TEI)
- Uses processing namespace (`p:`) for metadata
- Contains all transcluded content inline
- Has unique IDs via rewriting
- Anchors annotations before the first words of their target
- Preserves language attributes where needed
- Marks file sources for traceability

### What a consumer must handle

Every output stage (`tex/reledmac.xslt`, `html/html.xslt`) reads the compiled document, and must
handle each of the following. A construct missing from a stage is content silently dropped from
its output.

**Processing elements (`p:`)**
- `p:transclude` — the content of an external transclusion, in place of the `j:transclude`;
  `@target`, `@type`, and the source's `@p:project` / `@p:file_name`.
- `p:transcludeInline` — the text of an inline transclusion: words only, with any conditional
  markers of the scopes the range overlaps among them.
- `p:parallel` (`@column-order`) holding two `p:parallelItem`s (`@role` `primary` or
  `parallel`, `@xml:lang`, `@p:project`, `@p:file_name`) — one aligned unit of a parallel
  compile, its two streams side by side.
- A `j:conditional` whose `xml:id` ends in `__day` — the gate the compiler gives a declaration
  of the kind of day (`day_gates.py`, JLPTEI-3 "Conditions on a running order"), retained only
  by an electronic compile, with no rubric: silent. A print compile that cannot decide one keeps
  its section and leaves no marker.
- `p:pinned` — inside a retained `j:conditional` of an electronic compile, a JSON object of the
  settings decided at compile time that the condition reads -- and, where it reads anything
  derived, that any derivation reads (`derivation_graph.READ_FEATURES`) -- for the reader's
  device. A fixed static default is not pinned: the device puts it in place itself. A scope
  print would have left out, whose text includes a transclusion the priority list cannot
  resolve, is also pinned to the values print used for the reader's features its condition
  reads, so that the device decides it false; the rest of its text, from the transclusion on,
  is left out (`CompilerProcessor._settle_unavailable_scope`, `settle_unavailable_scopes`).

**Processing attributes**
- `@p:project`, `@p:file_name` — on content that came from a file other than its parent's:
  where a licence, a credit or a page reference belongs.
- `@p:part` (`first`, `middle`, `last`) — an element that alignment divided across several
  `p:parallel` units; each piece carries which it is, so that the element is closed once, after
  its last piece.
- `@p:heading-level` — on `tei:head`: the depth of the heading, counted through transclusions.
- `@p:destination="electronic"` — on the root, for a compile that leaves the reader's settings
  undecided (`--destination electronic`).

**Retained JLPTEI**
- `j:conditional` / `j:endConditional` — the markers of a scope whose condition was undecided,
  with their condition (`tei:fs`, `j:all`, `j:any`, `j:none`, `j:one`) and the scope's own
  rubric. Decided scopes are resolved away. A scope may begin with a rubric of its own instead
  (*Kinds of rubric*, JLPTEI-3).
- `tei:choice` with `j:read` / `j:written`.

**Notes**
- `tei:note type="instruction"` and `type="description"` are rubrics, set inline in the text.
- Every other note is an annotation, anchored before the first words of what it annotates. As
  well as in running text, it can sit inside a `tei:anchor`, inside a `tei:head`, and inside a
  `j:conditional`'s rubric.

The output stages add their own markers before rendering — `@p:silent` on scope markers
(`conditional_markers.mark_silent_scopes`), page labels, and note serials — which are not part of
the compiled document.

## Detailed State Machine Diagrams

### ExternalCompilerProcessor State Flow

```
[Initial State]
    |
    v
[before_start=True, after_end=False]
    |
    | (traverse tree)
    |
    v
[Reach DCA?]
    | Yes
    v
[inside_deepest_common_ancestor=True, command=COPY_ELEMENT_AND_RECURSE]
    |
    | (inside the DCA: ancestors of the start element are copied as empty
    |  skeletons; everything else before the start is traversed but not emitted)
    |
    |
    | (continue traversal)
    |
    v
[Reach start element?]
    | Yes
    v
[before_start=False, command=COPY_AND_RECURSE]
    |
    | (process transcluded content)
    |
    v
[Reach end element?]
    | Yes
    v
[after_end=True, command=SKIP]
    |
    | (skip remaining elements)
    |
    v
[End]
```

### InlineCompilerProcessor State Flow

```
[Initial State]
    |
    v
[before_start=True, after_end=False, command=RECURSE]
    |
    | (traverse tree, skip content)
    |
    v
[Reach start element?]
    | Yes
    v
[before_start=False, command=COPY_TEXT_AND_RECURSE]
    |
    | (extract text content)
    |
    v
[Reach end element?]
    | Yes
    v
[after_end=True, command=SKIP]
    |
    | (skip remaining elements)
    |
    v
[End]
```

## Processing Context Stack Behavior

The processing context stack grows as nested transclusions are encountered:

```
Stack Level 0: Root document processing
    |
    | (encounters j:transclude)
    |
    v
Stack Level 1: External transclusion processing
    |
    | (encounters another j:transclude)
    |
    v
Stack Level 2: Nested transclusion processing
    |
    | (completes)
    |
    v
Stack Level 1: Resume external transclusion
    |
    | (completes)
    |
    v
Stack Level 0: Resume root document
```

Each level maintains its own:
- Project and file name
- Range boundaries (from_start, to_end)
- State flags (before_start, after_end, etc.)
- Processing command

## ID Rewriting Algorithm

The ID rewriting process ensures global uniqueness:

1. **Build Path String**: For each context in the stack:
   - Format: `project/file_name:element_path`
   - Join contexts with `+`
   - Append current element path if available

2. **Generate Hash**: 
   - SHA256 hash of path string
   - Truncate to first 8 characters

3. **Rewrite Attributes**:
   - `xml:id`: `{original_id}_{hash}`
   - `target`: Rewrite each `#ref` to `#ref_{hash}`
   - `targetEnd`: Same as target

Example:
- Original: `xml:id="verse1"`, path hash: `a3f2b1c9`
- Rewritten: `xml:id="verse1_a3f2b1c9"`

## URN Resolution Process

1. **Parse URN**: Extract URN from `@target` or `@corresp`
   - May include range notation: `urn:.../1/1-2`
   - May include project specifier: `urn@project`

2. **Resolve Range**: Use `UrnResolver.resolve_range()`
   - Split range notation into start/end URNs
   - Query reference database for matches

3. **Prioritize**: Apply `project_priority` list
   - Select highest priority project
   - Ensure start and end are in same file

4. **Locate Elements**: Use XPath to find elements
   - For URNs: `./descendant::*[@corresp='{urn}']`
   - For IDs: `./descendant::*[@xml:id='{id}']`

5. **Handle Milestones**: If end is milestone element
   - Find next milestone at same/higher level
   - Adjust end element accordingly

## Annotation Resolution Process

### For Instructional Notes

1. Extract `@corresp` URN from note element
2. Query `UrnResolver.resolve()` for all matching notes
3. Apply `instruction_priority` to select best match
4. If found and different project: REPLACE current note
5. Otherwise: KEEP current note

### For Commentary/Editorial Notes

1. Extract `@corresp` URN or `@xml:id` from element
2. Query `ReferenceDatabase.get_references_to()` for matching notes
3. Filter by `annotation_projects` list
4. Apply project priority (if `return_all=False`, get highest priority)
5. Process each matching reference:
   - Create new `CompilerProcessor` for reference's project/file
   - Process the referenced note element
   - Mark file source if from different project
   - Add language attribute if different from context
6. INSERT all annotations at the target's first substantive text slot

## Implementation Details

### Namespace Handling

- JLPTEI namespace: `http://jewishliturgy.org/ns/jlptei/2` (prefix: `j`)
- Processing namespace: `http://jewishliturgy.org/ns/processing` (prefix: `p`)
- TEI namespace: `http://www.tei-c.org/ns/1.0` (prefix: `tei`)

### Element Creation

All new elements created during processing:
- Preserve original namespace mappings
- Add processing namespace to map
- Copy relevant attributes from source
- Maintain text and tail content appropriately

### Error Handling

The compiler raises `ValueError` for:
- URN not found in reference database
- Start/end elements not found in source file
- Start and end in different files (for ranges)
- No prioritized URN found (after filtering)

### Performance Considerations

- XML cache: Parsed XML files are cached to avoid re-parsing
- Reference database: Pre-indexed URN mappings for fast lookups
- Context stack: Minimal overhead for shallow nesting
- ID rewriting: Hash computation is fast (SHA256 truncated)

## Examples

### Example 1: Simple External Transclusion

**Input:**
```xml
<j:transclude type="external" target="urn:x-opensiddur:test:doc/1/1" 
              targetEnd="urn:x-opensiddur:test:doc/1/3"/>
```

**Processing:**
1. Resolve URNs to elements in source file
2. Find deepest common ancestor
3. Use ExternalCompilerProcessor to extract range
4. Create `p:transclude` wrapper
5. Append processed children

### Example 2: Inline Transclusion with Annotation

**Input:**
```xml
<p xml:id="verse1">
  <j:transclude type="inline" target="urn:x-opensiddur:test:doc/1/1"/>
</p>
```

**Processing:**
1. Resolve URN to start element
2. Use InlineCompilerProcessor to extract text
3. Create `p:transclude[@type='inline']` with the text content
4. Look up annotations for `xml:id="verse1"`
5. Insert annotations before the first words of `p`

### Example 3: Instructional Note Replacement

**Input:**
```xml
<note type="instruction" corresp="urn:x-opensiddur:test:instruction/1"/>
```

**Processing:**
1. Query for alternative instructions with same URN
2. Find higher priority instruction in different project
3. Process replacement instruction element
4. REPLACE current note with replacement

## Testing Considerations

The compiler should be tested for:
- Simple transclusions (external and inline)
- Nested transclusions
- Range transclusions with milestones
- Exclusive end handling
- ID rewriting uniqueness
- Annotation insertion and replacement
- Language attribute propagation
- File source marking
- Edge cases (empty ranges, missing URNs, etc.)
