# T570 · Family-domain model choice at family loci, and uncurated starfish-family domains in empty loci

**Status:** todo (T568 decided 2026-10-29)

**Feature:** Step 0 · Gene Prediction · lane Families

Python · effort L · depends on: T568 (S3, S4, S7), T558 (miniprot), T559 (combined), T565 (curation), T566 (projection), T567 (Pfam), T569

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

This card makes the user's decisions of 2026-10-29 concrete (T568). starfish's gene families must be well predicted, and
Pfam domains of starfish's families found where no gene model exists are registered at their location, tagged
`uncurated`. No gene is made from a domain (S4), and no pseudogene is called (S7).

## Evidence

**Claude Science diagnostic, 2026-10-29** (see T568 for the methods):

- **Family loci:**
  - choosing the most complete domain among gate-passing candidates gives intact, domain-complete models for 197 of 206
    host family genes (194 with the predictors alone);
  - YR-complete captain models: 62 of 79 loci with the predictors, 70 of 79 adding starfish's candidates;
  - exact structure: about 27% (55–57 of 206).
- **Repaired projections:** miniprot projections of starfish's family references, extended to ATG and stop, pass the
  intact rules at 52–85% per family. starfish's MetaEuk models do not (YR 1 of 96).
- **Pfam domain-only loci:** an intact predictor model carrying the domain exists at 292 of 398 non-mobile-element loci,
  and at 14 of 29 captain DUF3435 loci. 13 of the other 15 carry lesion-flagged YR alignments.
- **Registrations expected** under T568 S7 and the user's additions, on the 103 benchmark Starships (against the
  predictors' raw models; hits merged per family and strand, gap 1 kb): 12 empty loci on 11 Starships.
  - YR 6: 4 carry a starfish YR call, named prometheusFam (2) and hephaestusFam (2); 2 carry DUF3435 only. 4 of the 6
    are captain loci of the benchmark.
  - DUF3723 5 (one of them DUF3723_N only), Ferric_reduct 1; MYB, NLR and PLP 0.
  - A per-hit rule would register 41 hits on 24 Starships, many of them beside a gene that has a model.
- **Captain families from starfish** (Step 1's family `hmmsearch`, HMMER 3.4, and Step 1's `select_family_hits`):
  every starfish YR protein of the reproduction gets a family (96 of 96). At the 66 benchmark captain structures where
  starfish has a YR protein, its family equals the family of the host captain protein (66 of 66; 2 have no starfish
  protein).

## Task

1. **Family loci** (`gene_prediction/family_loci.py`): the union of T569's starfish family loci and T567's hits of
   starfish's Pfam families, merged per strand. Each locus carries its families.
2. **Repaired projections** (`gene_prediction/repair.py`, pure):
   - miniprot (T558 settings) aligns the starfish family references, plus the evidence proteins carrying the locus's Pfam
     family, to the locus;
   - each intact alignment is extended in frame to the most upstream ATG before an in-frame stop, and to the next stop;
   - extensions are capped by `TOOL_DEFAULTS` and stop at the sequence ends, where the model stays partial (T544 D2);
   - `method: funsuite-heuristic:orf-extension`.
3. **Family-domain choice** (T568 S3 as decided) over gate-passing candidates:
   - predictors, including models the consensus dropped;
   - host models, with the host-precedence rule and `host_model_conflict (domain_incomplete)`;
   - related-species projections and repaired projections.

   Domain coverage uses each family's HMM (Pfam or starfish's), with `hmmsearch --max` semantics and fixed Z/domZ, as in
   truth v3's YR scorer.
4. **Uncurated starfish-family domains** (T568 S7 as decided).
   - **Domain hits:** the Pfam 38.2 hits of starfish's families (T567): DUF3435 PF11917, DUF3723 PF12520, DUF3723_N
     PF29418, Ferric_reduct PF01794, Myb_DNA-binding PF00249, NACHT PF05729, HET PF06985, Patatin PF01734. For YR, also
     starfish's YR calls (T569 step 2, starfish's own profiles), as the user asked: "for captains, use also the
     personalized HMMs". The list is committed with these accessions.
   - **Loci:** after the final models exist, the hits of one family on one strand are merged when they overlap or lie
     within `family_domain_merge_gap_bp` (1,000 bp, measured) of each other. A locus that no kept gene model overlaps on
     its strand is empty. A hit beside a kept model, in a locus that model overlaps, is not registered.
   - **Registration:** each Pfam hit in an empty locus is written as a domain feature at its coordinates: the Pfam
     accession, name, envelope, score and frame, with `status=uncurated`. A starfish YR call there without a DUF3435 hit
     is written the same way over its span, with the family profile as its domain. It is never a gene and has no CDS.
   - **Captain family:** a feature at an empty YR locus carries the family that T569 step 3 gives starfish's YR protein
     there (`captain_family`, `family_evalue`, `family_bitscore`), as Step 1 labels a captain with no input gene. With no
     starfish YR call, or no profile hit at E ≤ 0.001, it is null (`no_family_hit`), as in Step 1.
   - Choose the GenBank feature key, the GFF3 type and the qualifiers from the current INSDC Feature Table and Sequence
     Ontology, and check that Step 1's tools ignore the feature. *Verify* each; nothing here is fixed.
   - Pseudogenes are not identified (S7). The lesion loci of T558 stay in the report as decided in T544 D7.
5. **Report and outputs:** per locus, the families, the candidates and their coverage, the source chosen and the reason;
   `family_loci.tsv`; GFF3 attributes `family`, `family_domain_coverage`, `choice`.
6. **Tests:** the choice tie rules; ORF extension on both strands, including a partial at a sequence end; a registered
   uncurated domain on both strands and all frames; a domain inside a kept model that is not registered; a hit within
   the merge gap of a kept model's locus that is not registered; an empty YR locus with and without a starfish family.

## Files

`src/funsuite_bgc_np/gene_prediction/family_loci.py` · `src/funsuite_bgc_np/gene_prediction/repair.py` · `src/funsuite_bgc_np/gene_prediction/strategies.py` ·
`src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/consolidation/models.py` · `docs/data_dictionary.md` · `docs/gene_prediction.md` §5a ·
`tests/test_family_choice.py` · `tests/test_orf_extension.py`

## Verify

```bash
python -m pytest tests/test_family_choice.py tests/test_orf_extension.py -q
```

## Acceptance

- Every family locus has a chosen model, or a registered uncurated domain, or neither, with the reason.
- No MetaEuk model is written, and no gene is made from a domain hit.
- Extension never crosses an in-frame stop.
- A registered domain never lies in a locus that a kept model overlaps on its strand (test).
- Every registered YR domain has a `captain_family` from Step 1's search and parser, or `no_family_hit`.

Commit: `feat(gene-prediction): family-domain choice and uncurated starfish-family domains (T570)`

## Outcome

*Written by the session that runs this card.*
