# Importing prayers from opensiddur.org

opensiddur.org is a WordPress site of about 4,100 posts. Roughly 3,250 are under
"Prayers & Praxes". Most are under a free licence and set the source text, a translation
and sometimes a transliteration side by side. This importer turns the prayers whose text
is on the site into JLPTEI projects, and keeps them current as the site changes
(issue #186). The code is in `opensiddur/importer/opensiddur_org/`; each module's docstring
says what it does.

## The source: the monthly GitHub export

The whole site is exported at the start of each month to
<https://github.com/aharonium/opensiddur.org>. The importer reads that export, never the
live site. The export is cloned as a sister repository of `opensiddur-ai` and
`sourcetexts`, at `opensiddur-repos/opensiddur.org/`. It is a plain clone with no
worktrees, because we never branch it.

What the export holds:

- `posts/<permalink category path>/<slug>_(<post_id>).json`, one file per post. The fields
  are `post_id, title, author, coauthors, date, last_updated, excerpt, content, categories,
  tags, custom_fields, featured_image, source_link, permalink, slug`.
  - `content` is the rendered HTML, the same markup the `feinstein_haggadah` importer
    already reads.
  - `custom_fields` carries the licence (`open_content_license`, an HTML `<a>`),
    `languages_meta`/`scripts_meta` (ISO 639-3 and ISO 15924 codes) and
    `date_src_start`/`date_src_end`. Those are the date range of the original work, and a
    part may be zero (`1440-00-00`).
- `categories and tags/categories.json`: categories with their `parent_id` and `post_ids`.
- `contributors/contributors_by_id.json`. Every WordPress user has an `author_slug`, a
  `display_name`, a `role_label`, `sibling_ids` and a `status`.
  - One person often has several users, one per role: "Isaac Gantwerk Mayer",
    "Isaac Gantwerk Mayer (translation)", "Isaac Gantwerk Mayer (transcription & naqdanut)".
    `sibling_ids` ties them together.
  - `status` is the account's WordPress role: `active` for a `contributor`, `inactive` for
    an `author`. The site lists them as living and deceased.
- `posts/posts.json` and `tags.json` are not needed: a coauthor's `profile_link` names their
  user directly, and a post carries its own tags.
- No media. Uploads appear only as `https://opensiddur.org/wp-content/uploads/...` URLs.

How the export changes:

- Diffs are noisy. A bulk re-save on the site rewrites `last_updated` in thousands of files.
- A post that moves category is deleted at its old path and added at a new one, with the
  same `_(ID)`.
- A deleted post simply disappears.

## Decisions

- **One project per post and language**, named `<title>-<author>-<date>-<lang>` by
  `specs/NAMING_SCHEME.md` (`maoz_tsur-mordekhai-1240-he-latn`). The post ID is recorded in
  each project's `index.xml`, which is how a post's projects are found again; a retitled post's
  project is renamed. The text file is named from the post's URN.
- **Source-only posts are one project.** An empty "Contribute a translation" column is
  dropped silently. If that column has text, it usually holds the original of quoted
  verses, so it is imported as a source column.
- **Transliteration columns are their own projects**, e.g. `maoz_tsur-mordekhai-1240-he-latn`.
  - On the site they are written by hand and follow no single scheme.
  - Some are historical sources in their own right, such as Leo Wiener's 1898
    romanization of Yiddish.
  - So they are imported as written, not regenerated.
- **`span.divine-referent` becomes `j:divineName` in every language**, not only Hebrew.
  The author's marks are kept: an epithet the author marks ("the Cause", "the Presence",
  "Your name") is the author's decision, as a translator's would be. A mark that holds only a
  pronoun is removed (pronouns are never `j:divineName`), and a mark that runs past the name
  into the words around it, or holds an adjective ("Thou art holy"), is corrected per post in
  `post_decisions.yaml` (`divine_name_marks`). The shared marker then adds every name the author
  left unmarked, in Hebrew, English and Yiddish (its own names, `גאָט`, and the Hebrew it quotes), and types
  Hashem and G-d `circumlocution`. A Yiddish
  ligature that hides a name in Hebrew or Aramaic text (`לַײָ`) is spelled as two letters; others are
  left as written, because posts label Yiddish passages `he` (`opensiddur_org/divine_names.py`, #391).
  A correction may name the text before or after its mark (`before: "is "`), to tell the "One" of
  "is One" from the "One" of "One is".
- **A Yiddish ligature outside Yiddish is decided per post** (`ligatures` in
  `post_decisions.yaml`, `opensiddur_org/ligatures.py`). `װ ױ ײ ײַ` belong to Yiddish spelling and
  to the languages that borrow it in Hebrew letters (Esperanto, Gothic, Judeo-Italian); Hebrew and
  Aramaic spell them as two letters, and a language written in another script has no Hebrew
  letters. A ligature in Hebrew, Aramaic or a Latin-script language therefore means a language
  labelled wrongly (Yiddish left `heb-Hebr` by WordPress's default, a Yiddish title, a Yiddish
  word quoted in English) or Hebrew spelling a foreign name the Yiddish way (`װאשינגטון`). Each is
  decided: `lang` puts the text in its language (the element it is all of, the nearest `scope`
  element around it, or else a `tei:seg`), `spell` spells it with two letters. The converter
  refuses a post with an undecided ligature, and a decision whose text the post no longer has.
- **A cell marked in the language its column is a Jewish variety of** (`ita` in a Judeo-Italian
  column, `deu` in a romanized Yiddish one) is in the column's language, as the column is
  (`resolve_disagreement`): it carries no `xml:lang` of its own. A column whose language
  `column_languages` decides carries that language to the cells marked as the column was.
- **Acrostics are semantic, not typographic.** `span.acrostic` becomes
  `<tei:seg type="acrostic">`, alongside `seg type="refrain"` (`schema/JLPTEI-3.md`).
- **Existing URNs come first.** A post that is a version of a text already in the
  collection uses that text's URNs: a psalm, Maoz Tsur, the Ḥanukkah blessings. See
  [URNs](#urns).
- **`last_updated` decides whether a post needs refreshing.** A post whose `last_updated`
  matches the manifest is not rewritten.
- **Licences are decided once, per column.** See [Licences](#licences).
- **Everyone credited with a profile on the site gets its contributor URN**, which claims
  nothing more. Who made the digital text is said by where they are credited. See
  [Credits](#credits).
- **Output is deterministic.** The same input gives byte-identical TEI. The access date
  recorded in the TEI is the upstream commit date, not the clock.
- **A post is cited by its post ID.** The source bibliography links to
  `https://opensiddur.org/?p=<post_id>`, which WordPress redirects to the post wherever it is
  filed, so the bibliography of an edition always leads back to the right page. The permalink
  is not kept: it changes whenever the post moves category. See [Header](#3-convert-tei_builderpy-convertpy).
- **What the post says about itself is a colophon, not front matter of the source.** See
  [The post's own words](#the-posts-own-words-colophon).

## Stages

### 1. Download (`download.py`)

1. Clone the upstream if it is missing, otherwise fetch it.
2. Read files at `--ref` (default `origin/master`) with `git show`, so whatever is checked
   out is never touched.
3. Write `sourcetexts/sources/opensiddur_org/`:
   - `posts/<post_id>.json`: in-scope posts, copied verbatim and stored flat by ID, so a
     category move changes no path here.
   - `categories.json` and `contributors_by_id.json`.
   - `manifest.json`: the upstream repository, commit and commit date, and the categories
     selected. Per post it records the upstream path, `last_updated` and a sha256.
4. Rewrite a post only when its `last_updated` changed. A run at an unchanged upstream
   commit, with the same selection, writes nothing.
5. `--category ID` restricts which posts are copied. The selection is remembered, and
   posts no longer selected or in scope are removed.

### 2. Scope and triage (`parse_post.py`, `languages.py`, `scope.py`, `survey.py`)

**A post is in scope** when it passes both tests:

- **Category:** it is in category 1132 ("Prayers & Praxes") or a descendant.
- **Content:** it carries prayer text the site itself sets. That means a
  `table.toggleable-table` with text in a column, or a body of `div[lang]` blocks.

**Out of scope**, with the reason recorded:

- `list-of-*` index posts and essays.
- Posts whose substance is a file link (`a.mtli_*`) or an embed.

**The parser** (`lxml.html`, XPath) strips `<script>`, `<style>` and the iframe plugin's
boilerplate. It reads:

- **Columns:** each `<th>` names a role and a language, e.g. "Source (Hebrew)" or
  "Transliteration (romanized Hebrew)".
  - Roles are matched forgivingly, because the site has typos such as "Souce" and
    "Tranlsation".
  - When the `<th>` and the `div@lang` name different languages, the rules in
    [Columns the converter resolves](#columns-the-converter-resolves) decide which is right.
  - They may differ only in precision and still agree: "Aramaic" over `jpa-Hebr`, or a
    transliteration whose markup leaves out the Latin script.
- **Rows:** one `<tr>` per stanza or block. Lines are split on `<br>`, and a line holding
  only `&nbsp;` marks a stanza gap. A cell of `<p>`s is prose. A row whose every cell is a
  heading opens a section.
- **Spans:** `divine-referent`, `instruction`, `acrostic`, `citation`, and emphasis.
- **Footnotes:** taken from the plugin's inline tooltip, numbered through the post.
- **Sources:** the `<h3>Source(s)</h3>` captions and links, recorded but never downloaded.
- **Intro and notes:** the paragraphs before and after the table. They are the post's own
  words, not the source's; see [The post's own words](#the-posts-own-words-colophon).

Languages are mapped from ISO 639-3/15924 to BCP 47 (`heb-Hebr` → `he`,
`yid-Latn` → `yi-Latn`, `lad-Hebr` → `lad`).

**Each in-scope post is classified** as `standard` or `irregular:<reasons>`. The reasons
are:

- a `<th>`/`lang` disagreement
- an unknown role or language
- colour-coded word alignment
- more than one table
- prose with no table
- verse and prose mixed in one column
- a heading inside a cell of text
- two columns in the same language
- an unregistered contributor (only when not registering)
- no URN decision, or an existing URN with unmapped rows

#### Columns the converter resolves

These rules were decided on 2026-11-01, from the survey of all of category 1132. A post that
one of them settles is not irregular for that reason.

- **When the header and the markup disagree on a language:**
  1. If the markup is a WordPress default (`heb`, `eng`), the header wins. The Kaddish's
     "Source (Aramaic)" is often marked `heb-Hebr`, and Romanian or German columns `eng-Latn`.
  2. If the header names a Jewish variety of the markup's language, the header wins, because
     it is the more specific: "Ladino" over `spa-Latn`, "Judeo-Italian" over `ita`.
  3. Otherwise the markup wins. A "Source (Hebrew)" column marked `yid-Hebr`, `fra-Latn` or
     `ara-Arab` holds Yiddish, French or Arabic, and an "Arabic" column marked `jye` is
     Judeo-Yemeni Arabic.
  4. If the language these rules give a Latin column is one the post does not declare in
     `languages_meta`, and the column's words are by far (5 function words, 3 times the
     label's) those of one it does, the words win: 68058, 68074 and
     68093 head and mark their German translations "English" (`_language_by_words`).
  5. Posts these rules get wrong are listed in `post_decisions.yaml`: the header wins in
     62205 (`arc`, not `txb-Hebr`) and 64855 (`en`, not `mr`). In 36267, rule 2 already
     reads "Romanization (Yiddish)" over `deu-Latn` as `yi-Latn`.
- **A transliteration header that names no language**, such as "Transliteration
  (Romanization)", takes the source column's language with `-Latn`.
- **"Hebraization (X)"** is a transliteration into Hebrew letters: `<X>-Hebr`.
- **Two columns in one language but different scripts** get script subtags, e.g.
  "Bukhori/Cyrillic" and "Bukhori/Judeo-Tajik" become `bhh-Cyrl` and `bhh-Hebr`.
- **Two or more columns in the same language and script are each their own project**, aligned
  by the same row milestones. This covers translations from different dates or translators,
  literal and singable versions, a source and its adaptation, and masculine and feminine
  god-language. The first column in a language has the plain name; each later one adds a
  variant before the language, drawn from its header (`1852`, `literal`, `adaptation`), or its
  column number when the header says nothing more. Like a title, the variant follows the
  header, so editing the header renames the project.
- **"Initials", "Acrostic Initials" and "Acrostic" columns are dropped.** Their letters are marked in the
  source text as `seg type="acrostic"` where a line begins with the stanza's initial.
- **"Commentary" and "Description" columns become notes** on their row in the project of the
  column they sit beside (the nearest column with text to the left, else to the right): a
  commentary as `note type="commentary"` after the row's text, a description as
  `note type="description"` before it (see "Kinds of rubric" in `schema/JLPTEI-3.md`).
- **A table with no column headers** takes each column's role from the column in the same
  language of another table in the post; where there is none, the Hebrew column is the source
  and the others are translations.
- **Coloured text means what the post's introduction says it means**, so each colour of each
  colour-coded post is given a meaning, recorded in `post_decisions.yaml` (decided
  2026-11-01):

  | The colour marks (meaning) | Encoding |
  |---|---|
  | the author's amendment of, or addition to, an older prayer (`amendment`) | `j:conditional type="marked"` on the `opensiddur:variant` feature `urn:x-opensiddur:condition:<text URN's path>/amended`, true; a word it replaces (`green \| original`, 19667) is wrapped in the same condition, false |
  | alternative wordings (`alternative <name>`) | the same, one variant `…/<name>` per alternative; `male`/`female` test `opensiddur:person` `gender`, and a rite's name tests `opensiddur:rite` |
  | the melody to read in (`cantillation <melody>`) | `seg type="cantillation" subtype="<melody>"` |
  | words in another language (`language <lang>`) | `seg xml:lang="<lang>"` |
  | a quoted verse (`quotation`) | `seg type="quotation"` |
  | words supplied to fill a gap (`supplied <who>`) | `seg type="supplied" subtype="<who>"` |
  | a ketiv beside its qere (`ketiv`, 67262) | `tei:choice` with `j:written`, and the word before it as `j:read` |
  | a ketiv before its qere (`ketiv first`, 1548, 1769, 2657, 28690) | the same, with the word after it, or the span coloured `qere`, as `j:read` |
  | acrostic letters (`acrostic`, 52874) | `seg type="acrostic"` |
  | text the site hides in white (`hidden`, 38069: instructions to destroy a place or kill a person) | kept, in a condition on the variant `…/concealed`; a setting that makes it false leaves it out |
  | emphasis only (`none`, 21219, 38595) | the colour is dropped |

  A cell set in a colour has each of its lines coloured; `<font color>` is a colour too. JLPTEI's quotation, supplied and
  cantillation `seg` types are documented in `schema/JLPTEI-3.md`.

  A condition's default cannot be written into the text: a declaration in the text would
  override the settings file, and nothing could choose the original. So when no setting
  chooses, both readings stand, set off as any undecided passage is. A settings file chooses
  by setting the variant (or the rite, or the gender).
- **A post with no table** is read from its `div[lang]` blocks:
  - When they are all in one language, the post is one project and each block is a row, as
    in a one-column table.
  - When they alternate languages (Hebrew, English, Hebrew, English…), each consecutive pair
    is one aligned row, as in a two-column table. An empty block still holds its place.
    Blocks that do not alternate cleanly leave the post irregular, to be decided one by one.
  - **A post that sets its text outside the site's toggleable tables** is described by a
    `layouts` decision in `post_decisions.yaml`: XPaths to the elements holding its text, in
    order (a `table`, or a `div[lang]` that becomes a one-column table). Before the first is
    the introduction and after the last the notes, as with a table. A layout may also:
    - name a table holding the introduction in several languages, a column each; each
      language's introduction goes in the project of that language (11906);
    - split a column whose cells hold several parts (the text before the first paragraph,
      then each `p`) into a column per part, under headers it gives, so the header rules read
      their roles; `null` drops a part (11906: number, explanation, translation,
      transliteration);
    - make what follows the text a source rather than notes, when it credits where the text
      was first published (14515);
    - transclude, where it stands in the notes, a passage the post quotes from a text already
      in the collection, rather than copying it: a book sets it from the edition it prefers,
      and the post's authors are not credited with it (3778's Micah 7:19).
  - Text before the first block and after the last is the post's own words, as with a table.
  - A post with text between its blocks may be an essay about the prayers it quotes, such as
    1769 (Tikkun Ḥatsot); which posts are essays is decided one by one (`essays` in
    `post_decisions.yaml`). Each top-level element holding `div[lang]` blocks (a blockquote) is
    one quoted passage: a row of a table with a column per language, the text
    `<post URN>/quoted`, in every language's project. The essay's paragraphs are the post's
    text, `<post URN>`, in the project of its own language, transcluding `<post URN>/quoted/<k>`
    where passage *k* stands. That project's index transcludes the essay; the others' the
    passages. What follows the last rule (`<hr>`) is the post's own words. An essay is always
    given new URNs, whatever its passages quote.
  - Art and essays that quote no prayer text are out of scope: 3393, 55035 and 56696
    (shiviti and illustrations), 12374 (a periodic table of the aleph-bet), 25888
    (pedagogy), 12754 (a reflection) and 56027 (a role-playing activity).
- **Verse and prose in one column, a heading inside a cell, and more than one table** are
  encoded as [Body](#3-convert-tei_builderpy-convertpy) describes, and are no longer reasons
  a post is irregular.

**`survey`** writes `output/opensiddur_org_triage.{json,md}`, which is untracked. It gives
counts by irregularity, language set, licence and category; the licences awaiting a
decision; and the URN proposals.

### 3. Convert (`tei_builder.py`, `convert.py`)

**Header**

- **Titles:** split from the `Hebrew | English` title. Each part's language, unless
  `title_languages` (`post_decisions.yaml`) decides it (`language_guess.py`,
  `tei_builder.title_language`):
  - mostly Hebrew letters: Hebrew, unless the post has a Yiddish column and the words are
    spelled the Yiddish way (a ligature, or only Yiddish pointing: `יאָרצײַט`), or a Ladino
    column and they use the varika (`קאבﬞריטיקו`). A Hebrew or Aramaic incipit of a Ladino or
    Yiddish text stays Hebrew (`הָא לַחְמָא עַנְיָא`);
  - mostly another script: tagged by script only (`und-Arab`);
  - Latin letters: the language among the post's own (`languages_meta`, its columns) whose
    function words ("der", "und", "pour", "le") it uses most, judged on the words outside
    brackets when there are any; else English. One such word is enough, two in a post with
    an English column, whose titles are often transliterations ("Ein Keloheinu", "Al Chet").
    "Am Fasttage des vierten Monats (שבעה עשר בתמוז)" is German, "Prayer for Non-Binary
    People's Day (Gebet zum …)" and "Tkhine for Rosh Ḥodesh Adar א" English.

  Words in the other script are a `tei:seg` with their own `xml:lang`: the Hebrew of a German
  title, the English gloss of a Hebrew one. The title in the project's language is `main` and
  its `tei:head`; where no part is in that language, the script rule decides as before (a
  part with any Hebrew letter for a Hebrew project, one in Latin letters for a project in a
  language written in Latin letters, none for a transliteration). The part that names a
  project is still chosen by the script rule (`naming.latin_title`), so labelling parts by
  their words renames no project. The others are `alt`.
- **Licence:** from `licence_decisions.yaml`. An allowed licence that is not the post's own
  says why, as a `tei:p` in `tei:availability`.
- **Credits:** see [Credits](#credits).
- **`sourceDesc`: the work and the post, cited apart.** The source bibl
  (`xml:id="project_source_bibl"`) cites the work the project's text is: who made it and
  when. The post on opensiddur.org, when it is not itself that work, is cited in a bibl of its
  own (`xml:id="opensiddur_org_post"`), as the JPS 1917 project cites both the printing and
  Wikisource. What a column's post is to its text (`tei_builder.source_kind`):
  - **digitised:** the post digitised the work from another document: its column credits a
    transcriber, or the work (`date_src_*`) is older than the post. Two bibls: the work (its
    authors, its date, the Source(s) links) and the post.
  - **born digital:** nothing was digitised and the work dates from the post's year or
    later. One bibl, the source bibl, that is both: the work's authors and date and the post's
    parts below.
  - **translation:** a translation made for the site, by a translator the site lists among
    the living (or by no one it names). The post is the translation: the source bibl names
    the original's authors and the translator, and is dated as the post. A second bibl, with
    no `xml:id`, cites the original it translates: its authors, its date and the Source(s)
    links.
  - **printed translation:** a translator the site lists as deceased, or a date decided in
    `column_dates`. Two bibls: the translation (dated only by a decision, since the export
    gives the original's date) and the post.

  The post's parts:
  - opensiddur.org as distributor
  - the post's date, and the upstream commit date as the access date
  - `<tei:idno type="url">https://opensiddur.org/?p=<post_id></tei:idno>`, the export's
    `source_link`, as the **first** `idno type="url"`. The exporter's bibliography links each
    entry to its first URL (`exporter/metadata.py`, `_url`), and a link by post ID still
    reaches the post after it moves category, where the permalink would not.
  - `<tei:idno type="opensiddur.org">` with the post ID, by which a later run finds the
    post's projects again (in `opensiddur_org_post`, else `project_source_bibl`)
  - the upstream commit, in an encoding note

**Body**

- The post is one `tei:div`, whose `corresp` is the post's URN, headed by its title in the
  project's language.
- Each row opens a `tei:milestone` (`unit="stanza"`, or `"paragraph"` for prose) whose
  `corresp` is the same in every language. That is what aligns the parallel texts.
- Line cells become `lg`/`l`; prose cells become `p`. A column may mix the two: each row's
  cell keeps its own form, side by side in the same `div`, with the row milestones between
  them.
- A heading inside a cell closes the current `tei:div` of that column's project and opens a
  new one headed by it. Row milestones are unaffected, so the languages stay aligned.
- A post with more than one table holds that many texts. Each table is its own file, with its
  own URN, in the same project, and the project's `index.xml` transcludes them in order.
  - A column belongs to the project of the column in an earlier table with the same language,
    role and header words. Another work in that language (a different translation, or the
    source where an earlier table had a translation) is a project of its own, named by a
    variant, so that its credits and licence are its own.
  - Each table is matched on its rows alone: the post's title names the post, not every table
    (4957, "Psalms 67 and Ana b'Khoach"). Two tables never share a text's URN.
- A cell in another language than its column (Aramaic in a Hebrew column) carries
  `xml:lang`.
- Spans and notes map as follows:

| Source | JLPTEI |
|---|---|
| `instruction` | `tei:note type="instruction"` |
| `divine-referent` | `j:divineName` |
| `acrostic` | `tei:seg type="acrostic"` |
| `citation` | `tei:bibl` |
| `em`, `strong`, `sup` | `tei:hi rend="italic"`, `"bold"`, `"superscript"` |
| footnotes | `tei:anchor` plus `tei:standOff type="notes"` |
| intro and notes | `tei:div type="colophon"` in the index's `tei:front`, gated on `opensiddur:paratext` |

- The intro and notes go in the project whose language they are written in: for Latin
  letters English if the post has it, else another Latin-script language, else the first.
  See [The post's own words](#the-posts-own-words-colophon).
- The footnote plugin's own list of notes after the post is dropped; notes are read from
  their tooltips.
- The index's body transcludes the text by its URN.

**Validation and pruning**

- Every file is validated before it is written.
- Stale files are pruned, and so are the projects of languages the post no longer has, but
  only for the posts being converted. A post rejected outright loses the projects an earlier
  run wrote; any other post that is no longer converted keeps them, with a warning.
- Then each project's URN and contributor references are checked.
- `--register` appends the registry records a new post's URNs need, after the post
  converts: the post, and each row with text in an imported column.

### The post's own words (colophon)

A post says things about the text it publishes that are not part of that text, and that no
JSON field holds apart: they are in `content`, in the paragraphs before and after the table
(set off from it by `<hr />`), and `excerpt` usually repeats the first of them. Typical
examples:

- where the text was first published ("first published in *The Union Prayerbook*, CCAR,
  1918, on page 110");
- who transcribed or translated it, and from what;
- what the transcriber changed ("I have replaced 'Adonai' with 'YHVH.' –Aharon Varady");
- an introduction to the text by the person who posted it.

This is colophon material about the digital edition, so it is front matter of a different
kind from front matter the source itself printed (a book's own preface, a translator's note
in the original edition). It is encoded so that the two can be told apart:

```xml
<tei:front>
  <j:conditional xml:id="..._introduction">
    <tei:fs type="opensiddur:paratext"><tei:f name="include"><tei:binary value="true"/></tei:f></tei:fs>
  </j:conditional>
  <tei:div type="colophon" subtype="introduction">
    <tei:p>...</tei:p>
  </tei:div>
  <j:endConditional target="#..._introduction"/>
  <!-- the same for the notes after the table, subtype="notes" -->
</tei:front>
```

- `type="colophon"` marks the post's own words; `subtype` says whether they came before the
  table (`introduction`) or after it (`notes`).
- Front matter that belongs to the source, if a post ever carries any, keeps an ordinary
  `tei:div` type (`preface`, `introduction`) without `colophon`. A post sets the source's
  own text in its table, so the importer does not produce it today.
- Like all paratext, the colophon is gated on `opensiddur:paratext/include`.
- `excerpt` is not imported, because it repeats the introduction.
- The exporter builds its own colophon (the logo and links) from the headers
  (`exporter/metadata.py`). A book that has `type="colophon"` divisions sets them **after**
  that colophon, not where they stand in the front matter, in both the PDF and the HTML
  outputs (decided 2026-10-29). They are still subject to the paratext gate.

### Licences

`licence_decisions.yaml` maps each licence URL the site uses to a decision:

- **Allowed:** the six JLPTEI licences (CC0, PD Mark, CC BY 3.0/4.0, CC BY-SA 3.0/4.0).
- **Allowed as the PD Mark**, with the basis recorded:
  - United States Government works (17 U.S.C. §105)
  - edicts of government (Compendium II §206.01)
- **Fair use (§107) and library reproduction (§108)** are not licences. A source column
  whose original was published before 1931 is clearly in the public domain and gets the PD
  Mark. Every other column of such a post, translations of public-domain originals
  included, waits for a decision about that post.
- **Anything else, and no licence at all,** is undecided until the maintainer decides. The
  decision is recorded in the YAML's `posts`, for the whole post or for some of its
  columns. A column can also be **held** while permission is sought; it is skipped like an
  undecided one, and reported as held.
- **No decision about a post is permanent.** Each records the post's `last_updated` and
  licence when it was made (`as_of`, `licence`). When a later export updates or relicenses
  the post, the decision lapses and the post is decided again. The export of 2026-11-02, for
  example, relicensed 53593 (rejected in the pilot as fair use) CC BY-SA 4.0.

`convert` imports allowed columns, skips rejected ones, and reports undecided ones.

### Credits

Every coauthor the site credits is credited under
`urn:x-opensiddur:contributor:opensiddur.org/<slug of the person's user with no role>`.
That URN claims only that the person has a profile on opensiddur.org. A collective or a
corporation is credited like a person. Some profiles are credited with nothing, and no
project is named after them:
- the placeholders "Unknown" and "Anonymous";
- profiles that are no agent at all (the Mesorah, a text tradition);
- the authors the TaNaKh attributes its texts to (David, the Bnei Qoraḥ, Isaiah). A biblical
  text is cited to the book-source it is taken from, as JPS 1917 and Miqra al pi ha-Masorah
  are, not to its attributed author.

The last two are listed in `contributor_decisions.yaml` under `not_credited`. The export's `status`
decides no one's credit: it is the account's WordPress role (`contributor` → `active`, `author` →
`inactive`), which the site lists as living and deceased. It only tells a translation printed
before the site (a deceased translator's) from one made for it (see the `sourceDesc` above).

Where a credit goes depends on the work it credits:

- **Work that made a new document** is credited in the source bibl. The original's authors
  (a coauthor without a role) are `tei:author`s; translators are
  `respStmt`s with `trl`. A translation is a new document whether it was printed or made
  for the Open Siddur: a born-digital submission has no source but itself.
- **Work that digitised a document from another source** is a `tei:respStmt` in the
  header: transcription or naqdanut (`trc`, on source and transliteration columns) and
  imaging (`fac`). A transcriber always transcribed from something else, whoever they are
  and whenever they did it (a scholar's printed transcription of a manuscript too).
- **Each translation column credits its own translators.** A post may credit several
  translators across several translation columns (a Latin and an English, say). A column
  credits, in this order: those decided for it in `post_decisions.yaml` under
  `column_credits` (column key → the profile slugs the post credits them under, `[]` for none
  of them); those its header names ("Translation of Yosef Goldman (English)", "1902
  Translation, Berthold Feiwel (German)"); else every translator. A post with several
  translation columns that says neither is reported (`column-credits`) and credits everyone
  on each until decided, when that would be wrong: it has several translators, or one whose
  columns the headers date apart ("Translation, 1852", "Translation, 2022"). A decision can
  also credit a translator on a source column: a printed translation the post digitises
  ("Source translation (German)"). The project's name takes the column's own translator, and
  a translation column whose translator tells it apart from the post's other columns in its
  language needs no variant in its name.
- **A book the post names only as a link is decided.** Where a post digitises an excerpt of a
  printed book that the export gives only as a Source link or in prose, `source_books`
  (`post_decisions.yaml`) records it: title, publisher, place, date and address. Every
  column's source bibl cites that book. A press the site credits as if an author
  (`publisher_profile`) is its publisher, and is neither credited as an author nor named in
  a project's name.
- **A column can be another author's work.** Every author the post credits is credited on
  every column, unless `column_authors` (`post_decisions.yaml`) names a column's own:
  Saadiah Gaon's Arabic beside the Psalm (47110) is his work, not the Psalm's authors'.
- **A translator the site credits with no role is a translator.** The site lists a translator
  who has died as an author. A coauthor with no role is credited as a translator when the
  title credits their translation ("Adōn Olam (Romanian translation by Moses Gaster, 1883)"),
  a column's header names them, or a decision does. An adaptation's maker ("an adaptation
  of Aleinu by Lise Tarlau") made a new work, and stays its author.
- **Editing and emendation (`edt`) can be either.** An emended text can be a new version
  (Alex and Peri Sinclair's Eshet Ḥayil, 4378, with verses replaced). Each editor is decided
  per post in `post_decisions.yaml`, under `credit_kinds`: profile slug → `source` (bibl)
  or `digitization` (`respStmt`). An editor with no decision is reported when their post is
  converted, and credited as digitising until decided.
- **Contributors are registered by the import.** `convert --register` adds a
  `contributor.jsonl` line for each credited person who has none, from the export
  (`label_en` is their name without the role). The update report lists them. Without
  `--register`, a post crediting an unregistered person is skipped, and
  `--emit-contributor-candidates` writes the lines to `output/`.

### URNs

Each post's URN decision is made once. It is recorded in
`specs/opensiddur_org/post_urns.jsonl` as one of:

```json
{"post_id": 12322, "kind": "existing", "urn": "urn:x-opensiddur:text:poem:maoz_tzur", "rows": {"1": "urn:x-opensiddur:text:poem:maoz_tzur/1", "...": "..."}}
{"post_id": 41025, "kind": "new", "urn": "urn:x-opensiddur:text:prayer:the_blessings_over_kindling_the_light_of_chanukah", "rows": {"1": "urn:x-opensiddur:text:prayer:hadlaqat_ner_chanukah/blessing"}}
{"post_id": 22916, "kind": "new", "urn": "urn:x-opensiddur:text:poem:banu_choshekh_leqaddesh_seidenberg"}
```

- An `existing` post is, as a whole, a version of a text in the collection: a translation,
  including an interpretive one, or an adaptation. It takes that text's URN and has no URN of
  its own.
  - Rows that map carry the existing part URNs.
  - Where the version departs from the original (verses merged, a passage rewritten, a stanza
    added), the first departing row's milestone corresponds to the span of the original the
    run stands in for, as a range (`…:bible:psalms/29/3-6`), and the rest of the run carries
    no milestone of its own. Added material gets a milestone with no `corresp`, which only
    ends the scope before it. `match` records each departing row's span in `spans`.
  - So everything stays aligned and no URN is minted. The departing text is an alternative to
    the original's: an edition that wants it gives the post's project priority as a source
    for the transclusion. (A transclusion can only target a URN, which is why a departure is
    not a file of its own.)
  - Such a post is not marked with `opensiddur:variant`: the version is the work itself.
    `opensiddur:variant` is for posts that draw attention to an amendment (see the colours,
    under [Columns the converter resolves](#columns-the-converter-resolves)).
- A `new` post's rows are `<urn>/<n>`, numbered from 1 over rows that are not headings,
  except where `rows` names an existing text. A post that includes an existing text among
  other material, like the Ḥanukkah blessings, is new as a whole: it keeps its own URN and row
  milestones, and corresponds to the existing text where it includes it.

**`match`** proposes existing URNs. It works from an index of the opening words of every
`@corresp` scope in the collection's Hebrew projects (prayers, poems and the Bible, never
`siddur:` positions).

- The index is cached in `output/`.
- Words are compared as consonant skeletons, with every spelling of the divine name made
  one and with internal ו and י dropped, so that full and defective spellings agree.
- A blessing is told apart by the words after its formula.
- When a lookup finds several candidates:
  - a part is preferred over the text it opens;
  - otherwise the candidate whose opening agrees with the row the longest is chosen;
  - otherwise the work that the unambiguous rows point into decides.
- A row that runs on into the next unit of its text is left unmapped, because one milestone
  cannot stand for two units.
- A URN is never given to two rows of one post.
- A slug or title naming a psalm restricts candidates to that chapter.
- The post's title is compared with the registry's labels.

How `match` handles each post:

- A post with no candidate at all is given a new URN at once, `text:poem:<name>` for a post
  whose tags or title call it verse (a piyyut, poem, hymn, zemer, qinah or pizmon, or a song in
  its title) and `text:prayer:<name>` otherwise, or when its title calls it a litany. This is a
  first guess at the form test in `specs/SIDDUR_URN_SCHEME.md` (`poem:` — texts composed as
  verse), since the site tags prose prayers as piyyutim and lineates prose: where the guess is
  wrong, the record's namespace is corrected in `post_urns.jsonl` and the post converted again.
  A `<name>` that either namespace already holds takes the post ID.
  - `<name>` is the post's title, as `specs/NAMING_SCHEME.md` names a project's: its Latin
    part up to the attribution, folded to ASCII. Its Hebrew prefixes are first joined to
    their words as the table writes them: a letter whose shva the romanization elides with an
    apostrophe, or a prefix letter with a hyphen, takes its `e` ("l’Garesh" is `legaresh`,
    "Y’qar" `yeqar`, "l-Tsur" `letzur`), and the article "ha-" joins its word. Each word is
    then respelled by `specs/naming/spellings.yaml`, a prefixed word by its word, since a URN
    follows the transliteration table where a project title keeps the post's own romanization
    (`maoz_tzur_…`, not `maoz_tsur_…`). A
    name cut at 60 characters does not end on a word like "of" or "the". The original
    author's name follows, as the project's author field gives it, or as the title's "by"
    gives it when no one else is credited (`chanukah_wise`, `rock_of_ages_gottheil`), since a
    new text on the site is someone's. It is respelled by the list like the rest (Yaaqov ibn
    Tsur gives `_tzur`); the person's own spelling stays in the label and the credits. The
    slug is not used: the bibliography's link still leads to the post on the site. A name is
    kept once given (`specs/opensiddur_org/post_urns.jsonl`), so a rule changed later renames
    an older post's text only when that file is respelled with it.
  - If that name is taken, `_<post_id>` is appended.
- Every other post gets a proposal in `output/opensiddur_org_urn_proposals.jsonl`.
  - A proposal is accepted without review when the slug or title names the text (a psalm, a
    registry label) or at least half its rows map. A sample of the accepted proposals is
    listed in the pull request.
  - A proposal with neither gives the post a new URN.
  - Rows of a new post that resemble an existing text are ignored: a shared opening phrase is
    not enough, and a false correspondence is worse than a missing one.
  - A proposal can still be reviewed and edited, then recorded with `match --accept <id>`, or
    replaced by a new URN with `--new <id>`.

### 4. Pilot: Ḥanukkah (category 183)

83 in-scope posts at upstream commit `2420d574f2` (2026-10-01).

- **68 converted**, into 128 projects: Hebrew, English, German, Yiddish, French, Ukrainian
  and Ladino (in Hebrew and Cyrillic letters), with seven transliterations.
- **URNs:** 13 proposals accepted (one with corrections) and one replaced by a new URN.
  - Six versions of Maoz Tsur use its stanzas.
  - The candle-lighting posts share `hadlaqat_ner_chanukah/blessing`, `sheasah_nissim` and
    `shehecheyanu`.
  - A qerovah for the Ḥanukkah Amidah shares the Amidah's blessings.
- **Contributors:** 13 registered.
- **Licences decided** in `licence_decisions.yaml`: posts 34548 (the Hebrew only), 47938
  and 53593.
- **Checks:** every file validated; `urn_registry --check` has no errors; every URN
  reference resolves; re-conversion is byte-identical.
- **Rendering:** parallel PDFs of 12322 (Maoz Tsur, including its `he-Latn`
  transliteration), 22916 and 65015 (footnotes) align at every row.

The 15 posts not converted are the worked examples for the skill (stage 6):

| Post | Why |
|---|---|
| 4957 | two tables (Psalm 67 and Ana b'Khoaḥ); proposal pending |
| 16071 | Psalm 30 in rows of several verses each; proposal pending |
| 13727, 28623, 53601 | prose with no table |
| 18267 | more than one table |
| 18422 | colour-coded alignment; two English columns |
| 41217, 48034 | two English columns |
| 41025, 59104, 66455 | verse and prose mixed in one column |
| 47590 | Judeo-Arabic marked as Hebrew |
| 53572 | a column headed as a Judeo-Arabic transliteration, set in Hebrew letters |
| 53593 | rejected (a modern work claimed as fair use) |

Post 34548's English translation is not imported until its licence is clarified.

### 4a. Bulk import (the export of 2026-11-02)

3,249 in-scope posts at upstream commit `624215eef0`.

- **3,242 converted**, into 5,661 projects in 108 languages and scripts. The largest groups
  are English (3,211), Hebrew (1,549), German (312), Yiddish (93) and Jewish Palestinian
  Aramaic (60).
- **URNs:** 176 posts use existing URNs and 3,073 have new ones.
- **Not converted:**
  - 3778, 11906 and 14515 waited on decisions about each post, since made (`layouts`):
    - 3778, Dolgin's Tashlikh practice: one English text; its notes transclude Micah 7:19.
    - 11906, Weiss and Rank's Seven Blessings: Hebrew, English and `he-Latn`, each row on
      the existing Sheva Berakhot URNs (`borei_peri_hagafen`, then
      `sheva_berakhot/shehakol_bara` … `asher_bara`), with the authors' explanation of each
      blessing as a note and their essay as each language's introduction.
    - 14515, Cohen's Vidui meditation: Hebrew and English on `ashamnu/1`–`24`, registered for
      it as parts of the existing `ashamnu`, one per confession in the traditional order.
  - 4017 and 29942's English are held (see `licence_decisions.yaml`).
  - 29959, 36831 and 52834 are rejected on licence.
- **Checks:** `urn_registry --check` and `validate_names` have no errors, and every URN
  and contributor reference resolves.
- **Rendering:** parallel PDFs and HTML of 4957 (two tables), 19667 and 67442 (colour-coded
  alternatives) and 1769 (an essay) render and align.
  - 1769's essay quotes a Hebrew passage that has no translation. A book of the English
    project must therefore list the Hebrew project in `priority.transclusion`.
- **What the full export turned up:**
  - Malformed source links: a second `#` (50267) and a truncated `%` escape (50879).
  - Lines that only named a post's download files ("DOWNLOAD: PDF | ODT"), in 39 posts.
    These are dropped.

## Later work

### 5. Updater (`update.py`)

This runs monthly, after each upstream export:

```bash
uv run python -m opensiddur.importer.opensiddur_org.update [--prune]
```

1. It downloads the export (stage 1). It then compares the new manifest with the one
   `sourcetexts` last committed, by post ID (`_(ID)`), not by path. A post's `last_updated`
   decides whether it changed, so the export's bulk re-saves are not changes.
   - Comparing with the committed manifest, not the one on disk, makes a run that stopped
     partway safe to run again: it finds the same changes. The same holds after a
     download run by hand.
   - Move the `sourcetexts` checkout to its latest commit before running, so that the
     comparison is with the last import.
2. It also compares the full set of exported IDs, to tell deletions from posts that left
   scope.
3. It classifies each post the download wrote or removed:

| Class | Meaning | Action |
|---|---|---|
| `new` | newly published, or entered scope | match its URNs (stage 3) and convert it |
| `changed` | `last_updated` differs | reconvert it |
| `override-stale` | changed, and `post_decisions.yaml` holds a decision about it | report it, for the decision to be reviewed; not reconverted. A post that changed only in what the export's format decides (`last_updated`, `author_id`, `category_terms`, `tag_terms`, `content_raw`, a coauthor's `id`) is `changed`: the decision was made against the same post |
| `left-scope` | still exported, but no longer a prayer or no longer filed under 1132 | report it; with `--prune`, remove its projects |
| `deleted` | no longer exported | likewise |

4. It converts the new and changed posts and registers their new URNs. Conversion is
   all or nothing per post: a post that fails leaves its projects as they were.
5. `--prune` removes a departed post's projects, unless another project would be left with a
   reference that resolves to nothing. Such projects are kept and reported. A reference
   counts when it:
   - is a `target` or `targetEnd`, a range counting as both its ends. `source` attributes
     are citations, and do not count;
   - is pinned to one of those projects (`…@project`);
   - has, as its nearest held URN (itself, else the nearest enclosing one), a URN that only
     those projects hold.
6. It writes `output/opensiddur_org_update_<date>.md`, named by the export's date. That file
   becomes the description of the run's pull requests. It lists, under **Needs review**:
   - stale decisions;
   - posts that failed or were not converted, with the reason. A licence decision about
     one post lapses when the post is updated or relicensed, so a held or rejected post
     that changed is listed here and asked about again. So is a column a converted post
     could not import, and any per-post licence decision that lapsed;
   - changed posts, stale overrides included, whose rows changed in number. Their row URNs
     were decided against the old rows, so `post_urns.jsonl` is reviewed for them. Both
     copies are read with today's `post_decisions.yaml`, so a layout decision does not seem
     to add rows;
   - translation columns that need a `column_credits` decision (see [Credits](#credits));
   - a lapsed licence decision on a post whose export changed only in format says so: bumping
     its `as_of` reaffirms it. A new
     post that already had a URN decision is listed too: it left the import and came back.

   It also lists the URNs decided for new posts. The proposals behind those that matched
   existing texts are in `output/opensiddur_org_urn_proposals.jsonl`, and the contributors
   the run registered.

Reconverting a post whose content did not change produces no TEI diff, because the output
is deterministic. A run against the export already imported does nothing.

### Scheduled monthly import (#346)

`.github/workflows/update-sources.yml` dispatches the reusable
`opensiddur-org-update.yml` workflow at **08:17 UTC on the 5th of each
month**, allowing time for the upstream export to land. It can also be run from
Actions → Update sources → Run workflow. The workflow definition and
processor code must first be merged to `main`; dispatch deliberately uses `main`.
The orchestration is `python -m opensiddur.importer.opensiddur_org.monthly`.
Updater and validator output streams live into the Actions console while also being
retained in artifact logs. Each phase reports its start, elapsed time and exit code;
post-reading, planning and conversion loops report progress every 15 seconds.

**One-time configuration:** set repository secret `OPENSIDDUR_IMPORT_TOKEN` to an
organization-approved fine-grained PAT restricted to opensiddur-processor,
sourcetexts, and opensiddur-projects, with Contents, Pull requests, and Issues write
access (Metadata read is implicit). Use an account allowed to push feature branches
and assign issues/PRs in those repositories. The workflow uses this token for pushes
and PR creation so the normal PR CI runs automatically. The default `GITHUB_TOKEN`
is sufficient for a read-only no-op, but is not a substitute for the import token
when publishing. Set repository variable `OPENSIDDUR_IMPORT_MAINTAINER` to the login
to notify by assignment; it defaults to `EfraimFeinstein`.

The workflow checks out the latest processor `main`, sources `master`, and projects
`main` independently; it does not move the processor's release submodule pins. It
clones the upstream with full commit history, no checkout, and `--filter=blob:none`,
then checks commits after the source manifest's recorded SHA for changes to `posts/`,
`categories and tags/categories.json`, or `contributors/contributors_by_id.json`.
Font-only commits and already imported exports produce no branches, PRs, or issue
comments, and skip dependency installation and conversion. A missing baseline or
rewritten upstream history fails explicitly instead of assuming nothing changed.

For a relevant update, it pins the upstream SHA, creates matching
`feat/opensiddur-org-update-YYYY-MM` branches (the **run's UTC month**), and calls
`update --ref <SHA> --no-fetch --prune`. Safe removals are included; projects that
other texts still need are retained and flagged for review. Only imported source
files, imported project directories, post URN decisions, registry records, and
importer licence/post decisions may enter the commits. Unexpected changes abort
publication. Output, databases, caches, and submodule pointers are excluded.

The updater's optional `--status-json PATH` writes schema version 1, the pinned
`upstream_commit`, `report_path`, `needs_review`, and `review_reasons` (each with
`code`, `post_id`, and `message`). These reasons also populate the Markdown report's
**Needs review** section. In addition to the cases above, they include credits whose kind
of work needs a decision (`credit_kinds`), pending URN proposals, and new table/row matches whose evidence is in
`post_urns.jsonl` rather than the proposal file. Newly minted URNs without proposed
matches do not alone require intervention.

After conversion, the workflow synchronizes refdb and runs `urn_registry --check`,
`validate_names --check`, and URN/contributor reference validation across the whole
project corpus. The converter continues to validate each XML file before writing.
PRs are opened only in repositories with changes, with the report, check results,
companion links, and artifact links in their descriptions. GitHub caps a description at
65536 characters; a report longer than that (a month in which upstream re-saved every
post) loses its list of converted posts first, then its new posts' URNs, then its tail
(never **Needs review** before those), and points to the full report in the run's
artifacts. When a `gh` command fails, what it said is printed and
recorded in the publication state. The entire set remains
draft if any review reason or failing check exists. A complete clean set is marked
ready for review after linking and assignment; merging is always manual. Validation
failures still produce drafts and a failed workflow. An updater exception before a
complete report/status prevents publication.

**Maintainer procedure:**

1. Start from the generated PRs and their workflow artifacts; a month may need fewer
   than three PRs. If the workflow failed before creating PRs, inspect its logs first.
2. Work through **Needs review** using the decisions and commands above. Download the
   URN proposals and contributor candidates from the run's artifacts when needed.
3. Reconvert affected posts and rerun the checks after making decisions. Mark drafts
   ready only when the report's unresolved items and failed checks are settled.
4. Merge the processor PR first when present, and delete its companion branch so
   projects validation falls back to processor `main`. Re-run the projects check,
   then merge opensiddur-projects and sourcetexts. Their normal configured CI must pass.

**Reruns and partial publication:** runs are serialized without cancellation. A
pre-existing monthly branch in any of the three repositories stops the run before
conversion; the summary links any existing PRs. It never refreshes a maintainer's
branch or PR. If no branch was published, rerun after fixing the failure. After a
completed import, another run against the same export is a no-op.

Reports, structured status, proposal/candidate JSONL, logs, publication state, PR
bodies, and Git bundles are retained for 90 days. The `opensiddur-org-prepared-*`
artifact is uploaded successfully **before** the first push. The
`opensiddur-org-result-*` artifact records final state, including successful pushes
and PR URLs if a later operation failed. Databases are not uploaded.

To recover a partial publication, download both artifacts and inspect
`opensiddur_org_automation.json`. For each missing branch, use a fresh checkout of
that repository with its recorded `base_sha` available, then fetch its
`opensiddur_org_<processor|sources|projects>.bundle`:

```bash
git fetch /absolute/path/opensiddur_org_sources.bundle refs/heads/feat/opensiddur-org-update-YYYY-MM
git switch -c feat/opensiddur-org-update-YYYY-MM FETCH_HEAD
```

Check that `HEAD` equals the recorded `commit`, and that the branch is still absent
upstream, before pushing it. Never replace a branch that exists. Create only missing
PRs, initially as drafts, with `gh pr create --draft --base <main|master> --head
<monthly-branch> --body-file <report-or-retained-PR-body>`. Link the complete set,
assign the first changed repository in processor/projects/sources order, and verify
CI and all recorded review/check results before marking any PR ready. The automated
publisher does not resume partially published state automatically.

### 6. A skill for irregular posts

`.claude/skills/opensiddur-org-post-to-jlptei/`, modelled on `scan-to-jlptei`. It writes a
per-post override (column relabelling, row-to-URN maps, verse milestones inside a row), or
a hand-written body when no override can describe the post. It starts from the pilot's
irregular posts above.

## Open questions

- Do any other category trees count as prayers, such as compilations? The first cut is
  1132 only.
- Is `status` a reliable sign that someone used the site? It separates the pilot's print
  translators from its contributors, but the export does not document it.
- How should `seg type="acrostic"` be displayed in the PDF and HTML exports? For now it is
  plain text.
- Row URNs of new posts are numbered. Named stanzas would be better where a post's stanzas
  have names.
