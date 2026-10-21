# T259 · Consolidation: read antiSMASH CASSIS subregions as boundary evidence

**Status:** done (t259-consolidation-reads-antismash-cassis-subregions, this commit; every prediction of antiSMASH's CASSIS module becomes `CassisBoundaryEvidence` (`upstream:antismash-cassis@8.0.4`, anchor locus tag, border genes, 1-based span, kept-in-region flag) on the consolidated BGC, in one list with the `cassis.pl` clusters (`upstream:cassis@<commit>`); contract in models.py, bgc.ts, data dictionary §2.A, dataIngestion test; trimmed real fixture `tests/fixtures/antismash_cassis/` (174 KB, T258's `full` run of NC_007199.1); base against branch on that run: same 9 BGCs, spans, genes, tools, tiers and TSV/GFF3/GBK exports, 11 predictions recorded (10 kept, 1 dropped by antiSMASH's containment filter), with `cassis.pl` beside them both AFUA_6G09660 predictions listed; unit 4237 passed, web 994 passed; unverified: a Snakemake and a web job end to end, other genomes, no page shows the list yet (T318))

**Feature:** Step 1: one run per tool

Step 1: one run per tool, phase 2 · effort M · depends on: T258 · spec: `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35

**Order.** After T258; before T260.

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec named above and the files listed under **Files**.

## Decided (the user, 2026-10-19)

- **35 (D6)** antiSMASH runs all 13 analysis toggles of 8.0.4 with `--hmmdetection-strictness relaxed` (old profiles stay selectable); CASSIS runs once per anchor gene (antiSMASH `--cassis` for antiSMASH core genes, `cassis.pl` only for other anchors; standalone CASSIS opt-in); SMIPS runs once; one MEME Suite (4.11.2).

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, the spec this card names (only the sections it cites) and the files listed under **Files**. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080. A card lists about ten files; if the work grows beyond that, stop, split the remainder into a new card under `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; no downloads or configuration at run time (`funsuite setup` does all of it, `AGENTS.md` Mandatory Rule); a missing binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries `method: upstream:<tool>@<version>`, any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and results trees and web jobs written before decision 30 need not load (the user, 2026-10-19); a reader that meets one stops with a message saying it predates the five-step layout and must be re-run; a new tool is wired in the CLI, Snakemake (adapter and `ToolAdapterFactory`), the web runner, `setup_tools.py` (a `SetupStep`, a `TOOL_ENVS` entry, `KNOWN_TOOLS`) and the package `ToolRegistry`; every asset path goes through `tool_assets.tool_asset_root` (decision 23); `ruff check src workflow tests` stays at 0 findings; the running frontend never shows mock data.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-19, base `f1f9320`)

With `--cassis`, antiSMASH adds CASSIS subregions to its regions (`antismash/detection/cassis/__init__.py`: `CassisResults.subregions`), which can widen region borders. The consolidation parser `consolidation/parsers/antismash.py` reads regions and protoclusters today; it has never seen a CASSIS subregion. The standalone CASSIS parser writes `cassis_boundaries` and a `CASSIS` evidence record (T33).

## Task card

**T259 · Parse antiSMASH CASSIS subregions into the consolidated BGC's boundary evidence** — M · spec `docs/bgc_mining.md` (was `docs/step_01_bgc_mining.md`) and decisions 32, 34, 35 —

Files: `src/funsuite_bgc_np/consolidation/parsers/antismash.py`, `src/funsuite_bgc_np/consolidation/models.py` (boundary evidence with `method: upstream:antismash-cassis@8.0.4`, the anchor locus tag), `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_consolidation.py`, a trimmed real fixture under `tests/fixtures/` (≤ 200 KB, its README naming the command).

Do:
0. Check T258 merged; produce a real full-profile antiSMASH output with at least one CASSIS subregion (record the genome and anchor).
1. Read how the JSON and the region GenBank carry the subregion (feature type, qualifiers, the anchor) before writing a parser line.
2. Each subregion becomes boundary evidence on the consolidated BGC it overlaps, with the anchor's locus tag; the same shape as the standalone CASSIS record so later steps read one kind of evidence with two `method`s.
3. Reports written before this card need not load (the user, 2026-10-19).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
python -m pytest tests/test_consolidation.py -q -k cassis
```

Done when: every antiSMASH CASSIS subregion appears as boundary evidence with its anchor and method, the contract is changed in its four places. Reports written before this card need not load (the user, 2026-10-19).

Commit: `feat(consolidation): read antiSMASH CASSIS subregions as boundary evidence`

## Outcome

**Step 0.** T258 (`3d31f7a`) is the commit below this branch (`git merge-base --is-ancestor`, decision 39). The real
`full`-profile antiSMASH output is T258's run of Af293 chromosome 6 (`NC_007199.1`, antiSMASH 8.0.4, MEME 4.11.2;
`$SCRATCH/T258/regress/branch/results/NC_007199.1/antismash`, read-only): 11 CASSIS predictions, anchors in the table of
`tests/fixtures/antismash_cassis/README.md`. antiSMASH was not re-run.

**Step 1, how antiSMASH carries a subregion (observed, not assumed).**
- JSON: `records[].modules["antismash.detection.cassis"].subregions` is every prediction CASSIS made
  (`CassisResults.to_json`, `antismash/detection/cassis/__init__.py` of the installed 8.0.4), each `feature_to_json` of a
  `SubRegion`: `location` `"[<75193:>124652](+)"` (0-based start, end exclusive, `<` / `>` from partial gene features),
  `type` `subregion`, one-element-list qualifiers `aStool` (`cassis`), `label` (the anchor), `gene_left` /
  `gene_right`, `genes`, `promoters`, `abundance(_left|_right)`, `motif_left|right`, `motif_score(_left|_right)`,
  `promoter_left|right`, `contig_edge`, `note` ("best prediction (most abundant) ..." for the first,
  "alternative prediction (n) ..." for the others, `create_subregions`) and `subregion_number` only on the predictions
  antiSMASH added to its record. `records[].areas[].subregions` is `[{start, end, label, tool}]` after
  `filter_subregions`, which drops a prediction lying wholly inside a larger one **for the same anchor** (10 of 11 here).
- Region GenBank: the same kept predictions as `subregion` features with the same qualifiers, located on the region
  record (`<1..87569` in region 4; `subregion_number` renumbered per region), and the region's own start fuzzy in the
  structured comment (`Orig. start :: <2273972`).

**Which list and why.** The parser reads the **module** list: it is the complete output (11 predictions with every
qualifier), while `areas[].subregions` is a filtered view with start, end and anchor only. Reading the areas would have
lost the eleventh prediction, which is the *best* (most abundant) prediction for `AFUA_6G03480` (748,327-753,617, one
gene), dropped by antiSMASH because its alternative prediction (748,327-761,190) contains it, and every border gene and
score. Each module prediction is tied to the area whose span it overlaps (it contains its anchor, a core gene of that
region, and antiSMASH grows a region over each subregion that overlaps it); `in_antismash_region` is `true` exactly when
that area lists it (and equals "carries `subregion_number`", tested). The coordinates are converted once, in
`_CassisPrediction.evidence` (start + 1, end unchanged). With no readable JSON, the region GenBanks' `subregion`
features are read instead (shifted by `Orig. start`), which hold only the kept ones, and a note says so.

**What changed.**
- `consolidation/models.py`: `CassisBoundaryEvidence` (`anchor`, `start`, `end`, `first_gene`, `last_gene`, `method`,
  `source_tool`, `source_id`, `in_antismash_region`, `metadata`; `extra="forbid"`; `method` must be
  `upstream:antismash-cassis@<version>` or `upstream:cassis@<commit>`; start <= end), `ANTISMASH_CASSIS_TOOL`,
  `CASSIS_PL_TOOL`, `CASSIS_BOUNDARY_TOOLS`; `ConsolidatedBGC.cassis_boundary_evidence` (list, default `[]`).
  `cassis_boundaries` keeps its T33 meaning (the first `cassis.pl` span); antiSMASH's CASSIS is never copied into it.
- `parsers/antismash.py`: `CASSIS_MODULE`, the location regex, `_cassis_prediction`, `_cassis_by_area` (JSON path),
  `_region_cassis` (GenBank fallback) and run notes for a prediction it cannot read or tie to one region and for an area
  entry the module lacks (never dropped silently, T149); **bug fixed on the way:** `_region_span` read a fuzzy
  `Orig. start :: <2273972` as unreadable and placed a CASSIS-widened region at `1..Orig. end` on the GenBank-only route
  (region 4 of this run: 1-2,410,042 instead of 2,273,973-2,410,042); the `<` / `>` marker is now stripped.
- `parsers/cassis.py`: each `cassis.pl` cluster also carries one `CassisBoundaryEvidence` (`upstream:cassis@<commit>`,
  promoter numbers and border motifs in `metadata`), the "same shape" step 2 asks for. `parsers/base.py`:
  `RawBGC.cassis_boundary_evidence` (not part of `to_evidence()`). `merger.py`: the list of the component's
  records, sorted by start, end, anchor, method, source id; it adds no tool and moves no border.
- Contract: `web/src/types/bgc.ts` (`CassisBoundaryEvidence`, `ConsolidatedBGC.cassis_boundary_evidence?`),
  `docs/data_dictionary.md` (§0 method list, §2 rows, new §2.A), `web/src/tests/dataIngestion.test.mjs` (T259 test:
  field parity in the three places, the two tool names, the `source_tool` union, the dictionary rows).
- Tests (`tests/test_consolidation.py`, `TestAntiSMASHCassisSubregions`, 20 cases + the cassis.pl merger test
  extended): the 11 predictions per region with spans, border genes and kept flags; the conversion and the qualifiers
  kept; kept = the area's list = numbered; no CASSIS in the `--minimal` fixture gives `[]`; the GenBank route gives the
  10 kept with the same spans plus its note; the fuzzy `Orig. start`; the merger (no tool added, spans unchanged, sorted
  list); both implementations for `AFUA_6G09660` listed side by side with `cassis_boundaries` the `cassis.pl` span and a
  JSON round trip; four unusable predictions and an unknown area entry named in the notes; the model's refusals.
  Four mutants of the parser (no fuzzy-marker strip, no +1, every prediction "kept", a GenBank offset off by one) and
  two of the contract (a TS field dropped, a dictionary row renamed) each fail the new tests.
- Fixture `tests/fixtures/antismash_cassis/` (174 KB: the run JSON cut to `version`, `areas`, the CASSIS module without
  its 955 promoter sequences and the KnownClusterBlast top hits; the six region GenBanks without translations,
  sequence and non-region features, every kept line byte-identical; the parser reads the same CDS, cores, domains,
  subregions and spans from them as from the originals, checked), its README with the command, and the index row in
  `tests/fixtures/README.md`.
- Docs: `docs/bgc_mining.md` (§2.1 "Reading antiSMASH 8 output": the CASSIS paragraph, the measurement, the fuzzy
  start; the notes table; §4.1; the CASSIS roster row), `README.md` (`--cassis` and the `cassis.pl` parser paragraph),
  `config/README.md`, the CASSIS comment of `config/config.yaml`, `CLAUDE.md` (the dataIngestion entity list).

**Base against branch, measured (2026-10-20).** T258's `full` tree of `NC_007199.1` (antiSMASH, f-BGM, FunBGCeX,
icsbgc outputs) copied twice, once alone and once with the `cassis.pl` run of `tests/fixtures/cassis` (anchor
`AFUA_6G09660`) as `cassis/`; `funsuite consolidate <copy> --assembly <NC_007199.1.gbk> --skip-mibig-blast
--skip-bigscape --cpus 2`, with a `git archive` of the base (`3d31f7a`) and with this branch on `PYTHONPATH`.
- BGC spans, genes, tools, tiers: identical in both variants. Without `cassis.pl`: 9 BGCs, 0 High / 6 Medium / 3 Low;
  with it: 9 BGCs, 1 High / 5 Medium / 3 Low (the `CASSIS` tool prediction raises `BGC_007` as before this card).
  The JSON reports are equal key for key once the new list is removed; the TSV, GFF3 and both GenBank exports are
  byte-identical (the exports do not carry the list).
- Boundary evidence (new): `BGC_001` 1 (`AFUA_6G00460`), `BGC_003` 2 (`AFUA_6G03480`: the dropped best prediction and
  its kept container), `BGC_006` 1 (`AFUA_6G08560`), `BGC_007` 3 (`AFUA_6G09610`, `AFUA_6G09660`, `AFUA_6G09770`),
  `BGC_008` 2 (`AFUA_6G12050`, `AFUA_6G12080`, same span), `BGC_009` 2 (`AFUA_6G13930`, `AFUA_6G13950`), the three
  FunBGCeX-only BGCs none: 11 records, 10 `in_antismash_region: true`. Each lies inside its antiSMASH region.
- With `cassis.pl`: `BGC_007` lists 4, `AFUA_6G09660` twice: antiSMASH `AFUA_6G09560`-`AFUA_6G09710`
  (2,327,495-2,367,679) and `cassis.pl` `AFUA_6G09630`-`AFUA_6G09785` (2,346,513-2,406,212, also `cassis_boundaries`).
- Tool support: no tool is added for antiSMASH's CASSIS (its predictions come with the antiSMASH region, which already
  spans the kept ones), so no tier changes.
- `funsuite view` on the branch run served the list through `GET /api/results` (`BGC_007`: 4 records); no page reads
  it (T318).

**For T260 (the choice between the two implementations).** The evidence model chooses nothing: it lists every
prediction of both implementations with its `method`, `anchor`, borders and (antiSMASH) whether antiSMASH kept it, and
`cassis_boundaries` stays the `cassis.pl` span as before. The anchors antiSMASH seeded are the `anchor`s of the
`upstream:antismash-cassis@...` records of a run (every antiSMASH core gene that CASSIS predicted for; an anchor whose
CASSIS run predicted nothing leaves no record, so T260 should read antiSMASH's core genes, not this list, to know which
anchors antiSMASH seeded). Which prediction wins when both exist (`AFUA_6G09660` here) is T260's policy, left open.

**Verify.** `ruff check src workflow tests`: all checks passed. `python -m pytest -m "not integration" -q`: 4237
passed, 64 deselected (base collects 4217; no failure). `python -m pytest tests/test_consolidation.py -q -k cassis`:
34 passed. `uvx snakefmt==2.0.3 --check workflow Snakefile`: 8 files unchanged. `snakemake -n --configfile
.tests/integration/config/config.yaml`: dry run passes (13 jobs). `npm --prefix web test`: 1012 tests, 994 passed,
18 skipped, 0 failed. `npm --prefix web run build`: built (`tsc` clean). Not rendered in Chrome: no component reads the
new field (only `types/bgc.ts` and the test name it), so no page changes.

**Not verified.** A Snakemake run and a web job end to end with the `full` profile (they call the same parser through
`funsuite consolidate` / `consolidate_sample`); other genomes (only `NC_007199.1` has a `full` run on this host); the
exports (TSV, GFF3, GenBank) do not carry the list, by scope; no page shows it (follow-up card T318).

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of the card's spec that the work touched, with what was found.
