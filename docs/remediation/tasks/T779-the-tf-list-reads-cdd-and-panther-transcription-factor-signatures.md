# T779 · The TF list reads the CDD and PANTHER transcription-factor signatures

**Status:** done, parts 1 and 2 (branch `t779-tf-list-cdd-panther-signatures`, commits `80062f20` and the one after it): the four decided signatures are in `tf_domains.tsv`, written by the script (72 batch genes `unknown_conserved` to `regulation`, none from another role); the mining of other TF signatures is a read-only proposal table; decision needed: the mined candidates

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

## Added (the user, 2026-11-11)

The user, once the four rows were decided: "include in T779, transcription-factor signatures. Mining for other TF signatures not included in
the original list and could give a role for genes." This part is a **read-only mining step that proposes**: no mined signature is added to
`tf_domains.tsv`; the four decided rows stay the only additions. The script is `src/funsuite_bgc_np/resources/tf/mine_tf_candidates.py` (no
network), its table `tf_candidates_proposed.tsv`, both described in `resources/tf/README.md`. Sources, in tiers: (1) InterPro entries that
InterPro2GO (InterPro 110.0) maps to GO:0003700 or a descendant, read through the pinned Gene Ontology, and their member signatures; (2)
entries mapped both to DNA binding and to regulation of DNA-templated transcription; (3) unintegrated CDD, PANTHER, SUPERFAMILY, Gene3D and
SMART signatures seen on batch genes whose name states a DNA-binding TF domain (a keyword, flagged as such). What the list matches is left out.

## Decision needed

Which of the proposed signatures join the TF list (rows of `tf_candidates_proposed.tsv`, each with its proposed role and flags). A
candidate joins by one entry of `SIGNATURE_ADDITIONS` in `build_tf_resources.py` and a rebuild with `--reuse-known-regulators`. Also open
from part 1: whether the CDD middle homology region cd12148 should count as the fungal-specific domain in the Zn(2)Cys(6) subtype
(`tf_subtype`, `possible_split_tf`), which would be a change of the mechanism the user said not to add.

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

**Part 1: the four decided signatures** (branch `t779-tf-list-cdd-panther-signatures`).

- `src/funsuite_bgc_np/resources/tf/build_tf_resources.py`: the four rows are data (`SIGNATURE_ADDITIONS`, beside `PI_OWN_ADDITIONS`),
  checked against InterPro 110.0's catalogue and the install's own member releases (CDD 3.21 `cddid.tbl`, PANTHER 19.0 PAINT annotation and
  tree of the family; the releases are pinned as constants and the build stops on any difference) and appended after the workbook's 189 rows;
  `check_workbook` of the PI's two sheets is unchanged. `tf_domains.tsv`: 193 rows, **only the four new lines differ** (`git diff`: 4 insertions,
  0 deletions); `te_domains.tsv` and `known_regulators.tsv` are byte for byte what they were.
- **UniProt drift (not committed).** A rebuild from a fresh cache rewrote `known_regulators.tsv` (81 of 93 rows: entry versions moved on, for
  example Q9Y7D3 78 to 79) and the validation document. Those were discarded. The script gained `--reuse-known-regulators`, which reads the
  committed `known_regulators.tsv`, asks UniProt nothing and leaves the file untouched; with it the script, run with no signature at all,
  reproduces the committed `tf_domains.tsv`, `te_domains.tsv` and `docs/tf_list_validation.md` byte for byte. The one thing it did not
  reproduce was the T488 paragraph of the document, which T488 had added by hand and not to the script: it is in the script now.
- `bgc_annotate/tf.py`: no matching change was needed (`read_run` indexes `signature.accession`, which for CDD is `cd14688` and for PANTHER the
  family `PTHR47785`, the subfamily model being in `model-ac`). One small change for a consequence: the counts table in the PI's workbook layout
  would have listed the four under the `(Shelest, 2017)` sheet, so `tf.sheet_of` puts them on a sheet `PI additions` after the workbook's rows.
- Tests (`tests/test_annotation_tf.py`, 98 tests, 0 failures; with the old list file 14 of them fail): real InterProScan 6.0.3.0
  matches of eight Starship proteins (`tests/fixtures/annotation/transcription_factors/signatures/`, README there) through `read_run`, the rule rows
  and a whole BGC Annotate run with reconciliation: all seven proteins with a signature get `regulation` at E3, the three that rest on cd12148 or
  PTHR47785 alone get `tf_without_dbd_check_gene_model` and the four with a DNA-binding family do not; the F-box protein (cd09917 alone) gets no
  row and no TF call; a PANTHER subfamily model matches by the family; a changed list moves the cache key and re-runs the reading and DIAMOND,
  with no InterProScan chunk; the script's check fails on a wrong release, a wrong database, an integrated signature, a missing file.
- Docs: `docs/tf_list_validation.md` (a section on the four, the F-box and the releases), `docs/bgc_annotate.md` §15 (items 1, 2, 3, 5, 12 and the
  new 13) and the references table, `docs/features_and_rules.md` BA-14, `docs/tools.md`, `resources/tf/README.md`, the fixture README.

*Measured* (read-only replay of `_reconcile` on the kept evidence tables of the 104 batch Starships whose InterProScan run holds one of the
four signatures, 11,710 genes; the transcription_factors rule rows recomputed from the kept JSON with the new list, every other annotator's
rows as kept; the replay with the kept rows gives the kept role and level of all 11,710 genes, 0 differ): **72 genes change from
`unknown_conserved` to `regulation`** (70 at E3, 2 at E1 where the reference homology already named them), **0 change from any other role**,
and nothing else changes in a role, level or class. 23 of them rest on cd12148 or PTHR47785 alone and gain `tf_without_dbd_check_gene_model`
(2 of the 23 also `possible_split_tf`); 49 have a DNA-binding family. Their products do not change (naming is T778's).
Not run: the full pipeline on the batch (there are no caches) and a rebuild of the known-regulator database.

*Noticed, not changed* (no new mechanism was asked for): `tf_subtype` reads PF04082 / PF11951 alone as the fungal-specific domain of a
Zn(2)Cys(6) protein, so a Zn(2)Cys(6) protein with cd12148 reads `no_fungal_specific_domain`, and a neighbouring MHR-only gene can then get the
review flag `possible_split_tf` (2 of the 72 did). Whether cd12148 should count there is a question for the user.

**Part 2: the mined candidates** (proposals only; nothing reads the table, nothing is added to the list).

- `mine_tf_candidates.py` (deterministic, no network, reads the install, the pinned GO and optionally a batch folder), its table
  `tf_candidates_proposed.tsv` (`git add -f`; 79 rows, `curation_status` `proposed`, made with the 368-Starship batch) and the rows of
  `resources/tf/README.md`. Tests: `tests/test_tf_candidates.py` (36 unit tests on excerpts of the real files, 84 KB, in
  `tests/fixtures/annotation/transcription_factors/mining/`, and one `integration` test that passes with the installs here): the tiers,
  what the list matches is left out, the TE rule, the batch counting, the ranking, the same bytes for the same input, that the list
  loader opens `tf_domains.tsv` and `te_domains.tsv` alone and no module but the script names the table, and that no candidate is
  already in the list.
- **Counts** (InterPro 110.0, GO release 2026-08-05; the list as it stands, the four decided rows included). Tier 1: 286 InterPro
  entries and 369 member signatures; tier 2: 102 entries and 152 member signatures; tier 3 (keyword, seen in the batch): 51 signatures.
  Most of tiers 1 and 2 are animal, viral or bacterial families no Starship gene carries: **in the table (carried by at least one of the
  25,294 batch genes) tier 1 has 12 entries and 14 member signatures, tier 2 has 1 and 1, tier 3 has 51**; 33 are proposed `dbd`, 46
  `conditional`, none `not_tf`. No candidate is a transposable-element domain by `te_domains.tsv` or by name (the InterPro2GO TF mapping
  does not reach them), and none of the `dbd` ones has a gene that also carries a TE Pfam family.
- **Top candidates** by the genes they would move (`unknown_conserved` genes with no `dbd` entry of the list): the `dbd` ones are
  IPR051059 "Transcription factor verF-like" (26 batch genes, 3 moved; with PANTHER PTHR40626), IPR040167 "Transcription factor CP2-like"
  (16, 3; PTHR11037), IPR039355 "Transcription factor GATA" (13, 3; PTHR10071), PTHR37012 "B-ZIP transcription factor (EUROFUNG)-related" (6, 2), IPR030456 "Fork head
  domain conserved site 2" (2, 2; PS00658), IPR050987 "ABC-transporter-regulating transcription factor-like" (18, 1; PTHR46910 PDR1), PTHR23235 (Kruppel-like TF, 1), PTHR37540 (ACR-2, 1),
  PTHR40618 (B-ZIP, 1). The rows with the most genes are keyword-based tier 3 or superfamily rows proposed `conditional` that are not TF
  domains: cd18186 (a BTB domain, 70 genes), Gene3D CCHC zinc finger (G3DSA:4.10.60.10, 54 of 117, the rest `te_derived`), Gene3D
  "Homeodomain-like" (G3DSA:1.10.10.60, 26 of 361; 182 are `te_derived`), the FHA domain (21), HIT/MYND zinc finger (20).
- **Genes that would move to `regulation` if every `dbd` candidate were accepted: 17** (the 14 `dbd` rows that move a gene; 12 genes come from tier 1 rows and 5 from tier 3 rows), **17 with and without the TE-confusable candidates** (none is flagged) and 17 without the genes that
  carry a TE family (none does). If every one of the 79 rows were accepted as `dbd` the bound is 256 genes, 239 of them from rows
  proposed `conditional`. These are upper bounds read from the kept evidence: reconciliation's class precedence was not replayed for them
  (it was for the four decided rows, where 72 of 72 genes moved).
- Not verified: the proposed roles and flags are keyword rules (the tier 3 ones rest on a name only); the table was made with the batch of
  this Mac, which is not in the repository, so a rebuild elsewhere needs the same results folder (`--batch`).
