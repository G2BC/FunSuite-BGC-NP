# T567 · Pfam domain lookup on the DNA: six-frame scan, domain loci report, starfish-family domains for T570

**Status:** done (t567-step0-pfam-domain-lookup-on-dna, this commit; unit tier 9,820 passed, ruff 0, web tests 2,187 passed and the build, snakefmt and `snakemake -n` clean; the real command with the Pfam stage on the three Starships: the four golden runs passed byte for byte (no gene changes), domain loci reported, the one empty starfish-family locus registered uncurated; unverified: `funsuite setup --tools pfam` itself (installed through `bootstrap_pfam` into a scratch root, `--check-only` ready), the download branch against the real FTP at setup time, the PI's review of the mobile-element list)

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

## Decided (the user, 2026-10-30, board decision 67)

The pack's two open points were confirmed before this card was built:

- **The Pfam support rule stays removed.** A domain never creates or rescues a gene (T568 S4); the scan only reports.
- **Uncurated domains are registered per locus**: the hits of one family on one strand are merged when they overlap or lie within 1,000 bp,
  and a locus is empty when no kept model overlaps it on its strand. The scan therefore writes the empty loci of starfish's families as
  `uncurated` domain features in `domain_loci.gff3` (never a gene, a CDS or a pseudogene); T570 writes them into the final feature files.

Two details of the card were adapted to the code as it stands: the committed lists live in `src/funsuite_bgc_np/resources/gene_prediction/`
(the package has no `data/` directory since T65), and the scan's files are in `evidence/` beside the other evidence tables.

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

**Built** (policy 1.16.0; spec `docs/gene_prediction.md` §5a *As built (T567)*, data dictionary §14.AC; board decisions 65 and 67):

- `pfam_db.py` and the setup step `pfam` (`FUNSUITE_PFAM_DIR`, default `third_party/pfam`, after `interproscan`): Pfam-A **38.2** (30,134 families, `Pfam-A.hmm`, 2,246,909,846 bytes, sha256 `4b0da639...739e`, CC0) pinned by size and sha256. InterProScan 6.0.3.0's `data/pfam/38.2/pfam_a.hmm` is the very same file (its sha256 equals the decompressed official `Pfam-A.hmm.gz`, downloaded and compared on 2026-10-30; the gzip is pinned too: 418,160,514 bytes, sha256 `2d82087b...4dab`), so setup links it when it has the pinned sha256 and downloads the gzip otherwise. The pre-flight checks the manifest, the size and the HMMER3 header. antiSMASH's Pfam-A 35.0 is never used.
- `gene_prediction/pfam_scan.py`: six-frame stop-to-stop translation (segments of at least 30 aa), pyhmmer `hmmsearch` of every profile at the gathering thresholds with every CPU, envelopes mapped to 1-based nucleotide coordinates (both strands, all frames), `evidence/pfam_domain_hits.tsv`; then, once the genes are final, domain loci per family and strand (hits merged within 1,000 bp, decision 67), their link to the kept models (the rule of the starfish family loci), `evidence/domain_loci.tsv` and `domain_loci.gff3` (SO `protein_hmm_match`). **No gene is made from a domain.**
- `resources/gene_prediction/pfam_mobile_element_families.tsv` (188 families, `mobile_element_like`, made by `build_pfam_lists.py` from Pfam 38.2's names and descriptions minus a reviewed exclusion list, `curation_status: proposed`) and `pfam_starfish_families.tsv` (the eight Pfam entries of starfish's six families); the class is read from the lists, never matched by keyword at run time.
- An empty locus of a starfish family is **`uncurated`** (a domain feature in `domain_loci.gff3`, never a gene, CDS or pseudogene); every other empty locus is `domain_only`; a locus a kept model overlaps is `covered`.
- Wiring: stage 2c of `run_combined_strategy` (`pfam_stage`), `finish_step(pfam=)`, `_run_pfam_step` of the CLI (stage count + 1), `pfam` in `STRATEGY_TOOLS` of `combined` and `combined_evm` (so the web launcher, Snakemake's `onstart` gate and the CLI verify it), `SetupStep("pfam")` with its health check and bootstrap, `TOOL_DEFAULTS["gene_prediction"]["pfam"]`, `outputs.remove_previous_outputs`.
- Contract in `models.py`, `bgc.ts`, the dictionary and `dataIngestion.test.mjs`: `PfamScanRecord`, `PfamDomainLocus`, `PfamLocusStatus` and `GenePredictionReport.pfam_scan` (the field is not called `pfam`: the frontend guideline scan forbids a `pfam` field in the gene contract, T261, where it stood for the input file's Pfam notes). A report written before loads with `pfam_scan` empty.
- Licences: `NOTICE`, `docs/third_party_licenses.md` (Pfam, CC0, relnotes of the release), README and CLAUDE.md (the `FUNSUITE_PFAM_DIR` row).

**Measured** (real, 2026-10-30; the golden regression test runs the real `funsuite gene-prediction --strategy combined --cpus 4` with the Pfam stage; scan 18-22 s on 4 CPUs, the host busy with other jobs):

| Starship | Segments (aa) | Domains | Loci | Covered | Uncurated | Domain only |
| --- | --- | --- | --- | --- | --- | --- |
| SSB000002.1 | 589 (30,460) | 16 | 7 | 5 (PigL_N x3, TPR_10, DUF7779) | **1: DUF3435, 2,520-3,135 (+), `tyr`** | 1 (Dimer_Tnp_hAT, mobile-element-like) |
| SSB000003.1 | 833 (51,025) | 16 | 12 | 12 (DUF3435, DUF3723, DUF3723_N x2, Ferric_reduct, BCS1/AAA, ...) | 0 | 0 |
| SSB000004.1 | 442 (24,037) | 8 | 7 | 7 (the Dicer / helicase / RNase III domains) | 0 | 0 |

- **No gene changes:** the four golden runs (`combined` on the three Starships and `combined_host_models` on SSB000003.1) passed byte for byte (GFF3, GenBank, proteins, rejections); only the policy-version column of `GOLDEN.tsv` moved (1.15.0 to 1.16.0, T595's 1.14.0 to 1.15.0 before it).
- The only empty starfish-family locus of the three Starships is the weak DUF3435 (34.0 bits, two hits) of SSB000002.1: no kept gene overlaps it and it is registered `uncurated`. Every other starfish-family domain (DUF3435, DUF3723, DUF3723_N, Ferric_reduct of SSB000003.1) lies in a kept gene.
- Coordinates: a test maps every residue range back to the nucleotides on random sequences in all six frames and checks the translation against the genetic code, and plants a domain in each frame on both strands; 1, 2 and 4 CPUs give the same hits.

**Hooks left for T570** (`family_loci.py`, the family-domain choice): `PfamScanResult.hits` (`DomainHit`: family, strand, frame, envelope, scores), `pfam_scan.merge_domain_loci` / `link_domain_loci` (the loci and their link to kept models, one rule of "empty"), `read_list(STARFISH_LIST)` (accession to starfish family key, the eight entries T570 names), `report.pfam_scan.loci_list` and `evidence/domain_loci.tsv` / `.gff3` (with `status`, `starfish_family`, `models`), the family keys of the report's `starfish.loci` (T569) and `PfamDomainLocus.starfish_family` share one vocabulary. T570 adds starfish's own YR calls, the captain family and the final feature files and chooses their GenBank key and qualifiers.

**Not done / follow-ups:** (1) the web shows the scan only as a row of the Step 0 tool list (role `domain_scan`); the domain loci are in the report and the evidence files, not drawn. (2) `funsuite setup --tools pfam` was not run for real (setup is not run by the card sessions): the installation was made by `pfam_db.bootstrap_pfam` into a scratch root (a link to InterProScan's copy, 1.7 s) and `funsuite setup --check-only --tools pfam` was ready there; the download branch is tested with a synthetic pin and the official gzip's pin was checked by hand. (3) The mobile-element list is `proposed`: the PI reviews its 188 families and the 44 exclusions of the builder. (4) The scan runs in process with no time limit (pyhmmer has no timeout hook); on the largest accepted input (1.19 Mb) it is expected to take a few minutes. (5) `docs/gene_prediction.md` repeats the tail of §5a after §8 (a defect of the base, left alone).
