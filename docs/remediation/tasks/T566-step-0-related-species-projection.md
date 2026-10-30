# T566 · Related-species ortholog projection: closest proteomes (OrthoDB first, NCBI when missing), miniprot projection, `homology_projected` genes in empty loci

**Status:** done (t566-step0-related-species-projection, this commit; unit tier 9,683 passed + web 2,187 passed and built + ruff 0 + snakefmt/`snakemake -n` clean; real runs on the three Starships and a live NCBI fallback; goldens recorded again and `test_gene_prediction_regression.py -m integration` 24 passed, 1 skipped (the BGC Mining golden needs the antiSMASH databases, absent from the worktree); unverified: the fallback adopting a gene from fetched proteins on a real sequence, an exact-name taxon for inputs with no taxid)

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

**Built** (policy 1.14.0; spec `docs/gene_prediction.md` §5a *As built (T566)*, data dictionary §14.AB):

- `gene_prediction/related_species.py`: the closeness order (`same_species`, `same_genus`, `same_family`, `other`, `unknown` with no taxon) from the lineage columns of T562's table or the pinned NCBI Taxonomy (`taxdump` is now a pre-flight tool of `combined` and `combined_evm`); candidates from the complete intact miniprot alignments of OrthoDB proteins (MetaEuk already pre-selects every OrthoDB protein with a call, so no new search); an overlap with a kept model is protein evidence only; the rest are gated one at a time and adopted by closest rank, identity, CDS length, start, id; the NCBI fallback (only when the partition lacks the input's genus; at most 3 annotated assemblies, genus then family, RefSeq / reference / newest annotation; `NcbiFetcher.protein_package`; MetaEuk database of the fetched proteins, then miniprot).
- `homology_projected` genes name the protein and organism (`PredictedGene.projected_from`, GFF3 `projected_*`, `/inference` `similar to AA sequence:<RefSeq|INSD|OrthoDB>:<protein>`); `related_species` in the report; `candidates/projection.tsv`.
- Contract in `models.py`, `bgc.ts`, the dictionary and `dataIngestion.test.mjs`; golden reports of the web regenerated (`tests/gene_prediction_testkit.py`).

**Measured** (spec §5a): with host models 0 genes added on SSB000004.1, SSB000003.1 and SSB000002.1 (the projections all overlap kept genes); without host models SSB000003.1 gains the two genes T565's host models retrieved (24 -> 26, same species); the live fallback on SSB000004.1 with the genus *Hamigera* fetched 3 RefSeq proteomes (30,502 proteins), MetaEuk selected 3 and miniprot aligned them, none a complete intact model, 12.7 s.

**Goldens** (T554): `combined` and `combined_host_models` recorded again (T565 and T566 change them: curation attributes on the GFF3, SSB000003.1 `combined` 24 -> 26 genes) and the single-predictor goldens recorded again for the one policy version a test demands (their files did not change, only the version column).

**Not done / follow-ups:** (1) an input with no taxon id has an unknown order (SSB000002.1: `Taxonomy-TaxID :: not written`, although its own proteome *P. flavigenum* is in OrthoDB at identity 1.0); an exact scientific-name lookup in the pinned NCBI Taxonomy would rank it, but the card says unknown, so it needs a decision. (2) The sample sheet's taxon column does not reach the guard (only the record's taxon is read). (3) No real run adopted a gene from fetched proteins (unit-tested with stand-ins for NCBI and the two programs).
