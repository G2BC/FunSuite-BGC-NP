# T370 · Annotation: no antiSMASH TFBS rows (every model of antiSMASH 8.0.4's TFBS finder is bacterial)

**Status:** done (t370-no-antismash-tfbs-rows, this commit; every PWM of the installed antiSMASH 8.0.4 read and bacterial (50 of 50); `antismash_harvest` counts the TFBS hits and writes no row; `antismash_tfbs` retired in vocabulary 1.3.0, kept readable; live A/B on a copy of T280's NC_007199.1 tree: the 209 TFBS rows go, 177 of 177 genes unchanged; pytest 5047 passed, ruff 0, web 1068 pass 0 fail, build ok, headless-Chrome render of the BGC Annotate tab; the profile question is decision card T379)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: none (`origin/main`) · spec: decision 42 (C234), decision 35 (antiSMASH's 13
analysis toggles), `docs/bgc_annotate.md` §4.1 (the feature type), §5 and §6.2 (P15), §7 and §11 (the antiSMASH harvest),
`docs/data_dictionary.md` §8

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the decisions and
sections named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked the user to confirm, as built (T267, PR #234): "antiSMASH TFBS hits are BGC-level E5 rows.
Every antiSMASH 8.0.4 TFBS model is bacterial; a hit never sets a role." The user chose **"Change it"**, with the note:

> "remove TFBS hits, is bacterial."

As built (`origin/main` `5769ba7`): `antismash_harvest` reads the `antismash.modules.tfbs_finder` module (antiSMASH's `--tfbs`)
in `_tfbs` (`bgc_annotate/antismash_harvest.py`) and writes each binding-site hit of a region as a BGC row, feature type
`antismash_tfbs`, level hint E5; `bgc_annotate/antismash_module_map.yaml` gives the reason ("antiSMASH 8.0.4's TFBS finder holds
50 position weight matrices (modules/tfbs_finder/data/PWMs.json), every one of a bacterial regulator"), and reconciliation never
lets the rows inform a level or a role (`resources/annotation_policies.yaml`: `never_informs_level`, the P15 cap). On Af293
chromosome 6 they are 209 of the 1,097 BGC-level rows (`context_rows`; T350's measurement).

## Task card

Files: `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (the `antismash.modules.tfbs_finder` entry),
`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` (`_tfbs`, `HARVEST_VERSION`), `src/funsuite_bgc_np/annotation_vocab.yaml`
(`antismash_tfbs`), `src/funsuite_bgc_np/resources/annotation_policies.yaml` (the entries that name `antismash_tfbs`),
`src/funsuite_bgc_np/bgc_annotate/reconcile.py` (its docstring), `web/src/utils/annotationRecord.ts` (the E5 sentence names
TFBS), `web/src/components/annotation/BgcEvidenceRows.tsx` (its comment), `tests/test_annotation_antismash_harvest.py` and its
fixture `tests/fixtures/annotation/antismash_harvest/`, `docs/bgc_annotate.md`, `docs/data_dictionary.md`.

Do:
1. The harvest writes no `antismash_tfbs` row. The map's rule is "Nothing is dropped": give the module a status that says it is
   read and not ingested, with the reason (bacterial PWMs), and count its hits in the harvest summary, so the report says how
   many TFBS hits were left out and why. Raise `HARVEST_VERSION` (it is in the cache key) so cached runs are made again.
2. Retire or keep the vocabulary term `antismash_tfbs`. Retiring it is a contract change (`annotation_vocab.yaml` and its
   version, spec §4 and §5, `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`,
   `web/src/tests/dataIngestion.test.mjs` and `tests/test_annotation_contract.py` together), and the policy entries that name it
   go with it. Say which in the Outcome.
3. **A separate choice, not made by this card:** whether the default antiSMASH profile `full` keeps running `--tfbs`
   (`mining.ANTISMASH_ANALYSIS_TOGGLES`). Decision 35 runs all 13 toggles; dropping `--tfbs` would amend it and change BGC
   Mining's antiSMASH run (its JSON and HTML lose the TFBS results antiSMASH shows), so it is the user's. Write it as a decision
   card, with antiSMASH's run time measured with and without `--tfbs` on `NC_007199.1`, and leave the profile as it is.
4. Measure on the T279 / T281 tree of `NC_007199.1` (every annotator from the cache but `antismash_harvest`), base against
   branch: the rows (209 BGC rows fewer expected), no gene's role, level or class changed (TFBS rows inform none), and the
   merged dataset's size.

Verify:

```bash
python -m pytest tests/test_annotation_antismash_harvest.py tests/test_annotation_contract.py tests/test_annotation_reconcile.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
```

Commit: `fix(annotation): leave antiSMASH's bacterial TFBS hits out of BGC Annotate`

## Outcome

**Verified first: every TFBS model of the installed antiSMASH 8.0.4 is bacterial.** Read in the `funsuite-antismash` env
(`antismash/main.py` `__version__ = "8.0.4"`): the module `antismash/modules/tfbs_finder/` reads one matrix file,
`data/PWMs.json` (`PWM_PATH` in `tfbs_finder.py`, sha256 `ceb96f4a…f529d`; `load_matrices` reads every entry of it), and
`run_on_record` calls `run_tfbs_finder(record, options.tfbs_pvalue, options.tfbs_range)` with that default path: no taxon, and
`--tfbs` takes no other matrix file (its only options are `--tfbs-pvalue` and `--tfbs-range`). The file holds 50 matrices
with 24 `species` strings, all bacteria: Streptomyces coelicolor 16, Escherichia coli K-12 MG1655 6, Pseudomonas putida 3,
Mycobacterium tuberculosis, Caulobacter crescentus, Geobacter sulfurreducens, Pseudomonas aeruginosa 2 each, and one each of
Streptomyces lividans, Bacillus subtilis, Pseudomonas protegens, "Streptococcus & Clostridium sp.", Corynebacterium glutamicum,
"Bacillus, Lactococcus & Streptococcus sp.", Lactococcus lactis, "Bacillus, Pseudomonas, Yersinia sp.", Shewanella oneidensis,
E. coli BL21(DE3), Vibrio campbellii, Listeria monocytogenes, "Bacillus & Staphylococcus sp.", Pseudomonas sp., "Salmonella &
Vibrio sp.", Vibrio fischeri and Vibrio cholerae. An integration test reads the installed file and keeps it so
(`test_every_pwm_of_the_installed_tfbs_finder_is_bacterial_as_the_map_says`, run here with `FUNSUITE_ANTISMASH_ENV`: passed).

**Step 1, the harvest.** `antismash_module_map.yaml` (map 1.1.0) gives `antismash.modules.tfbs_finder` the new status
`not_ingested` with a `reason` and no `parts` (`parse_harvest_map` refuses a `not_ingested` module without a reason or with a
part, and any part mapped to a retired feature type). `_tfbs` now counts every hit of every region (`ModuleCount.not_ingested`)
and writes nothing; hits of an unknown shape are a warning, never a row. The summary says it in three places:
`modules["antismash.modules.tfbs_finder"].not_ingested`, `keys.modules[...]` (`status: not_ingested`, the map's `reason`) and
`coverage` (`harvested` 21, `not_ingested` 1, `modules_not_ingested`); the run log adds "209 antismash.modules.tfbs_finder
entr(ies) read and not ingested". `HARVEST_VERSION` 1 -> 2.

**Step 2, the vocabulary: kept and retired, not removed** (vocabulary 1.2.0 -> 1.3.0). A removal would have broken reading a
current report: `BgcAnnotateReport` validates every `context_rows` row through `check_feature_type`, so a report written by
`origin/main` (209 `antismash_tfbs` rows on NC_007199.1) would no longer load in the server's merge or in
`load_annotation_features`. So the entry stays, with a new key `retired: T370` (`FeatureType.retired`, checked by
`parse_vocabulary` to name a card): a row of it still validates when a report is read, and `AnnotationEvidence.create`, the one
place rows are written (the runner, fresh or from the cache), refuses it (`annotation_contract.check_not_retired`). The E5
definition no longer names TFBS (also in `web/src/utils/annotationRecord.ts`, which a web test keeps equal). The policies drop
`antismash_tfbs` from `never_informs_level` and its P15 cap (`annotation_policies.yaml` 1.0.0 -> 1.1.0); they never acted on it
(TFBS rows were BGC rows since vocabulary 1.1.0, and BGC rows never enter a gene's level). `models.py` gained the write check
only; `bgc.ts` needs nothing (`feature_type` is a `string` there); `dataIngestion.test.mjs` needs nothing (the term stays in
the file and in the dictionary's §8.J) and was left alone because T358 edits the same file; the retired-type checks are in
`tests/test_annotation_contract.py` (`TestARetiredFeatureType`: the one retired type, the spec and dictionary rows say so, a new
row is refused, a pre-T370 report validates and merges).

**Step 3, the profile:** not changed. Decision card **T379** (todo) puts it to the user with antiSMASH's own `timings`:
`tfbs_finder` took 0.64 s of 4,343.5 s of module time on NC_007199.1 (0.015 %) and 0.86 s of 3,016.6 s on NC_007198.1
(0.029 %), its JSON 65 / 75 KB of 14.6 / 16.2 MB; recommendation A (keep `--tfbs`; T370 already keeps the hits out of the
evidence).

**Step 4, measured** (2026-10-21, `funsuite bgc-annotate` on two `cp -c` copies of `scratchpad/T280/tree` (every annotator
cached at `5769ba7`), T278's env, no network; base = `git archive origin/docs-board-decision-42 src`, branch = this worktree,
`funsuite_bgc_np.__file__` asserted each side):

- Rows: the antiSMASH BGC table goes from 1,070 to 861 rows; the 209 that go are exactly the `antismash_tfbs` rows (none
  added, every other row identical), all E5, on BGC_001 30, BGC_003 38, BGC_006 17, BGC_007 66, BGC_008 31, BGC_009 27
  (Streptomyces coelicolor matrices 50, E. coli K-12 25, Listeria 15, ...). `context_rows` 1,097 -> 888. The summary counts the
  same 209 hits as `not_ingested`.
- Genes: 177 of 177 gene summaries identical (role, level, class, integrity, flags, conflicts, evidence ids, summary text);
  every BGC summary identical but its `context_rows`; levels E1 13, E2 1, E3 158, E5 5 on both sides.
- Files: of 34 output files (outside `cache/` and `raw/`) only `bgc_annotate.json` and `evidence/antismash_harvest.bgc.tsv`
  differ; every other evidence table, derived table, export and `interproscan/` file is byte-identical.
- Sizes: the report 2,228,679 -> 1,909,986 bytes; the merged dataset (`load_merged_dataset`) 1,663,471 -> 1,455,503 bytes.
- Time: the harvest's cache key changed (`HARVEST_VERSION`, map sha256), so it ran again: 0.37 s (base, from the cache:
  0.32 s); the whole step 8.5 s wall (base 13.6 s; it ran first), every other annotator served from the cache.
- A report written before T370 still loads with the branch code: the base tree's report merges with no failure (209 TFBS
  rows in the dataset, 1,663,471 bytes) and `load_annotation_features` reads it (`available`).
- Web (headless Chrome 155, branch build, light and dark, 1280 and 390 px): BGC_007's BGC Annotate tab lists 9 evidence-row
  groups and no TFBS one on the branch report, and the 10 groups with "antismash_tfbs (66 rows)" on the report written before;
  the E5 gene AFUA_6G09530's drawer reads the new E5 definition; no sideways scroll, no console error.
