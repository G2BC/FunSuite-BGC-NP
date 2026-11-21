# T822 · Integrity check: what T820's review left for a decision

**Status:** done (t820-integrity-check). The user's answers: item 1 "follow all recommendations" (2026-11-20), built; of 2026-11-21: item 2 "a" (leave), item 3 "add" (built), item 4 "a" (no check), item 5 "b" (moved to card T824, which starts with the check of InterProScan's output), item 6 "a" (stop here)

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

## Outcome of item 1

Every model of the eighteen older rules was surveyed as T820's were (the reviewed UniProtKB entries of the model, `hmmsearch` at the gathering cutoff,
the rules' own allowed residues at the essential states): `MEASURED_T822` of `build_catalytic_rules.py` holds the counts and the lists, the build writes
each list as the model's `members_without` and a sentence of the counts into the rule's exceptions. 439 accessions on 31 models in all (with T820's);
eight models have none (PF00067, PF00172, PF00096, PF00082, PF00202, PF01212, PF00282, PF00450). VdtD of the viriditoxin cluster (A0A443HK52), aacG and
FDB34 are on the carboxylesterase list. For the best-copy ABC rule only the proteins with no intact domain are listed (31 of the 514 with a degenerate
one: the half transporters TAP1 and ABCG8 among them). Measured on the *Fusarium* replay: 4 genes keep E1 beside a degraded domain
(`e1_degraded_as_reference`; references FGM5, terpene cyclase 4, SubE, IliA).

## Outcome of items 2 to 6 (the user's answers of 2026-11-21)

- **Item 2 (a):** left as it is. Measured first on the *Fusarium avenaceum* replay: 3 genes have a characterized reference blocked by a degraded domain,
  all three Swiss-Prot entries that keep the residue the gene lost (a correct block); no MIBiG, MITE or FunBGCs reference is affected.
- **Item 3 (add):** P16's E2 sources gain `A01: [PF00026]` (policies 1.53.0). Measured: the 3 A01 peptidases of the run with a competent dyad
  (HG530_003853, HG530_003974, HG530_013749) rise from E3 to E2, nothing else moves; on the kept batch of 368 Starships nothing moves.
- **Item 4 (a):** no completeness check for MFS transporters.
- **Item 5 (b):** card T824; its first step, the check of what InterProScan 6 reports for a PIRSR or SFLD match, is done there.
- **Item 6 (a):** no further family survey.
