# T558 · miniprot 0.18 protein evidence: the light set in full and the OrthoDB proteins that MetaEuk selects; intact and lesion-flagged alignments

**Status:** todo (T545 decided 2026-10-29; waits for T561 N5)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Setup + Python · effort L · depends on: T545 (decided), T544 (D6, D7), T551, T562, T563

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

Protein alignments give the support classes and the combiners their evidence, and they locate lesion loci. Only miniprot
models frameshifts and in-frame stops.

## Evidence

- **Homology pilot** (Claude Science, 2026-10-26; 80 intact multi-exon genes with simulated lesions; own protein as query):
  - miniprot 0.18-r281 found 100% of loci at full CDS and flagged 100% of the del1, ins1 and RIP-type stops; 1 of 80
    wild-type genes was falsely flagged;
  - the defaults `--outs 0.99 -p 0.7 -N 30` kept 29, 36 and 25 of 80 mutated copies in a shared index, while
    `--outs 0.3 -p 0.3 -N 100 --outn 100` kept 80 of 80.
- **False lesions** on intact RefSeq genes: 8.7% (identity ≥0.97) to 25.3% (<0.3) of single alignments. At identity ≥0.7,
  52% of the false frameshifts and 81% of the false stops lie in reference introns.
- The truth-v3 maximum CDS intron is 3,478 nt.
- The evidence (T545 D1, decided 2026-10-29; T562) is the light set (Swiss-Prot Fungi 2026_03; MIBiG 5.0rc1 filtered
  to Ascomycota) and the OrthoDB v13.0 Pezizomycotina partition, reached through MetaEuk's pre-selection (T563, T561 N5).

## Task

1. Environment `workflow/envs/miniprot.yaml` (miniprot 0.18-r281, MIT) with `FUNSUITE_MINIPROT_ENV`. The evidence FASTA
   is T562's light set plus the OrthoDB records whose ids are in T563's pre-selection, extracted by id from T562's
   partition.
2. Runner:
   - `miniprot -d` on the single guarded sequence, then `--gff --outs 0.3 -p 0.3 -N 100 --outn 100` with the evidence;
   - read the 0.18 manual for the intron options (`-G`, `-I`), set them explicitly, and record why;
   - parse `Identity`, `Positive`, `Rank`, `Target`, query coverage, `Frameshift` and `StopCodon`.
3. Split the alignments.
   - **Intact:** no frameshift or stop, and coverage ≥ a `TOOL_DEFAULTS` value. These become evidence for support and the
     combiners, plus miniprot-derived candidate models.
   - **Lesion-flagged:** these become `deferred_lesion_loci` (T544 D7) and the `possible_truncation_at_lesion` flag (D6). A
     lesion call needs ≥2 independent references from different organisms within ±10 nt.
4. Measure the runtime on the T554 fixtures and record it.

## Files

`workflow/envs/miniprot.yaml` · `src/funsuite_bgc_np/setup_envs.py` · `src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/gene_prediction/miniprot.py` ·
`src/funsuite_bgc_np/gene_prediction/evidence.py` · `src/funsuite_bgc_np/defaults.py` · `NOTICE` · `docs/third_party_licenses.md` ·
`tests/test_miniprot_parse.py` · `tests/test_gene_prediction_lesions.py`

## Verify

```bash
funsuite setup --tools miniprot
python -m pytest tests/test_miniprot_parse.py tests/test_gene_prediction_lesions.py -q
```

## Acceptance

- The parse tests cover both lesion attributes.
- On T554's lesion copies, every lesion is in `deferred_lesion_loci` and no kept model holds one.
- `--min-intron 1` (a MetaEuk option) appears nowhere.

Commit: `feat(gene-prediction): miniprot protein evidence with intact and lesion-flagged alignments (T558)`

## Outcome

*Written by the session that runs this card.*
