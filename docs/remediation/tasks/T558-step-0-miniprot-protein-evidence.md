# T558 · miniprot 0.18 protein evidence: the light set in full and the OrthoDB proteins that MetaEuk selects; intact and lesion-flagged alignments

**Status:** done (t558-step0-miniprot-evidence, this commit; policy 1.7.0; real run on Starship SSB000004.1: 672 alignments of 668 proteins, 493 intact, 157 lesion-called in 19 calls, 11 complete candidate structures, 7 to 10 s at 4 threads, 0.19 GB, byte-identical at 1 and 4 threads; unit and integration tests, ruff, snakefmt and snakemake -n green; not verified: T554's lesion copies do not exist (replaced by six real lesioned windows of Af293), the 795 kb Starship was not run, and what the combiners do with the alignments is T559's)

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

Built (policy 1.7.0; `docs/gene_prediction.md` section 4.9 has the detail):

- **Environment and setup:** `workflow/envs/miniprot.yaml` (bioconda `miniprot=0.18`, name `funsuite-miniprot`, `FUNSUITE_MINIPROT_ENV`, no database), the `miniprot` setup step and `CondaEnvSpec`, `check_miniprot_health` (`miniprot --version` = `0.18-r281`), `gene_prediction.MINIPROT_TOOLS` (`miniprot`, `orthodb_pezizomycotina`, `gene_evidence`; the strategy `combined` lists them once each). An environment already built for T562's residue check (`T562/env-miniprot`, bioconda 0.18) matches the spec and ran everything below.
- **The runner** `gene_prediction/miniprot.py` `run_miniprot`, `funsuite miniprot`, the adapter and the factory entry, `timeouts.miniprot`. It reads T563's pre-selection from the same `--output-dir` (and refuses a MetaEuk run of another contig or length), **extracts the OrthoDB proteins by id from the partition** (decision by measurement: one sequential pass 5.3 s against `createsubdb` + `convert2fasta` 3.6 s, byte-identical; the pass kept for reading the md5-pinned FASTA with no database internals), then `miniprot -d` and `miniprot --gff --outs 0.3 -p 0.3 -N 100 --outn 100 -G 10000` over the light set and those proteins. `-G` is explicit (the manual's `-I` gives the same 10,000 for every accepted sequence; MetaEuk's `--max-intron`; 2.9 times the longest truth-v3 intron) and every option is recorded with its reason. `--min-intron` appears nowhere.
- **Parse:** `##PAF` and the GFF3 lines are read together and must agree on protein, strand, span and the `Frameshift` / `StopCodon` counts (`fs` / `st`); the identity, positive fraction, query coverage, rank, `da` / `do` and exons are kept. 0.18's last `CDS` line already includes the stop codon (read in `format.c`).
- **Classes:** `intact` (no lesion and at least 0.8 of the protein, `intact_min_query_coverage`), `partial`, `lesion_called`, `lesion_unconfirmed`. **Lesion call:** flagged sites of at least two organisms (NCBI taxon ids) within 10 nt on one strand. Sites are positioned by walking the CIGAR over the sequence (both strands) and the walk must reproduce miniprot's own counts (all 672 real alignments and 66 test alignments do). The confirmed sites are `MiniprotResult.lesion_alignments`, the `LesionAlignment` input of T551's gate (D6, D7).
- **Outputs:** `evidence/miniprot_alignments.tsv`, `evidence/miniprot_lesions.tsv` (with `call_flagging` / `call_covering`), the EVM `miniprot_protAln` track of the intact alignments (as EVidenceModeler 2.1.0's converter makes it), `candidates/miniprot.tsv` (complete intact structures, one per distinct structure), `evidence/miniprot_orthodb_proteins.faa`, `evidence/miniprot.run.json` (role `protein_evidence`).
- **Real run, Starship SSB000004.1 (2026-10-30, after `funsuite metaeuk`, 4 threads):** 672 alignments of 668 proteins (660 OrthoDB, 12 light set; 592 plus strand, 80 minus): 493 intact, 16 partial, 157 lesion-called in 19 calls, 6 flagged and unconfirmed; 11 candidate structures (the 6-exon 2,580-bit locus among them); 9.4 s for the run, 0.19 GB; the same bytes at 1 and 4 threads. 163 of 672 alignments (24%) carry a frameshift or stop.
- **Acceptance** (T554's lesion copies do not exist; the equivalent is six real windows of Af293 with a deleted base, a new stop codon and their reverse complements, real miniprot output, committed): every called lesion is in the deferred lesion locus the gate lists and no kept model holds one (the full model is rejected as `internal_stop`); the intact window's single false frameshift is not a call. The integration tier runs the real miniprot on the windows and reproduces the committed GFF3 byte for byte.
- **Two findings, now decision cards:** T580 (the 2-organism rule confirms 14 of 19 calls that 0% to 16% of the covering alignments flag) and T581 (D6 does not flag a model that ends at the stop codon a lesion created).
- Not done: T554's fixtures and the runtime on the 795 kb Starship (not measured: only the 20 kb Starship and the 3 kb windows were run); the per-protein support counts of `PredictedGeneSupport` (T559); no rule runs `funsuite miniprot` in Snakemake (the `combined` strategy does, T559); the web shows nothing of Step 0 (T553).
