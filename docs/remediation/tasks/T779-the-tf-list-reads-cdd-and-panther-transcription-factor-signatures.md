# T779 · The TF list reads the CDD and PANTHER transcription-factor signatures

**Status:** todo (decided 2026-11-11: the bZIP, middle-homology-region and Zn(II)2Cys6 signatures join the TF list, the F-box signature does not; ready to run)

**Feature:** BGC Annotate

BGC Annotate · effort S · depends on: T276 (the TF annotator and the PI's list), T484 (`tf_basis`, `dbd_detected`, the review flags),
T778 (the names of the same signatures) · spec: `docs/bgc_annotate.md` §15 and §6.2 P12, `docs/features_and_rules.md` BA-14,
`src/funsuite_bgc_np/resources/tf/README.md` · opened by the user's answer to T778 Q4, 2026-11-11

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Decided (the user, 2026-11-11)

Answering T778 Q4 (names from the signatures InterPro has not integrated), the user: "when bZIP of YAP, and bZIP (38 together), F-box (22),
Fungal transcription factor middle homology region (9) or PANTHER Zn(II)2Cys6 transcription factor (12) - the role is Transcription factor.
this signatures must be included together with the PFAM/INTERPRO list of transcription factor domains."

After Q1 below (the user removed the F-box), these four signatures join `resources/tf/tf_domains.tsv`, the PI's list (source `PI`, `curation_status` `confirmed`, this decision as the
reason), and a protein that carries one gets the TF call and the role `regulation` through P12, as a Pfam or InterPro entry of the list gives
it today:

| Signature | Member database | List role and flags | Treated like |
|---|---|---|---|
| cd14688, bZIP domain of Yeast Activator Protein (YAP) and similar proteins | CDD | `dbd` | PF00170 / IPR004827 |
| cd14686, bZIP domain of bZIP transcription factors | CDD | `dbd` | PF00170 / IPR004827 |
| cd12148, fungal transcription factor regulatory middle homology region | CDD | `dbd`, `tf_specific_non_dbd` | PF04082 / PF11951 |
| PTHR47785, ZN(II)2CYS6 TRANSCRIPTION FACTOR (EUROFUNG)-RELATED-RELATED | PANTHER | `dbd`, `tf_specific_non_dbd` | PF04082 / PF11951 |

The last two carry `tf_specific_non_dbd` because neither finds a DNA-binding domain: cd12148 is the middle homology region, and PTHR47785 is a
whole-protein family assignment (on the 12 genes it would move, InterProScan found no Zn(II)2Cys6 domain, PF00172 / IPR001138, and no
other InterPro entry). A call that rests on them
alone is a TF call at E3, as an MHR-only call is (decision 58 U7), and carries P12's review flag `tf_without_dbd_check_gene_model`. No new
mechanism, flag or role is added.

## Measured (2026-11-11, base `aa160648`, the kept EBC batch: 368 curated Starships, 25,294 genes)

Genes of the batch whose InterProScan rows carry the signature, and their role today:

| Signature | Genes | `regulation` today | Other role today |
|---|---|---|---|
| cd14688 (bZIP, YAP) | 44 | 6 | 38 `unknown_conserved` |
| cd14686 (bZIP) | 22 | 11 | 11 `unknown_conserved` |
| cd12148 (MHR) | 97 | 78 | 19 `unknown_conserved` |
| PTHR47785 (PANTHER Zn(II)2Cys6) | 44 | 32 | 12 `unknown_conserved` |
| **Any of the four** | **173** | 101 | **72 `unknown_conserved`** |

So about 72 genes move from `unknown_conserved` to `regulation`. 23 of them carry no bZIP, only the MHR or the PANTHER family, and so would
carry the review flag. Script: the session scratchpad's
`a11/tf_sigs.py` (read-only, the kept InterProScan evidence rows and the reports).

## Decided: the F-box signature stays out (the user, 2026-11-11, Q1: "remove it")

- **Q1. The F-box signature (CDD cd09917, "F-box domain superfamily").** The user named it with the TF signatures. The F-box is a motif of
  about 50 residues that binds Skp1: F-box proteins are the substrate-recognition subunits of SCF E3 ubiquitin ligases (Kipreos and Pagano,
  "The F-box protein family", Genome Biology 2000). It binds no DNA. It is in neither Shelest 2017's fungal TF list nor the MycoCosm list
  (PF00646 and IPR001810 are not in `tf_domains.tsv`). On the batch 65 genes carry cd09917, none is `regulation` today, and none carries one of
  the four TF signatures above. **Decided: not in the TF list.** It gets its name from T778 ("F-box domain-containing protein") and no
  role; the user removed it from the list of TF signatures.

## Task card

Files:
- `src/funsuite_bgc_np/resources/tf/build_tf_resources.py`: the four rows as data beside `PI_OWN_ADDITIONS`, each with its source, role,
  flags, the member database release it was checked against (CDD and PANTHER of the InterProScan 6.0.3.0 install) and this decision
- `src/funsuite_bgc_np/resources/tf/tf_domains.tsv` (written by the script, never by hand), `src/funsuite_bgc_np/resources/tf/README.md`
- `src/funsuite_bgc_np/bgc_annotate/tf.py`, only if a CDD or PANTHER accession does not already match through `match_accessions` (the index
  reads a match's signature accession, so it should)
- `docs/tf_list_validation.md`, `docs/bgc_annotate.md` §15, `docs/features_and_rules.md` BA-14, `docs/tools.md` (the TF list's row)
- `tests/test_annotation_tf.py`: real cut-down InterProScan matches of the batch, one per signature, and one protein with cd09917 only that
  gets no call (Q1)

Do:
1. Add the rows through the script. Its checks read the installed InterProScan's InterPro entries and Pfam data; give the CDD and PANTHER rows
   their own check against the member releases of the install, and keep the workbook check for the PI's sheets unchanged.
2. The list's sha256 is in the TF annotator's cache key (`tf_domains_sha256`), so a cached tree runs the annotator again: it reads the kept
   InterProScan run and runs DIAMOND against the known regulators, never InterProScan. Check that on a tree with kept caches.
3. Measure on that tree and with the read-only script over the batch: genes whose role becomes `regulation`, with their basis and flags, and
   genes whose role changes from anything but `unknown_conserved`. The second list must be empty, or each entry is explained.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`.

Commit: `feat(annotation): the TF list reads the CDD and PANTHER transcription-factor signatures`

## Outcome

(empty until the card is run)
