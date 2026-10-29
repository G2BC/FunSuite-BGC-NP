# T567 · Pfam domain lookup on the DNA: six-frame scan, domain loci report, starfish-family domains for T570

**Status:** todo (T568 S4 and S7 decided 2026-10-29: no gene from a domain; starfish-family domains in empty loci are
registered as uncurated features by T570)

**Feature:** Step 0 · Gene Prediction · lane Evidence

Setup + Python · effort M · depends on: T561 (N10), T568 (S4), T551 (gate), T559 (rescue), T566 (projection); feeds T570

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["gene_prediction"]`, and a change bumps the Step 0 policy version; reports written before the card load unchanged; a card
lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line. Anything this card marks
*unverified* is checked against the named upstream source at the pinned release before it is coded, never guessed.

## Why this card exists

The user proposed on 2026-10-29 a lookup for conserved domains directly on the DNA, for loci without an annotated host
and for loci left empty. It needs no host and no related proteome.

## Evidence

**Claude Science diagnostic, 2026-10-29** (Pfam-A 38.2, the current release, dated 2026-01, 30,134 families; pyhmmer
0.12.3 `hmmsearch` at the gathering thresholds; 153,352 six-frame segments of at least 30 aa from 103 Starships, 9.19 M aa;
530 s wall on 10 threads):

- **Missed genes:** 4 of the 82 (4.9%) carry a domain, and the DNA scan finds all 4. 3 are not reached by projection.
- **Found genes:** the DNA scan detects a domain in 46.5% of them, against 48.0% for the protein scan.
- **Domain-only loci:** 713, outside any host CDS, on 93 Starships. They are mostly mobile-element families: DDE_1 78,
  RVT_1 55, HTH_Tnp_Tc5 47, HTH_psq 41, RNase_H 31, DUF3435 29.
- **FunSuite's Pfam copies today:** antiSMASH's pressed Pfam-A 35.0, and the Pfam release bundled with InterProScan
  (used by T277).

## Task

1. **Database:** Pfam-A at the current release (38.2 on 2026-10-29), installed by `funsuite setup`.
   - Pin the release, URL, size and sha256.
   - Reuse InterProScan's Pfam file when it is the same release (sha256 check). Never use antiSMASH's 35.0 for this step.
2. **Scan** (`gene_prediction/pfam_scan.py`), on the guarded sequence:
   - six-frame stop-to-stop translation, keeping segments of at least `TOOL_DEFAULTS["gene_prediction"]["pfam"]["min_segment_aa"]`
     (30);
   - pyhmmer `hmmsearch` with `bit_cutoffs="gathering"`, using all cores (the thread-invariance test applies);
   - envelopes mapped to nucleotide coordinates.
3. **No gene from a domain** (T568 S4: "don't do it"). This card adopts no candidate because of a domain hit.
4. **Domain loci for T570:** `domain_loci.tsv` and `domain_loci.gff3`.
   - Each locus carries its families and a `mobile_element_like` class. The class comes from a committed list of Pfam
     accessions; this card writes the list with its source, never by keyword matching at run time.
   - The hits of starfish's families (T568 S7: DUF3435, DUF3723, DUF3723_N, Ferric_reduct, Myb_DNA-binding, NACHT, HET,
     Patatin) go to T570, which registers those in empty loci as uncurated domain features. Other families stay in the report.
     This card writes no gene and no feature itself.
5. **Tests:** the coordinate mapping on both strands and all frames; a known domain in a fixture; thread invariance.

## Files

`src/funsuite_bgc_np/setup_tools.py` · `src/funsuite_bgc_np/gene_prediction/pfam_scan.py` · `src/funsuite_bgc_np/gene_prediction/rescue.py` ·
`src/funsuite_bgc_np/gene_prediction/related_species.py` · `src/funsuite_bgc_np/data/gene_prediction/pfam_mobile_element_families.tsv` ·
`src/funsuite_bgc_np/defaults.py` · `docs/gene_prediction.md` §5a · `tests/test_pfam_scan.py`

## Verify

```bash
python -m pytest tests/test_pfam_scan.py -q
```

## Acceptance

- Minus-strand and frame-2 hits map to the right nucleotides (test).
- This card writes no gene; every domain locus reaches T570 with its families and class.
- The Pfam release is recorded in the report.

Commit: `feat(gene-prediction): Pfam domain lookup on the DNA (T567)`

## Outcome

*Written by the session that runs this card.*
