# T569 · starfish in Step 0 for its six families; Step 1 skips starfish when Step 0 ran it

**Status:** todo (T568 decided 2026-10-29)

**Feature:** Step 0 · Gene Prediction · lane Families

Python + Snakemake + web · effort L · depends on: T568 (decided), T546, T551, T559

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that starfish stays in Step 1, also runs in Step 0 when Step 0 is requested, and is skipped
in Step 1 when Step 0 ran it. In Step 0 it finds the family loci (YR captains at 91.8% of the benchmark captain loci; 5
family loci that no predictor modelled) and labels captain families. Its MetaEuk models are never written as genes
(T568).

## Evidence

- **FunSuite's starfish chain** (`src/funsuite_bgc_np/starfish.py`, unchanged from `main` `64d8d4a3` to `1797e4c6`): `annotate -i tyr` with
  `YRsuperfams.p1-512.hmm` and `YRsuperfamRefs.faa` → `consolidate` → `sketch` → family `hmmsearch`.
  - The toolkit is starfish 1.1.0 (MetaEuk 6.a5d39d9, HMMER 3.3.2, bedtools 2.30.0), with a macOS route through osx-64
    builds (Rosetta).
  - Assets come from clone `37a0544`.
  - Only the YR family is run today.
- **starfish's `db/`** also holds `duf3723.hmm`/`duf3723.mycoDB.faa`, `fre.hmm`/`fre.mycoDB.faa`, `myb.hmm`/`myb.SRG.fa`,
  `nlr.hmm`/`nlr.mycoDB.faa` (NACHT, HET) and `plp.hmm`/`plp.mycoDB.faa` (Patatin).
- **`consolidate`** replaces every overlapping existing model with the MetaEuk model, so Step 0 never runs it.
- **Captain families in Step 1:** `hmmsearch --noali --notextw -E 0.001 --max` (`STARFISH_FAMILY_HMMSEARCH_OPTIONS`)
  of the candidate captains against the 14 profiles of `YRsuperfams.p1-512.hmm`. The family is the lowest full-sequence
  E-value per captain, picked by `consolidation/parsers/starfish.py:select_family_hits`; a captain without a hit at
  E ≤ 0.001 keeps `captain_family` null.
- **Measured** (Claude Science, 2026-10-29; MetaEuk 7 + HMMER 3.4 reproduction of `annotate`, 103 benchmark Starships):
  Step 1's search and parser give every starfish YR protein a family (96 of 96). At 66 captain structures, starfish's
  family equals the host captain protein's (66 of 66).
- **Downstream use:** Step 2 reads captains through `bgc_annotate/context_ingest.py` (decision 36). The captain gene is
  the input gene it overlaps.

## Task

0. **Toolkit versions** (T568 S6: "try to use the latest version always, step 0 and 1. if is not possible, use version 6").
   - Check the latest MetaEuk (7-bba0d80 on 2026-10-29), HMMER and bedtools releases at card time.
   - Build the starfish toolkit env with them, for Step 0 and Step 1 alike: `workflow/envs/starfish_toolkit.yaml` and the
     macOS env/post-deploy route.
   - Run the full chain on `tests/fixtures/starfish` (Af293, with and without gene models, as T31) and on T554's fixtures.
     It must give the closing "done" line of every step, the same output files, and a parseable `.filt` set.
   - If any step fails or its output differs in format, both steps fall back to MetaEuk 6.a5d39d9 (the starfish package's
     pin). Record the failure in `starfish.py`'s docstring and the report. Never mix versions between the steps.
1. **Assets:** extend the pinned starfish assets (sha256 at clone `37a0544`) to the family files of T568 S5. Setup copies
   them as it copies the YR files today.
2. **Step 0 runner** (`gene_prediction/starfish_families.py`), reusing `starfish.py`'s toolkit lookup, chain environment
   and failure checks (the closing "done" lines; the no-YR-gene case):
   - one `annotate` per family on the guarded sequence, without `-g` (no input models), with `-i <family tag>`. Write the
     family loci (coordinates, strand, family, profile, coverage) and starfish's proteins as evidence;
   - no `consolidate`.
3. **Captain calls, as Step 1 makes them** (the user, 2026-10-29: "step 1 run starfish for this task and step 0 should
   do the same"):
   - after the final models exist (T559 → T565 → T570), run `sketch` on Step 0's final GFF3, and the family `hmmsearch`
     with Step 1's command (`STARFISH_FAMILY_HMMSEARCH_OPTIONS`, `YRsuperfams.p1-512.hmm`), parsed by Step 1's
     `select_family_hits`. Import both from Step 1's modules; write no second search or selection rule;
   - the candidate captains are the proteins of Step 0's kept models at YR loci, and starfish's own YR protein at each YR
     locus with no kept model (T570 step 4). One search per input, as Step 1 runs one per genome;
   - write `report.starfish_captains` with Step 0 locus tags, `captain_family`, `family_evalue`, `family_bitscore` and
     the neighbourhood, in the shape Step 1 writes today. A captain at an empty locus has `gene_origin: "predicted"` and
     starfish's coordinates, as in Step 1, and links to T570's uncurated feature; it is never written as a gene.
4. **Skip in Step 1:**
   - `mining.py`, the `bgc_mining.smk` starfish rule and `server/pipeline_runner.py` check for a Step 0 report with a
     `starfish` block for the same input sha256;
   - when present, Step 1 records starfish as `skipped (ran in Step 0)` and carries Step 0's captain records into its
     report and the consolidation;
   - otherwise Step 1 runs starfish exactly as today (whole genomes, annotated input).
5. **Step 2:** `context_ingest.py` reads the same captain records. With Step 0 the captain gene is Step 0's own gene
   (`coord_source: "Step 0 gene model"`), so no overlap renaming is needed.
6. **Tests:**
   - Step 1 skips starfish only when a matching Step 0 starfish block exists (sha256 mismatch → it runs);
   - all six families run on a fixture;
   - Step 0 and Step 1 give the same `captain_family` for the same captain protein (one parser);
   - no MetaEuk model appears as a gene;
   - Step 1's existing starfish tests (T31, T79) still pass unchanged.

## Files

`src/funsuite_bgc_np/starfish.py` · `src/funsuite_bgc_np/gene_prediction/starfish_families.py` · `src/funsuite_bgc_np/mining.py` · `workflow/rules/bgc_mining.smk` ·
`workflow/rules/gene_prediction.smk` · `src/funsuite_bgc_np/server/pipeline_runner.py` · `src/funsuite_bgc_np/bgc_annotate/context_ingest.py` ·
`src/funsuite_bgc_np/consolidation/models.py` · `src/funsuite_bgc_np/consolidation/parsers/starfish.py` (import only) ·
`tests/test_starfish_step0.py` · `docs/gene_prediction.md`

## Verify

```bash
python -m pytest tests/test_starfish_step0.py tests/test_starfish.py -q
```

## Acceptance

- A Step 0 run writes starfish family loci for all six families and captain records on Step 0 genes.
- The following Step 1 run reports starfish as skipped and carries the same captains.
- A Step 1 run without Step 0 is unchanged.

Commit: `feat(gene-prediction): starfish families in Step 0; Step 1 skips starfish after Step 0 (T569)`

## Outcome

*Written by the session that runs this card.*
