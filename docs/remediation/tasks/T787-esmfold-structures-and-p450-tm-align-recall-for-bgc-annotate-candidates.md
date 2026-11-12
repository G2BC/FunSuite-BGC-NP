# T787 · BGC Annotate: ESMFold structures and P450 TM-align recall for the candidates reconciliation lists

**Status:** closed, not needed now (the user's decision of 2026-11-12, "close with the record"; nothing was built). The measurement behind it is in "Outcome": the Baktfold structure search found no P450 fold among the 828 labelled dark Starship proteins. Reopen if a genome run shows P450-like proteins that both the sequence methods and the structure search leave unnamed.

**Feature:** BGC Annotate (Step 2) · opt-in structural evidence

Python · effort L · depends on: T287 split (b) (the `structure_search` annotator, spec `docs/bgc_annotate.md` §34) and T278 (the `p450` annotator, §22) · spec: `docs/bgc_annotate.md` §6.2 P2, §8, §22, §34

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists

T287's first card asked for three things: ProstT5 3Di strings searched with Foldseek (built as `structure_search`, split (b)), **ESMFold structure prediction for a short list of candidates**, and **P450 recall by
TM-align** of the predicted structures to three reference P450 structures. The user decided at gate G4 (2026-11-12) to build the first and to leave the other two for later; this card holds them so they are not lost.

What the built annotator does and does not do (`docs/bgc_annotate.md` §34): it labels a protein by the units of its nearest structural neighbour in four databases, as a class and a name at E4, never a role. A
Foldseek search of 3Di strings gives an E-value, a bit score, an identity and two coverages, **no TM-score**, and it finds a P450 only when a P450 (or a protein with a P450 domain) is among the hits' informative
units. The old card's idea is a second, different check for the proteins the sequence searches miss: fold a short list of candidates and compare the fold to the P450 structures.

## What the old card said (kept as the starting point, not as a decision)

- ESMFold only on the candidate list reconciliation writes (no whole-proteome folding).
- P450 recall by TM-align to 3EL3, 7WEX and 7TLO, TM-score at least 0.6, only on those candidates.
- Level E4; a second reconciliation pass reads the rows.
- Opt-in (decision 15), unless the user decides otherwise. GPU-bound: ESMFold on this Mac's CPU was not measured; the user's rule of 2026-11-12 is CPU only for T287.

## Decision needed (nothing is built until the user answers)

1. **Are ESMFold and the P450 recall wanted at all** now that the Foldseek search exists? The measured question is how many P450s of the kept 368-Starship batch the sequence methods (`p450`, PF00067, PANTHER) and the
   structure search together leave unnamed. If it is a handful, this card can be closed as not needed.
2. **ESMFold on the CPU.** The ESMFold weights and the `esm` package are large (the ESM-2 3B backbone plus the folding trunk); folding a 500-residue protein on a CPU takes minutes and several GB. Is a CPU run
   acceptable for a short list, or does the card wait for a GPU host?
3. **The reference structures.** 3EL3, 7WEX and 7TLO are named in the old card; their licences and the TM-align program (TM-align is free for academic use; check) need review before anything is pinned.
4. **What a recall does.** The old card said E4 and a second reconciliation pass. A TM-score of 0.6 is "the same fold", not "the same function": the claim would be a protein class `cytochrome_p450`-like and never a
   role, a reaction class or an EC, as P2 now states for every structural row.

## Files (when decided)

`workflow/envs/` (an ESMFold environment and its pin; a TM-align build), `src/funsuite_bgc_np/` (the setup tool, pre-flight and standalone command in the T232 / T287 pattern), `bgc_annotate/` (an annotator reading
the candidate list through `reads_rows`), the vocabulary (a feature type or the existing `structure_hit` with another database), `docs/bgc_annotate.md`, `docs/features_and_rules.md`, adapters and factory.

## Verify

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
uvx snakefmt==2.0.3 --check workflow Snakefile && snakemake -n --configfile .tests/integration/config/config.yaml
npm --prefix web test && npm --prefix web run build
```

Done when: a decision is recorded; if built, the candidates are folded and compared offline, the rows are E4, and the runtime per sample is recorded.

## Outcome

**Closed, not needed now (the user, 2026-11-12: "close with the record").** Nothing was built: no ESMFold environment, no TM-align, no reference structures.

**The measurement (decision question 1)**, read-only, on the T287 study's records (`~/funsuite-batch/a11-study/phase4/G4_records.tsv` and `G4_family_records.tsv`, the chosen setting "S1B"):

- Of the 828 dark representatives the structure search labels at superfamily level (784 at family level), **none** carries a P450 unit in its label: Pfam PF00067, InterPro IPR001128, IPR036396, IPR002401 or IPR017972, CATH 1.10.630.10, SCOP SSF48264.
- The test works: 44 labelled proteins of the study's truth set (set B, proteins with a named family) carry such a unit, so the search finds a P450 fold when there is one.
- The 368-Starship batch holds 76 genes the sequence methods already class as `cytochrome_p450` (`phase0/genes.tsv`).
- So over the 4,997 searchable dark proteins of the batch (at least 100 residues; a P450 is about 500), the sequence methods and the structure search together leave no detectable P450 unnamed.
- What ESMFold and a TM-align recall to 3EL3, 7WEX and 7TLO would add is an independent check of the same fold question, at the cost of a large CPU-only model, a download at setup and two licence reviews (TM-align, the reference structures).

**Limit.** This is a Starship batch. A whole fungal genome holds many more P450s and could hide divergent ones. The card is reopened if a genome run shows proteins that look like P450s (for example a P450-like structural neighbour below the label's thresholds, or a P450 PANTHER family without PF00067) and that both methods leave unnamed.
