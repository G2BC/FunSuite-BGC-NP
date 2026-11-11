# T779 · The TF list reads the CDD and PANTHER transcription-factor signatures

**Status:** done (branch `t779-tf-list-cdd-panther-signatures`, commits `80062f20`, `f0607a75`, `68f6f690` and the fourth one after it: the four decided signatures, the mining as a proposal table, the user's decision on the mined candidates and, the same day, on the last two points: the AflR region joins the list and the TF family label prefers a domain or family row to a superfamily; 208 rows in `tf_domains.tsv`; replay on the 368-Starship batch: 95 genes `unknown_conserved` to `regulation`, none from another role; unit tier, ruff and local CI green; not run: the full pipeline on the batch)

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

## Decided (the user, 2026-11-11, on the mined candidates: "follow all recommendations")

- **Group A, whole-protein TF families: join as `dbd` + `tf_specific_non_dbd`** (the treatment of PTHR47785; a call resting on one alone is E3 with
  `tf_without_dbd_check_gene_model`): IPR051059, PTHR40626, IPR040167, PTHR11037, IPR039355, PTHR10071, PTHR37012, PTHR40618, IPR050987,
  PTHR46910, PTHR37540, PTHR23235.
- **Group B, DNA-binding homologous superfamilies: join as `dbd`** like the superfamily `dbd` entries (flag `superfamily_suspected`; decision 61,
  `tf_superfamily_only_counts_as_dbd` is true): IPR036864 and IPR046347. Their members SSF57701, G3DSA:4.10.240.10 and SSF57959 are
  integrated in them in InterPro 110.0, so none got a row of its own.
- **Group C, rejected:** the PROSITE patterns and conserved sites (IPR030456, PS00658, IPR017970, PS00027) and every protein-interaction, RNA-binding or
  keyword-only domain (BTB, CCHC, homeodomain-like, FHA, HIT/MYND, RING, NmrA, MIZ, glucocorticoid-receptor-like, and the other tier 3 keyword rows).
- **Group D, deferred:** every row that moves no gene of this batch waits for the whole-Starbase annotation.
- The decisions are recorded in `tf_candidate_decisions.tsv`, which `mine_tf_candidates.py` reads so a run does not propose them again.
- **cd12148 counts as the fungal-specific domain of the Zn(2)Cys(6) `tf_subtype`**, as PF04082 and PF11951 (the same middle homology region).

## Decided (the user, 2026-11-11, "follow recommendations": the last two points)

- **The AflR region joins the list:** IPR013700 ("Aflatoxin regulatory protein") as `dbd` + `tf_specific_non_dbd`, the treatment of the middle homology region. The Pfam family
  PF08493 is integrated in IPR013700, so only the entry has a row. Both are `accepted` in `tf_candidate_decisions.tsv` (group E); the candidates table holds the 9
  deferred rows and nothing undecided. It does **not** count as a fungal-specific domain of the Zn(2)Cys(6) subtype: InterPro's own words are "This domain is found in the
  aflatoxin regulatory protein (AflR) and related fungal sequences ... It occurs together with the fungal Zn(2)-Cys(6) binuclear cluster domain", while it describes the
  middle homology region (IPR007219) as "present in the large family of fungal zinc cluster transcription factors".
- **The TF family label (`subclass`) prefers a Domain or Family row to a homologous-superfamily row,** the longest id still deciding within each kind. It is chosen in
  `reconcile._subclass`; the preference is data of the class map (`subclass_prefer`, class map 1.10.0), and the class map's sha256 is part of the reconciliation version.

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

*Noticed in part 1* (settled by part 3): `tf_subtype` read PF04082 / PF11951 alone as the fungal-specific domain; the user decided that cd12148 counts too (below).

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

**Part 3: the user's decision on the mined candidates** (third commit).

- `build_tf_resources.py`: `SIGNATURE_ADDITIONS` holds the 14 picks (12 of group A, 2 of group B) beside the four, each with its decision, origin and, for a
  PANTHER family an InterPro entry integrates, `integrated_in`; the check now covers InterPro entries (catalogue = release) and an integration
  that differs from the one recorded stops the build. Rebuilt with `--reuse-known-regulators` and the pack: `tf_domains.tsv` gained 14 rows
  (207; 14 insertions, 0 deletions), `te_domains.tsv` and `known_regulators.tsv` are byte-identical. The four PANTHER families beside their
  InterPro entries are redundant for matching (a match carries the entry) but follow the user's list and the workbook's Pfam-beside-entry convention.
- `tf.py`: `FUNGAL_SPECIFIC_SIGNATURES` / `FUNGAL_SPECIFIC_ENTRIES` (cd12148 in the first, the values of `FUNGAL_SPECIFIC_DOMAINS` in the second;
  `FUNGAL_SPECIFIC_DOMAINS` itself is unchanged), `ZN2CYS6_FAMILY_ENTRIES` (IPR036864 counts as the Zn(2)Cys(6) domain for `zn2cys6_only_dbd`,
  without it every Zn(2)Cys(6) protein that also carries the superfamily would have lost `dbd_motif_noncanonical`; the subtype row still reads
  `ZN2CYS6_ENTRIES` alone, so its extent does not move), `TF_VERSION` 3, and `sheet_of` (a `PI` row other than IPR012340 is on the "PI additions" sheet).
- `mine_tf_candidates.py` reads `tf_candidate_decisions.tsv` (77 rows: 17 `accepted`, 51 `rejected`, 9 `deferred`; one reason per group, the user's words,
  the date); `tf_candidates_proposed.tsv` is now 11 rows: the 9 deferred (marked) and IPR013700 / PF08493 (tier 2, aflatoxin regulatory domain, one gene), which no
  group of the decision covers and which stay undecided.
- Tests: `test_annotation_tf.py` (111) and `test_tf_candidates.py` (43) pass; real batch excerpts (`signatures/interproscan.groups.json`, five proteins, README):
  a group A family alone (GATA), a group B superfamily alone (two), the Zn(2)Cys(6) domain beside its superfamily, a rejected candidate (BTB) that gets no
  call, and the cd12148 subtype case with its `possible_split_tf` neighbours; mutants of `ZN2CYS6_FAMILY_ENTRIES` and `FUNGAL_SPECIFIC_SIGNATURES` fail them.
- **Measured** (read-only replay of `_reconcile` on the kept evidence tables of all 368 Starships, 25,294 genes, four states: the kept rows; the list of the first
  commit; the full list; the full list with the cd12148 rule; the replay with the kept rows reproduces all 25,294 kept roles and levels):

  | step | genes `unknown_conserved` to `regulation` | other role changes |
  | --- | ---: | ---: |
  | the four signatures of T778 (part 1) | 72 | 0 |
  | group A and group B | 22 (A only 13, B only 7, both 2) | 0 |
  | the cd12148 subtype rule | 0 | 0 |

  The 22: all E3. The 13 that rest on group A alone have `tf_basis` `tf_specific_non_dbd` and `tf_without_dbd_check_gene_model` (4 also keep
  `membership_support_weak`); the 9 with a superfamily have basis `homologous_superfamily` and no review flag. Level, EC and product change for none.
  13 genes that were TF calls already change their `subclass` (it is the longest feature id of the class's rows: cd14688 to IPR046347 ...).
  Group B changes no `tf_subtype` row and no `zn2cys6_only_dbd` of a gene that had a TF call; the 9 new B calls: 7 are Zn(2)Cys(6)-only.
  **The `te_derived` genes that carry the Zn(2)Cys(6) superfamily (7) stay `te_derived`:** they also carry IPR001138 (the list matched them before) and a
  transposable-element Pfam family of `te_domains.tsv`, which makes their class `transposable_element`; the class map ranks that before `transcription_factor`.
  **cd12148 rule:** 34 `tf_subtype` rows change from `no_fungal_specific_domain` to `fungal_specific_domain` (45 to 79 `fungal_specific_domain` rows);
  no flag changes. The expected loss of the 2 `possible_split_tf` flags did not happen, and rightly: SSB000322.1_g00320 and SSB000430.1_g01730 each have a
  neighbour with a Zn(2)Cys(6) domain and no middle homology region at all, so the neighbour is exactly the split gene's other half (part 1's guess, that the
  neighbour carried cd12148, was wrong).
- Not run: the full pipeline on the batch (no caches); the gene tables and exports of a whole run with the new list.

**Part 4: the AflR region and the family label** (fourth commit).

- `tf_domains.tsv` gained one row, IPR013700 (208; 1 insertion, 0 deletions; `te_domains.tsv` and `known_regulators.tsv` byte-identical): source `PI`, `confirmed`, `dbd` +
  `tf_specific_non_dbd`, checked against InterPro 110.0 by the script (`SIGNATURE_ADDITIONS`, decision `AFLR_DECISION`, origin "mined, AflR region"). `tf_candidate_decisions.tsv`
  has 79 rows (19 accepted: the two of group E; 51 rejected; 9 deferred); `tf_candidates_proposed.tsv` is 9 rows, all deferred.
- `reconcile._subclass` and the class map: `subclass_prefer: {homologous_superfamily_only: [null]}` on `transcription_factor` (a `tf_dbd_family` row says
  `homologous_superfamily_only` when every DNA-binding entry of its family is a homologous superfamily); a preference, not a filter (a superfamily alone is still the label);
  class map 1.11.0 (1.10.0 on its own branch; 1.11.0 once stacked on T776, whose class map is 1.10.0).
- Tests (111 + 4 new in `test_annotation_tf.py`, 43 in `test_tf_candidates.py`, one in `test_annotation_reconcile.py`; real batch excerpts, `signatures/interproscan.groups.json`
  now eight proteins): an AflR-only protein is a `tf` call with `tf_without_dbd_check_gene_model`; the AflR region beside the Zn(2)Cys(6) domain leaves the subtype
  `no_fungal_specific_domain`; a bZIP protein with cd14688 and IPR046347 is labelled cd14688, and the mutant without the preference gives IPR046347.
- **Measured** (read-only replay of `_reconcile` over all 368 Starships, 25,294 genes, the kept rows reproduce all kept roles and levels): the AflR region moves **1** gene
  (`SSB0005258.1_g00750`, `unknown_conserved` to `regulation`, E3, basis `tf_specific_non_dbd`, flags `membership_support_weak` + `tf_without_dbd_check_gene_model`); 95 in all
  since the first commit, **none from any other role**; level, class, EC and product change for no other gene. **The label rule changes 6 labels.** Of the 13 genes whose label had changed to the id of a longer row, 3 get `cd14688` back (from IPR046347)
  and 1 gets PTHR40618 (a Family row beside its cd14688, which the rule treats as the same kind as the domain, so the longest id decides); the other 9 keep the label
  (IPR050987 beside cd12148 or PF04082, PTHR37540 beside PF11951, PTHR37012 beside cd14688 or cd14686: a group A Family row with a longer id than the domain). Two
  genes that moved to `regulation` in the third commit change from a superfamily to a family label (IPR046347 to PTHR37012, IPR036864 to IPR050987). No other label changes.
- `web/src/tests/captainWords.test.mjs` pinned the class map to `version: "1.9.0"` (the version that brought `label_step_0`); local CI's `npm test` caught it, and the pin is
  now a floor (1.9 or later), so a later bump of the class map does not break it again.
- Not run: the full pipeline on the batch (no caches).
