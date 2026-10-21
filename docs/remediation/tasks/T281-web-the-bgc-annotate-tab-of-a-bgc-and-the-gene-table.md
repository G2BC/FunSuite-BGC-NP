# T281 · Web: the BGC Annotate tab of a BGC and the gene table

**Status:** done (t281-web-bgc-annotate-tab, this commit; verified: `npm test` 1086 tests, 1068 pass, 0 fail, 18 skipped (base 1016 / 998 / 0 / 18), `npm run build`, ruff 0, `pytest -m "not integration"` 5038 passed, 80 deselected, snakefmt and the dry run unchanged; headless Chrome renders of the BGC page on three real trees (NC_007199.1 every default annotator, NC_007198.1 six annotators, NC_007199.1 with no annotator), base against branch, 1280 / 390 / 320 px, light and dark: no sideways scroll, no console error; real Tab / Shift+Tab / Enter over the new controls, 100 stops, each with a visible indicator, none under the header or off screen; seven untouched routes identical base against branch. Not verified: a whole genome (T350), Firefox and Safari, a screen reader; the step page and the gene evidence rows are cards T351 and T352)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2), phase 3 · effort L · depends on: T280, T261 · spec: `docs/bgc_annotate.md` (written by T262) §2, §5

**Order.** After T280.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **31 (D2)** per-gene evidence under `results/{sample}/bgc_annotate/` plus a summary block per gene and per BGC in the consolidated report (`models.py` → `bgc.ts` → `docs/data_dictionary.md`).
- **34 (D5)** no functional annotation is read from input files any more; every annotation is computed by the pipeline. Input files give identity and gene models only.
- **38** levels E1–E5; approved role list; scope = consolidated-BGC genes, no flanks; default tool list approved; `gene`/`product` kept as identity labels.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

T261 removed the gene-table columns that came from input files. The BGC page has no view of gene roles, levels, integrity or evidence. `AGENTS.md` frontend rules apply (light/dark, contrast, ≥ 11 px, three widths, no mock data in the running app).

## Task card

**T281 · Show roles, levels, integrity and evidence per gene, and the BGC summary** — L · spec `docs/bgc_annotate.md` (written by T262) §2, §5 —

Files: `web/src/components/annotation/` (new: gene role table, BGC summary card, evidence drawer), `web/src/components/inspector/GeneFeatureTable.tsx` (columns from the annotation), `web/src/components/visualizer/GenomicTrackCanvas.tsx` (colour by role), `web/src/App.tsx` (tab), `web/src/utils/annotationRecord.ts` (new pure helpers), `web/src/tests/annotationRecord.test.mjs`, `web/src/tests/frontendGuidelines.test.mjs`.

Do:
0. Every value shown comes from the report; a gene without annotation says why (step not run, out of scope), never a placeholder.
1. Evidence drawer lists rows with tool, version, method and level.
2. Render on two real samples at 1280, 390 and 320 px, light and dark; a report whose Step 2 ran no annotator shows the tab's not-computed state.

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: the tab and table show the annotation truthfully on real samples, a run without annotators shows the not-computed state, and the frontend checks pass.

Commit: `feat(web): show functional annotation roles, levels and evidence on the BGC page`

## Outcome

Built on `t280-annotation-exports-and-reader` (2769399, 2026-10-21).

- **One reader** (`web/src/utils/annotationRecord.ts`, pure): the only file that reads `GeneFeature.annotation`,
  `ConsolidatedBGC.annotation` and their fields (a `frontendGuidelines.test.mjs` scan with mutants, the T231 pattern). It hands
  the components views: `bgcAnnotation()` is `not_in_dataset` (no summary in the dataset), `no_annotator` (a summary whose
  `tools_run` is `[]`, the report's `no_annotator_run`: the tab's not-computed state) or `annotated`; `geneAnnotation()` adds
  `not_in_summary`; a value only one annotator sets (integrity, localization, TM count, the TF and TC families) is `not_run`
  (the annotator is not in `tools_run`) apart from `none`; `context_rows` absent from the dataset (card T350's option B) is
  told apart from `{}`; an integrity fraction is shown with its parts only when the genes on the page give it. Its words are
  the producer's, each checked against its file by `web/src/tests/annotationRecord.test.mjs`: `ROLE_WORDS` (= `reconcile.py`'s,
  the words of every gene summary), level names and definitions, role meanings and MIBiG categories, integrity `assessed`,
  flag `set_by`, ECO terms and annotators (`annotation_vocab.yaml`), protein class labels (the class map, 42 classes), policy
  titles (spec §6.2), integrity meanings and the "degraded" caution (spec §4.4). A term none of them knows is printed as
  recorded. The test also reads 16 real genes of 8 real BGC summaries (`annotationRecord.records.json`, from T280's merged dataset of
  NC_007199.1 and a real `--annotators ''` run of the same tree): a hand-written table of their views, and every gene's role
  words equal to the start of the summary reconciliation wrote for it; 33 mutants of the module are each caught.
- **The BGC page's first tab, "Step 2: BGC Annotate"** (`web/src/components/annotation/`): the summary card (genes per role and
  per level, tailoring profile by class label, TF and TCDB families, integrity and unknown fractions, the annotators that ran
  and those that did not), the gene role table (one row per gene: role chip, protein class, level badge, integrity,
  localization and TM segments, flags and conflicts) in a labelled scroll region, an "Evidence" drawer below it (the template
  summary as reconciliation wrote it, every decided value in the vocabulary's words, flags and conflicts with their policies,
  reasons, notes and evidence ids, the annotators that searched the gene, did not search it, or did not run on the cluster,
  and the gene's evidence ids with where their rows are), and the cluster's BGC-level rows grouped by annotator and feature
  type behind buttons, paged 25 at a time, each row with feature, annotator, tool and version, method, database, level hint,
  evidence class with its ECO id, score and position. The open gene is the page's one gene selection (T193). A key opens the
  drawer with the focus in it (a click event with `detail` 0, as the GCF drawer does, T215: revealing it with the focus left on
  the button scrolled the button off the top of the screen in the first keyboard run, 4 of 4 configurations); a pointer leaves
  the focus on the button and scrolls the drawer into view; Close gives the focus back to the button. No summary, or a run with
  no annotator, shows one "Not computed" note with the command and nothing else.
- **Decision taken: a gene's evidence rows are not in the dataset** (the server sends summaries; spec §2.5: no consumer reads
  the evidence tables). The drawer lists the gene's evidence ids and names `bgc_annotate/evidence/<annotator>.tsv`; rows the
  dataset holds (the BGC's `context_rows`) are shown in full. On NC_007199.1 no id of a gene, its flags or its conflicts is a
  BGC row (177 genes, 1 to 23 ids each), so the drawer resolves none in full: card **T352** (decision) asks whether to serve
  them. The summary's `nearest_captain` is not read (the T193 rule; the Mobilome tab shows it, and `context_ingest`'s
  `captain_proximity` row is among the BGC rows).
- **The gene table** gains "BGC Annotate Role" and "Level" (the old "Role" is now "BGC Mining Role"), a note when the cluster has
  no summary, and, in the gene panel, the gene's BGC Annotate role, level and summary with a button to its evidence on the tab.
  `GENE_IDENTITY_NOTE` says where each column comes from; the T261 scan was updated to the six columns.
- **The track** colours genes by BGC Annotate's role when the cluster has a summary of an annotator run (the default then;
  "Colour by" in the legend, two `aria-pressed` buttons, switches to the BGC Mining role), else says it is coloured by the BGC
  Mining role and why; `web/src/utils/geneColour.ts`, `ANNOTATION_ROLE_COLORS` (13 fills, each with the ink `readableTextColor`
  gives, at least 4.52:1, added to the T142 ink test and the T200 ring-fill set); the minimap, the gene popover, the arrow's
  accessible name, the legend and the export's legend follow the choice.
- **Measured** (headless Chrome 155, branch on port 8281 from the worktree, base on 8282 from a detached worktree of 2769399, both
  serving copies under `$SCRATCH/T281/results/`): the BGC page of NC_007199.1 BGC_007 and BGC_008 (every default annotator),
  NC_007198.1 BGC_001 (a real BGC Annotate run of six annotators on T260's BGC Mining tree: antismash_harvest, context_ingest,
  reference_homology, dbcan, merops, tcdb; 47 s, 3.8 GB) and NC_007199.1 with no annotator, at 1280 / 390 / 320 px, light and
  dark: the tab, the drawer, a group of BGC rows, the gene table with a gene selected and the track, 48 configurations base and
  branch, no sideways scroll (`scrollWidth` = `clientWidth`, `innerWidth` = the device width), no console error; the branch
  re-rendered on the final build. Keyboard (real `Input.dispatchKeyEvent`, light and dark, 1280 and 390 px): the tab by Enter,
  Tab into the table and to an Evidence button, Enter (focus in the drawer), Tab to Close, Enter (focus back on the button),
  Shift+Tab up five stops, a BGC-row group by Enter, the track's colour buttons: 100 stops, each `:focus-visible` with an
  indicator, none under the sticky header or off screen. Seven routes T281 does not touch (`#/bgc-mining`, `#/bgcs`,
  `#/chemical-structure`, `#/chemical-classification`, `#/gcf-network`, `#/pipeline`, `#/help`) at 1280 and 390 px, light and
  dark: the same text and 0 element boxes moved base against branch (28 route states).
- **Follow-up cards:** T351 (the step page `#/bgc-annotate`, which `docs/pipeline_five_steps.md` §3.8 gave to T281; outside this
  card's Files and Done-when), T352 (decision: a gene's evidence rows), T353 (`getGeneRoleColor` reads keywords of the input's
  `product` label, against decision 38; found here, not changed).
- **Not verified:** a whole genome (the dataset size is card T350's); Firefox and Safari; a screen reader (the semantics are
  pinned by tests); the SVG / PNG export of the track in the BGC Annotate colour mode was not opened as a file (its legend and
  reference instance read the same `colourOf`).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
