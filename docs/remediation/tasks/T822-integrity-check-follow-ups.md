# T822 · Integrity check: what T820's review left for a decision

**Status:** todo (each item needs the user's yes or no; found by T820's review)

**Feature:** BGC Annotate · the integrity check (BA-9)

Python · effort M (the items are independent) · depends on: T820 · spec: `docs/bgc_annotate.md` §4.4, §6.2 P16, §16

1. **`members_without` for the eighteen older rules.** T820 measured, for its nine rules, the reviewed UniProtKB entries
   with a domain that lacks an essential residue, and P16 keeps the E1 of a gene whose reference is one of them
   (`e1_degraded_as_reference`). The older rules have no list, so a gene whose characterized reference naturally lacks the
   residue still loses E1 (VdtD of the viriditoxin cluster on the carboxylesterase rule is the known case). Measure them
   the same way (the survey is `hmmsearch` of the model at its gathering threshold over the reviewed entries) and add the
   lists to the curation. No decision of substance: say yes and it is built.
2. **References that are no UniProtKB entry.** The list holds UniProtKB accessions, so a gene whose E1 reference is a MIBiG,
   MITE or FunBGCs protein is never excused. Options: (a) leave it; (b) at `funsuite setup --tools refhits`, run the rules
   over the reference databases and record each reference's own label per model, so that P16 compares the gene with its
   reference directly (the principled form of the guard; a builder-version change of `refhits`, so every reference cache is
   made again).
3. **Family A01 as an E2 source.** P16's `e2_sources` raise a MEROPS family to E2 when its Pfam domain is `competent`
   (S08, S09, S10). T820's rule `aspartic_peptidase_a1_dyad` (PF00026) makes the same possible for A01. It moves levels,
   so it is the user's call.
4. **A completeness check for MFS transporters.** No residue is shared by the superfamily; the run already records the
   transmembrane helix count (on the *Fusarium avenaceum* run: 12 helices in 48 of 68 MFS genes, 14 in 12, 13 in 2, 9 to
   11 in 5, 17 in 1). A domain-integrity verdict `truncated_model` below a floor is possible; the floor needs calibration
   on characterized transporters and a decision on what a 9-helix MFS protein is.
5. **InterProScan's own site rules as a second source.** PIRSR and SFLD annotate residues themselves; 105 of the 237 enzyme
   genes that had no verdict before T820 carry a PIRSR or SFLD match. Today they are only cross-referenced beside a site
   (`upstream_sites`). What a PIRSR match guarantees about its residues was not verified here: read InterProScan 6's PIRSR
   module before deciding.
6. **Regulators and other families not surveyed.** GATA has no sourced zinc site in UniProtKB (a paper would have to be
   cited by residue); homeobox, Myb, bZIP and the amino acid permeases, mitochondrial carriers and channels were not
   surveyed (one to six genes a family on the run measured).
