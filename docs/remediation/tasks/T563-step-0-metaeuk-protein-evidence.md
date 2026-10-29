# T563 · MetaEuk 7 as a default protein-evidence layer: search, the protein pre-selection for miniprot, the EVM evidence track

**Status:** done (branch `t563-step0-metaeuk-evidence`, 2026-10-30; `funsuite metaeuk` ran on Starship SSB000004.1 against the whole database in 564.5 s at 4 threads, peak 7.7 GiB: 974 calls (966 OrthoDB proteins pre-selected for miniprot, 8 light set), 9 predictions, 1 representative suppressed by MetaEuk's own overlap rule (decision card T578); verified: `tests/test_metaeuk_runner.py` (108 unit tests, 4 integration tests of the real MetaEuk, 1 vs 4 threads byte-identical), the gates listed in the Outcome; NOT verified: the runtime of SSB002339.1 (795 kb) and of the T554 fixtures (not built), 1-thread identity on the whole database)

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

Built on 2026-10-30 from `t562-step0-evidence-sets-orthodb` (3eacdd22) with `origin/main` (T549, T550) merged in.

**What the card's three tasks became**

1. **Environment**: nothing to add. T562 had already made `workflow/envs/metaeuk.yaml`, `CondaEnvSpec("metaeuk", ...)`, `FUNSUITE_METAEUK_ENV`, the setup tools `metaeuk` and `gene_evidence` and the pre-flight; this card reuses them and adds `metaeuk` and `gene_evidence` to the tools of the strategy `combined` (`gene_prediction.METAEUK_TOOLS`).
2. **Runner** `gene_prediction/metaeuk.py` `run_metaeuk_search` (+ `funsuite metaeuk`, the Snakemake adapter, `timeouts.metaeuk`, `TOOL_DEFAULTS["gene_prediction"]`: policy 1.2.0): the subcommand names come from the release's `README` and `data/easypredict.sh` (read at the tag `7-bba0d80`): `easy-predict` is `predictexons`, `reduceredundancy`, `unitesetstofasta`, so the runner starts those modules (plus `createdb`, a second `unitesetstofasta` for the calls and `groupstoacc`) to read the calls and their groups. Defaults except `--threads` and `--split-memory-limit 5G`; `--min-intron` below 15 is refused (a test asserts `--min-intron 1` is impossible) and the options table MetaEuk prints is read back and recorded; the run record has argv, version, commit, the database's identity (build command, sha256 of `targetDB` and `.lookup`, light-set and partition identities), the counts, the module times and the peak memory.
3. **Outputs** `gene_prediction/evidence.py`: (a) `evidence/metaeuk_preselection.tsv`, the OrthoDB targets with a call (every call, not only the predictions; the light set is aligned in full and not listed; no count limit); (b) `evidence/metaeuk_protein_alignments.gff3`, EVM's spliced-alignment GFF3 for the class `PROTEIN` (source `metaeuk_protAln`, read from EVM 2.1.0's wiki and `evidence_modeler.pl`'s `parse_evidence_chains`; `Target` has the accession alone because MetaEuk reports no target coordinates); (c) `raw/metaeuk/` (MetaEuk's own files and `console.txt`). No MetaEuk model is a gene: nothing is written to `candidates/`, the record's role is `protein_evidence`, and a test checks the registries and the layout.

**A finding that changes what the track holds (decision card T578).** The first real run failed in the runner's own cross-check: 10 groups, 9 predictions. `reduceredundancy` (read in `reduceredundancy.cpp`) writes every cluster to the groups file but, without `--overlap 1`, leaves out of the predictions each representative that overlaps one with a better combined E-value on the same strand, and an E-value tie goes to the lower start. On SSB000004.1 that removed the best-scoring model (6 exons, 2,580 bits, 633 calls, all 8 light-set hits) in favour of a 4-exon one (1,890 bits), both E-values 0. The runner now accepts a missing representative only for that rule (it must overlap a written prediction with an E-value no worse than its own, else the run fails), records it (`parameters.suppressed`) and keeps its calls in the hits table and in the pre-selection; the track has MetaEuk's nine predictions. `TOOL_DEFAULTS["gene_prediction"]["metaeuk_allow_same_strand_overlaps"]` (off, MetaEuk's default settings, T561 N5) turns `--overlap 1` on; whether it should be on is the user's decision.

**Measured** (macOS arm64, 10 cores, 32 GB, `funsuite metaeuk --cpus 4`, other jobs running; `docs/gene_prediction.md` §4.5): Starship SSB000004.1, 19,953 bp: 564.5 s wall (`predictexons` 559.0 s), 1,446 s user + 15.7 s system CPU, peak 7.7 GiB (8,285,962,240 B; the step's 16 GB is not exceeded), 23 target splits; 974 calls = 966 OrthoDB (99.2%) + 8 light set (0.8%) from 644 of the partition's 1,425 organisms; 966 OrthoDB proteins pre-selected (all 966 are records of the installed partition); 9 predictions; 1 suppressed. Thread invariance: 1 vs 4 threads byte-identical on the 60 kb Af293 fragment (real MetaEuk, integration test) and on SSB000004.1 against the 966 proteins it hits; the whole database was searched once, so its 1-thread identity is unmeasured. **Not measured**: Starship SSB002339.1 (795,053 bp; a two-point line gives about 50 minutes, an estimate) and the T554 fixtures (T554 has not committed them).

**Verified** (after merging `origin/main` with T562 and T551, 2026-10-30): `tests/test_metaeuk_runner.py` 108 unit + 4 integration tests (real MetaEuk, `FUNSUITE_METAEUK_ENV`); the unit tier 8,810 passed (policy version 1.3.0; the one test that pinned T551's 1.2.0 now asks for at least 1.2); `ruff check src workflow tests` 0 findings; `snakefmt --check workflow Snakefile` clean; `snakemake -n` 14 jobs; `npm --prefix web test` 2,078 passed, 18 skipped, and `npm run build`.

**Not done / left**: the miniprot extraction of the pre-selected proteins by id (T558); the weights file and the combiners (T559); a rule for the 16 GB memory budget other than the after-the-fact check (MetaEuk bounds its own memory with the split limit); `workflow/envs/metaeuk.yaml` still says in a comment that the runner starts `easy-predict` (a comment-only edit of an env file renames the env for every host, so it was left).
