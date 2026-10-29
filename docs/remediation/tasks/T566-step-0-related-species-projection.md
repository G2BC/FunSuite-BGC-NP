# T566 · Related-species ortholog projection: closest proteomes (OrthoDB first, NCBI when missing), miniprot projection, `homology_projected` genes in empty loci

**Status:** todo (waits for T561 N8, N9)

**Feature:** Step 0 · Gene Prediction · lane Host models

Python + network · effort L · depends on: T561 (N8, N9), T562, T563, T558, T565; T564 (shared NCBI fetch, cache and board-rule exception)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user decided on 2026-10-29 that when no host genome is available, each Starship is searched for orthologous genes in
closely related species. The user also asked how to reduce the 82 benchmark genes that every predictor missed.
Projecting related-species proteins is the measured route; how much it reaches is below.

## Evidence

**Claude Science diagnostic, 2026-10-29** (DIAMOND 2.2.8 against the OrthoDB v13.0 partition; miniprot 0.18 projection of
the top five other-species homologs; truth v3):

| Scenario | Missed by all 5 (82): any overlap | Coverage ≥ 0.5 | Intron chain | Exact CDS | Found genes (1,866): coverage ≥ 0.5 |
| --- | --- | --- | --- | --- | --- |
| Other species | 23 | 21 | 10 | 6 | 1,384 (74.2%) |
| Other genera only | 7 | 6 | 3 | 1 | 885 (47.4%) |

- Residual missed genes: 82 (4.1%) → 59 (3.0%) with other-species projections, or 75 (3.8%) with other genera only.
- The homologs were selected with the known protein, so the rates are optimistic.
- Closest proteome in the local partition, for the 4,673 Starships: the same assembly for 3.2%, the same species for 75.5%,
  and the same genus for 20.7%.
- miniprot timing: 7,071 proteins against 11.7 Mb of Starships took 179.7 s wall (543.7 CPU-s).

## Task

1. **Closeness order** (`gene_prediction/related_species.py`).
   - From the input's organism taxid (sample sheet, GenBank `db_xref`, or EXP-01 metadata), rank the partition's organisms
     as same species > same genus > same family > rest. Use the lineage columns of T562's organism table, never a guess
     from names.
   - With no taxid, the order is `unknown`, and all organisms are equal.
2. **NCBI fallback** (N8 A): only when the partition holds no organism of the host's genus.
   - Fetch through T564's fetch layer (cache, provenance, `--offline`, the board-rule exception) the protein sets of at
     most 3 nearest annotated assemblies: same genus, then family; RefSeq first; reference/representative first; newest
     annotation release.
   - Record each accession.version and annotation release.
3. **Search and projection.**
   - MetaEuk's hits (T563) select the candidate proteins, with the fetched sets added to its database for this run.
   - miniprot (T558 settings) aligns them.
   - Intact alignments become candidate models with `source=homology_projected`, the protein accession and organism, and
     the closeness rank.
4. **Adoption** (N9 as decided).
   - Projected candidates pass the gate.
   - In a locus with no model left after curation (T565) and rescue (T559), the best candidate is adopted. The order is:
     the closest rank, then the higher identity, then the longer CDS, then the lower start.
   - Projected candidates that overlap kept models count as protein evidence only.
5. **Report:** the closeness ranks used, the NCBI fallbacks (with accessions), the counts adopted and rejected, and the
   per-gene `source`, protein and organism.
6. **Tests:**
   - ranking on a 6-organism table;
   - adoption tie rules;
   - an offline run without the fallback is recorded, not failed;
   - a fixture run reproduces the recorded projected models.

## Files

`src/funsuite_bgc_np/gene_prediction/related_species.py` · `src/funsuite_bgc_np/gene_prediction/ncbi_fetch.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` ·
`src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/consolidation/models.py` · `docs/gene_prediction.md` §5a · `docs/data_dictionary.md` ·
`tests/test_related_species_projection.py`

## Verify

```bash
python -m pytest tests/test_related_species_projection.py -q
```

## Acceptance

- Every adopted projected model names its protein and organism.
- No projected model overlaps another kept model.
- The NCBI fallback is used only when the genus is absent from the partition (test).

Commit: `feat(gene-prediction): related-species ortholog projection for empty loci (T566)`

## Outcome

*Written by the session that runs this card.*
