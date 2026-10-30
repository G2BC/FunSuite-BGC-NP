# T559 · The default strategy `combined`: TSEBRA or EVidenceModeler consensus (T561 N7), and the relaxed rescue

**Status:** in progress (wip commit on t559-step0-combined-strategy: code built and run end to end on SSB000004.1 with MetaEuk's recorded output; tests, docs, Snakemake/web refusals, final real run and gates NOT done; see ## Outcome)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Python · effort L · depends on: T545 (decided), T561 (N3, N6, N7), T549, T550, T555–T558, T563

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user made the combination the default (2026-10-29): what one predictor misses, another can find. In benchmark v1 the
union of the five predictors missed 4.3% of genes against 6.9% for geneML alone, while equal-weight EVM without evidence
missed 13.7%. A consensus alone loses genes, so a rescue step follows it. The user
reinstated TSEBRA on 2026-10-29 ("maybe better than evidencemodeler").

## Task

1. **TSEBRA v1.1.2.5** (reinstated by the user on 2026-10-29), the consensus step when T561 N7 = A:
   - **gene sets:** the five predictors' models converted to TSEBRA's GTF (transcript_id/gene_id per its README);
   - **hints:** intron, start and stop hints from intact miniprot alignments (T558), with `src=` and `mult=` as its README
     specifies. Prefer the upstream converter `tomasbruna/miniprothint`, pinned by commit (GitHub reports its licence as
     NOASSERTION; record it). Otherwise write `method: funsuite-heuristic:miniprot-hints`;
   - **config:** a FunSuite copy of TSEBRA's default config with the hint-source weights in `TOOL_DEFAULTS`. Read the
     parameter meanings in its docs at v1.1.2.5; this card does not set them;
   - **install:** from the tagged release; record the commit. Its repository has no licence file. The user decided on
     2026-10-29 that this is not a blocker now; list it in `NOTICE` and the pre-release licence review as "no declared
     licence".
2. **EVidenceModeler 2.1.0** (BSD-3-Clause), the consensus step when N7 = B, and the strategy `combined_evm` either way:
   - **inputs:** the five ab initio GFF3s in EVM's gene format; the miniprot intact alignments and MetaEuk's predictions
     (T563) in EVM's protein-alignment format. Read the formats in EVM's documentation at 2.1.0;
   - **weights:** T561 N6 (decided): proportional to benchmark-v1 gene precision, with the protein tracks at the top weight;
   - **macOS:** ParaFly is Linux-only in bioconda, so the command list runs with `xargs -P`. *Verify* identical output.
3. **Rescue** (T561 N3 as decided, relaxed; `method: funsuite-heuristic:supported-rescue`). It runs after host curation
   (T565), in loci and strands that are still empty:
   - a candidate from **one predictor that overlaps no other prediction is kept**, flagged `single_source`;
   - where candidates overlap, the one with 2 agreeing predictors (reciprocal CDS overlap ≥ 0.5) or intact protein support
     wins, then the higher support, then the longer CDS, then the lower start;
   - candidates that lose are listed in `unsupported_candidates.tsv`.
4. **The strategy `combined`** = the five predictors → MetaEuk + miniprot → consensus (N7) → host curation (T565) → rescue
   → related-species projection (T566) → gate → locus tags.
   - This card leaves the curation and projection slots as no-ops recorded as `not_requested`; T565 and T566 fill them.
   - `combined` is the config default (test). It records every member's version, the combiner and its parameters, and the
     members opted out (T557).

## Files

`workflow/envs/tsebra.yaml` · `workflow/envs/evm.yaml` · `src/funsuite_bgc_np/gene_prediction/combine_tsebra.py` · `src/funsuite_bgc_np/gene_prediction/combine_evm.py` ·
`src/funsuite_bgc_np/gene_prediction/rescue.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` · `src/funsuite_bgc_np/defaults.py` · `config/config.yaml` ·
`tests/test_gene_prediction_combiners.py` · `NOTICE` · `docs/third_party_licenses.md`

## Verify

```bash
python -m pytest tests/test_gene_prediction_combiners.py -q
```

## Acceptance

- Both combiners run on every T554 fixture, and the default one is the N7 choice (test).
- A single-predictor model with no overlapping prediction is kept and flagged `single_source` (test).
- The rescue tie rules are tested.
- `combined` runs end to end with and without host models.

Commit: `feat(gene-prediction): the combined default strategy (TSEBRA/EVM consensus, relaxed rescue) (T559)`

## Outcome

### State at the wip commit (2026-10-30)

**Built (all under `src/funsuite_bgc_np/gene_prediction/` unless said):**
- `rescue.py` (pure): footprints with reading frame, `shared_coding`, `agrees` (same-frame shared bases >= 0.5 of each CDS), `supports` (intact miniprot alignment: same frame, introns inside both spans agree, >= 0.5 of the shorter CDS), `assess`, `choose` (greedy by: supported, support lines = agreeing predictors + 1 if protein support, longer CDS, lower start, tool order, id; identical-structure copies are `Lost.identical`), `combine` (consensus reduction to one model per locus, then the rescue in loci with no kept consensus model; `single_source` = exactly one predictor has a model there).
- `combine_tsebra.py`: TSEBRA 1.1.2.5 (bioconda noarch, Artistic-2.0: it DOES declare a licence, `bin/LICENSE.txt`, README "Licence", bioconda metadata; the brief's "no licence file" is wrong, only GitHub's detector misses it). GTF writer (explicit start/stop_codon lines: TSEBRA 1.1.2.5 never derives them, a bug read in `genome_anno.py`), hints from intact miniprot alignments (`funsuite-heuristic:miniprot-hints`, `src=P`, `mult`), config = upstream `default.cfg` values from `TOOL_DEFAULTS`, run, parse output and `--score_tab`. `miniprothint` NOT used (needs `miniprot --aln` + a compiled boundary scorer; recorded in the docstring).
- `combine_evm.py`: EVidenceModeler 2.1.0 (bioconda). The EvmUtils programs are run one by one (partition, write commands, run list with `xargs -P`, recombine, convert). Finding: the package's `bin/ParaFly` is a native Mach-O, but the driver calls `plugins/ParaFly/bin/ParaFly`, a Linux ELF that cannot run. Verified byte-identical output of native ParaFly, `xargs -P 4` and serial `sh` on EVM's own example (`$T/scripts/evm_manual.sh`). The N6 weights and the real-data run of `combined_evm` are NOT done yet.
- `strategies.py`: `run_combined_strategy` (predictors one at a time, per-tool pre-gate, MetaEuk, miniprot, consensus, host slot, rescue, projection slot), `COMBINED_STRATEGIES`, `write_combination_table` (`candidates/combination.tsv`), `stage_count`. `step.py`: `CombinationRecord`, `GeneExtra`, `finish_step(combination=)`, no gene files when a required tool failed. `outputs.py`: `unsupported_candidates.tsv`. `models.py`/`bgc.ts`/data dictionary: flag `single_source`, curation kind `supported_rescue`. `defaults.py`: policy 1.10.0, `combined` block. `cli.py`: `_combined_command`, `_StageReporter`, help texts. `setup_envs.py`/`setup_tools.py`: `tsebra` and `evm` steps and health checks. `workflow/`: `common.smk` (the T552 refusal and `GENE_PREDICTION_PENDING_STRATEGIES` removed, strategies tuple gains `combined`, `combined_evm`), factory + strategy classes, `workflow/envs/tsebra.yaml` and `evm.yaml` (NOT pinned to exact versions yet: tsebra solved python 3.15.2, numpy 2.5.4; evm 2.1.0 build h28ef24b_5, perl 5.32.1; pin them), `config/config.yaml` comment.

**Real dev run (SSB000004.1, MetaEuk from T578's recorded output, everything else real, 123 s):** 10 genes kept (7 by TSEBRA, 2 single_source + 1 supported by the rescue), 6 rejected by the gate, 18 not kept before the "identical copy" change. Per predictor candidates / intact: geneML 8/7, Tiberius 6/6, Vipsania 5/4, Helixer 10/6, ANNEVO 5/5. **Finding for a decision card (T584 to write):** at the locus 7169-8815 (-) three predictors agree on a full-length model (support 5) but TSEBRA, whose default config needs every intron hint-supported and always keeps intron-less transcripts, keeps Helixer's 255-nt single-exon fragment, which then blocks the full models (the rescue only fills empty loci, as the card says); the result is two fragments instead of one gene. Option: let a consensus model be displaced by an overlapping, better-supported pool model.

**Not done:** (1) tests `tests/test_gene_prediction_combiners.py` (plan: pure rescue tests; GTF/hint/config writers against the real `default.cfg`; parse of real TSEBRA output; fake EVM env copying recorded real outputs; `run_combined_strategy` with patched runners incl. ANNEVO opt-out and each failure; CLI; integration twins for TSEBRA/EVM) and updating the tests that name T559 or the old refusal (`tests/test_workflow_config.py`, `tests/test_gene_prediction_input_guard.py` line ~381, `test_setup.py` env/tool lists, `test_setup_gene_prediction.py` combined list, `test_workflow_patterns.py` env-file/adapters registries, `test_cpus.py`, `test_log_directory.py`); (2) coordinator's request: after merging origin/main (T553 web) make `combined` the web job's default and offered strategy in `server/gene_prediction_job.py`, `GET /api/pipeline/gene-prediction`, the launcher text, update `tests/test_server_gene_prediction.py`, the T553 block of `frontendGuidelines.test.mjs`, `web/src/tests/genePrediction*.test.mjs`, `docs/gene_prediction.md` section 9, then `npm --prefix web test` and the build; (3) docs: `docs/gene_prediction.md` section 4.10 (new) and updates to the header status, section 4 table (TSEBRA licence is Artistic-2.0), 5a, 6 (`unsupported_candidates.tsv`, `candidates/combination.tsv`, `raw/tsebra/`, `raw/evm/`), 7; `docs/data_dictionary.md` (new `metadata.combination`, 14.D tables), README.md, CLAUDE.md (rows for `FUNSUITE_TSEBRA_ENV`, `FUNSUITE_EVM_ENV`), `config/README.md` (strategy row), `NOTICE`, `docs/third_party_licenses.md` (TSEBRA Artistic-2.0, EVM BSD-3-Clause, miniprothint not used), `web/src/types/bgc.ts` ok; (4) the final real run of the full `combined` (MetaEuk included, ~7 min, 7.7 GB) with a RAM/time sampler, and a `combined_evm` run; (5) card T584 (decision on the fragment finding), then gates: ruff, full unit tier, snakefmt, `snakemake -n` with and without Step 0, npm test/build; (6) merge origin/main, policy renumber is the orchestrator's.

**Scratch (keep; `source $SCRATCH/T559/scripts/env.sh` sets every variable):** `$SCRATCH/T559/envs/{tiberius,vipsania,annevo,helixer,miniprot,tsebra,evm}` (scratch envs, none named funsuite-*), `$SCRATCH/T559/assets/{tiberius,vipsania,annevo,helixer}`, geneML env `$SCRATCH/T551/env-geneml`, MetaEuk env/db/partition in `$SCRATCH/T562`, dev outputs `$SCRATCH/T559/dev/ssb4` (five predictors) and `$SCRATCH/T559/dev/ssb4c` (combined dev run, `candidates/combination.tsv`), upstream sources `$SCRATCH/T559/up/{tsebra,evm,miniprothint}`, EVM runner comparison `$SCRATCH/T559/live/evm_{parafly,xargs,serial}`, scripts `$SCRATCH/T559/scripts/` (`dev_combined.py`, `build_envs.sh`, `evm_manual.sh`).

**Next command:** `source $SCRATCH/T559/scripts/env.sh && cd $T/dev && $PY $T/scripts/dev_combined.py combined $T/dev/ssb4c2` (about 2 min, MetaEuk recorded), then write the tests and docs above.

