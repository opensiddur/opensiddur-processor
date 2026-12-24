# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **The distribution notice says that the book is open source**, and links to the sources,
  contributors and licenses at its end, with their page numbers in the PDF. Any notice can link to
  those sections, as `[words](#sources)`.
- **A book's web app carries its fonts**, compressed, and keeps them offline, so that it looks the
  same on every device. Before, it only named them, and most phones and tablets have none of them.
  The colophon links to their licences.

### Changed
- The sections at the end of a book are titled "Contributors", "Sources" and "Licenses" in every
  format. The PDF called two of them "Contributor credits" and "Legal".
- **The expanded siddur transcludes Birnbaum's texts whole**, with his headings, where it used to
  write out the structure of those that hold only headings and transclusions. Psalms and other
  Bible passages within them now have his own translation instead of JPS 1917's.
- **An electronic book's contents open and close.** They list every heading, not only those down to
  `table_of_contents.depth`, which now says how far the list is open at first. A heading and its
  translation are one entry.
- **Birnbaum's directions to continue on another page** after the prayer for rain and the Hakkafot
  are given where he places those texts, not in the texts, so other services do not repeat them.
- **The web apps' landing page is written for readers**: it shows each book with its icon and a
  description, and says how to install one on a phone, a tablet or a computer.

### Removed
- SBL Hebrew is no longer in the default Hebrew font chain: its licence is for non-commercial use
  only, and the release builds never had it.

### Fixed
- The titles that `electronic.psalm_titles: uniform` gives whole psalms stand at the level of their
  place, not always at the second, so the contents list each psalm in its service, and no longer
  leave out some sections that begin with one.
- **Birnbaum's notes on whole texts and sections appear in the expanded siddur**: his
  introductions to Hallel and its psalms, Taḥanun, the Hoshanot, Tashlikh and others were lost.
  The compiler now also sets a text's notes at an element that says with `sameAs` that it sets
  that text again; JLPTEI-3 says when to use it and when `corresp`.
- The distribution notice reads "Distributed by the Open Siddur Project", with a lowercase "the".

## [0.10.0] - 2026-12-22

**Highlights.** Heidenheim–Marmorstein's Day of Atonement is digitized from all 703 of its scans,
in Hebrew and English (#366). Every name of God is marked by one shared rule in every importer
(#391). An electronic book can be built in parts, so that a low-memory tablet can open the
expanded siddur, and published as a web app that works offline (#423). Typst is a second PDF
engine, beside LuaLaTeX (#86). In the scanned editions each text has one home and a `prayer:` or
`poem:` name of its own, and `siddur:` names only places; scan links follow each printing of a
shared text to its page (#451, #453). A book's choice of sources decides which rubrics it prints
(#501).

Many URNs and six opensiddur.org projects are renamed, with no aliases, and the
`opensiddur:paratext/performance-rubrics` feature is gone (see *Changed*). Settings and texts that
use them must be updated.

### Added
- **Heidenheim–Marmorstein's Day of Atonement**, the daytime volume, digitized from all 703 of its
  scans, in Hebrew and English documentary projects
  (`prayerbook_for_the_day_of_atonement-heidenheim-1965-he` and `-marmorstein-1965-en`). The
  expanded maḥzor gains the closing service after the fast (#366).
- **Expanded books take their pages from the texts they set.** The expanded siddur and
  maḥzor may set any edition's words, so their own files no longer carry any edition's page
  breaks (#453). Where a transcluded text begins inside another project's file, the compiler
  sets the page of each printing in force there (`p:opening`), and the scan links open that
  page where the transclusion begins and the page source changes. Documentary books are
  unchanged; the expanded siddur gains about 660 links (mostly JPS 1917 readings), the
  expanded maḥzor about 160.
- **The Rosh Hashanah volumes keep no words under `siddur:`.** Each passage the two
  Heidenheim–Marmorstein Rosh Hashanah volumes printed under a place address now has a
  `prayer:` or `poem:` text URN (`opensiddur/importer/heidenheim_1965/text_urns.tsv`, one table
  for both days), applied wherever a stage of either volume writes or checks its files. A text
  printed in more than one place is qualified by the place (`prayer:ashrei/minchah_rosh_hashanah`)
  until its printings are folded; a service section that page breaks name stays a place; a
  Pesuqei de-Zimrah place another edition shares keeps its division and holds its words in one
  with the text URN.
- **Asher's Selichoth keeps no words under `siddur:`.** Every text the 1912 volume prints has one
  home with a text URN (`opensiddur/importer/asher_selichot/homes.yaml`); a section printing a
  text again transcludes its home, declaring its own wording where the printings differ by a
  few words (a `tei:choice` of `j:option`s per place, the first printing's wording the registry
  default). Each printing's page breaks move into the home, named by the section that prints
  them, so scan links still open the page the book is on. Two scan-link fixes go with it: a
  section that holds only a transclusion is named on that transclusion in a parallel compile
  (`p:sections`), and a break moved up to words other breaks already stand before goes first.
- **Flow transclusion.** `j:transclude type="flow"` is a third transclusion type, beside
  `external` and `inline`: it keeps the included text's markup (divine names, quotations,
  choices, notes, page breaks, anchors) but not its paragraphs and lines, so the text flows
  into the `p`, `ab` or `l` that holds the call. It replaces `layout="caller"` on an external
  call, which is gone; the Yom Kippur daytime volume uses the new type.
- **Yom Kippur daytime passages have text identities.** Each passage the Heidenheim–Marmorstein
  daytime volume prints is now a `prayer:` or `poem:` text (`text_identities.tsv`), and the
  documentary service rows transclude a `row` range of it instead of reprinting its words. The
  `row` milestone unit is not ended by the stanzas, prayer parts or verses inside it.
- **Notes that belong to one transclusion.** `j:transclude` takes an `xml:id`, so that a note can
  target one occurrence of a text, and may hold a `tei:standOff type="notes"` whose instructions
  target anchors inside the text it includes. A speaker's label in the middle of a shared stanza
  is then set only where that service calls for it (#471, #472).
- **Page indicators.** `tei:pb type="context"` restates the page a text is on where the page does
  not begin, so that a text transcluded elsewhere keeps its page. A page break must now name its
  page in `n` or its scan in `facs` (#507, #510).
- **Default wordings.** A wording condition in `specs/urn_registry/condition.jsonl` may carry
  `"default": true`; where nothing declares which of a text's alternate wordings to use, the
  compiler sets that one instead of keeping them all. Birnbaum's reprintings that differ from
  their home only in spelling, pointing or punctuation (Al ha-nissim, Modim de-rabbanan, Elohai
  netzor, Mimeqomekha, Psalm 67) are now one text with those readings as wordings, the book's
  own declared at each place that printed it.
- **`siddur:` URN rules are checked.** `urn_registry --check` rejects a `siddur:` occasion
  off the closed list in `specs/SIDDUR_URN_SCHEME.md`, a listed service spelled another way
  (`maariv` for `arvit`), and a URN filed in another namespace's registry file. It warns,
  per project, about words printed inside a `siddur:` scope, which holds only headings,
  pagination and transclusions.
- **Off-list `siddur:` places renamed.** `regalim` is `shalosh_regalim`; Hallel, Yizkor and
  the Omer are under `hosafot/`; Pirqei Avot is `all/pirqei_avot`; the life-cycle services are
  under `lifecycle/` (the wedding is `lifecycle/nissuin`); meals and the traveller's prayer
  under `berakhot/`; the bedtime Shema and Birnbaum's concluding prayers under `bayit`; Musaf
  of Hol ha-Moed is `shalosh_regalim/musaf/chol_hamoed`; Metsudah's Rosh Chodesh Hallel is
  `rosh_chodesh/hallel`; and `maariv` is `arvit` in the Yom Kippur eve and second-day books.
  A Sefaria grouping node with no place of its own now passes its children to its parent.
- **Typst as a second PDF engine.** `print.engine: typst` in a settings file (or `--engine
  typst` on the PDF stage) typesets the PDF with Typst instead of LuaLaTeX, which stays the
  default (#86). A backup backend for now: it honours every typography setting, though its
  pages are not LuaLaTeX's page for page. A long book is set in windows of
  `print.typst.window` blocks, so the Hebrew humash builds in about 50 s at about 470 MB per
  Typst run (the facing-pages humash, 1,791 pages, in about 4.5 minutes). Typst is pinned
  in `opensiddur/exporter/typst/typst-version.txt` (0.15.1), which `install-typst.sh`
  installs; the release and test workflows run it, and the weekly "Next Typst release"
  workflow runs the engine tests on Typst's newest release before the pin moves. Tests in `test_engine_*.py` check the flow of text and each
  typography setting in both engines (page geometry, styles, fonts, paragraphs, notes and
  endnotes, line numbers, lists, headings/instructions/bookmarks `from`, column position,
  the interleaved translation, markers, scan and skip links).
- **Electronic books in parts.** `electronic.layout: parts` stores a book's text compressed,
  in parts of about 5,000 elements, and builds only the parts around the reader's place, at
  most three at a time. The expanded siddur opens with 17,838 DOM nodes in Chromium instead of
  1,648,123, in a 16 MB file instead of 77 MB, so that a low-memory tablet can open it (#423).
  A long run of text an earlier part holds, such as a Torah reading said on several
  occasions, is stored once.
  The contents and links come from an outline, and go to parts not yet built. A book in parts
  needs scripts; `layout: whole`, the default, is the book as before.
- **`measure` weighs a book in parts by what reading it costs:** the page without its parts,
  plus the heaviest run of parts the device keeps built (three) and the most it ever holds
  (six); `--max-elements` applies to the heavier of loading and reading (#423).
- **A book as an installable offline web app.** `electronic.pwa: true` also publishes the
  electronic book on opensiddur-projects' GitHub Pages site (`html/pwa.py`): the one-file book
  with a manifest, icons and a service worker, which keeps it offline under the release tag and
  offers a new edition without reloading by itself. The release attaches each such book's
  folder as `<book>-<tag>.site.zip`, deploys them with a landing page, and the downloads list
  links to each (#423).
- **A siddur can leave its readings to a humash.** The new `opensiddur:volume/readings`
  setting (default true) gates the Torah, maftir and haftarah readings; a volume that declares
  it false says where to read them instead. Unlike the reader's settings, an electronic book
  decides it when compiled, since what it leaves out is not in the file. The expanded siddur's
  importer gates its readings on it, so its electronic book can be published without them:
  134,662 elements instead of 1.1 million, small enough for a low-memory tablet
  (opensiddur-processor#423).
- **How heavy is an electronic book?** `python -m opensiddur.exporter.html.measure` counts the
  elements a reader's browser must build for each book, lists the sections that hold the most,
  and fails a book over `--max-elements` (#423).
- **Projects PRs check names of God.** The projects validation runs the shared divine-name
  check on every changed project, and fails on a name left unmarked, a marked pronoun, a mark
  on part of a word or a ligature in Hebrew or Aramaic text, with an annotation on the line.
  The Tanakh projects get the reviewed verse decisions (new `--scripture-projects` option)
  (#413).
- **opensiddur.org titles and front matter are labelled by their words.** A title part in
  Latin letters was always English, and one with any Hebrew letter Hebrew. 135 German, 23
  French and a few Spanish, Italian, Dutch, Hungarian and Ladino parts were mislabelled, and
  so were German titles holding a Hebrew word and English ones holding a Hebrew gloss. A part
  in Latin letters is now labelled by the post's language whose function words it uses
  (`language_guess.py`); one in Hebrew letters is Yiddish or Ladino when the post has that
  language and the words are spelled its way, else Hebrew. Words in the other script are a
  `tei:seg` of their own. The part that names a project, and the title of a project none of
  whose parts is in its language, still follow the script rule, so no project is renamed for
  this. A column whose language is one the post does not declare, but whose words are by far
  one it does, is that one: three German translations headed and marked "English"
  (68058, 68074, 68093) become `-de` projects. The post's own words are labelled `en` where an
  English introduction goes in another language's project, and its names of God are then
  marked as English.
- **Names of God in Yiddish text are marked.** The shared marker used to skip Yiddish entirely, so the
  Hebrew a Yiddish tkhine quotes (`רִבּוֹנוֹ שֶׁל עוֹלָם`, `ה׳`, `יְיָ`) went unmarked. It now matches Yiddish
  in Hebrew letters as Hebrew, except that unpointed `יי` after a letter is Yiddish spelling (`בּיי`),
  and adds Yiddish's own names: `גאָט` and its old spellings and endings (`גאָטט`, `גאָטס`, `גאָטשׂ`,
  `גאָטעניו`), `באַשעפֿער`, `אייבערשטער`, `האַר` in "Lord of the world(s)" and "Lord over all lords",
  and `ג-ט` as a circumlocution; not `אַ גאָט`, `קײן גאָט` or a compound (`גאָט־פֿאָרכטיק`). Romanized
  Yiddish marks Got (Gott), Gotenyu, Eybershter and Bashefer. Exceptions apply to Yiddish words as
  they do to Hebrew. In Hebrew and
  Yiddish alike, `השם יתברך`, `ירצה השם` and the acronym `השי״ת` are marked as circumlocutions;
  `השם` alone stays unmarked ("the Name") (#391).
- **Every name of God is in scope for `j:divineName`.** The guide now says what is marked (every
  name of the God of Israel, its abbreviations and substitutes, epithets such as HaMakom; never
  pronouns, other gods or titles) and that a prefix letter stays outside the mark. A substitute
  spelling (`אֱלֹקִים`, `ה׳`, G-d, Hashem) is marked `type="circumlocution"`, a new attribute; the
  double-yod `יְיָ` is untyped. One shared marker, `opensiddur/importer/util/divine_names.py`, is
  for the importers to use in place of their own rules, and
  `python -m opensiddur.importer.util.divine_names PROJECT` lists a project's unmarked names and
  marked pronouns (#391).
- **The scan builders mark every name of God.** Heidenheim–Marmorstein (Rosh ha-Shanah I and II,
  Eve of Yom Kippur), Asher's *Selichoth* and Birnbaum run the shared marker on every document
  they write. It also puts an existing mark's prefix outside it and types a substitute spelling
  that was marked without `type="circumlocution"`. `python -m opensiddur.importer.util.divine_names
  --write` marks files in place, for the parts of a project no importer regenerates (#391).
- **One rule for the Tetragrammaton in every scan builder.** Heidenheim–Marmorstein day one, day
  two and the Eve of Yom Kippur no longer mark names with rules of their own; the shared marker
  does it when a document is written. Day one's source-encoding step runs the shared marker before
  its interpretations, and a configured `divine_names` decision now asserts that the shared marker
  marked the name instead of marking it (#391).
- **Acronyms and the divine name.** A letter of an acronym (the `י` of `בא״י`) is never marked;
  the expansion beside it is. An acronym that is a whole epithet (`הקב״ה`, `רבש״ע`) is marked
  whole. The marker unwraps a mark that holds part of a word, and the check reports one (#391).
- **No Yiddish ligatures in Hebrew or Aramaic text.** The guide now asks for `יי`, `וו`, `וי`
  instead of `ײ`, `װ`, `ױ`: NFKD leaves them alone, and a ligature hides a name (`לַײָ`). The
  divine-name check reports them. Yiddish and Ladino keep them (#391).
- **The Sefaria importer marks every name of God.** The Metsudah projects are written through the
  shared marker, in Hebrew and English. The marker now knows Metsudah's Ashkenazi spellings,
  "Adonoy" and "Shadai", and reads `ד׳` before `פרשיות` as the number four. Aleinu's
  `אֵל לֹא יוֹשִׁיעַ` and the judges of Psalm 82:1, 6 are no longer marked, and a formatted file
  keeps the space between two names that are alone in an inline element (#391).
- **The Tanakh importers mark every name of God.** WLC, Miqra al pi ha-Masorah and JPS 1917 run the
  shared marker on every book they write. Verses where `אֱלֹהִים` or `אֵל` is not God (other gods, judges,
  angels, Moses "as God", `לְאֵל יָדִי`, the demonstrative `הָאֵל`) are listed with their reasons in
  `opensiddur/importer/util/divine_names_verses.yaml`, which the Tanakh importers apply inside each verse's
  `bible:` milestone and to the notes on it. Liturgy is decided by its own translation instead: Birnbaum's
  "There is no God like thee" (Psalms 86:8) keeps its mark. `הַרְרֵי אֵל`, "mighty mountains" in every
  translated edition, and Micah 4:5's "each in the name of its god" are no longer marked anywhere. A word that is a name on one traditional reading and not another (`קֹלֹת אֱלֹהִים`,
  Exodus 9:28; `אֱלֹהִים לֹא תְקַלֵּל`, 22:27) is marked `type="interpretation"`, a new value. The marker
  also reads letter ranges (`א׳-ה׳`) and the Masorah's counts (`<ה׳ מל>`) in notes as numbers, never marks a
  word that begins inside an acronym (`מ"ק-ל`), takes exceptions in English ("Hashem the Gizonite"), and
  reads a word through a zero-width joiner, a combining grapheme joiner or a varika (`אֵלְﬞכָה` is not El)
  (#391).
- **The Feinstein/Heidenheim Haggadah marks every name of God.** Both projects are written through the
  shared marker (`validate_and_write(..., divine_names=True)`, which marks after formatting so that two
  names alone in an element keep the space between them). Where a word could be read otherwise, Feinstein's
  translation decides: `יָשַׂר לָאֵל` is "fought with God". The marker learns what the Haggadah showed it
  missing: English "Yah" and "the blessed Holy One"; HaMakom in `לַמָּקוֹם עָלֵינוּ` and `קֵרְבָנוּ הַמָּקוֹם`; the
  epithets `קְדוֹשׁ יַעֲקֹב`, `קְדוֹשׁ יִשְׂרָאֵל`, `אֲדֹנֵי הָאֲדֹנִים` and `מִלִּפְנֵי אָדוֹן` (Psalms 114:7); and Yah in
  `יְהַלְלוּיָהּ`. The projects already marked are marked again for these (#391).
- **The opensiddur.org importer marks every name of God.** The authors' own marks
  (`span.divine-referent`) are kept, epithets included ("the Cause", "the Presence"), except marks
  of a pronoun, which are removed; marks that run past the name, or hold an adjective, are corrected
  per post (`divine_name_marks` in `post_decisions.yaml`). The shared marker adds the names the
  authors left unmarked, Hebrew and English. A Yiddish ligature that hides a name in Hebrew text
  (`לַײָ`) is spelled as two letters; other ligatures are left as written, since posts label Yiddish
  passages `he`. `validate_and_write_all(after_formatting=...)` marks after formatting, so a name
  that is all a line holds stays on its line. The hand-written example projects and `siddur_expanded`
  are marked too. The shared marker learns, for every importer: men called Lord ("our Lord the
  King", "Lord Tennyson"), "a God who cannot save", and "Thy Almighty power" are not names; "God" in a
  compound with a common word ("God-fearing") is part of that word and is not marked, while a name
  joined to a name stays one ("Hallelu-Yah", "Adonai-nissi"); `ד׳`/`ה׳` before
  a month is a date; Guaraní and Quenya in Hebrew script are not Hebrew (#391).
- **The opensiddur.org importer checks Yiddish ligatures.** A ligature in text labelled Hebrew,
  Aramaic or a Latin-script language fails the post's conversion unless `post_decisions.yaml`
  decides it (`ligatures`): the text's language (Yiddish titles and stanzas left marked Hebrew,
  Yiddish quoted in English or Hebrew) or Hebrew spelled with two letters (foreign names such as
  `װאשינגטון`). English titles that name a Yiddish word are decided English (`title_languages`),
  and a cell marked in the language its column is a Jewish variety of takes the column's
  (Judeo-Italian lines marked `it`). A column whose language `post_decisions.yaml` decides carries that language
  to its cells too, which kept the markup's own (`txb-Hebr`, `mr`). The Judeo-Old Norse Ḥad Gadya
  is `non-Hebr` (#391).
- **The shared marker's exceptions reach across the lines of a stanza.** A verse set in short lines
  (`בְּקֶרֶב אֱלֹהִים` / `יִשְׁפֹּט`, Psalm 82:1) is one run of words for an exception, so the judges
  are no longer marked where the verse breaks after them. The check reports a mark that an
  exception excludes (`excepted`): marks left from before the exception, as on Psalm 82:1 and 82:6
  in Birnbaum and both Heidenheim volumes and on `כְּהַרְרֵי־אֵל` in Metsudah, now removed (#391).

### Changed
- **Six opensiddur.org projects are renamed** for the language they are in (#400, #407): three
  German translations (`amarer_b_vekhi-de`, `atanu_lkha_yotser-baer-de`, `sheeh_neesar-baer-de`),
  two in Ladino in Latin letters (`kuando_el_rey_nimrod-1890-lad-latn`,
  `ya_komimos-1700-lad-latn`), and the Judeo-Old Norse Ḥad Gadya, whose Hebrew-letter text is
  `einn_kidlingr_an_old_norse_translation_of_had_gadya-1501-non-hebr`. The name ending in `-1501-non`,
  which was that text's, is now its romanization's, which was `-script-non`.
- **The Heidenheim–Marmorstein volumes share one importer** (#390, #416). The second day of Rosh
  Hashanah and both Yom Kippur volumes are built from their readings by the shared modules and
  assembly stages of `heidenheim_1965`, which replace each volume's own builders. `--check`
  compares what a stage builds with the committed projects.
- **The expanded siddur heads each Torah reading with its parasha or festival.** The contents list
  the occasions, not runs of "Aliyah 1 … 7", and each maftir and haftarah names its occasion (#406).
- **Birnbaum's words are under text URNs.** About 550 places that the siddur printed words in under
  `siddur:` names now have `prayer:` or other text URNs, and passages it prints again word for word
  are one text (#464).
- **A book's choice of sources decides which rubrics it prints** (#501).
  `priority.instructions` now selects the sources of a book's rubrics as well as ranking their
  versions. A rubric whose `corresp` a higher-ranked listed source also carries prints in that
  source's version; otherwise a rubric from a listed source prints, and one from a source the
  list leaves out does not. Left out, the list is the book's own project; an empty list prints
  no rubrics. A replacement is always a note: a role URN on another element (a speaker's word
  in a gloss) no longer stands in for a label. The `opensiddur:paratext/performance-rubrics`
  feature is retired, with the gates the 1965 importers put around speaker labels; Yom Kippur
  eve Minchah's documentary order is the
  `urn:x-opensiddur:condition:siddur:yom_kippur/eve/minchah/as_printed` variant. Settings that
  listed `instructions: []` now list their sources, and the second-day Kaddish directions
  ("The Reader says half Kaddish.") no longer carry the reader's role URN, which made the
  undated maḥzor print "The Reader says the whole Kaddish." for every reader label.
- **Words under `siddur:` are an error.** `urn_registry --check` now fails a project that
  prints words inside a `siddur:` scope (it was a warning while the scan editions moved their
  words to text URNs). The last Yom Kippur day words move with it: the Pesuqei de-Zimrah verses
  the volume prints in the weekday places take the names Birnbaum and the Rosh Hashanah volumes
  give them (`prayer:yehi_khevod/…`), and a documentary row that keeps words of its own (a
  refrain its piyyut does not print) holds them in an inner division or line group named
  `<text>/row_<n>`, in both languages.
- **Scan links follow every printing of a Birnbaum text (#453).** The Birnbaum build names
  each page break by the section that prints it, and a page that begins with a shared text
  breaks in the text's own file, once per printing, instead of in the outline before it.
  The expanded siddur keeps Birnbaum's `siddur:` sections and drops the outline breaks it
  used to copy (752 to 121), so its scan links now point at the printing of the section it
  sets a text in (Hebrew pages linked: 263 distinct to 325). Its sections also bring in
  Birnbaum's notes on them. A one-word printing (`ed="1949 purim"`) is read as a path.
- **`poem:` and `prayer:` by form.** JLPTEI-3 said `poem:` was for poems outside a prayer
  service, and the URN scheme for poems outside its *fixed* order, with examples (Adon Olam,
  Yigdal, the Hoshanot) both rules contradicted; each importer guessed its own way. Now a text
  composed as verse is `poem:` wherever it is said, and prose prayers, blessings and litanies
  (a petition, confession or response repeated over a list) are `prayer:`; an acrostic list of
  praises is verse (`specs/SIDDUR_URN_SCHEME.md`). 112 texts move: kinot, piyyutim, hymns and songs
  from opensiddur.org, three rhymed selichot of the Metsudah Selichot and Unetaneh Tokef to
  `poem:`; Shokhen Ad, Yishtabbach, Barukh She'amar, the half Kaddish, Ahavah Rabbah and other
  prose that the site tags as piyyutim to `prayer:`. Yedid Nefesh, filed under both, is one
  `poem:` text, and the three opensiddur.org Anim Zemirot posts are `poem:anim_zemirot`, their
  couplets matched to its named divisions. The opensiddur.org importer's first guess reads the title as well as the tags,
  takes a litany for a prayer, and never mints a path the other namespace holds.

### Fixed
- **Paragraphs and stanzas keep their spacing when transcluded.** Importers put the milestones of a
  unit that is exactly one paragraph or stanza outside it, so that Maoz Tzur's stanzas and Birkat
  Hamazon's paragraphs no longer run together in the expanded siddur (#388).
- **Electronic book layout.** An instruction in the other direction from the text around it is set
  as a block of its own, in reading order (#439). An inline rubric is separated from the word
  before it (#444). A contents link keeps both headings of a bilingual pair in view (#452). A
  footnote marker no longer wraps onto a line by itself (#458).
- **Rubrics kept in place.** A speaker's label in a PDF no longer erases the verse break before it
  or stands alone at the foot of a page (#463). A printed direction that labels an otherwise empty
  condition is kept (#431).
- **Asher's expanded Selichoth links page 16 for the closing Zekhor rachamekha on the second
  and fourth days (#453).** Since every text got one home, the two homes that stand directly in
  those days' services (רַחֲמֶיךָ רַבִּים, מַה־בֶּצַע) named their page breaks after the whole
  service, which made every unit of the service count as printed there, so the scan links linked
  no page for the texts the service only refers to. A home that was a section now names the
  section it was, and those days link the first day's pages like the third, fifth, sixth and
  seventh days and Tzom Gedaliah, instead of the pages that only refer
  to them (114 and 139, which #412's kept breaks linked).
- **A page that begins in a left-out passage still links (#412).** When a compile leaves out a
  passage holding a page break -- Monday's psalm in a Rosh Hashanah volume dated Thursday -- the
  passage's last break of each printing is kept, empty, where it ends (`p:omitted`), so the
  text after it links the page it is on (Psalm 81 now opens n352, not n350). Such a break links
  only when the book is on its edition's pages and it names another page, and never decides
  another break's printing. Undated books are unchanged but for one: Asher's expanded Selichoth
  links the second and fourth days' closing Zekhor rachamekha to the page that prints them.
- **The Typst engine selects every font by its fontconfig name (#456).** Typst names 38 of the
  Builder's installed families differently from fontconfig (Mplus 1p and Shuneet weights, some
  Noto fonts, and the five Shlomo fonts, which it files under `Ezra SIL SR`), so a Typst book
  that named one fell back to the next face of its chain. Before setting a book, the engine
  copies each such face, as fontconfig selects it, into a font directory of the build under a
  family name of its own, and gives Typst that name. A face that neither Typst nor fontconfig
  finds, ahead of the face its chain falls back to, is now a warning.
- **A borrowed text links its scan again (#453).** A book that sets an edition's text where the
  edition does not print it links the nearest printing's page, even when the edition prints a
  unit of that name elsewhere: the expanded maḥzor's Shabbat Shuvah, whose evening Shema and
  morning Mah tovu come from the second day of Rosh Hashanah, lost their links once that volume
  printed its own Shabbat Shuvah Modim. A unit of the context now leaves a text without a link
  only after the book has reached a page of the edition through its context.
- **Birnbaum pages named by their section link again.** The rule that a unit printed by its own
  name (a service's repetition) takes none of its service's pages (#451) cost the Birnbaum book
  and the expanded siddur about 30 links, where Birnbaum names a unit's page by the section
  around it (the Sabbath Shema, a wedding's grace). It now applies only while the book is on
  the unit's own pages, and only to a service page behind the one the book is on.
- **Day one places its printings of shared texts in the spines (#451).** The Heidenheim–Marmorstein
  first-day volume no longer writes a `siddur:` wrapper module for a place that only prints a shared
  text: 53 caller modules and 12 host context modules became `"in_place": true` units, whose page
  break, rubrics, conditions, declarations and transclusions the spine places itself. Its reprints
  of the evening Adonai sefatai and Yehi ratzon transclude their homes: the second gave the book
  two texts with one URN, so the day-one build failed. The Yehi ratzon's two spellings of
  קדמוניות are wordings of the one text, its home's the default. The expanded maḥzor labels the
  cantor and congregation in both languages.
- **Shared texts printed in the Heidenheim–Marmorstein volumes have `prayer:` names (#451).**
  The Kohanim Yehi ratzon is `prayer:birkat_kohanim/yehi_ratzon`; the Shacharit Barukh shem and
  Shema yisrael are printings of `prayer:shema/…`; the verses on entering the synagogue and
  before prayer are `prayer:entering_synagogue` and `prayer:verses_before_prayer`, on both days.
  Each printing declares its own wording where the printings differ. A printing that prints the
  whole of a text transcludes it once, so its Hebrew and English pair verse by verse, and a page
  it turns inside a verse is that printing's page break in the text's home.
- **Day one's Aleinu and Al ken are one text (#451).** The first-day Musaf and its repetition
  print `prayer:aleinu/aleinu` and `prayer:aleinu/al_ken`, whose home is the evening Aleinu,
  instead of keeping their own copies under `siddur:` names; וְיִפֹּלוּ/וְיִפּוֹלוּ, the
  maqaf in כְּכָל־הֲמוֹנָם, the punctuation of Hu Eloheinu and the divine name in
  Deuteronomy 4:39 are each printing's wordings. The Aleinu part is divided into its opening,
  Hu Eloheinu (which the cantor repeats) and Ka-katuv be-torato (a `prayer` milestone around
  `prayer-part` milestones, the segment key `container`). Its English is one home printed at
  Musaf; a host may declare the other language's wording at its place (`translated_wording`).
  A printing's page break in a text whose printings differ in wording is now always in that
  printing's option, so a book setting other words links none of its pages, and the compiler
  leaves out a choice of page breaks none of whose wordings is set. Scan links: a unit printed
  in its own right (Musaf's repetition) no longer links the pages of the printing of the
  service around it.
- **Day two's Aleinu and Al ken are one text (#451).** The second-day evening Aleinu is the
  home of `prayer:aleinu`; Musaf, its repetition and the closing Aleinu after Musaf are its
  printings, each printing's pointing (meteg throughout, or not) an option of the paragraph
  or segment where it differs, so no words stay under `siddur:` names. Its English is one home
  printed at Musaf, whose page breaks are told apart by the Hebrew wording each place declares.
  Yom Kippur eve's closing Aleinu names its rows by the parts of `prayer:aleinu`. A page turned
  inside a printing's own option is a plain break there. Scan links: where printings share as
  much of a place, the place's own printing comes before one of a unit inside it.
- **Day one's closing Aleinu is a printing too (#451).** The Aleinu after Musaf (also said
  after Minchah) prints `prayer:aleinu` with its own pointing instead of a copy under
  `siddur:rosh_hashanah/musaf/conclusion/aleinu`. Day one's Aleinu wordings are now one condition
  per segment and printing, as on day two (`prayer:aleinu/aleinu/opening/he/first_day_*_printing`
  and the like), replacing the maqaf and divine-name word choices.
- **Day one's last wrapper files are printings (#451).** Mah tovu, the morning Barukh shem,
  the repeated last verses of Psalms 91 and 150, the Sunday psalm, the Kohanim appendix's Modim
  and Yehi ratzon, both Ve-attah qadosh, the Musaf repetition's Modim de-rabbanan and the
  evening Avodah are placed in the spines as printings of their texts; their 16 `siddur:` files
  are gone. The evening Avodah's word library is `prayer:amidah/avodah/word_parts`; the Musaf
  repetition's Modim de-rabbanan is a third wording of the text (לְחַצְרוֹת). A printing's page
  turn is found at its word whatever order the word's vowel marks are stored in. An in-place
  caller cannot hold citations (the Sunday psalm's number moved to its home, as the other daily
  psalms have it), and a reprint of a range may name the whole text its own module transcludes
  (`standalone_transclude`).
- **Day two's appendix reprints are placed in its spine (#451).** The Kohanim appendix
  (Retzeh, Modim, Modim de-rabbanan, Ve-al kullam, U-khetov, Ve-khol ha-chayyim, the call to the
  priests, their blessing, the three responses, Yehi ratzon and its Amen, Addir ba-marom, Sim
  shalom, Be-sefer), the Sunday, Friday and Shabbat psalms and the closing Kaddish's preface no
  longer have `siddur:` wrapper files: 20 files are gone. A rows-stage reprint marked `in_place`
  writes no file; the assembly places its content with a `{"remapped": stem}` step (its ids
  prefixed with its stem). Day two's own appendix Modim and Yehi ratzon are in-place printings of
  the Kohanim appendix section, as on day one, and the modules stage finds printing homes as day
  one's build does.
- **Shabbat Shuvah's Modim is printed from the Hodaah home (#451).** The second-day volume's
  Shabbat Shuvah Shacharit, Musaf and Minchah printings of the Hodaah and Modim de-rabbanan are
  in-place printings of `prayer:amidah/hodaah` and `prayer:amidah/hodaah/modim_derabbanan`,
  each printing's pointing a wording (`.../second_day_shuvah_<service>_printing` where it is
  new). Nine rows-stage modules and their `siddur:` units are gone; Minchah's Sim shalom keeps
  a module of its own (`siddur:shabbat/minchah/shuvah/sim_shalom`). As on the festival days,
  Modim de-rabbanan follows the whole Modim paragraph. An in-place printing placed twice in
  one document (the expanded maḥzor's silent prayer and repetition) numbers its ids.
- **Modim de-rabbanan is one text in each Rosh Hashanah volume (#451).** The first day's
  Minchah and Shacharit-repetition printings and the second day's Shacharit and Musaf
  repetition printings are printings of `prayer:amidah/hodaah/modim_derabbanan`, each
  printing's pointing a wording (`.../first_day_<printing>_printing`,
  `.../second_day_<printing>_printing`; the first day's page turn splits off
  `.../utqayyemenu`). Five `siddur:` units are gone. The second day's English line-order
  correction is now a correction of its home, and the expanded maḥzor's Musaf repetition sets
  that printing's wording.
- **The Hodaah is one text on both days (#451).** Every Heidenheim–Marmorstein printing of
  Modim, Ve-al kullam, U-khetov and Ve-khol ha-chayyim (the evening, eve Minchah, Shacharit,
  Musaf, both repetitions and the Kohanim appendix, on both days, in both languages) is placed
  as a printing of `prayer:amidah/hodaah`; each printing's pointing and spelling is a wording
  (`.../first_day_<printing>_printing`, `.../second_day_<printing>_printing`), the evening's the
  default. Modim has two parts, `modim/opening` and `modim/veal_nissekha`, so that a page turn
  inside it can carry its own wording. 25 `siddur:` files are gone, and the two typo
  corrections in Modim are corrections of one printing's wording. Day two's Musaf
  Yehi ratzon wrapper is placed in place too. An in-place host whose place's instructions stand
  between its texts (`canonical_home.instructions_in_context`) transcludes each part of its
  home rather than the whole; a printing correction may target an overlay for one fragment of a
  text printed across a page turn; the expanded book may place a printing inside a coarser
  section that holds the one it names. A printing's page break in a shared home is named by a
  wording no other printing of the text sets (printings with no page of their own count too):
  the wording of a later text in the home when the first is shared, or two wordings together
  (nested options); breaks named by different texts' wordings are separate choices. Day one's
  Shacharit repetition prints its Hodaah in a section of its own
  (`siddur:rosh_hashanah/shacharit/repetition/hodaah`). Scan links: page breaks moved before
  the same reading of a choice keep their order.
- **Haggadah text errors (#436).** Eḥad mi yodea, Ki lo na'eh and Ḥad gadya are set a
  stanza to a paragraph, in both haggadah projects, so the Hebrew and English align stanza by
  stanza. The rubric for Sefirat HaOmer and the two seder-night piyyutim is printed once, where
  they are transcluded. The English's scripture citations are notes, no longer "[9] Joshua
  24:2-4" in the running text. Addir hu is given in full, as the 1822 print sets it: the
  refrain after each of its six stanzas, each stanza marked for alignment.
- **A shared text links one scan page per place** (#453). Where a book sets a text that its
  printings' sections do not name, the scan link goes to the nearest printing (the longest
  shared `siddur:` path), else the first, instead of to every printing; scan links now also
  see the sections of a parallel compile. Day two of Heidenheim–Marmorstein keeps its
  in-place printings' page breaks in the shared texts, one per printing, and the expanded
  books name their day-two and Shabbat Shuvah sections with the documentary books' `siddur:`
  URNs, so both link the page the text is printed on. An in-place printing may turn a
  page between the texts it prints: each page it turns to is a break of its printing in
  the home, at the text that begins on it.
- **A colophon lists only real sources, each once.** A project arranged from other projects
  (the expanded siddur, the humash readings) points to them in its index with a
  `urn:x-opensiddur:` link. Those pointers were printed as sources of their own: the project's
  URN, a title-only second Birnbaum, "Humash reading divisions" and a second Miqra al pi
  ha-Masorah. Now a pointer is followed to the project it names, whose index cites the real
  sources, and a web `tei:ptr` gives its source a link.
- **URN reference check: an unbound range from another project.** The check now starts such a
  range in a project where its end also resolves. Before, it started in whichever candidate the
  reference database returned first, and that depends on the order projects were indexed. So a
  pull request that re-indexed Birnbaum and day two failed on `machzor_expanded`'s
  `shetargilenu`–`gomel_chasadim` transclusion, which main passed (#391).
- **Titles of God are marked only where they are names, and in every project.** The shared
  `j:divineName` marker had learned Creator, Rock, Maker, Holy One, the Cause and "Master of …"
  without the existing projects being marked again, so the whole-corpus check found 744 unmarked
  names. The marker now applies the guide's rule to these titles in English, for every importer
  (`opensiddur/importer/util/divine_name_titles.py`): "endowed by their Creator" and "I bless You,
  Holy One" are marked; "Lord, my Rock and my Redeemer" and "You are our Creator" are not. It also
  marks a name whose prefix is an acrostic's letter (`הָ|אֵל`). The check now knows which project a
  file is in, so decisions reviewed for one project hold there too.
- Sefaria importer: the Metsudah books can be regenerated again. The incipit index read
  הללו־יה as two words where the name in it is marked, so the verses that open with it
  (Psalms 113:1, 147:1 and 148:1) lost their milestones and the conversion stopped at Psalm 148.
  A verse shorter than an incipit (Exodus 15:18) is also found where a prayer opens with the
  same words.

### Pinned sources

- `opensiddur-projects`: ef7f3a3c23f245d30b81feaf69f23dd2bf0103d0
- `sourcetexts`: 97fa5f8a9129794767d711ad1a94d04b1370b213

## [0.9.0] - 2026-12-07

**Highlights.** Two more Heidenheim–Marmorstein maḥzorim are digitized from their scans: Rosh
ha-Shanah, volume II, and the Eve of Yom Kippur, with an expanded Minḥah (#331, #357). The Metsudah
Siddur Ashkenaz is imported from Sefaria, and most of the Bible verses that the Sefaria importer
left unmarked in the Metsudah volumes now have their milestones (#326, #367). A monthly workflow
updates the opensiddur.org and Tanakh sources (#358, #363). December's opensiddur.org import
credits each contributor with the work they did (#380, #385). The electronic book can skip past an
undecided passage, and it hides the heading of a section it leaves out. `check_book` reports every
transclusion a compile would fail on before compiling. Scan links, page references and parallel
rows get many fixes in the printed and electronic books.

About 180 opensiddur.org projects and one URN are renamed, with no aliases (see *Changed*).
Settings and texts that name them must be updated.

### Added
- **A settings check before compiling.** `python -m opensiddur.exporter.check_book SETTINGS.yaml`
  reports every transclusion the compile would fail on, without compiling. It reports the project
  that carries a missing text, to add to `priority.transclusion`, and the paratext feature that
  leaves it out. A machine-readable copy is written with `--json`. The builder runs it before
  each build, so that a build fails with a readable reason, not a traceback (#376).
- **A link past an undecided passage** (#386). `typography.markers.skip_link` sets a link (`↓`
  by default) at the end of the rubric that announces an undecided passage, such as "On Hanukkah
  add:" before Al haNissim. The link jumps past the passage. It is on by default in the
  electronic book, where it is hidden once the passage is decided, and off in the PDF.
- **Heidenheim–Marmorstein's Rosh ha-Shanah, volume II**, the second day, digitized from all 385
  of its scans, as volume I was in 0.8.0 (#331).
- **Heidenheim–Marmorstein's Eve of Yom Kippur**, digitized from all 216 of its scans, in Hebrew
  and English documentary projects and an expanded Minḥah (#357, #359). It holds the
  preparatory rites, Minḥah, Kol Nidrei and Ma‘ariv, the Seliḥot, the closing hymns and Keter
  Malkhut. Al Yisrael in the final Kaddish is under a condition, as it now is in both Rosh
  ha-Shanah volumes.
- **The Metsudah Siddur Ashkenaz, from Sefaria** (#326), as
  `metsudah_siddur_ashkenaz-davis-1981-he` and `-en`. Sefaria has only part of the book: the
  weekday services, Friday night, Birkat haMazon and Hallel (Hebrew only). What it has is imported.
  The importer reads whole-paragraph segments, condition labels, replaced blessing endings and
  inline alternatives. Some of these fixes also correct the weekday and Shabbat volumes: "On
  Shabbos and Yom Tov say:" in Grace now ends at מגדול ישועות מלכו, not at the end of the text.
- **Monthly source updates** (#358, #363). An *Update sources* workflow runs on the 5th of each
  month. It imports the opensiddur.org export, refreshes Miqra al pi ha-Masorah and the JPS 1917,
  and regenerates the projects they change. After validating them, it opens companion pull
  requests in sourcetexts and opensiddur-projects. An update that needs a decision opens as a
  draft. Book releases move to the 15th. The opensiddur.org conversion is nearly seven times faster
  (#377), and the job streams its progress to the log (#362) and keeps its pull request
  descriptions within GitHub's limit (#379).
- **The 2026-12 opensiddur.org import** (#385): 17 new posts, with every post reconverted.

### Changed
- **opensiddur.org credits follow the work** (#380, #385). An `opensiddur.org` contributor URN
  means only that the person has a profile on opensiddur.org, and every credited coauthor with
  a profile gets one. Authors and translators are credited in the source `tei:bibl`, digitizers
  (transcription, naqdanut, imaging) in a header `tei:respStmt`, and editors as each post is
  decided. Each translation column credits its own translator, and the work and the post are
  cited in separate bibls. Biblical texts are credited to their book, not to an attributed
  author such as David or Asaph. The exporter reads a `tei:respStmt` in `tei:sourceDesc` as a
  source credit. It no longer lists it in the colophon as a digitizer, and the bibliography
  names translators and editors as such.
- **Renamed projects and a URN** (#385). Before 1.0 a renamed project or URN replaces the old one
  outright, with no alias. About 180 opensiddur.org projects are renamed; opensiddur-projects#130
  lists them all. The kinds of change are:
  - Biblical texts no longer name an attributed author. This renames about 65 Psalm and Ashrei
    projects and about 15 others, such as Shirat haYam, the Shema and Eshet Ḥayil:
    `psalms_100-mesorah-1000bce-he` is `psalms_100-1000bce-he`.
  - An original no longer carries its translator's name: `qaddish-brenner-2009-arc` is
    `qaddish-2009-arc`, and `die_zehn_gebote-miro-1829-de` is `die_zehn_gebote-1829-de`.
  - A project names the person who did the work: `licht_und_wahrheit-adler-1826-de` is
    `licht_und_wahrheit-kley-1826-de`. A translation that named no translator now names one:
    `adon_olam-de` is `adon_olam-einhorn-de`.
  - A translation column is named for its own translator. Some existing names now belong to a
    different column of the same post: `qinat_beeri-weingarten-en` was Goldman's column and is
    now Weingarten's; Goldman's is `qinat_beeri-goldman-en`. A column no longer gets a variant
    suffix when its translator's name already tells it apart from the post's other columns.
  - Some posts have new titles: `shabbat_and_chanukkah_met_and_fought-*` is
    `mi_khamokha_shabbat_vachanukah-*`, and `a_prayer_for_the_kaiser-*` is
    `a_prayer_for_the_kaiser_and_our_homeland-*`. The English column of the latter is not made
    until its translator is known.
  - Sharvit haZahav's two posts are one poem: `poem:shabbat_and_chanukah_met_and_fought_shelomoh`
    is `poem:mi_khamokha_shabbat_vachanukah_shelomoh`.
- The code is formatted with `ruff format`, and CI checks the formatting. The formatting commit
  is listed in `.git-blame-ignore-revs` (#364).

### Fixed
- **An electronic book compiles wherever print does.** The electronic compile leaves the
  reader's settings undecided, so it kept passages the settings file leaves out, and failed
  when one transcluded a text the volume's priority list does not reach (Birnbaum's Hebrew
  volume with `opensiddur:paratext/include: false` and no English project). Such a passage is
  now left out, and pinned to the values print used: the reader's device leaves it out too, and
  the settings panel does not offer a setting that would bring back nothing. A passage print
  would keep still fails, as it does in print (#375).
- **…including a book compiled beside its translation.** The primary text of a parallel
  compilation was treated as a parallel column, which leaves the reader's settings undecided,
  so Birnbaum's Hebrew volume with its English column still failed. Now only the column does
  (#378).
- **A heading goes with its section in the electronic book.** When the reader's settings leave
  out all of a section's text, its heading is hidden as well, along with a row of parallel text
  that holds only that heading. Before, the heading stayed on the page and the section was
  dropped only from the contents. On a day without Taḥanun, for example, Hallel now follows the
  Amidah directly, with no Taḥanun heading between them. A heading printed once in each language
  goes with the section of the last one (#383).
- **Birnbaum's parenthesised Amidah additions are marked, not bracketed in the text.** Zokhrenu,
  Mashiv haRuaḥ, Mi khamokha, the Ten Days seals, ‘Anenu, Ya‘aleh veYavo, Modim deRabbanan,
  Al haNissim, Ukhtov and Besefer Ḥayyim no longer carry the printed parentheses as text, which
  were shown even once the passage was known to be said. Their conditionals, including those of
  every service that reprints them, are `type="marked"` instead. An undecided passage is still
  set off, and a decided one is shown plainly (#383).
- **Scan links appear only where the visible scan page changes** (#374). The electronic book
  recomputes them from the passages the reader's settings show. The PDF chooses them after
  instructions are selected. They are no longer repeated after optional or full-width passages
  or across conditional scopes (#349, #350). They stay in the margin on narrow screens when the
  book puts them there (#353). They stay visible and clickable in passages whose writing
  direction differs from the book's, poetry included, and an English conditional rubric in a
  Hebrew column takes its own paragraph direction (#365).
- PDF page references link to the page they print, not to the start of the previous section
  (#352). Their digits read left to right inside Hebrew rubrics (#354).
- A PDF font takes a glyph its first face lacks from the next face in its configured chain, for
  example U+2058 in Frank Ruehl CLM from FreeSerif (#371).
- **Parallel texts.** A translation whose conditions leave out its text counts as missing, so the
  next configured translation is chosen and the primary keeps its annotations (#347). PDF
  parallel rows no longer have blank lines, HTML no longer shows blank rows, and adjacent labels
  in two languages are spaced apart (#348). Decided rows that hold only captions or rules collapse,
  and a contents link to a heading in two languages shows both (#373). Transcluded responses stay
  beside their speaker labels in HTML (#370).
- In the electronic book, a trailing space in an undecided inline insertion is outside its
  brackets: `[the Sabbath and] Israel` (#368).
- A prayer-part or stanza transclusion no longer stops at the first biblical chapter or verse
  quoted in it (#369).
- Standoff notes that target an edition-qualified URN (`…@edition`) are no longer dropped (#372).
- **The Sefaria importer marks whole Bible verses it left without milestones** (#367): the
  verses of chapter texts, verses printed after a word such as וְנֶאֱמַר, verses that look like
  others, and verses that open inside a phrase. The Metsudah Shabbat volume's verse milestones
  nearly double.
- **Birnbaum's divine name after a patah prefix is לַייָ**, with no sheva under the first yod,
  as printed. 78 such forms are corrected, and two after מֵ that the page prints without the
  sheva. The importer warns about any others after a patah (#382).

### Pinned sources

- `opensiddur-projects`: a3b51640e94b95f1f1adb75ff224f8592f96b969
- `sourcetexts`: 9934136aa622cb4a46f843a48e545046f4063bef

## [0.8.0] - 2026-11-26

**Highlights.** Three Metsudah works are imported from Sefaria, aligned phrase by phrase with the
texts already in the corpus: the weekday siddur, the Shabbat siddur and the Selichot (#307).
Heidenheim–Marmorstein's Rosh ha-Shanah, volume I, is digitized from its scans, with an
expanded maḥzor built on it (#296). Page breaks of scanned editions link to the scans of their
pages, and the electronic book can show a scan beside the text (#303). The humash prints each
festival reading's aliyot in the order read, and the maftir of Shabbat Chol HaMoed Sukkot by
the day and the place. Miqra al pi ha-Masorah is imported from MAM-parsed plus. Many layout
faults in the printed and electronic books are fixed, among them parallel columns and line
numbers under TeX Live 2024. The package runs on Windows, and ruff runs in CI.

Some URNs are renamed, with no aliases (see *Changed*); settings and texts that use them must
be updated.

### Added
- **The maftir of Shabbat Chol HaMoed Sukkot by the day.** The humash printed all five of
  hebcal's maftirs for that Shabbat whatever a volume declared. Each is now printed with its own
  citation under a condition on the day of Sukkot (`opensiddur:holiday` `sukkot`) and on
  `opensiddur:israel`, following hebcal's numbering of the days of Chol HaMoed: the first
  maftir is read on the third day of Sukkot in the Diaspora and on the second in Israel. A
  volume that declares a date and a location prints only that Shabbat's maftir. One that
  declares no location, with or without a date, still prints all five, each headed with its
  day, since the day of a festival is derived only for a place.
- **A scan viewer in the electronic book.** With `electronic.scan_viewer`
  (`full` | `vertical` | `horizontal`), a link to the scan of a page opens the scan inside the
  book: over the text, beside it or below it. It can be zoomed (buttons, wheel, pinch, keys) and
  panned (drag, arrow keys). The reader can switch layouts, and the book remembers the choice.
  Archive.org and Wikisource scans are shown as images; HebrewBooks pages as their one-page PDF.
- Schema validation, the reference-database sync and URN reference validation log their
  progress to stderr: how many files or projects are done, the time elapsed and an estimate of
  the time left, at most every 15 seconds. A slow step in the projects check no longer looks
  the same as a hung one.
- **Links to the scans** (#303). `typography.markers.scan_links` sets a symbol (`↗` by default)
  at each page break of a scanned source edition. The symbol links to the scan of that page.
  It goes in the line or in the margin, in the PDF and in the electronic book. Where an edition
  prints a text in several places and marks a page break for each, only the page breaks of
  the printing the book uses are linked.
- The JPS 1917 importer links each page break to its page of the Wikisource scan.
- **The Metsudah siddurim and Selichot, from Sefaria** (#307). `opensiddur.importer.sefaria`
  downloads a work from Sefaria, divides it into texts, and aligns its Hebrew and English phrase
  by phrase (the `metsudah:` phrase namespace). A text that the corpus already has (from
  Birnbaum, Asher or opensiddur.org) gets that text's URN. Calendar rubrics and inline
  alternatives become conditions from a curated table. Alignment decisions are recorded, so a
  rerun repeats them, and a monthly update brings a work up to date with Sefaria's text. There
  are three works so far: the weekday siddur (#308), the Shabbat siddur, Sefard (#314), and
  the Selichot, Nusach Lita, matched to Asher's Selichoth (#317).
- **Heidenheim–Marmorstein's Rosh ha-Shanah, volume I**, digitized from its scans, and an
  expanded maḥzor composed from it with the other editions (#296, `specs/MARMORSTEIN_ROSH_HASHANAH_1.md`).
  The exporter gained what the volume needed: scripture-backed liturgical units, full printed
  Divine Names, audience conditions, occurrence-specific source corrections, combined speaker
  roles, and sparse bilingual ranges with refrain spans. `specs/SCAN_DIGITIZATION_INSTRUCTIONS.md`
  records what the digitization taught (#330).
- TEI character highlights are rendered in the PDF and the electronic book (#298).
- Edition-qualified text references in exports link to their targets (#301).
- `ruff check` runs in CI (#339). Its rules are E4, E7, E9, F, B, I, UP and PLE, the same as
  opensiddur-infra (#342).
- `AGENTS.md` documents the contributor conventions (#321).

### Changed
- **Renamed URNs.** Before 1.0 a renamed URN replaces the old one outright, with no alias:
  - `prayer:hallel/yehalelukha` is `prayer:hallel/yehallelukha`, which doubles the dagesh
    hazak as the transliteration table does (#335).
  - `prayer:eruv_tavshilin/blessing` is `prayer:eruv/blessing`: one blessing is said over every
    kind of eruv (#314).
  - A text that Metsudah shares with an opensiddur.org post or with Birnbaum has one URN, with
    no author in it, for example `prayer:kegavna` and `poem:azammer_bishvachin`. Zemirot are
    `poem:` texts, and the three Atkinu texts are parts of `prayer:atqinu_seudata` (#314).
  - In Asher's Selichoth, `prayer:dirshu_adonai_behimmatzeo` is now
    `prayer:dirshu_adonai_behimmatzo`, and El Erekh Appayim Attah is
    `prayer:el_erekh_appayim_attah`, a separate text from `prayer:el_erekh_appayim`. A text Asher
    prints twice in different words (Adon Din, Adon Befaqdekha, the fast-day Yisrael Nosha) is
    one URN with an `opensiddur:variant` for the later printing (#317).
- **Miqra al pi ha-Masorah comes from MAM-parsed plus**, the JSON files of MAM-basics
  (`MAM-parsed/plus/*.json`, pinned to a commit), instead of the TSV export of MAM's frozen
  Google Sheet. `download` fetches them and MAM's `LICENSE.md` and records the commit in its
  manifest; `convert` (formerly `convert_tsv`) walks the parsed templates with a closed dispatch
  that rejects an unknown template; the humash reads its aliyot from the same files.
  When GitHub rate-limits it, `download` waits as asked, at most a minute at a time; a
  longer wait fails at once, saying when to try again. `convert` converts every book
  before it writes any, so that a missing book or a rejected template stops it before anything
  is written and `--only-book` writes the same file as a full run. `convert --check` reads and
  converts the whole download without writing anything, for use after moving the pin. From the
  same text the output is unchanged except that every file's source note (`tei:sourceDesc`)
  names MAM-parsed plus instead of the Google Sheet, that the index also names the commit and
  quotes MAM's credit to its editors and its attributions instead of the sheet's README tab,
  and that words the wikitext front
  end garbled are as MAM has them: the speaker headings of Job and the title of Proverbs 10:1,
  the spaces documented in Deuteronomy 23:8, Ezra 2:69 and Nehemiah 3:2, 3:10 and 7:68, the
  accents of the ten words with geresh or gershayim and telisha gedola, the inverted nuns of
  Psalms 107, כׇּ֥ל in Psalms 35:10 and Proverbs 19:7, and the sheva of ירושלמה. Six qere-only
  words in documented passages, which had become Wikisource links, are words again, and the
  other 11 ketiv-only and qere-only forms have MAM's one pair of parentheses or brackets
  instead of three. Deuteronomy 11:21's scroll-difference note is now marked before the sof
  pasuq. With its title restored, Proverbs 10:1 carries the ole-we-yored of שְׁלֹ֫מֹ֥ה, so like
  the WLC's it is no longer divided into half-verses (`proverbs/10/1/a` and `/b`): in the poetic
  books a verse with ole-we-yored is not divided at the etnachta. `openpyxl` is no longer a
  dependency. The sourcetexts commit that adds the download
  needs the `.gitattributes` line `sources/miqra_al_pi_hamasorah/** -text`, since `download`
  and `convert` compare the files byte for byte.

### Fixed
- Parallel two-column PDFs keep their columns in order and their line numbers in the outer
  margins under TeX Live 2024 (Debian trixie). There the right column's language switch did
  not take, so the row and the right column's lines were built right to left: the columns
  swapped places and the numbers were printed over the text (#338).
- A Hebrew title with parentheses or quotation marks is set as one Hebrew run in running
  heads, table-of-contents entries and the bibliography, so its punctuation is mirrored and
  stays on the right side. Invisible bidi marks no longer print as a missing-glyph box, and
  the opensiddur.org importer no longer stores them (#338).
- Distinct source-page links on the same output line remain separately clickable in
  PDF and HTML margins. PDF symbols use nearby free positions within the page; HTML
  symbols clear earlier margin links. Narrow-screen links remain inline.
- The expanded maḥzor no longer pins the Complete Kaddish and ha-Motzi to Birnbaum, so a
  volume's priorities choose their edition, as for its other prayers. The Half Kaddish of the
  preparatory weekday Minchah and Kabbalat Shabbat's Mourner's Kaddish outside the Ten Days
  stay pinned (`EXPANDED_EDITION_PINS`): they are said outside the Ten Days, and Heidenheim,
  first in the volume's priorities, prints only the Ten Days Kaddish.
- The expanded siddur no longer pins prayers to Birnbaum. Birnbaum pins some of its own
  transclusions to itself (the Kaddish's parts among them), and the expanded siddur copied
  them with the rest of Birnbaum's structure, so a volume could not take those prayers from
  another edition by its priorities. The pins are now dropped, and a pinned structural unit
  is expanded like any other.
- The expanded siddur reads the right maftir on Shabbat Chol HaMoed Sukkot in Israel. It
  chose the day's maftir by the Diaspora's count alone, so in Israel, where Chol HaMoed begins
  a day earlier, it read the maftir of the day before: the first instead of the second when
  that Shabbat is the third day of Sukkot, the third instead of the fourth on the fifth, the
  fourth instead of the fifth on the sixth. It now follows hebcal's count in each place, as
  the humash does.
- Source-scan links no longer repeat at each paragraph or transcluded module while the
  same column remains on the same source page. Returning to a different page keeps its
  link; optional passages and instructions cannot hide a required later link.
- Faults that Windows exposes. Python on Windows has no time-zone database of its own, and
  `hdate` needs one when it is imported, so `tzdata` is now a dependency there; without it the
  exporter could not start. The validator lets jing open its temporary files. Every text file
  the package opens is now read and written as UTF-8 rather than in the locale's encoding,
  which on Windows read the Hebrew in settings files and the Asher importer's sources as
  mojibake and made the validator reject valid Hebrew files; a test keeps any new call from
  leaving the encoding out. The page-break aligner for the 1822 Haggadah facsimile reads
  pdftotext's output as UTF-8. `write_if_changed`, the Wikisource downloaders and the download
  manifests write LF line endings, and `write_if_changed` compares bytes, so the Sefaria
  download no longer fetches unchanged files again, even ones a Windows checkout gave CRLF
  endings. The feature validator reports paths with forward slashes, as the naming check
  does. The tests no longer assume POSIX paths, a UTF-8 locale, or that Saxon can open a
  temporary file that is still open. On Windows the suite now fails only the tests that need
  jing and the compiled schema.
- The last verse of a book no longer runs on into the notes after the text. The passes that
  place the `half-verse` and `verse-part` milestones ended a verse only at the next verse or
  chapter milestone, so a book's last verse ran on past the end of `tei:text` into the notes
  of its `tei:standOff`. In Miqra al pi ha-Masorah, Lamentations 5:22, Ruth 4:22 and Song of
  Songs 8:14, which have no etnachta, were divided at an etnachta in a note, so that their
  second half began inside the note; they are no longer divided. Proverbs 31:31 was not
  divided, because the half-verse pass leaves undivided a verse of Psalms, Proverbs or Job
  that has an ole, and a note has one; it is now divided at its etnachta. The WLC's books are
  unchanged. A part that `VERSE_PARTS` declares for a book's last verse is no longer looked
  for in the notes: one whose incipit only a note has is now reported as unplaceable, where
  before it was placed inside the note. No part declared today is in a book's last verse. A
  document that ends inside `tei:text` now raises `ValueError` instead of being read to its
  end.
- The monthly Sefaria update (`opensiddur.importer.sefaria.update`) no longer stops with a
  traceback when Sefaria's new text makes a misprint correction or an alignment decision stale.
  Such a leaf is reported for review, under its own heading, and its work is not converted. If a
  conversion still fails on one, the report says so for that work and the other works are still
  converted and reported.
- Scan links no longer link pages of another printing among the pages of the one the book
  uses. In a Minchah Amidah, a blessing printed at Minchah with no page break inside it had
  been given the Shacharit page's link. Where the edition prints the unit around a text, only
  that printing's breaks are linked.
- The humash's festival Torah readings print only the verses read, in the order they are read.
  A day that reads two passages of one book printed everything between them as well: over 600
  verses of Numbers on the sixth day of Hanukkah, on the seventh when it is Rosh Hodesh, on
  Shabbat Rosh Hodesh during Hanukkah and on the fourth day of Hol HaMoed Pesah, and 44 of
  Exodus on fast days. Hanukkah's Numbers 7 came before the Rosh Hodesh aliyot read first, and
  on the intermediate days of Sukkot the fourth aliyah came second (third on Hoshana Raba), with
  the instruction to repeat the verse also before the aliyah after it, which repeats nothing.
  The opening citation lists the passages, and each later passage opens with its own. The five
  maftirs of Shabbat Hol HaMoed Sukkot, of which a congregation reads the one for the day that
  Shabbat falls on, are no longer marked as repeating one another.
- The second half of a verse (its `half-verse` milestone `b`) no longer begins a word late
  where Miqra al pi ha-Masorah ends the first half with a line break. The pass that places the
  milestones read a `tei:lb` as nothing at all, so a line break with no space beside it joined
  the words on either side into one. Now a line break ends a word, unless it is marked
  `break="no"`, as TEI marks one that falls inside a word. In the project as now imported,
  3,606 verses, all but 23 of them in Psalms, Proverbs and Job, begin their second half one
  word earlier (46 of them two words earlier), and 15 verses, in which line breaks joined every
  word of the second half to the last word of the first, are divided where they were not.
- Printed book layout:
  - Parallel PDFs: column flow, heading direction and note placement (#297). Running-head
    marks no longer displace parallel lines.
  - Rubric overflow, overlapping note marks, actor cues kept with their prayer, conditional
    separator rules on their own lines, and anchored notes kept beside their text (#310).
  - Paragraph, heading and apparatus boundaries. A standalone rubric in the other language is
    set in its own paragraph direction (#318).
  - PDF page anchors stay distinct across folio resets (#332).
  - Scan-link margins are placed at shipout, and a bilingual rubric shared by both columns is
    set across them with its characters in order (#344).
- Rubrics and text in both exports:
  - When a rubric's edition wins the instruction selection, its local wording is kept.
    Run-in rubric labels are separated from the words after them (#313), and so are copied
    parallel rubrics (#315).
  - Divine Name tags survive inline transclusion (#312).
  - A named alternate wording is selected at the scope where it is declared (#311).
  - Unrelated transclusions are kept out of parallel text pairs (#309).
  - Marker mode omits poetry line shells before a range (#300). Empty optional poetry lines
    and the spacing around omissions are suppressed (#324).
  - Long source identifiers wrap in electronic colophons (#310).
- Source page markers survive empty parallel fragments, and reference validation accepts an
  optional edition page destination that is absent (#301). Scan links within visible source
  rubrics are kept (#327).

### Pinned sources

- `opensiddur-projects`: d854d7c86eac05ca78aef1a7b0ebf0d9ad403a54
- `sourcetexts`: c7a7be01582fd054219daa5428febeb367a53bb5

## [0.7.0] - 2026-11-08

### Added
- **Monthly book releases** (#216). On the first of each month opensiddur-projects is tagged
  with the date (`vYYYYMMDD`). Its books are built, electronic and printed, with the latest
  opensiddur-processor release and attached to that tag. `DOWNLOADS.md` in
  opensiddur-projects lists the newest release's books (#275).
- New settings:
  - `requires_processor:` (`">=0.7.0"`) says which processor releases can build a book. Every
    settings file in opensiddur-projects must declare it.
  - `formats:` chooses the forms a release builds a book in (`html` and/or `pdf`). `books`
    with no `--format` builds each book's own formats, no longer only the PDF.
  - `distribution:` sets the Open Siddur distribution notice and the back-page statement that
    every book now carries, typeset by `styles.distribution_notice` and `styles.back_notice`
    (#269).
  - `electronic.psalm_titles: uniform` gives every whole psalm one bilingual heading.
- Typography roles for text whose look was hard-coded: each kind of highlight, foreign text,
  references, poetry lines, list items and the forms of a reading (qere/ketiv, corrections,
  abbreviations…) (#294).
- **An importer for opensiddur.org** (#186) converts the site's Prayers & Praxes posts into
  JLPTEI projects. A monthly updater brings the import up to date with each new site export.
- The electronic book's colophon cites its sources, as the printed book's does (#250).
- `python -m opensiddur.common.validate_names` checks a corpus's names against the naming
  scheme (#266).

### Changed
- **Everything is renamed by a naming scheme** (#266, `specs/NAMING_SCHEME.md`). This breaks
  existing settings and text files:
  - Projects are named `<title>-<author>-<date>-<lang>`. A book's settings live at
    `settings/<project>/<variant>.yaml`, and its release files are named
    `<project>-<variant>-<tag>`:

    | Was | Is |
    |---|---|
    | `asher_selichot_{he,en}_1912` | `selichoth-asher-1912-{he,en}` |
    | `birnbaum_ashkenaz_{he,en}_1949` | `hasiddur_hashalem-birnbaum-1949-{he,en}` |
    | `heidenheim_haggadah_1822` | `haggadah_leleil_shimmurim-heidenheim-1822-he` |
    | `feinstein_haggadah_translation_2009` | `haggadah_leleil_shimmurim-feinstein-2009-en` |
    | `humash` | `chumash-opensiddur-he` |
    | `siddur_expanded` | `siddur_expanded-opensiddur-he` |
    | `jps1917` | `tanakh-jps-1917-en` |
    | `miqra_al_pi_hamasorah` | `tanakh-miqra_al_pi_hamasorah-he` |
    | `wlc` | `tanakh-wlc-he` |
    | `original-example`, `translation-example` | `example_original-he`, `example_translation-en` |

  - URNs and file names spell Hebrew by one transliteration table (`schema/JLPTEI-3.md`). For
    example, `amidah/kedushah` is now `amidah/qedushah`, and `pesukei_dezimra` is now
    `pesuqei_dezimrah`. URNs that broke the URN grammar now follow it: the Chumash's triennial
    divisions, maftir and readings, Miqra al pi ha-Masorah's headers (`bible:amos`, was
    `bible:tanakh:amos`) and the WLC's notes (`notes:wlc/<code>`).
  - There are no URN aliases before 1.0: a renamed URN replaces the old one outright. A
    settings or text file that names an old project, URN or condition must use the new name.
  - An electronic book's saved reader settings are kept per project, so its readers start
    from the book's defaults once.
- The repository and Python distribution are renamed **opensiddur-processor** (was
  opensiddur-ai). `validate-projects.yml`'s input is now `opensiddur_processor_ref`. Issue
  numbers are unchanged: `opensiddur-ai#N` means `opensiddur-processor#N`.
- PDFs are right-bound by default (#265), and their pages are mirrored to match. Set
  `typography.page.binding: left` to keep the old layout.
- A processor release no longer builds books. `release-book.yml` builds one book for an
  opensiddur-projects release.
- Between releases, `main` is versioned as the development of the next release
  (`0.8.0.dev0` after this one).
- Every output stage reads a settings file the same way, and a file that is not valid is an
  error in every stage (#251). The PDF stage used to fall back to the default typography.
- A Latin-script foreign phrase is no longer italic in the PDF, matching the electronic book,
  and the electronic book's large and small highlights match the PDF's sizes (#294).

### Fixed
- HTML books apply the typography settings the same way the PDF does (#293).
- The last line of a multi-line column heading is no longer set full width under the other
  column (#291).
- A book credits the contributors of every file it uses part of. A range transclusion used to
  drop them: the expanded siddur credited 1 of 12 JPS 1917 transcribers (#250).
- The URN registry check read a URN's `@project` from the first `@` instead of the last (#274).

### Pinned sources

- `opensiddur-projects`: c91943dc9ec9b039447bbed358e982cc529ae621
- `sourcetexts`: dacca4a8e4317c4555e5c849d1a75db8df28e3dd

## [0.6.0] - 2026-10-24

### Added
- An electronic-book output format (#92): one self-contained HTML file. Its undecided
  passages are resolved on the reader's device, against settings the reader chooses in the
  book: the rite, who is present, a house of mourning, and the like. The text changes as
  they do, and they are remembered in the browser. Read without scripts, the page is the
  printed book.
  - **The book follows the day.** By default it reads the date and the time from the
    device's clock, at a place the reader gives, and works out what a compile would: the
    Hebrew date, the holidays, Shabbat, the omer, the weekly reading, the service by the time
    of day, bein hashmashot, and the rest. At nightfall it moves to the next day while open.
    - **The place** is a city from a list (`html/places.yaml`), the device's location
      (asked for only when the reader chooses it, and refreshed on opening only if already
      allowed), or coordinates with a time zone. Until there is one, passages that turn on
      the day show every option, as in print.
    - **The reader can override it:** choose a day and time instead, set any calendar
      feature in Advanced, or choose no particular day and set the kind of day by hand. A
      setting for the day that contradicts the date sets the date aside, with all it implies.
    - **Only what is appropriate for the day is shown.** A section that declares its kind of
      day (`opensiddur:holiday-aggregate`) is gated on it: on a day of another kind, as the
      weekday services on Shabbat, it is left out. A dated print edition leaves it out too;
      an undated one is unchanged.
    - **Remembered:** the mode, the place, a chosen day and the overrides. The clock's time
      is never saved; it is read afresh each time the book opens.
    - The calendar is a JavaScript port of the compiler's (`html/assets/calendar.js`),
      tested against it for exact agreement over sampled days, places and times.
  - `python -m opensiddur.exporter.compiler --destination electronic` leaves the reader's
    settings undecided, and records on each undecided conditional what the compile did
    know (`p:pinned`).
  - `python -m opensiddur.exporter.html.html` renders the compiled file.
  - `python -m opensiddur.exporter.books --format html` builds the electronic books in the
    settings directory, alone or alongside the PDFs.
  - Every release attaches each book as `<book>-<variant>-<tag>.html` as well as `.pdf`. The
    electronic book is built first, and a PDF that fails does not keep it off the release.
  - The device's evaluator is a JavaScript port of the compiler's. The two are tested
    against one corpus of cases, the JavaScript under Node.
  - With no particular day, the day, the place and the service are set by hand.
    - **The top of the panel** has plain choices: where, the day of the week, the kind of
      day, the service, the reading cycle, the rite. Each sets several features at once
      (`html/basic_settings.yaml`). Only the ones that decide the most of the book's text
      are there; the book's build decides which. Options that change nothing in a book are
      left out of it.
    - **The kinds of day are worked out from the calendar.** Each sets what is the same on
      every such day over five years, in Israel and outside it (`html/kinds_of_day.py`). The
      first and second days of a festival are separate choices.
    - **An Advanced box** sets any feature one by one.
    - **Some settings are always at the top**, however little text they decide: those marked
      `top: true` in `basic_settings.yaml`. The front matter and the title pages
      (`opensiddur:paratext`) are, so the reader can find them.
    - The reading cycle is now the reader's, so an electronic humash carries both cycles.
    - The device also derives the recitation from the service, and the festivals a day that
      is not yom tov cannot be.
  - **Columns:** a bilingual book can show both columns, the Hebrew alone, or the
    translation alone. A passage with no counterpart stays, and the choice is remembered.
  - **A book chooses how it starts:** a settings file's `electronic` section gives the day mode
    (`now` or `none`) and the columns. The haggadah starts with no particular day.
  - **Scrolling through text the settings hide** no longer shows blank space that pulls the
    page back: a row of parallel text with nothing left to show is hidden whole, and one with
    no words is laid out always.
  - **The settings dialog** opens with × in the upper-right corner. ×, Cancel, Escape or a
    click outside leaves the settings as they were; Done keeps and saves them. Its buttons
    stay on screen however far the settings scroll.
  - **Page references link to the passage.** Where the PDF prints a page number ("Grace is
    continued on page 52"), the electronic book links to the passage, shown as →. They used
    to show an empty gap.
    - The link goes to the first occurrence of the passage that the settings show.
    - An optional reference to a passage the book leaves out is dropped, as in print. One to a
      passage the settings hide is hidden with it.
  - **Links within the book land on their passage.** A contents entry or a page reference to a
    passage far down could stop short of it, because the rows between are not laid out until
    the browser reaches them. The reader now goes to it again until it stays put, and it lands
    below the toolbar rather than under it.

### Fixed
- Output fixes, PDF and electronic book (#242):
  - **Notes set inside an anchor or a milestone were dropped.** The electronic book kept
    neither an anchor's children nor a numbered milestone's. The PDF dropped those inside
    verse, chapter and citation milestones and page-label anchors. Both still numbered the
    notes. They are shown now. The electronic book also shows notes the compiler set beside
    a conditional's rubric. No current book has a note inside an anchor or milestone: the
    compiler's annotation placement moves notes out first.
  - **The PDF flattened a `tei:choice` to plain text.** It took the `string()` of each
    reading, so a note anchored inside a ketiv was spliced into the word as text (WLC
    Ecclesiastes 10:3), and markup inside a reading was lost. The readings are now set like
    any other text.
  - **The PDF printed every `tei:hi/@rend` it did not recognise in bold**, including the 3288
    `rend="sup"` marks of Miqra al pi ha-Masorah. `@rend` is now a list of tokens, each
    styled in turn (`small superscript` is both). Layout and reading marks (`centered`,
    `ketiv-only`, `qeri-only`) set their text plain. An unknown token sets it plain with a
    warning. The electronic book styles `centered`, `raised` and `suspended` too.
  - **A backslash in the text printed as `\{}`.** The PDF's escaping escaped the braces of
    its own `\textbackslash{}`. One escaping function, in `tex/common.xsl`, now serves both
    the book and its bibliography.
  - **The PDF left out `tei:back`.** It is now set after the body, under `\backmatter`, as
    the body is (parallel blocks included).
  - **Note numbers counted notes in the TEI header**, so a book's first note could be
    numbered 2. The PDF and the electronic book also disagreed about nested and standoff
    notes. Both now number the same notes: those in the text, standoff notes and
    instructions excluded.
  - **Direction.**
    - A transliteration (`he-Latn`) was set right to left, in the Hebrew font.
    - Text in `arc` or `yi` (Aramaic or Yiddish in Hebrew letters) was set left to right in
      some places of the PDF.
    - A script subtag now decides, the same way in the PDF, the electronic book and the
      running heads. The PDF's three inline Hebrew tests now use the shared function.
- More compiler fixes from the review (#241):
  - **Parallel transclusions are paired by what they transclude**, not by position. When one
    column transcluded a file the other did not, that content was dropped, and the next
    file's translation was set beside the wrong text. As many as keep their order now pair
    by target. What is left between two pairs pairs by position, as before, which covers a
    chapter set beside its verses. Anything still unmatched is set alone, with a warning.
  - **Repeated alignment keys.** An alignment key repeated in one column keeps its first
    segment, as before, but now warns.
  - **One resolver for transclusion targets.** The primary text and parallel columns now
    share it. A `targetEnd` the project lacks now falls back on its verse in the primary
    text too, and a parallel column now checks that a range lies in one file.
  - **A standoff note now points at its anchor.**
    - Its ids were rewritten twice, once by its own processor and again where it was
      inserted, so its `@target` carried two hashes and never matched the anchor's
      rewritten id.
    - Its pointers are now set from the source, in the context of the text it annotates.
  - **Longer parallel marker ids.** They take 64 bits rather than 32, which would collide in
    a book the size of a parallel Humash.
  - **Text taken back into the file it came from.** In a chain of transclusions such as
    a.xml → b.xml → a.xml, the innermost text is now credited to a.xml rather than to b.xml.
  - **Contributors without a URN** are told apart by name, rather than collapsed to one per
    role.
  - **Credits and failed parallel columns.** The credits of a failed parallel column are
    rolled back with it.
  - **Reference database.**
    - Editing a comment or docstring in `refdb.py` no longer discards it. Neither does
      changing the Python version.
    - `urn_registry --check` fails against an empty database instead of passing without
      looking.
    - The compiler warns when a file has changed since it was indexed.
  - **XML cache.** It is keyed by the project directory too, so changing directory no
    longer serves files from the old one.
  - **Default namespace.** A document in the default TEI namespace no longer crashes the
    compiler.
  - **Hidden chapter milestone.** A comment between a chapter milestone and the verse
    milestone after it no longer hides the chapter milestone.
  - **Empty transclusion type.** A `j:transclude` with an empty `@type` is treated as
    external everywhere.
  - **Empty output.** A compile that produces nothing now reports it, instead of raising
    `IndexError`.
  - **Rubrics in a holding condition.** A rubric that replaces the one in a condition that
    holds no longer has its ids rewritten twice.
  - **Parallel column failures.** A column the project does not carry is skipped quietly,
    but any other failure to resolve it now warns.
- **Last milestone in a file** (#240). When nothing ended a milestone's scope, it stopped at the end
  of its own paragraph. It now runs to the end of its outermost division. The last chapter of 42
  JPS 1917 books, and of 30 WLC and 31 MAM files, had resolved to its first paragraph alone;
  so had Ecclesiastes 12:14 and two Birnbaum English prayers.
- **Inline transclusion** put a space before every child's tail, which split words divided by
  markup (`<hi>נֹ</hi>צֵר` came out `נֹ צֵר`). It also printed both the ketiv and the qere of
  a `tei:choice`. It now keeps the text exactly as it is, and reads only the `j:read`, or the
  first `j:option`.
- **Fallback for a missing sub-verse URN.** When a project lacks a sub-verse URN, the compiler
  falls back on the containing verse. That fallback widened both ends of a range, so
  `2:2b–2:5` became 2:2 to the end of chapter 2. It also applied to any URN, so a part of a
  prayer could fall back on the whole prayer. Now only an end that does not resolve and is
  below a Bible verse falls back, on its verse.
- **Reference database indexing.**
  - A `corresp` repeated within a project is kept the first time and dropped, with a warning,
    after that. It used to raise an error, which was then swallowed.
  - Each file is indexed in one transaction, so a failure leaves nothing of the file behind.
    It used to leave the file half indexed.
  - `python -m opensiddur.exporter.refdb` exits non-zero if any file failed.
  - Notes on a target come back in document order, however the files were re-synced.
- **New errors in place of crashes or wrong output.**
  - A transclusion cycle used to end in a `RecursionError`; it is now an error naming the
    chain.
  - A range whose end comes before its start silently copied to the end of the file; it is now
    an error.
  - A range across two files reported "not found"; it now says the ends are in different
    files.
- **Smaller fixes.**
  - An explicit `urn…@project` target is no longer refused when that project is not in the
    priority list.
  - A settings file without a transclusion priority uses the compiled file's project, as the
    README says.
  - Writing the compiled file to standard output no longer fails.
  - After a failed parallel column, the processing-context stack is restored.
- Settings declared in a transcluded file no longer leak into the file that transcludes it (#239).
  Each file's checkpoint cut the settings stack back to its old length. A recalculation of
  derived settings moves entries around inside the stack, so the cut could keep the inner
  file's `j:declare` and drop one of the outer file's derived values. The checkpoint now
  restores the whole stack.
- Other settings-stack fixes:
  - A derived value is withdrawn when one of its inputs is declared undefined, instead of
    staying in force. A static default takes its place again.
  - A `j:declare` that declares nothing is now reported where it stands. It used to crash at
    its `j:endDeclare` with "No declared settings found".
  - `tei:binary value="1"` was read as false. `tei:binary` now accepts every xsd:boolean
    form, and rejects a value that is not one.
  - A fraction `tei:numeric` (`1/2`) crashed; it now parses.
  - A `tei:f` with two values silently used the first; it is now an error.
- The schema now checks what the compiler relies on:
  - every `j:declare` is closed by a `j:endDeclare` that follows it as its sibling;
  - a `j:declare` holds only `tei:fs`, and no `tei:vAlt` or `tei:vNot`;
  - every `tei:fs` in a condition or declaration has a `@type` and at least one `tei:f`;
  - the note of a `j:conditional` is an instruction.

  The corpus already satisfies all of these.
- Calendar features that were computed wrongly or not at all (#237):
  - **Holidays never set.** Lag BaOmer and Tu BiShvat were never detected, because hdate
    names them `lag_bomer` and `tu_bshvat`. As a result, Birnbaum's tahanun and burial
    services lost their Lag BaOmer text. Pesah Sheni, Sigd, the fast of the firstborn, Purim
    Katan, Shushan Purim Katan and the three-day Purim were never computed; they are now
    worked out from the Hebrew date. `purim-meshulash` numbers its days `1`–`3`.
  - **Renamed feature.** `yom-yerusahalayim` is now spelled `yom-yerushalayim`.
  - **`minor-fast` included Tish'ah b'Av**, so Avinu Malkenu and the morning reading of
    Va-yehal were printed on it. It no longer does. Birnbaum's weekday Minhah Amidah now
    conditions Anenu, the priestly blessing and Sim Shalom on a minor fast *or* Tish'ah b'Av,
    since those are said at Minhah of Tish'ah b'Av.
  - **`regalim`** now includes Shemini Atzeret and Simhat Torah.
  - **`musaf`** is now true on Yom Kippur, Rosh Hodesh and Shemini Atzeret.
  - **`day-before-holiday` and `day-after-holiday`** were always false. They are now the eve
    of a festival and isru hag (the day after Pesah, Shavuot or Sukkot).
  - **Undefined settings.** A date declared undefined (`null`, `<tei:default/>`) crashed the
    compiler. An `is-israel` declared undefined, or given as the string `"false"`, counted as
    Israel. Now undefined is not known, and nothing is assumed. Where Israel and the diaspora
    could both apply, a feature on which they disagree is undefined, instead of defaulting to
    the diaspora.
  - **Israel's border.** Israel is now recognised by its time zone rather than a bounding box
    that took in Amman, Aqaba, Tyre and Quneitra.
  - **Tal u-matar outside Israel** began a day early. It now begins at Ma'ariv on 4 (or 5)
    December.
  - **Times of day.**
    - Before sunrise, `hebrew-time` gave the first daytime hour; it now counts the night that
      began at the previous sunset.
    - `part` is now a 1080th of the variable hour rather than of a clock hour.
    - `motzaei-shabbat` now lasts until dawn on Sunday, not civil midnight.
    - The Torah reading on Saturday night is now the coming week's.
  - **Omitting Vi-hi No'am.** For a Hebrew date that is itself Shabbat, the decision now looks
    at the week that follows it.
  - **Pirkei Avot.** The default `complete: false` was discarded whenever no date was given.
  - **Warning.** A Gregorian date with no location now warns that nothing is derived from it.
- Undecided conditional scopes keep both of their markers through compilation (#219). In a
  compiled Birnbaum, 652 of 1459 scopes had lost their `j:endConditional` and 12 their
  `j:conditional`. In the PDF, each of those opened a bracket or rule that never closed.
  There were four causes:
  - A segment with no words, pruned after a div is split around a transclusion, took any
    marker it held with it.
  - A range transcluded from the middle of a file picked up the markers and rubrics of scopes
    before its start.
  - A range that ended inside a scope never closed it.
  - Each level between a file's root and the range rewrote ids its children had already
    rewritten, so ids carried their path hash several times over.

  A range now carries the markers of exactly the scopes that overlap it. The compiler warns
  about any marker that still doesn't pair. A range that ends on a transclusion now ends
  there, instead of running on to the end of its file.

### Pinned sources

- `opensiddur-projects`: f52dbf981fb0ac5bd7d9b1b7b4b2da00d73e79e0
- `sourcetexts`: 7713ae87299e563fe0d1a6ba4c69ca0e1e734bfe

## [0.5.1] - 2026-10-05

### Fixed
- Release books build again on CI. `install-tex.sh` did not install `texlive-lang-arabic`, which
  provides `luabidi.sty`; polyglossia's Hebrew module loads it under LuaLaTeX, so every book
  with Hebrew stopped at the preamble and the v0.5.0 release went out without its PDFs.

### Pinned sources

- `opensiddur-projects`: cf50102c451a1823e88656c52f74131b5e180e9d
- `sourcetexts`: 5927629e34a555649f6c35e3e5b814be9e7205b2

## [0.5.0] - 2026-10-05

### Added
- Printed books at release (#153). Exporter settings files gain an optional `book:` key naming
  the root file they format, so the compiler needs only `-s`, and an optional `description:`.
  `opensiddur-projects/settings/<book>/<variant>.yaml` holds the books, several variants per
  book allowed (an annual and a triennial humash): `python -m opensiddur.exporter.books` builds
  them all, and when a release is published the new `release-books.yml` workflow starts one
  `release-book.yml` job per settings file, which builds that book and attaches it as
  `<book>-<variant>-<tag>.pdf`. A book that fails is not attached and its job goes red; the
  others are unaffected. opensiddur-projects pull requests now run `books --check`: each settings file is
  where it belongs, parses, matches the schema, names a project and file that exist, and has an
  installed font for every font chain it will be set with.

### Fixed
- Page breaks no longer strand a line or a heading in the PDF (#198). The last line of a
  paragraph no longer opens a page and its first line no longer closes one. A heading,
  together with its translated title, stays whole and on the same page as at least the first
  lines of what it heads. Each layout needed its own fix. In single-stream text, LaTeX's club
  and widow penalties of 150 were preferences, not rules, and nothing tied a heading's
  `\pstart` to the next. Under `pairs`, reledpar sets a column with every penalty zeroed, and a
  column's paragraphs and headings are all one `\pstart`, so the column's lines are now tagged
  and read back before each row is set. Under `pages`, reledpar ends each page itself by
  counting, so the same reading tells it to end a page early when the lines that must stay
  together would not fit.
- A rubric set on lines of its own is no longer left at the foot of a page with the text it
  introduces on the next. A rubric of up to five lines stays whole with that text, and a longer
  one keeps at least its last five lines with it. This also holds when the rubric ends its
  block, as "Reader:" and "Chanted on the eighth day of Sukkoth during Musaf" do in the
  Birnbaum compiles, and the text, or the heading over it, starts the next block. One case is
  not covered under `pages`: a rubric that ends its block while the facing page runs on further.
  reledpar then pads the rubric's page with blank lines until the facing page catches up, so
  the rubric is parted from its text by that padding anyway.

### Pinned sources

- `opensiddur-projects`: cf50102c451a1823e88656c52f74131b5e180e9d
- `sourcetexts`: 5927629e34a555649f6c35e3e5b814be9e7205b2

## [0.4.0] - 2026-10-02

### Added
- The English side of the Birnbaum siddur, from two new sources over the same scan
  (`opensiddur/importer/util/internet_archive.py`,
  `opensiddur/importer/birnbaum_siddur/{en_wikisource,internet_archive}.py`). The Hebrew Wikisource
  edition already downloaded is not a faithful reproduction of the 1949 printing — it renders
  Birnbaum's English rubrics into Hebrew of its own and omits the English-only front matter — and
  it holds none of the translation: its 408 English leaves are `{{iwpage|en}}` stubs transcluding
  en.wikisource, and its 405 Hebrew leaves carry English footnote commentary nothing had captured.
  The Internet Archive item and the Commons file Wikisource transcribes are provably the same scan
  (both report SHA-1 `4208e06b…` at 488,138,938 bytes), so the Archive's OCR of the whole book
  pairs with the transcription leaf by leaf for nothing: **IA leaf `n` is scan page `n + 1`**,
  checked against all 361 pages where both sources state a printed page number, with none
  disagreeing. Four whole-book derivatives (~1 MB) are fetched rather than 815 per-page files, and
  their search text is sliced into `ia/ocr/NNN.txt` using the Archive's byte-offset page index —
  on bytes, since the file holds 40,983 non-ASCII bytes and decoding first would shift every leaf
  after the first of them. English Wikisource supplies `en/`: 284 of 815 pages exist, of which 129
  are proofread or better and non-empty, so it is a quality overlay on the OCR rather than a
  replacement. Everything on disk is named by scan page, never by leaf, so `text/100.txt`,
  `en/text/100.txt` and `ia/ocr/100.txt` are one leaf and the off-by-one lives in one function.
  `ia/ocr/` on a Hebrew page is not prose: the OCR reads Hebrew as Latin gibberish and interleaves
  it with the real English footnotes, which the region-segmentation stage will separate.
- `pages.json`, the table that says what each of the Birnbaum siddur's 815 leaves is and where its
  text comes from (`opensiddur/importer/birnbaum_siddur/correspondence.py`), plus a `download.py`
  front door running all four stages in the order they depend on — the reconciliation reads all
  three layers off disk, so running the commands by hand in the wrong order yields a table
  describing a book that is no longer there. Each page records its IA leaf, printed page number
  and where that number came from, which side of the opening it is, its facsimile URL, its facing
  page, and its text source. Three things it works out rather than assumes. **Side** comes from
  the markers, never from parity: ten pages break the odd-English/even-Hebrew rule, in two
  contiguous runs that print Hebrew with no facing English at all, and a parity rule would
  mis-pair everything after each run — those 20 pages are reported as unpaired rather than
  wrongly paired. **The running header** is parsed by argument shape, not position: the printed
  page number sits in the first, second or third slot depending on the variant, and reading slot 0
  positionally loses 44 of the 405 pages that carry one. **The printed page number** prefers the
  human transcription over OCR, but checks the sequence for monotonicity and falls back to the
  Archive where a transcribed number goes backwards — which catches exactly one page in the book,
  scan 738, where the running header was copied from scan 722 and its `697` never updated to
  `713`. Both readings are kept and the correction is reported, and a number that cannot be
  repaired is left alone and flagged rather than invented; `--check` exits non-zero on those.
- The Archive stage now leaves its manifest and its 815 OCR files untouched when nothing changed,
  matching the Wikisource downloaders. Rewriting a manifest whose only difference is its own
  timestamp turns a run that fetched nothing into a diff, which teaches people to ignore diffs on
  exactly the file that records provenance. `pages.json` is held to the same rule.
- `internet_archive.py` reuses the Wikisource client's pacing and backoff rather than growing a
  second idea of politeness. archive.org's bot policy sets no numeric rate limit but requires a
  descriptive `User-Agent`, honouring `429` and `Retry-After`, exponential backoff, and preferring
  bulk endpoints; the existing client already does all of that, so the only addition is the model
  name the policy asks of AI-agent clients (`--agent-model`, `$OPENSIDDUR_AGENT_MODEL`), omitted
  entirely for a human-invoked run.
- A Wikisource downloader that follows Wikimedia's rules, and a Birnbaum siddur importer built on
  it (`opensiddur/importer/util/wikisource.py`, `opensiddur/importer/birnbaum_siddur/`). The JPS
  1917 downloader scrapes `action=raw` and an Atom history feed through `/w/index.php` at two
  requests per page, sends no `maxlag`, ignores `Retry-After`, and refetches the whole book every
  run. The new client reads the Action API instead: batched 50 titles per request, `maxlag=5`,
  backoff on 429 and replication lag, strictly serial as the unauthenticated concurrency limit of
  1 requires, and gzipped. The contact address in the `User-Agent` is now a `--contact-email`
  parameter (or `$OPENSIDDUR_CONTACT_EMAIL`) with no default, because the address baked into the
  old downloaders was `opensiddur@example.com`, a reserved domain that reaches nobody.
  `manifest.json` records each page's revision id, so a re-run probes revisions and rewrites only
  what changed — for the 815-page Birnbaum siddur that is ~17 requests and no file writes, against
  ~1,630 requests before. Downloads all 815 pages into `sourcetexts/sources/birnbaum_siddur/`
  as `text/NNN.txt` and `credits/NNN.txt`, matching the `jps1917` layout.
- The Birnbaum importer now also downloads the pages the scans transclude their text from. Those
  815 scan pages hold almost no text — median size 109 bytes — because 405 of them are mostly
  `{{#קטע:PAGE|SECTION}}` calls, the Hebrew localisation of `{{#lst:}}` (labeled section
  transclusion), with the text living in mainspace pages. The client gained generic support for
  that mechanism (`find_transclusions`, `find_sections`, `is_redirect`, `download_closure`),
  matching the localised parser-function and tag aliases rather than only the English spellings,
  which is what hid this to begin with. 324 subtree pages land under `source/`, transitively
  referenced pages outside it under `external/`, both mirroring the wiki's title hierarchy as
  directories; a new `structure.json` records which named sections each page defines and which it
  transcludes, including for the scan pages, since that is what ties printed pagination to
  liturgical text. Redirects are kept — 151 of the subtree pages are redirects carrying
  alternative names for a service.
- A third parallel layout, `typography.parallel.layout: interleaved`, for a measure too narrow to
  split into columns: each aligned block is followed by its translation in one column rather
  than set beside it (#112). `parallel.column_order` decides which text comes first, and the new
  `typography.parallel.interleaved` settings decide how the translation is set apart
  (`translation_size`, `translation_indent`, the `spacing` between a block and its translation)
  and whether its lines are numbered (`line_numbers: primary | both`). Headings, rubrics,
  bookmarks and the `-alt` running heads behave as in columns, with the text that comes first
  as the first column. The whole run is one reledmac numbered section, with the direction
  changing from one paragraph to the next; reledpar is not loaded.

### Fixed
- Honor exact registered URNs before stripping numeric subdivisions during reference-database checks. Canonical Mishnah references such as `tamid/7/4` no longer fail as unregistered.
- `ReferenceDatabase.get_references_to` dropped references in different files or projects that
  happened to sit at the same element path, such as the first note of two notes files targeting
  the same URN; only one of them reached the compiled output. It now treats references as the
  same only when project, file and path all match (#173).
- Hebrew reads the right way round in the table of contents. A contents entry is written once
  and read twice — hyperref builds a PDF outline string from it, and `\tableofcontents`
  typesets it on a page — and only the outline existed when it was first written, so the entry
  took the heading's own language and left Hebrew titles unwrapped. The contents page runs in
  the document class's direction, not the heading's, so every Hebrew line of it came out
  reversed. Each run now takes its own wrapper, as a running head already did.
- Contributor URNs are validated. Nothing checked them before: `specs/urn_registry/` had no
  contributor file and the reference validator looked only at `@target`/`@targetEnd`, so a
  misspelt identifier on `tei:name/@ref` was not a broken link but a different person, credited
  silently — the only signal was a warning at typeset time, after the credit had already been
  set. The shape is now enforced by Schematron (so an ordinary file validation catches it), the
  new `specs/urn_registry/contributor.jsonl` is the roster, and both
  `validate_urn_references` and `urn_registry --check` apply the rules in CI. `opensiddur.org`
  identifiers are ours, so they must be registered; wikisource usernames arrive from the wiki
  and are grammar-checked only. The malformed references fixed by hand below would now fail a
  build rather than waiting to be noticed.
- The author of a source is no longer credited as a contributor. Meir Halevi (Wolf) Heidenheim
  carried an `edt` "Edited and published by" `respStmt` on all 97 files of
  `heidenheim_haggadah_1822`, while also standing as `tei:author` in the project's source bibl.
  A `respStmt` credits whoever made the *digital* text, so this claimed he did work he did not do
  and, having no `@ref` to a contributor URN, made the LaTeX exporter warn once per file and list
  him under no namespace heading. He is removed from every `titleStmt` and stays in the
  bibliography, where a reader looking for who made the book will find him: the exporter gathers
  each referenced project's `index.xml`, so the printed Sources section is unchanged.
  `opensiddur/importer/feinstein_haggadah/heidenheim_haggadah_1822_header_stub.xml` no longer
  emits the credit, so re-running the importer will not put it back.
- Both haggadah header stubs wrote contributor references as `urn:x-opensiddur:opensiddur.org/…`,
  missing the `contributor:` type segment the URN form requires. The committed project XML has the
  correct shape, so re-running either importer would have regressed the references it writes and
  made the LaTeX exporter report each one as "not a contributor URN".
- The humash importer wrote the same malformed shape,
  `urn:x-opensiddur:opensiddur.org/efraim-feinstein`. As with the haggadah stubs, the projects had
  already been corrected and the generator had not, so a regeneration reintroduced it.
- `schema/JLPTEI-3.md` now says that a contributor namespace is a claim about the person rather
  than a default — `opensiddur.org/` names someone who contributed to Open Siddur — and that a
  source's translator or editor gets no contributor URN at all, belonging in the `tei:bibl`
  instead. Nothing said this, which is how a credit under an invented identifier passed review.
- Batched Action API queries are sent as POST. Fifty Hebrew subpage titles percent-encode past the
  URL length limit and the server answered `414 URI Too Long`, so batching was silently capped by
  URL length on any wiki whose titles are not short and Latin.
- Line numbers in a Hebrew text outside reledpar columns were printed over the first word of
  each line instead of in the margin. reledmac hangs the number off a line-width box built in
  the prevailing direction, so in right-to-left text its "left" edge was the right-hand one. The
  box now has a fixed left-to-right direction, and `line_numbers.margin` names the same margin
  for Hebrew lines as for English ones.
- Unnumbered lines put reledmac's per-page line-number restart early, so numbering began again
  partway down a page. reledmac counts an unnumbered line but wrote no page record for it; it
  now writes one for every line.
- A line break that ended its paragraph set an empty line, with a line number of its own, before
  the paragraph's end. Verse is encoded line by line and a source closes the last line of a
  paragraph with a `tei:lb` like every other, so a psalm aligned verse by verse carried a blank
  numbered row after every verse, in every layout. A break with nothing that prints after it
  before the paragraph ends is now dropped; a break before a rubric likewise, since the rubric
  breaks the line itself.
- A note on a whole division — which the compiler sets beside the division's heading rather than
  in any of its paragraphs — was set after the heading as a mark alone on a line of its own,
  and where the heading was hoisted above the columns, under a heading that had already been
  set. It is now set after the title of the heading it is about: in the heading itself, in the
  heading set across the page (given a numbered section of its own for the purpose), or, where
  a column suppresses its copy of the heading, on that column's placeholder row. A division of
  only a heading and rubrics, as the haggadah has, keeps its note this way too.
- The Birnbaum Minḥah commentary on **מנחה** targeted the Ashrei division instead of the service
  whose title it explains; it now targets `chol/minchah` (opensiddur-projects).
- The rule marking a conditional paragraph was sized to `\hsize` and ignored the paragraph's own
  indents, so in an indented paragraph (a list item, an interleaved translation) its box overran
  the right margin by the indent.
- The facing-pages layout, `typography.parallel.layout: pages`, now keeps a spread together
  (#113). A heading a parallel block opened with was hoisted out to span the page, as it is in
  columns, but `\Pages` cannot be interrupted and starts its spread on the next verso, so the
  heading was left alone on a page of its own, often with a blank page after it. Facing pages
  now hoist nothing: each page sets its own heading, and under `headings.from: combined` both
  pages do so even where the titles agree. The blank recto `\Pages` inserts to start a spread
  on a verso no longer carries a running head, and the space between aligned units is no longer
  halved, which was right only for `\Columns`. A verso's running head names its own text with
  `{section-title}`, a recto's with `{section-title-alt}`. A Hebrew page's line numbers were
  printed over the first word of their lines, because `\Pages` builds a Hebrew page's rows right
  to left and the outer margin was then each row's far end; they now sit in the outer margin.
- `typography.parallel.column_width` and `column_position` were accepted under the `pages` and
  `interleaved` layouts and did nothing; naming either outside `pairs` is now a settings error.
  The stylesheet's own default layout was `pages` while the settings model's is `pairs`; it is
  now `pairs` too.

### Changed
- The JPS 1917 downloader now reads the Action API through the shared client, like the Birnbaum
  importer does. It had been scraping `action=raw` plus an Atom history feed through
  `/w/index.php` — two uncached, unbatched requests per page, so ~2,300 for the book's 1,152
  pages, where 50 batched API requests do the same work — sending no `maxlag`, ignoring
  `Retry-After` in favour of a flat three-retry loop, and refetching every page on every run. It
  also identified itself with `opensiddur@example.com`, a reserved domain that reaches nobody and
  so fails Wikimedia's User-Agent policy; the address is now `--contact-email` or
  `$OPENSIDDUR_CONTACT_EMAIL`, with no default, and `--force` refetches regardless of the
  manifest. The page range is no longer hardcoded: `list_book_pages` reports what is actually
  transcribed, which also retires a stale `start_page = 443` left behind by a partial re-run. The
  `sourcetexts/sources/jps1917/` layout and its four-digit filenames are unchanged.
- The download loop the two Wikisource importers would otherwise duplicate now lives in
  `opensiddur/importer/util/wikisource_book.py`: the manifest, the zero-padded page naming, and
  the enumerate → probe revisions → fetch only what changed → write pass. `util/wikisource.py`
  stays free of filesystem knowledge; what remains in each importer is what is particular to its
  book, which for Birnbaum is its mainspace source tree and `structure.json`, and for JPS is
  nothing beyond the book's name and where its files go.
- Credits now name registered accounts only, and are written in sorted order rather than whatever
  order a `set` happened to yield. `prop=contributors` reports anonymous edits as an aggregate
  count rather than by address, so the five JPS credits files that listed a bare IP no longer do —
  a TEI `respStmt` wants people who can be identified. MediaWiki's temporary accounts
  (`~2026-44995-25`), which under IP masking stand in for logged-out editors, are excluded on the
  same reasoning, alongside bots. The old Atom feed was also capped at its most recent entries, so
  pages with long histories gain the names it never showed.
- The JPS TEI `sourceDesc` now reports the date the Wikisource pages were actually downloaded,
  read from the manifest, instead of a date written into the source once by hand and left to go
  stale. Conversions of a tree with no manifest keep reporting the old literal date.
- `RELEASE_PROCEDURE.md` now says to re-lock and push `uv.lock` after a release. The release script
  writes the new version into `pyproject.toml` but never re-locks, so `uv.lock` kept the previous
  version and the next `uv sync --all-groups` left a modified lockfile in the working tree — which
  then collides with the "must be clean" check the procedure opens with.
- `RELEASE_PROCEDURE.md` is now the only release documentation. Its pre-flight gains the two
  checks that until now lived only in `specs/RELEASING.md` — `uv run coverage report -m` and
  `uv build` — and `dist/`, where `uv build` writes, is gitignored so the build check does not
  leave the working tree dirty.

### Removed
- The unused LangGraph text-encoding agent (`opensiddur/importer/agent/`), along with the
  dependencies only it used (`langgraph`, `langgraph-supervisor`, `langchain`, `langchain-openai`,
  `langchain-community`, `diff-match-patch`) and those nothing used (`openai`, `chromadb`,
  `unstructured`, `markdown`, `pyppeteer`).
  `pyyaml` and `pypdf`, which the code imports but had only been installed through those
  dependencies, are now declared directly.
- `specs/RELEASING.md`, a v0.1.0-era release guide superseded by `RELEASE_PROCEDURE.md` and the
  release script. It described tagging and publishing by hand, which the script now does.

### Pinned sources

- `opensiddur-projects`: 73555a3feb879a0c374a400701b4f9416a22012f
- `sourcetexts`: 5927629e34a555649f6c35e3e5b814be9e7205b2

## [0.3.0] - 2026-08-21

### Added
- Sub-verse URNs. A URN reached no further than a whole verse, so a reading that begins or ends
  inside one could not be said: Emor's third-year haftarah is Nachum 2:2b–3a, the Thirteen
  Attributes open partway through Exodus 34:6, and kiddush opens on the last words of Genesis
  1:31. Two milestone units now divide a verse, each hanging its URN one path component below
  the verse's, so no URN grammar changes: `half-verse` (`…/1/31/a`, `…/1/31/b`), the accentual
  division at the etnachta, placed mechanically on every verse the accents divide; and
  `verse-part` (`…/34/6/adonai_adonai`), any other break at a word boundary, named by its
  transliterated incipit and declared in `opensiddur/common/subverse.py`. See JLPTEI-3.md,
  "Sub-verse scope", for what the two cover and what they deliberately do not.
- Ranges may state their end absolutely: an end beginning with `/` replaces the whole path below
  the work, so `…:nahum/2/2/b-/2/5` runs from a half-verse to the end of a whole one. The
  relative form always lands at the start's own depth and cannot express that.
- `validate_urn_references` reports references that resolve only after a division is dropped
  from the end of them, so that reading a whole verse where half was asked for is never silent.

### Fixed
- A range whose relative end was deeper than the start it replaced — `…:nahum/2/2-2/3/a` —
  silently built a URN with the scheme sliced off it, which then resolved to nothing. It is now
  rejected, with the absolute spelling named in the message.
- Parallel alignment joined on exact URN equality, so an edition that divided the text more
  finely than the one beside it put its subdivisions in rows facing empty cells. Rows are now
  formed at the divisions both sides carry.

### Pinned sources

- `opensiddur-projects`: 075863d9754578b4b46a221a4dfdc0c5c3c1b9ef
- `sourcetexts`: 9557244eacdd33d03906148a0bfc67600664dff6

## [0.2.0] - 2026-08-17

### Added
- Shared table of the 54 weekly parshiyot (`opensiddur/importer/util/parshiyot.py`), mapping any
  source's spelling of a parshah name to a canonical Hebrew name and a URN slug.
- The humash emits the triennial haftarot: 150 readings over 51 parshiyot, each a headed
  alternative to the annual haftarah of its week rather than an addition to it.
- `opensiddur:reading-cycle`, the feature structure by which a volume says which haftarot it
  carries: `annual`, and one binary per year of the triennial cycle, so that a volume may be
  for one Shabbat or for a whole three-year cycle. `opensiddur:torah-reading` gains
  `triennial-year`, the cycle year of the declared date.

### Fixed
- `readings.triennial_haftarot` was read but never called, and dropped the 36 readings hebcal
  records as a list of pieces. A piece lying inside one already listed is the verse the pairing
  with the parshah turns on, and is no longer taken for a continuation of the reading.
- `parse_hebcal_ref` no longer raises on a boundary stated inside a verse, such as the
  Nachum 2:2b-2:3a of Emor's third year.
- Miqra al pi ha-Masorah importer: the `{{מ:כפול}}` template, which carries a verse in both
  cantillations (ta'am elyon and ta'am tachton), was discarded by the stylesheet, emitting the
  Ten Commandments as empty verses in Exodus 20 and Deuteronomy 5. The two readings now become a
  `tei:choice` of `j:option`, each carrying a `corresp` URN by which a setting selects one, and
  the manuscript apparatus attached to the merged doubly-accented text is preserved.
- Miqra al pi ha-Masorah importer: a row whose text contained a parashah break lost both its
  text and its verse milestone, dropping 54 verses across the project — among them Exodus 20:13,
  Deuteronomy 5:17, and most of the Shirat haYam and Ha'azinu shirah.
- JPS 1917 importer: the 22 acrostic stanza headings of Psalm 119 are no longer emitted as
  `tei:milestone[@unit='parsha']`; they become `@unit='acrostic'` and carry no URN.
- JPS 1917 importer: parsha URNs are transliterated path segments
  (`…/ki_teitzei`) instead of raw Hebrew with literal spaces, and `@n` carries the canonical
  name (`לך־לך`, not `לךלך`).
- JPS 1917 importer: the opening parshah of each book of the Torah, which has no running head in
  the source, is now emitted. All 54 parshiyot are present.
- JPS 1917 importer: each generated file declares its own document URN instead of all 44 sharing
  `urn:x-opensiddur:text:bible:tanakh@jps1917`.

### Pinned sources

- `opensiddur-projects`: ba29479e194a3426f9aa7fd59eb9d526a85ddf5b
- `sourcetexts`: 2e59018fba559edc22affa47135d8f5c006e95c0

## [0.1.0] - 2026-05-26

Initial public release.

### Added
- JLPTEI v2 schema source (`schema/jlptei.odd.xml`) and build pipeline (`scripts/build-schema.sh`) producing RelaxNG output for validation.
- Import tooling for canonical sources:
  - WLC importer: `uv run python -m opensiddur.importer.wlc.wlc`
  - JPS 1917 MediaWiki importer: `uv run python -m opensiddur.importer.jps1917.convert_wikisource`
- Reference database sync for resolving `urn:x-opensiddur:` URIs to project files:
  - `uv run python -m opensiddur.exporter.refdb`
- Compilation and export pipeline:
  - Compiler (JLPTEI → compiled linear XML): `uv run python -m opensiddur.exporter.compiler`
  - TeX export (compiled XML → LuaLaTeX): `uv run python -m opensiddur.exporter.tex.latex`
  - PDF export (compiled XML → PDF): `uv run python -m opensiddur.exporter.pdf.pdf`

### Known limitations
- This is a pre-1.0 release; schemas, CLI flags, and module APIs may change quickly.
- PDF/TeX output requires an external TeX toolchain and may need environment-specific tuning.
