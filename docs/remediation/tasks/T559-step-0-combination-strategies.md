# T559 · The default strategy `combined`: TSEBRA or EVidenceModeler consensus (T561 N7), and the relaxed rescue

**Status:** done (t559-step0-combined-strategy, this commit; policy 1.12.0; `combined` real run on Starship SSB000004.1: 427 s, peak 7.8 GiB, 9 genes; T584 option B built; `combined_evm` real EVM run at stage level; unit tier, ruff, snakefmt, snakemake -n, web tests and build green; NOT verified: a full `combined_evm` run with live MetaEuk, `--starfish` inside `combined` on real data, Linux, the web job end to end)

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

### As built

See `docs/gene_prediction.md` §4.11. Order of stages: five predictors one at a time (each gated on its own), MetaEuk, miniprot, optional starfish (`--starfish`, T569's `run_starfish_families`, then `finish_step(starfish=)`), TSEBRA (or EVM), host-model step (recorded, curation is T565's), one greedy choice by the rescue's preference rule (T584 option B: supported, more support, longer CDS, consensus wins ties), projection slot (T566), final gate with miniprot's lesion calls. TSEBRA 1.1.2.5 with upstream's `default.cfg`, hints from intact miniprot alignments (`miniprothint` not used), explicit start/stop lines (TSEBRA 1.1.2.5 never derives them); EVM 2.1.0 weights = benchmark-v1 precisions with the protein tracks at the top weight, command list run with `xargs -P` (the osx-arm64 package's `plugins/ParaFly` is a Linux ELF; native ParaFly, xargs and serial give identical output), full path for `--weights` (found by the first real run). Decisions taken: TSEBRA does have a licence (Artistic-2.0), not "none"; section numbered 4.11 because T569 took 4.10; a consensus failure fails the step and writes no gene file; the kind of web strategy `combined_evm` is `variant`.

### Real runs (SSB000004.1, `--cpus 4`, tree RSS sampled)

`combined`: 427 s, peak 7.8 GiB at MetaEuk. Stage times and counts: docs §4.11. Genes: 9 (geneML alone 7, Tiberius 6, Vipsania 4, Helixer 6, ANNEVO 5, all intact). Locus 7169-8815 (-): full model kept (before T584: fragment 7169-7423 + Vipsania 7805-8815). The first `combined_evm` run failed loudly at `write_EVM_commands.pl` (relative weights path); fixed, then run at stage level with MetaEuk's recorded output: 6 EVM models, 9 genes.

### Kept in scratch (not deleted)

`$SCRATCH/T559/envs/{tiberius,vipsania,annevo,helixer,miniprot,tsebra,evm}` (about 7.5 GB), `$SCRATCH/T559/assets`, `$SCRATCH/T559/live/final_combined`, `final_evm`, `$SCRATCH/T559/dev`; geneML env `$SCRATCH/T551/env-geneml` and MetaEuk/OrthoDB in `$SCRATCH/T562` were not mine to delete. Fixture committed with `git add -f`: `tests/fixtures/gene_prediction/real/combined_ssb000004/` (`.tsv`, `.gff` are git-ignored).
