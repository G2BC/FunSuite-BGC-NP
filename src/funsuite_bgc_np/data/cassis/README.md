# CASSIS / SMIPS bundled data

Upstream: SMIPS and CASSIS, Wolf et al., *Bioinformatics* 2016, 32(8):1138–1143,
DOI [10.1093/bioinformatics/btv713](https://doi.org/10.1093/bioinformatics/btv713);
<https://github.com/lu-p-us/smips>, <https://github.com/lu-p-us/cassis> (GPL-3.0).

## `smips_domains.json`

Holds only the `ipr_to_domain` table: the InterPro accession → SMIPS domain label mapping
(`%iprs` hash) of the upstream `smips.pl`, lines 72–142 of the `lu-p-us/smips` clone
`cfbd7fc`, transcribed one-to-one (44 entries; `tests/test_cassis.py` compares it against
the clone when `third_party/smips` is present). It is reference data only: the wrapper
(`src/funsuite_bgc_np/cassis.py`, T35) runs the real `smips.pl`, whose own table decides,
and no code path reads this file. Three of its accessions (`IPR020801`, `IPR020842`,
`IPR013624`) no longer exist in InterPro (checked against the InterPro API on 2026-09-23),
so current InterProScan releases never emit them; `smips.pl` simply never sees those hits.

## Removed in T18

- `smips_pfam.hmm`: 18 Pfam-A profiles (PF00109, PF02801, PF00698, PF00550, PF00501,
  PF00668, PF08659, PF14765, PF04449, PF00975, PF11991, PF02742, PF01222, PF08545,
  PF13193, PF08241, PF08242, PF04675) that a PyHMMER scan used in place of InterProScan.
  SMIPS is defined on InterProScan output (`PrositePatterns, SuperFamily, PfamA, SMART,
  TIGRFAM` with `-iprlookup`, `smips.pl:305`), not on this subset, so the file and the scan
  were deleted.
- The invented `domains` block of `smips_domains.json` (label → Pfam accession lists),
  which existed only to drive that substitute scan.

Both upstream CLIs are wrapped (`T32` for `cassis.pl`, `T35` for `smips.pl`); see
`src/funsuite_bgc_np/cassis.py`.
