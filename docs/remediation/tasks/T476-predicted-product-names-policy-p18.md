# T476 · Predicted product names (policy P18): ENZYME names for enzymes, then a ranked evidence ladder

**Status:** review (t476-predicted-product-names-p18, this commit; policy P18 with all six rungs built and green, 7,428 unit tests, ruff 0, web 1,863 tests and build ok; Af293 base-vs-branch: nothing outside the seven product fields moves, 745 of 1,066 genes named, 78 of the 271 with no informative input product; WAITS for the PI's review of the three name tables, `curation_status: auto` until then; unverified: a live CUPP, a rendered web check, T437/T441 modes)

**Feature:** BGC Annotate · naming · annotation pack 2026-10-28, lane Naming, position 2 (the naming deliverable)

Python · effort L (split at rung N4 if it grows) · depends on: T489, T474, T475; uses T493, T490 · spec §6.2 P18 and §29 (the card said §25; §25 is ENZYME) · comparison rows A15,
A12, B19

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U3** Product naming is a high-priority feature, after EC. Enzyme names come from a specialised enzyme database; the other products are named by a ranked scientific method. **A product already annotated in the input (anything other than 'hypothetical protein' / 'uncharacterized protein') keeps its original product and gene name.**
- **U2** EC consensus is essential in BGC annotation. More EC sources are useful, and an EC predictor joins the consensus, as in the *R. edulis* annotation.
- Formatting follows the International Protein Nomenclature Guidelines (EMBL-EBI, NCBI, PIR, SIB; recommended by INSDC since 2018; `github.com/ncbi/International-Protein-Nomenclature-Guidelines`).
- Enzyme names come from ExPASy ENZYME, the IUBMB-based nomenclature database (T489; Bairoch 2000, doi:10.1093/nar/28.1.304).
- The PI reviews the three name tables named below before the card is marked done (`curation_status: auto` until then).

## Why this card exists

- Most BGC genes are enzymes, so their names should come from the specialised enzyme-nomenclature database (U3), through the EC consensus (T474) rather than from a single homolog.
- The *R. edulis* annotation (Methods Report v2 §12, Table S-F2) shows the failure modes a naming rule must block, measured on 11,078 genes:
  - **Symbol-keyed product lists:** 912 of 3,559 genes shared no content word with their own Swiss-Prot hit, e.g. prh1 → human salivary PRH1.
  - **Pathway-specific KO names:** K20981 LovB on 13 PKS.
  - **Location suffixes:** removed from 232 names.
  - **Invented `_N` symbols:** 1,158 in the Funannotate parity emulation.
- On Af293, single-reference EC transfer already gives compound-specific ECs at E1 (A12). A name copied from a pathway-specific reference would repeat that error in words.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **A15 · Product names, symbols and inherited compound-specific labels.** FunSuite today: FunSuite writes no product name. GenBank and GFF3 exports add only fs_role, fs_class, fs_subclass, fs_level, fs_integrity, fs_method and a template /note. The summary cites the E1 reference as '<db>:<acc> (<reference name>)', which is attributed and not presented as the gene's name. The eggNOG preferred_name is a qualifier of the primary OG row and a column of the standalone eggnog.tsv; the spec notes 16 numeric preferred names. kegg_ko rows carry no KO definition label. Compound-specific labels can still reach users through the gene 'ec' field (A10) and go_term labels (A05).
  Measured: R. edulis §12 parity emulation: plain Funannotate rules gave 663 symbols on 'hypothetical protein' CDS and 1,158 invented _N suffixes.
  Code: src/funsuite_bgc_np/consolidation/models.py:941; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1000-1003; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1558-1562; src/funsuite_bgc_np/bgc_annotate/eggnog.py:233-237; src/funsuite_bgc_np/bgc_annotate/eggnog.py:589; docs/bgc_annotate.md:2161
- **A12 · Compound-specific 4th EC digit inherited at E1 identity 0.50.** FunSuite today: E1 needs identity ≥0.50 and both coverages ≥0.80 (0.70 identity for a P450). The class-consistency check reads only the EC prefix (ec_prefixes, e.g. 2.3.1. for a PKS, 2.1.1. for a methyltransferase). The full 4-digit EC of the best E1 reference becomes reaction_class.
  Measured: R. edulis: rules in §12 and S-F4 G3 (18 changes). FunSuite measurement on Af293 output results/GCF_000002655.1/bgc_annotate (23 Oct 2026 03:35; policies 1.5.1, sha256 identical to HEAD; the only later commit to these modules, bfb3132a, is a Python 3.10 compatibility fix): reaction classes already include compound-specific ECs, for example 2.1.1.293 (6-hydroxytryprostatin B O-methyltransferase, ftmD), 1.14.14.118 (tryprostatin B 6-hydroxylase, ftmC) and 1.14.14.184 (af510). These are correct on Af293 (self-hits at identity 1.0), but the same reference at identity 0.50 in another genome would pass on its methyltransferase EC 2.1.1.293. Literature, DOIs verified via Crossref (cut-off values not re-read, closed access): Rost 2002 J Mol Biol 'Enzyme function less conserved than anticipated' (10.1016/S0022-2836(02)00016-5); Tian & Skolnick 2003 J Mol Biol (10.1016/j.jmb.2003.08.057).
  Code: src/funsuite_bgc_np/defaults.py:90-92; src/funsuite_bgc_np/defaults.py:99-100; src/funsuite_bgc_np/bgc_annotate/reconcile.py:866-878; src/funsuite_bgc_np/bgc_annotate/reconcile.py:1118-1144; src/funsuite_bgc_np/resources/annotation_class_map.yaml:29-31
- **B19 · P450 family/subfamily assignment (Nelson 40/55 %) vs project groups.** FunSuite today: No CYP family is named. cyp_clade = PANTHER family/subfamily (E3, E2 with PF00067 Cys competent). cyp_project_group = MMseqs2 groups of one sample at 40 % and 55 % identity, both coverages >= 0.80, E5, "never a family".
  Measured: Report: 20 of 59 assignable against an incomplete reference with no Pezizomycetes; 2 subfamilies. Assigned families include CYP51 (1) and CYP61 (1).
  Code: src/funsuite_bgc_np/defaults.py:101-102; docs/bgc_annotate.md:2617-2660; docs/bgc_annotate.md:455 (§5 E2)

## The rule (P18, `funsuite-heuristic:product-name`, rule version 1)

The first rung that yields a name passing the cleaning rules wins. The result is `predicted_product`, with `predicted_product_source = funsuite:<rung>` and its evidence ids. It becomes the gene's `product` only when the input product is uninformative (T475).

1. **N1 Enzyme name (ENZYME).**
   - One accepted **complete** consensus EC (T474) and no veto → the ENZYME accepted name (`DE` line, as written, trailing period removed).
   - Two accepted complete ECs → "bifunctional <name 1>/<name 2>".
   - More than two → fall to N2/N4, with the ECs kept in `ec`.
   - **Scaffold-forming classes** (`polyketide_synthase`, `type_iii_polyketide_synthase`, `nonribosomal_peptide_synthetase`, `nrps_like`, `terpene_cyclase`, `dmats_prenyltransferase`, `isocyanide_synthase`) have serial ECs named after one product (e.g. EC 2.3.1.161 lovastatin nonaketide synthase). Their ENZYME name is used only when the REF family supports the complete EC at decision 56's 4-digit depth, i.e. a close characterised reference. Otherwise use N2.
2. **N2 Core-enzyme architecture name** (scaffold classes). A reviewed table `resources/naming/core_architecture_names.yaml` maps the class and the domains antiSMASH already called (T267 harvest; no new detection) to a name:
   - "highly reducing polyketide synthase" (KS–AT–DH–KR–ACP, no SAT/PT);
   - "non-reducing polyketide synthase" (SAT–KS–AT–PT–ACP);
   - "polyketide synthase-nonribosomal peptide synthetase";
   - "nonribosomal peptide synthetase";
   - "NRPS-like protein" (A–T–R without C);
   - "terpene cyclase";
   - "UbiA family prenyltransferase";
   - "dimethylallyl tryptophan synthase family prenyltransferase";
   - "isocyanide synthase";
   - "type III polyketide synthase".

   Label `funsuite-heuristic:core-architecture-name`. T284 (later) may refine NR-PKS groups.
3. **N3 Characterised reference name.** A Swiss-Prot Fungi E1 reference (identity ≥ `ref_hit_e1_min_identity`, both coverages ≥ 0.80) whose RecName passes cleaning.
   - Transfer at decision 56's 4-digit identity for the relation: R0/R1 ≥ 0.80, R2–R3 ≥ 0.70. With the relation `not_assessed`, use ≥ 0.80.
   - **A pathway-specific name** transfers only at R0 (own record: identity ≥ 0.98, both coverages ≥ 0.95); otherwise fall through. Pathway-specific means: it contains "biosynthesis cluster protein", "biosynthesis protein" or "cluster protein"; or it contains a compound name from the pinned MIBiG compound list (T491); or it is "protein <SYMBOL>".
   - MIBiG and FunBGCs gene names are never transferred.
4. **N4 Curated-family name**, from the family that gave the gene's class at E3 or stronger, using the reviewed templates in `resources/naming/family_name_templates.yaml`:
   - **TCDB** family (after T485's floors) → "<family short name> transporter" (e.g. "MFS transporter", "ABC transporter"). TC class 9 without a subfamily gives no name here.
   - **TF** (`dbd` domain, T276) → "<DBD type> transcription factor" (e.g. "Zn(II)2Cys6 transcription factor", "C2H2-type zinc finger transcription factor", "bZIP transcription factor"). Coregulator or conditional only → fall through.
   - **CAZy** family (dbCAN or P8 consensus) → "glycoside hydrolase family N protein", "glycosyltransferase family N protein", "carbohydrate esterase family N protein", "polysaccharide lyase family N protein", "auxiliary activity family N protein", "carbohydrate-binding module family N protein".
   - **MEROPS** family (unit coverage ≥ 0.5; never an NPH, T477) → "<family> family peptidase"; an inhibitor family → "<family> family peptidase inhibitor".
   - **P450** (PF00067) → "cytochrome P450". No CYP family names (B19: the reference set is incomplete).
   - **Other enzyme classes** of the class map → a new `product_name` field per class. Seed it in NCBI PGAP style (e.g. "SDR family oxidoreductase", "zinc-binding alcohol dehydrogenase family protein", "FAD-dependent monooxygenase", "O-methyltransferase", "glutathione S-transferase", "GNAT family N-acetyltransferase"). The PI reviews it.
   - A gene with an accepted **partial** consensus EC takes its class name here.
5. **N5 Corroborated KEGG KO definition.** The protein-name part of the KO definition (before `[EC:...]`), cleaned, only when KofamScan and eggNOG give the same KO, or one of them agrees with a Swiss-Prot reference KO (*R. edulis* rules a/b). Never for an unsupported specificity-flagged KO (T493).
6. **N6 InterPro name.**
   - A Family-type entry whose member signatures cover ≥ 60% of the protein → "<name> family protein".
   - Otherwise the Domain-type entry with the longest coverage → "<name> domain-containing protein".
   - Family names tied to one pathway, toxin cluster or organism are replaced by the domain name. Homologous-superfamily entries are not used.
7. **N7** "hypothetical protein".

## Cleaning (`resources/naming/name_rules.yaml`; mirrors *R. edulis* Table S-F2 and the Guidelines)

Applied to the N3, N5 and N6 text; N1 uses ENZYME text as written, and N2/N4 use reviewed tables.
- **Formatting rules:**
  - American spelling;
  - Greek letters and diacritics folded;
  - no organism or strain names, gene symbols, locus tags, EC or database identifiers;
  - no "homolog", "homologue" or "ortholog";
  - no location suffixes (", mitochondrial");
  - no hedging words ("putative", "probable", "possible"); confidence is carried by `level` and `product_source`;
  - "Zinc finger, X-type" → "X-type zinc finger"; a trailing "[...]" → "(...)"; "X-like" → "X-like protein".
- **Hard QC blocks a name** and moves to the next rung: a colon or semicolon, unbalanced parentheses, non-ASCII after folding, a name that is only a symbol, or "Uncharacterized X".

## Task

1. Implement P18 as data: rungs, thresholds in `TOOL_DEFAULTS`, cleaning rules, templates and the core-architecture table.
2. Add `product_name` to `annotation_class_map.yaml`. Bump the class-map version.
3. Fill `predicted_product*` for every gene (T475 decides the final `product`).
4. Write tests per rung and per cleaning rule, on synthetic rows.
5. **Evaluate on Af293**, with names used for evaluation only (decision 34: the input product is never run-time evidence):
   - the rung distribution;
   - for the 795 genes with an informative RefSeq product: exact agreement, normalised agreement and head-noun (class-level) agreement with `predicted_product`;
   - a hand review of 50 disagreements;
   - how many of the 271 uninformative genes get a name, and from which rung.

   Repeat under T441's leave-own-species-out mode to remove self-hit names.

## Files

`src/funsuite_bgc_np/bgc_annotate/naming.py` · `src/funsuite_bgc_np/resources/naming/name_rules.yaml` ·
`src/funsuite_bgc_np/resources/naming/core_architecture_names.yaml` · `src/funsuite_bgc_np/resources/naming/family_name_templates.yaml` ·
`src/funsuite_bgc_np/resources/annotation_class_map.yaml` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` (P18) ·
`src/funsuite_bgc_np/defaults.py` · `tests/test_product_names.py` · `docs/bgc_annotate.md` §29 (§25 is ENZYME) · `docs/data_dictionary.md`

## Verify

```bash
python -m pytest tests/test_product_names.py tests/test_annotation_reconcile.py -q
funsuite bgc-annotate <Af293 run dir>   # rung distribution and agreement table in the Outcome
```

## Acceptance

- No predicted name contains an organism name, symbol, identifier, hedge word or compound name unless it came from N1 under the scaffold rule or from N3 at R0.
- The Af293 evaluation table is in the Outcome.
- The PI review of the three tables is recorded.

Commit: `feat(bgc-annotate): predicted product names, ENZYME first, policy P18 (T476)`

## Outcome

**Built (policies 1.19.0, class map 1.5.0, vocabulary unchanged; the card wrote 1.20.0 and 1.4.0, renumbered at merge after T480 and T485).** Policy P18, the predicted product names: a ranked ladder over rungs N1 to N6 (N7 is
"no name", T475's `hypothetical protein`). **All six rungs are built and green; nothing was split at N4** (T512 holds what is left). Spec: `docs/bgc_annotate.md`
§6.2 P18 (the rung table), §29 items 6-12 (ladder, tables, Guidelines, cleaning, measurement, not done) and §23 item 15 (the card said "new §25"; §25 is ENZYME
since T489, so the product rule stays in §29 where T475 put it). Code: `bgc_annotate/product_names.py` (new, pure), `naming.predict_product` (T475's seam, now
delegating), `reconcile.py` (P18 required by `parse_resources`, `ProteinClass.product_name`, `ProteinCall.rows` / `e1_rows`, `GeneInput.protein_length`, the tables in
`reconciliation_version`, the tool run's databases and `metadata.reconciliation.product_names`), `runner.py` (passes the protein length), `defaults.py`
(`product_*`). Data: `resources/naming/{name_rules,core_architecture_names,family_name_templates,mibig_compound_stems}.yaml`, `build_compound_stems.py`,
`evaluate_product_names.py`; `annotation_class_map.yaml` `product_name` on all 42 classes; `annotation_policies.yaml` P18. No contract change (T475's eight
fields carry everything); the web types differ by two comments; the web display is T509.

**Where this card went beyond its text** (each is a policy setting or a table the PI can flip):
- N1 refuses an ENZYME name that carries a MIBiG compound stem **and** (new, `n1_specific_ecs: refuse`) one whose EC the definition of a flagged KEGG ortholog lists
  (970 ECs of 1,770 flagged KOs). T491's MIBiG compounds miss the intermediates; on Af293 this refused 6 of 67 N1 names ("chanoclavine-I aldehyde reductase",
  "5-dehydro-6-demethoxyfumagillol dioxygenase", "versiconal hemiacetal acetate reductase" ...) and one legitimate one (EC 1.11.1.6 "catalase", which a flagged KO's
  definition also lists).
- N5 refuses every flagged KO (`ko_flagged: refuse`), supported or not; the card says "never for an *unsupported* flagged KO", which two-annotator agreement already
  excludes. Af293: 60 of the 321 KOs both annotators give are flagged and every one of those definitions names a compound or a cluster ("helvolic acid
  biosynthesis cytochrome P450 monooxygenase", "tryprostatin B 6-hydroxylase").
- N2's highly-reducing rule needs an **active** KR (`kr_activity:active`): without it Af293's pyr2 (AFUA_6G13930) is named "highly reducing".
- The cleaning also removes a trailing gene-symbol-like word, refuses commas outside a chemical name, `protein <SYMBOL>` and KEGG BRITE's "small/large subunit
  ribosomal protein" names, and replaces an InterPro family named after one founding member (`Hri1`, `AsaB`, `At2g23090`) or a virus by its domain name.
- N7 is not a `predicted_product`: a gene no rung names keeps T475's `hypothetical protein` with `product_source` `none`.
- The Guidelines were fetched from github.com/ncbi/International-Protein-Nomenclature-Guidelines (`internatprot_nomenguide.md`, "Last updated 07-AUG-2025", sha256
  `581d9417997d3f8ffe214678c3e2b5002779b75735aac5ca2aefbd03942f1e80`) and implemented section by section (§29 item 8); what is not enforced is in `name_rules.yaml`
  `not_enforced`.

**Measured on Af293** (`GCF_000002655.1`, 1,066 genes of 53 BGCs; the tree of T474 reconciled on its caches by the base `round14-tip` `65db8384` and by this branch;
CUPP not run (its cache is a rows version behind and CUPP needs 11 GB); DeepLoc ran for the one protein whose digest changed (peak 5.2 GB); no other tool searched):
- **Base against branch: no field of any of the 1,066 gene summaries or the 53 BGC summaries outside the seven product fields differs**; `reconciliation_version` is the
  only other change.
- Predicted names **745 of 1,066**: N1 61, N2 61, N3 17, N4 323, N5 109, N6 174 (321 none). **Of the 271 genes with no informative input product, 78 get a name**: N1 1, N2 5,
  N4 37, N5 10, N6 25; 193 stay `hypothetical protein`.
- Agreement of the 667 informative genes that have a predicted name with their input product (evaluation only, decision 34): exact 92 (13.8 %), normalised 152 (22.8 %), head noun
  354 (53.1 %); over all 795 informative genes 11.6 / 19.1 / 44.5 %. By rung (genes, exact, normalised, head noun): N1 60, 10, 17, 37; N2 56, 0, 10, 34; N3 17, 0, 3, 13; N4 286, 61,
  90, 203; N5 99, 10, 18, 36; N6 149, 11, 14, 31.
- **Leave-own-species-out emulation** (T441's mode is not built: the 1,208 *A. fumigatus* reference rows were deleted from a copy of the cached references): E1 31 to 11 genes, N3
  names none (its 17 go to N4), N1, N2, N5 and N6 are unchanged; agreement 13.8 / 22.3 / 51.3 %.
- **Hand review of 50 head-noun disagreements** (seed 7; an approximate classification): about 36 the same function at another level of generality or in other words, about 11
  related but not the same name, **3 different functions** (AFUA_3G15140, AFUA_5G10090, AFUA_5G14880: N6 names from a partly covering entry) and 2 doubtful ones (AFUA_1G10160 "terpene
  cyclase" for a UbiA terpene synthase; AFUA_3G03510 "3-dehydroshikimate dehydratase", which both KO annotators give). Reproduce with
  `python src/funsuite_bgc_np/resources/naming/evaluate_product_names.py <results/sample> --review 50`.

**For the PI's review before this card is marked done** (every table is `curation_status: auto`):
1. `resources/naming/core_architecture_names.yaml` (N2): the ten names and conditions. Decide the highly-reducing rule (active KR, no ER required: add "partially reducing"?), the
   non-reducing rule (PT required, SAT not), "NRPS-like protein", "dimethylallyl tryptophan synthase family prenyltransferase", "UbiA family prenyltransferase".
2. `resources/naming/family_name_templates.yaml` (N4): 15 TCDB families (their names; that classes 8 and 9 give none), the 12 DNA-binding domains (C2H2 names a splicing factor,
   AFUA_5G02420, "C2H2-type zinc finger transcription factor"), the CAZy and MEROPS templates ("S8 family peptidase", zero padding dropped).
3. `annotation_class_map.yaml` `product_name` (N4; 34 names and 8 nulls as built; 9 after the merge with T485, whose class 9 class takes null): the PGAP-style names ("SDR family oxidoreductase", "FAD-binding oxidoreductase" for the vanillyl-alcohol-oxidase
   fold, "aminotransferase" for the PLP class, "terpene cyclase" for a class that also names prenyl synthases and the UbiA terpene synthase).
4. Also: `name_rules.yaml` (the cleaning rules, the forbidden lists, what is not enforced) and `mibig_compound_stems.yaml` (404 stems; the intermediates are missing, T512); that ENZYME
   names are kept as written even where the Guidelines let an expert override (a trailing parenthesised qualifier); the three settings above (`n1_specific_ecs`, `ko_flagged`, the
   active KR).

**Not done.** The web shows no name (T509). T437 (taxon relation) and T441 (leave-own-species-out) are not built: card T512 re-measures with them and widens the compound list. No
"partially reducing" rule; the integrity of a gene is not read; the PKS, NRPS and terpene names carry no substrate.

**Verify.**
- `python -m pytest -m "not integration" -q` (`PYTHONPATH=$WT/src`): **7,428 passed**, 127 deselected (126 integration and `tests/test_server.py::TestOpeningASampleWritesNothing::test_concurrent_opens_all_serve_the_same_dataset_and_write_nothing`, which fails under load on the base and passed alone here), 724 subtests, 5 min 38 s. The card's own: `tests/test_product_name_rungs.py` (per rung, per cleaning rule, the tables, 12 mutants of the rungs) and `tests/test_product_names.py`, 249 passed. Pins moved by the card: the policies and class-map versions, the reconciliation databases, the TOOL_DEFAULTS key set, the policy titles (web).
- `ruff check src workflow tests`: 0 findings. `npm --prefix web ci && npm --prefix web test`: 1,881 tests, 1,863 passed, 18 skipped, 0 failed; `npm --prefix web run build`: ok (the web change is one policy title and a count; no rendered check was made).
- Af293 base against branch on the same caches: see above (the scripts are in the scratchpad `T476/scripts/`: `run2.sh`, `ab.py`, `make_loso.py`).
- Not run: `snakefmt` and `snakemake -n` (no workflow file changed), the integration tier, a live CUPP.

```bash
# the tests of the card
PYTHONPATH=$PWD/src python -m pytest -m "not integration" -q tests/test_product_name_rungs.py tests/test_product_names.py tests/test_annotation_reconcile.py
# the names of a sample, and the measurement against its input products
funsuite bgc-annotate results/GCF_000002655.1 --cpus 8
cut -f1-9 results/GCF_000002655.1/bgc_annotate/exports/fungi_bgc_annotated_genes.tsv | head -30
python src/funsuite_bgc_np/resources/naming/evaluate_product_names.py results/GCF_000002655.1 --review 50
```

**Commit message.** See the commit.

## Board review (2026-11-04)

Built and merged (PR #374; web T509, PR #378). It stays `review` only for the PI's review of the naming tables (`curation_status: auto`); N0 and N1b were added by T628 and T605; leftovers are T512. The names reach `/product` of the final GenBank and GFF3, so the review matters for the batch's outputs. The Not-done line 'the web shows no name' is stale (T509).
