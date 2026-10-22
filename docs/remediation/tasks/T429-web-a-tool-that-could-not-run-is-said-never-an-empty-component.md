# T429 · Web: a tool that could not run is said in the web, never shown as an empty component

**Status:** done (branch `t429-web-a-tool-that-could-not-run-is-said`, <this commit>; scope: Chemical Classification and Bioactivity & Properties, the user's case; Chemical Structure, BGC Mining and BGC Annotate are T430, T431 and T432, todo, each with its inventory; `npm --prefix web test` 1468 tests / 1450 pass / 0 fail / 18 skipped (base 1398 / 1380), `npm --prefix web run build` green, `python -m pytest -m "not integration" -q` 5579 passed, `ruff check src workflow tests` 0; measured in headless Chrome 155 on real trees made by the real producers, base `origin/main` `521bf707` against the branch, 1280 / 390 / 320 px, light and dark; not run: Firefox, Safari, a real phone, a whole-genome dataset, a live ClassyFire outage (the server answering HTTP 500 was reproduced by the real client against a local stand-in, see the Outcome))

**Feature:** Five steps (web)

Web, phase 1 · effort L · depends on: nothing (built on `origin/main` `521bf707`, not on PR #325 / T368) · decision 52

## Why this card exists

The user ran a web job in which ClassyFire's server answered HTTP 500 (the record said: `ClassyFire: <SMILES>: no ClassyFire entity
for InChIKey ...; not submitted: query submission at http://classyfire.wishartlab.com is unavailable (... HTTP 500 ...)`) and saw
empty components in the web. Their instruction (2026-10-22, board decision 52), verbatim:

> ok. when a tool as classyfire is not able to run. This information must be shown in the web interface. do not show empty frontend components.

What they saw, found by rendering the base build on real trees: the **Chemical Classification page** said nothing about ClassyFire or
NP-Classifier at all and drew a card "BGC-MAC Deep Learning Distribution - 0 Clusters - No BGC-MAC attention predictions recorded for
this dataset." above a table whose BGC-MAC column read "-" in every row; a cluster's **Chemical Classification tab** drew a tree
card with two sub-cards each saying "not asked" or the error, a "Structural Scaffold Topology: Not computed" tile, a MIBiG tile, a
BGC-MAC card "probabilities not computed for this cluster" and a CHAMOIS card whose only content was "not requested"; the **Bioactivity
& Properties** tab drew six "N/A" tiles, a radar and a drug-likeness card that each said "Not computed", and the page a plot, a radar
and a column of "Not computed". None of them said which tool had not run, in a state word, with its recorded reason (BGC-MAC recorded
no per-record reason at all).

## Decided (decision 52, as the orchestrator worded it for this card)

1. For EVERY tool whose result the web shows (BGC Mining, BGC Annotate, Chemical Structure, Chemical Classification, Bioactivity &
   Properties), a page, card, tab, table cell, tree, chart or chip whose tool did not run, failed, was skipped or was withheld says
   so: the tool's name, a state word and the producer's recorded reason, in the record's own words (T125: nothing inferred, no guess,
   no default value).
2. No empty component: a component with nothing to show is never drawn empty (no empty card, a tree with no labels, a chart with no
   points, a table with only its header, an empty chip row); it is replaced by that note. A tool that gave no answer for every
   cluster is said ONCE at page level, with the reason; a row or cell carries a short state word that points at the page note. An
   opt-in tool the run did not request (CHAMOIS, Deep-PK, PARAS, CUPP) is not a failure: no component, at most one plain line.
3. Read every state through the existing one-reader helpers and extend them; where a producer records no reason, the note says the
   record gives none; change Python only for a small additive record field wired through `models.py` -> `bgc.ts` ->
   `docs/data_dictionary.md` -> `dataIngestion.test.mjs`.
4. No mock data in the running app; AGENTS.md and CLAUDE.md's frontend rules apply (dual theme, 4.5:1, 12.33 px, 24 px, 390 / 320 px,
   the focus ring pair, a correct `role`); a scan with mutants that fails a result component rendered with no data and no state note.
5. If the work outgrows one card, split by step into T430, T431, T432; do the Chemical Classification and Bioactivity & Properties
   pages first (the user's case) and commit what is finished.

## Inventory (method (a): every component that shows a tool's result, from the code of `origin/main`)

The Chemical Classification and Bioactivity & Properties rows were made in this card; the other three steps' inventories were read by
three read-only agents from the same code and are in the cards that will fix them (T430, T431, T432, with the verdict of each row,
the record fields no view reads and the states for which a producer records no reason).

### Chemical Classification and Bioactivity & Properties: what each component showed, and what it shows now

| Component (page or tab) | Tool | States the record can be in | Recorded field read | Base | Branch |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `DiscoveryPage` Chemical Classification: the page | all | per tool, over the sample | `metadata.<tool>_error`, `<tool>_http_status`, `metadata.withheld`, the values | no statement about ClassyFire, NP-Classifier or BGC-MAC; a CHAMOIS note box | `ToolStatesPanel`: one row per tool with its state word, the grouped recorded reasons and the clusters; opt-ins as one line |
| `DiscoveryPage` BGC-MAC column | BGC-MAC | answered, skipped, failed, no answer | `bgc_mac_prediction`, `bgc_mac_error` | "-" in every row when nothing scored | the column is drawn only when some cluster scored; a cell with none prints its state word and points at the page row |
| `BgcMacEnsembleChart` | BGC-MAC | as above | `bgc_mac_prediction` | card "0 Clusters" + "No BGC-MAC attention predictions recorded for this dataset." | not drawn when no cluster scored |
| `ChamoisSampleSummary` | CHAMOIS (opt-in) | not requested, failed, no answer, answered, older report | `metadata.chamois_requested`, `chamois_error` | a dashed note box on the page | gone: one plain line in the panel ("Not requested (opt-in): CHAMOIS ... To add it, ...") |
| `ChemotaxonomyTree` (tab) | ClassyFire, NP-Classifier | answered, failed (HTTP status), skipped, not asked (route / partial), no input, no answer | `classyfire_*`, `npclassifier_*`, `metadata.classyfire_error`, `npclassifier_error`, `withheld` | a card of two sub-cards that said "not asked" / the error, plus two tiles | drawn only for a service that answered; the others are in the tab's list |
| `BgcMacProbabilityBar` (tab) | BGC-MAC | as above | `bgc_mac_probabilities`, `bgc_mac_error` | card "probabilities not computed for this cluster" | not drawn without probabilities; a "Predicted Class: N/A" placeholder is gone |
| `ChamoisClassesCard` (tab) | CHAMOIS | as above | `chamois`, `chamois_error` | a card whose only content was the state (a `role="alert"` for a failure) | drawn only when CHAMOIS answered; "ran and called no class" stays as the one real note |
| Scaffold and MIBiG tiles (tab) | scaffold (no tool), MIBiG class of BGC Mining | value, no hit (reason), none | `scaffold_family`, `mibig_chemical_class`, `metadata.mibig_chemical_class_reason` | two tiles, "Not computed" and "no MIBiG hit" | `ClassificationFacts`: a tile only for a value; otherwise a row of the tab's list with the recorded reason |
| `BioactivityRadar` (tab) | bioactivity scores | not computed | `provenance.bioactivity_scores` | card with the note "Not computed: no bioactivity predictor is wired" | not drawn; the tab's list has the row |
| `PhysicochemicalMetrics` (tab) | PIKAChU, ADMET-AI | answered, failed, skipped, not asked, no input | `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `rotatable_bonds`, `metadata.molecular_weight_error`, `admet_ai_error`, `withheld` | six tiles, "N/A" for each missing value | a tile only for a value; no card when none |
| `LipinskiAuditCard` (tab) | ADMET-AI | as above | `qed`, `lipinski_violations`, `admet_ai_error` | card with a title and "Not computed"; rows "Not computed" | not drawn without a QED or a violation count; a rule row only for an input the record holds |
| `MechanismTargetChips` (tab) | predicted targets (no tool) | not computed | `predicted_targets` | `null` (silent) | `null`; the tab's list says the scores and targets are not computed |
| `DeepPkProfileCard` (tab) and `DeepPkSampleSummary` | Deep-PK (opt-in) | answered, not requested, failed, withheld, no input, no answer, older report | `deeppk`, `metadata.deeppk_requested`, `deeppk_error`, `withheld` | a card whose only content was the state; a note box on the page | drawn only when Deep-PK answered; one plain line otherwise (the privacy statement stays in the launcher) |
| `DiscoveryPage` Bioactivity & Properties: the page | PIKAChU, ADMET-AI, Deep-PK, bioactivity scores | per tool, over the sample | as above | a plot, a radar note and a column of "Not computed"; "Withheld" in five cells of each row | `ToolStatesPanel`; plot, radar and the Top Bioactivity column only when they have a value; one state word across the five value columns of a cluster that was not asked |
| `ChemicalSpaceScatter`, `GenomeBioactivityRadar` | PIKAChU + ADMET-AI QED; bioactivity scores | no point / no score | `molecular_weight`, `qed` | cards with a note | not drawn |
| A cluster with no record of the step | every tool | not run | the record is absent | tiles of dashes | "has no results for this sample" (page) and "Not run" per tool (tab); no table |

Not in this card (T430-T432; the Explorer's QED and Top Bioactivity columns and the Chemical Structure page's gallery tiles are
listed there because PR #325 edits the same files): BGC Mining, BGC Annotate and Chemical Structure components.

## Task

1. **The states, in one place.** `web/src/utils/toolStates.ts` (pure) reads a record's state per tool (`classificationToolState`,
   `bioactivityToolState`, `bgcToolStates`: Answered, Failed, Skipped, Not asked, No input, No answer, Not run, Not computed, Not
   requested) and a sample's per tool (`summarizeTool`, `summarizeStep`: counts, the distinct recorded reasons grouped, failures first,
   the by-design states folded; `stepNotRun`). It is built on `serviceReasons.ts`, which now reads EVERY `<tool>_error` /
   `<tool>_http_status` key (ClassyFire, NP-Classifier, BGC-MAC, CHAMOIS, PIKAChU, ADMET-AI, Deep-PK; `chamois.ts` and `deeppk.ts` read
   theirs through it), on `structureCompleteness.ts` (`metadata.withheld`) and on the producer's own `skipped (` wording.
2. **Two small additive record fields** (the only Python): `metadata.bgc_mac_error` (BGC-MAC is a BGC-level tool: the record had no
   reason for a BGC it did not classify; the report-level warnings are not in the dataset the web loads) and `metadata.admet_ai_error`
   for a skipped ADMET-AI, written on each record that would have reached it. Both wired `chemical_classification.py` /
   `bioactivity_properties.py` -> `models.py` -> `bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`, with tests.
3. **The pieces that say it** (`components/common/ToolStateNote.tsx`): `ToolStatesPanel` (the page's statement), `ToolStatesList` (a
   tab's one box), `ToolStateCell` (a cell's state word, `aria-describedby` the page row), `NotRequestedLine`, `ToolStateChip`.
4. **The pages and tabs** (`DiscoveryPage`, `ClassificationTab`, `BioactivityTab`, `ClassificationFacts`; the twelve registered result
   components start with a guard `if (...) return null;`): described in the inventory.
5. **The tests**: `toolStates.test.mjs` (33 tests over the real records of five situations in `toolStates.scenarios.json`, with 13
   mutants of the module), `resultStates.test.mjs` (33 tests: the first test of the frontend that renders the real components, with
   Vite's `ssrLoadModule` and `react-dom/server`, over every page and tab of the five situations; `htmlReader.mjs`
   `emptyComponents` is its detector, with its own mutants), and a source scan in `frontendGuidelines.test.mjs` (every registered result
   component has a guard, every tab lists the tools, the page says each step once, with 16 mutated sources; a new component in those
   folders must be registered). The 17 existing tests that pinned the old empty states were rewritten to pin the new behaviour.
6. **Real failure trees, method (b)**: below.
7. **Documentation**: `docs/chemical_classification.md` (the state table), `docs/bioactivity_properties.md`,
   `docs/data_dictionary.md`, CLAUDE.md's Frontend stack, the README, the Help page; T430, T431 and T432 written.

Verify:

```bash
cd /path/to/worktree
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite view <results root> --upload-dir <uploads> --host 127.0.0.1 --port 8429 --no-browser   # then open #/chemical-classification
```

Commit: `feat(web): say which Chemical Classification and Bioactivity tool could not run and draw no empty component`

## Outcome

**Scope.** The Chemical Classification and Bioactivity & Properties pages and tabs (the user's case) are done; BGC Mining, BGC Annotate and
Chemical Structure are T431, T432 and T430 (todo, each with its inventory, the producer fields no view reads and the states for which
a producer records no reason). BGC Annotate and the two Explorer columns of this step (QED, Top Bioactivity) are left to cards that run
after PR #325 (T368) because it edits the same files.

**Real failure trees (method (b)).** One sample (Af293 chromosome 6, `NC_007199.1`: 9 BGCs, 1 whose route is Assembled), a copy of
T368's five-step tree, then the real `funsuite chemical-classification` and `funsuite bioactivity-properties` (the branch's code,
NP-Classifier and ADMET-AI really run) with `--classyfire-cache-dir` set to a scratch directory:

| Tree | Made by | What it holds |
| :--- | :--- | :--- |
| `cfdown` | ClassyFire's mirror and origin = a local stand-in that answers an entity lookup 404 and a query submission 500 (what the user's server did), `--skip-bgc-mac` | the real client's record `ClassyFire gave no usable answer for query submission for GUSRNCDVNLCVEM-CENBSLRLSA-N after 1 attempt(s): HTTP 500 from ClassyFire ...` with `classyfire_http_status: 500`; NP-Classifier answered; BGC-MAC `skipped (--skip-bgc-mac)` |
| `cfok` | the same stand-in answering with a ChemOnt entity | ClassyFire answered |
| `skipall` | `--skip-bgc-mac --skip-npclassifier --skip-classyfire`, `--skip-admet-ai` | every tool skipped, with the producer's `skipped (...)` text on each record |
| `cfdown_macfail` | BGC-MAC not skipped and `consolidated/clusters` removed from the copy | the real BGC-MAC failure per BGC (`no region GenBank file located by its coordinates ...`), now in `bgc_mac_error` |
| `mac` | T258's real tree (BGC-MAC run for 6 of 9 BGCs) | a report written before `bgc_mac_error`: 3 BGCs with no BGC-MAC prediction and no reason |
| `notrun` | the sample with no Chemical Classification or Bioactivity & Properties report | the two steps' records absent |
| `normal` | T368's tree as it was | NP-Classifier, ADMET-AI answered; ClassyFire and BGC-MAC skipped |

The one limit: ClassyFire's real server was not asked (it is the failing service), so the HTTP 500 is the real client's answer to a local
server that returns it. A second SMILES in the same run would have produced the other message the user quoted (`no ClassyFire entity ...;
not submitted: query submission at ... is unavailable`); this sample has one structure, and the Python test of that message
(`tests/test_chemical_classification.py`, `TestPerBgcServiceReasons`) pins it.

**Measured (method (c)), headless Chrome 155, the base `origin/main` `521bf707` against the branch, served on separate ports.** 210 page
states per side: `cfdown` on every route (19: the five step pages, Explorer, GCF network and three tabs of four BGCs) x 1280 / 390 /
320 px x light and dark (114), and the six other trees on eight routes at 1280 px, light and dark (96). Findings are the in-page probe's
(`$SCRATCH/T429/measure.mjs`: an empty list or table body, a table with only its header, an empty row of chips, a card with only its title
or only a placeholder, and the sentences of the components this card replaced):

| | Base | Branch |
| :--- | :--- | :--- |
| empty-component findings | 202 on 150 of 210 page states | 24 on 24 (all on the Chemical Structure page and tab: the "N/A" BGC-MAP tile, T430) |
| in the two steps | `No BGC-MAC attention predictions recorded` 16, `probabilities not computed for this cluster` 66, `N/A` 68 (of which 24 on the Chemical Structure page and tab) and the `Ideal: ... N/A` tiles 44, `No Chemical Classification Available` 8 | 0 |
| the failed or skipped tool named with its reason (checks over the pages and tabs listed in the table above) | 50 of 136 checks | 136 of 136 |
| sideways page scroll (`scrollWidth > clientWidth`) | 0 | 0 |
| text of the new components under 12.3 px, or under 4.5:1 against its composited background | not applicable | 0 of 210 states (light and dark, 1280 / 390 / 320 px on `cfdown`) |

The normal tree renders as before except where a component was empty (the base's empty components are the findings above; the cards
that held a value are unchanged, checked with the same probe and by eye on the screenshots). Keyboard: Tab reaches each disclosure
(`summary`, a 26 px high `w-fit` target, the cyan-700 two-pixel ring, not under the sticky header) and Enter opens it (real key events
through CDP); light and dark screenshots of the pages and tabs at 1280 / 390 / 320 px were read.

**Verified.** `npm --prefix web test`: 1468 tests, 1450 pass, 0 fail, 18 skipped (the base `origin/main`: 1398 / 1380 / 0 / 18; this card
adds `toolStates.test.mjs` 33, `resultStates.test.mjs` 33 and a 4-test block, and rewrites the 17 tests that pinned the old empty
states). `npm --prefix web run build` green. `python -m pytest -m "not integration" -q`: 5579 passed, 0 failed, 0 skipped. `ruff check src
workflow tests`: 0. Not run: `snakemake -n` and `snakefmt` (no workflow file changed).

**Changed contract.** `metadata.bgc_mac_error` and `metadata.admet_ai_error` (additive; a report from before them loads and the web says
the record gives no reason). The two TSV files and every other field are byte-identical. `chemical_classification.py` /
`bioactivity_properties.py` write them on the CLI, Snakemake and web paths alike (one code path).

**Merge with T368 (PR #325).** Files this branch changes that T368 also changes: `web/src/pages/DiscoveryPage.tsx` (the real conflict:
T368 adds a `<th>BGC Annotate</th>` and a `<BgcAnnotateCell bgc={b} />` cell to both tables, and here both tables are re-indented one level
inside `!classificationNotRun &&` / `!bioactivityNotRun &&`: re-apply those two insertions per table, nothing else), `web/src/pages/HelpPage.tsx`
(adjacent list items), `web/src/tests/frontendGuidelines.test.mjs` and `dataIngestion.test.mjs` (appended blocks and edited sentences),
`web/src/types/bgc.ts` and `src/funsuite_bgc_np/consolidation/models.py` (a comment and a docstring), `docs/data_dictionary.md`,
`README.md`, `CLAUDE.md`. `BgcDataGrid.tsx`, `BgcAnnotateCell` and the annotation components are not touched.

**What stays unverified.** Firefox, Safari, a real phone; a whole-genome sample (the tree has 9 BGCs, so the page's many-reasons
disclosure was exercised on 3 reasons per tool and, with 13 mutants and a unit test, on more); a live ClassyFire outage; BGC-MAC
and CHAMOIS run for real in this card (BGC-MAC's answered state comes from T258's real tree, CHAMOIS `failed` / `no answer` from unit tests
of the existing helper); the web job itself (a job whose Chemical Classification step failed outright shows no report: the page then says
the step has no results, which `notrun` covers).

**Found and not done.** (1) The Progress page's ClassyFire card says `failed` with a count and the hosts, not the recorded message (the
message is in the log): a one-line change in `_report_classyfire_status`, left because it is a Progress change. (2) The web job's
Bioactivity & Properties step stops when Deep-PK is unreachable (`DeepPKError` stops the step), so a results tree has no Bioactivity &
Properties report then and the page says the step has no results without the reason; the reason is in the job and its log only. (3) The
Explorer's QED and Top Bioactivity columns (T431) and the Chemical Structure page's tiles (T430) still read "N/A" / "Not computed".
(4) `ToolStateCell`'s `aria-describedby` points at a row of the page's panel; on a page without a panel (the Explorer) a cell needs the
`title` pattern of `WithheldValue`: decide in T431.

**Decision needed from the user.** None. (A recommendation: merge T368 first, then rebase this branch; DiscoveryPage's two insertions are
mechanical.)
