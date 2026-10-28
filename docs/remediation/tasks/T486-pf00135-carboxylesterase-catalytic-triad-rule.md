# T486 · A cited catalytic-triad rule for PF00135 carboxylesterases (and their α/β-hydrolase class)

**Status:** done (branch `t486-pf00135-carboxylesterase-triad-rule`, off `origin/main` `6480a2f8`, this commit; unit tier 6,735 passed, 0 failed, ruff 0, `test_annotation_catalytic.py` integration test against the installed Pfam 38.2 passed; Af293 re-run with InterProScan not run again: AFUA_7G01180 is class `alpha_beta_hydrolase`, role `tailoring`, E3, integrity `competent`, and no other gene changes; the PI's sign-off of the residues is pending; web and workflow untouched)

**Feature:** BGC Annotate · `catalytic_integrity` (T277), class map · annotation pack 2026-10-28, lane Families, position 3

Python · effort M · depends on: T477 · spec §16 · comparison rows B30, B08

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.
- The PI signs the residues, as for every catalytic rule.

## Why this card exists

- After T477, the carboxylesterase AFUA_7G01180 (PF00135 COesterase only) gets no class: PF00135 is not in the α/β-hydrolase class.
- No integrity rule covers this fold, which is common among BGC tailoring esterases.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B30 · Catalytic integrity: families the report suggests need rules.** FunSuite today: 17 rules on 27 Pfam models (P450 Cys, α/β-hydrolase triad, SDR, FAD class A, BVMO/FMO, class I terpene synthase, DUF3328, ABC NBD, Zn2Cys6, subtilase, POP, PLP Lys, S10, β-lactamase fold, Methyltransf_2, TGS1, R domain). No CAZy rule. PF01565 FAD_binding_4 was left out because no residue is shared across its M-CSA entries. The α/β-hydrolase triad references include MEROPS-NPH-type enzymes (epoxide hydrolase O31243, haloalkane dehalogenase, brefeldin A esterase).
  Measured: R. edulis: 22 FAD_binding_4/BBE proteins called AA7/AA4 by dbCAN (computed here), and 62 MEROPS NPH best hits. Af293 AFUA_7G01180 carries only PF00135 (COesterase), which has no rule and no class.
  Code: docs/bgc_annotate.md:1718-1751; docs/bgc_annotate.md:475-483 (§5 rule 6); src/funsuite_bgc_np/resources/catalytic_rules.yaml

## Task

1. **The rule.** A PF00135 Ser–Glu/His triad rule in `resources/catalytic_rules.yaml`. Each residue is cited from M-CSA or UniProtKB features with experimental evidence (e.g. acetylcholinesterase entries). `build_catalytic_rules.py` verifies the alignment states.
2. **The class.** Add PF00135 to `alpha_beta_hydrolase` in the class map, with the citation.
3. **Tests.** Fixture alignments: a competent triad and a degraded one.

## Files

`src/funsuite_bgc_np/resources/catalytic_rules.yaml` · `src/funsuite_bgc_np/resources/build_catalytic_rules.py` · `src/funsuite_bgc_np/catalytic_rules.py` · `src/funsuite_bgc_np/resources/annotation_class_map.yaml` · `tests/test_catalytic_integrity.py` · `docs/bgc_annotate.md` §16

## Verify

```bash
python -m pytest tests/test_catalytic_integrity.py -q
```

## Acceptance

- AFUA_7G01180 gets class `alpha_beta_hydrolase` and an integrity label.
- The PI's sign-off is recorded.

Commit: `feat(bgc-annotate): PF00135 carboxylesterase triad rule (T486)`

## Outcome

**What changed.** `build_catalytic_rules.py` (rules version 4 to 5) gained the rule `carboxylesterase_triad` on the Pfam model
PF00135 (COesterase, PF00135.35, 515 states, pinned by version, HMMER checksum and sha256 from the InterProScan 6.0.3.0 install's
Pfam 38.2) and rewrote `catalytic_rules.yaml` (every earlier rule byte for byte as before: the diff is the new rule and 3 new
`pubmed_ids_resolved` entries, besides the version and the header) and the fixture (`pfam_rules.hmm.gz` 28 models,
`references.faa` 65 sequences). The class map (1.2.0 to 1.3.0) lists PF00135 in `alpha_beta_hydrolase`, with the citation (Pfam
clan CL0028, InterPro API read 2026-10-28). Tests: `tests/test_annotation_catalytic.py` (the rule's sites, references and sources;
fixture alignments of competent triads and of degraded ones; a run of the annotator on a carboxylesterase and a VdtD-like
copy) and `tests/test_annotation_reconcile.py` (the AFUA_7G01180 scenario). Docs: `docs/bgc_annotate.md` §6.2 and §16, `README.md`,
`docs/third_party_licenses.md`, the fixture's README. Split-off card: **T504** (P9 reads PF00135).

**The rule, sourced.** Ser, His and the acid lie on the match states 191, 432 and 316 of PF00135 in all seven references (the
build aligned each pinned UniSave sequence with `hmmalign`; nothing is typed): human carboxylesterase 1 (P23141: Ser221, Glu354,
His468; UniProtKB active sites and S221A, E354A, H468A "Loss of activity", ECO:0000269 PMID 12022871), human acetylcholinesterase
(P22303: S234A, E365A, H478A "Loss of activity", ECO:0000269 PMID 1517212; the paper's mature numbering is 31 less),
mouse acetylcholinesterase (P21836, M-CSA M0922), bile salt-activated lipase of *Bos taurus* (P30122, M0401, the acid is Asp338),
the lipases of the fungi *Geotrichum candidum* (P22394, M0520) and *G. fermentans* (P79066, UniProtKB active sites ECO:0000269 PMID
8464065) and the para-nitrobenzyl esterase of *Bacillus subtilis* (P37967, M0900). Every reference reads `competent` and, with
the serine, the histidine or the acid mutated to alanine, `degraded` (the build and the tests check it). The M-CSA residues are
read through its API (`/api/entries/?format=json`, which answers JSON only to an `Accept: application/json` header) in the sequence
numbering it gives. Not used as references: human bile salt-activated lipase (P19835: its active-site evidence, PMID 1991511,
labels the serine only), *Torpedo* AChE (P04058: S221 and H461 mutated, the glutamate not), human BChE (P06276), the *Candida
rugosa* lipases (P20261, P32946: no evidence in the entries).

**Decisions made inside the card.** (1) A rule of its own, not a fourth model of `alpha_beta_hydrolase_triad`, so that rule is
byte for byte what it was and the acid can differ. (2) **The acid is essential** (the sibling rule's is supporting): alanine in
place of the glutamate leaves no detectable activity in the two references that were mutated (PMID 12022871, 1517212; the
Ser-His-Asp variant of AChE "did not yield effective AChE activity"), and Ollis et al.'s "more than one type of amino acid"
(PMID 1409539) is here the Glu or the Asp, which the site allows. A counter-case exists and is listed in the rule's `exceptions`:
the fungal FDB34 (W7MSI0) has an Asn there and reads `degraded`; the rule says which triad residues a protein has, not what it
does. If the PI prefers the sibling's policy (the acid recorded, not decisive) it is one `True` in the builder. (3) P9's
Pfam list (`hydrolase_integrity_pfams`) is not touched, so as not to race the two other cards that edit
`annotation_policies.yaml`: T504.

**Measured on the whole PF00135 family** (UniProtKB, the 165 reviewed entries of PF00135, searched 2026-10-28, aligned with the
pinned model): 121 carry Ser, Glu or Asp, and His on the three states (102 SEH, 19 SDH); the neuroligins have a Gly and the
thyroglobulins an Arg where the serine is; three fungal cluster members read `degraded` (VdtD, A0A443HK52, Asp for the serine;
aacG, A0A1L9X9H4, Ser for the histidine; FDB34, W7MSI0, Asn for the acid). VdtD is the spec's own P9 example (§4.4).

**Acceptance, Af293** (`results/GCF_000002655.1` of 2026-10-23, cloned with `cp -c -R`; 1,066 genes, 1,065 BGC proteins;
InterProScan not run again, `interproscan_ingest` 0 chunks run, every annotator but MEROPS, `catalytic_integrity` and the P450
grouping served from its cache; `reference_homology` left out of both sides because this host's refhits databases are builder 1;
base `6480a2f8` against the branch): 159 domains on 148 genes against 158 on 147; the one added is the PF00135 domain of
AFUA_7G01180 (BGC_048, coverage 0.9494, `competent`; Ser237, Glu367, His476 all `present`). **AFUA_7G01180 was** "Unknown,
conserved (E3). Class: accessory factor of a transport system (TCDB class 8) (8.A.117)", role `unknown_conserved`, subclass
8.A.117, integrity `not_assessed`; **it is** class `alpha_beta_hydrolase`, role `tailoring`, level E3 (unchanged), integrity
`competent`, no subclass, EC:3.1.1.7 and its `housekeeping_candidate` flag (P4: K01049) unchanged, no conflict. The class map lists
the domain class before the TCDB-only ones, so no precedence change was needed. Of the 1,066 genes that one changes (role, class,
subclass, integrity, summary), and with it BGC_048's role counts (tailoring 1 to 2, unknown_conserved 8 to 7), tailoring profile and
unknown fraction (0.615 to 0.538); the other 1,065 keep every field but `evidence_ids` (each catalytic row has a new id: the rules
file's sha256 is in its `db_version`). The report's `reconciliation_version` moves with the class map.

**Verified.** `ruff check src workflow tests` 0; `python -m pytest -m "not integration" -q` 6,735 passed, 123 deselected, 0 failed (the first full run, before two later edits of a test's loop variable and of the docs; `tests/test_annotation_catalytic.py`, `test_annotation_reconcile.py`, `test_docs_layout.py` and `test_tools.py` run again after them: 558 passed); the integration test `test_the_installed_interproscan_holds_the_pinned_models` passed against the real InterProScan 6.0.3.0 install (the fixture's 28 models are the release's own text); `node --test web/src/tests/annotationRecord.test.mjs` (it reads the class map) 140 passed. Eight mutants of the new data are each caught (the acid supporting, an Asp nucleophile allowed, the acid a Glu only, a match state typed, a reference dropped, the rules version or the class map version not moved, PF00135 out of the class). The build was re-run from a cold cache (UniSave, UniProtKB, PubMed; 100 s) and reproduces every earlier rule byte for byte.

**Unverified.** The web was not rendered (no UI change). No workflow file was touched (`snakemake -n` and `snakefmt` not run). The
pre-flight of InterProScan and SMIPS needs a container engine that is not running on this host: the live check skips those two
pre-flights in its harness (every annotator that would start a tool was forbidden, and none started), and `funsuite setup` was not
run. The PI's sign-off of the residues is **pending**, as for every catalytic rule (the class map's `curation_status` stays `proposed`).

**For the user.** The host's installed models lack PF00135, so the pre-flight of `catalytic_integrity` refuses until
`funsuite setup --tools catalytic_integrity` copies the 28 models again (nothing is downloaded; seconds).
