# T563 · MetaEuk 7 as a default protein-evidence layer: search, the protein pre-selection for miniprot, the EVM evidence track

**Status:** todo (waits for T561 N5)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Setup + Python · effort M · depends on: T561 (N5), T562

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that MetaEuk runs by default. In the homology pilot it was about 15× faster than miniprot,
so it is the practical way to search 16.5 million OrthoDB proteins per sequence. It never reports lesions.

## Evidence

- **MetaEuk 7-bba0d80** (2024-05-30; the latest release on 2026-10-29; GPL-3.0).
- **Homology pilot** (2026-10-26; 8.19 Mb, 200,637 proteins):
  - 33.8 s wall and 185 CPU-s at default settings;
  - MetaEuk chains stop-to-stop fragments with a minimal intron (default 15 nt), so it cannot chain across a 1–2 nt
    frameshift or an in-frame stop;
  - with `--min-intron 1`, a lesion became a fake intron of ≤14 nt in 90% of the RIP-type stops and 16–36% of the
    frameshifts.
- **Per-sequence cost** against the full partition: not measured.

## Task

1. **Environment:** `workflow/envs/metaeuk.yaml` (bioconda `metaeuk` at the pinned build), a `CondaEnvSpec("metaeuk", …)`
   and `FUNSUITE_METAEUK_ENV`.
2. **Runner** `gene_prediction/metaeuk.py`:
   - run the prediction workflow on the single guarded sequence against T562's target database, at MetaEuk's default
     settings;
   - take the exact subcommand and output file names from the 7-bba0d80 documentation; this card does not fix them;
   - refuse `--min-intron` values below the gate's minimum (a test asserts that `--min-intron 1` is impossible);
   - record argv, version and the database provenance.
3. **Outputs to the strategy:**
   - **(a) the pre-selection:** the set of OrthoDB target ids with a hit on the sequence, which T558's miniprot aligns;
   - **(b) the evidence track:** MetaEuk's predictions in EVM's protein-alignment format (T559 reads the format from EVM's
     documentation);
   - **(c) raw files** under `raw/metaeuk/`.

   MetaEuk models are never written as genes (T561 N5 A).
4. **Measure** wall time, CPU time and peak RSS on the T554 fixtures and on SSB002339.1 (795,053 bp, the largest
   Starship). Record them in `docs/gene_prediction.md`. If the peak exceeds the step's `mem_mb`, stop and report; never
   lower the evidence silently.
5. **Thread invariance:** the pre-selection and the track are identical at 1 and N threads, or the card fixes the thread
   count and records it (T543 D5).

## Files

`workflow/envs/metaeuk.yaml` · `src/funsuite_bgc_np/setup_envs.py` · `src/funsuite_bgc_np/gene_prediction/metaeuk.py` ·
`src/funsuite_bgc_np/gene_prediction/evidence.py` · `src/funsuite_bgc_np/defaults.py` · `NOTICE` · `docs/third_party_licenses.md` ·
`docs/gene_prediction.md` · `tests/test_metaeuk_runner.py`

## Verify

```bash
funsuite setup --tools metaeuk
python -m pytest tests/test_metaeuk_runner.py -q
```

## Acceptance

- The pre-selection list and the evidence track exist for every fixture.
- The runtime and RSS of the largest Starship are recorded.
- No MetaEuk model appears as a gene in Step 0's GenBank (test).

Commit: `feat(gene-prediction): MetaEuk protein evidence and miniprot pre-selection (T563)`

## Outcome

*Written by the session that runs this card.*
