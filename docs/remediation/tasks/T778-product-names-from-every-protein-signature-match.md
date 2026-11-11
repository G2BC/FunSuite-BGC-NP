# T778 · Product names: no gene with a protein-signature match is named "hypothetical protein"

**Status:** todo (decided 2026-11-11: Q1-Q6 take their recommendations; ready to run; the PI signs the superfamily and CDD tables row by row)

**Feature:** BGC Annotate

BGC Annotate · effort M · depends on: T475, T476 (product names, policy P18), T509 (the web's one reader of a product) · spec:
`docs/bgc_annotate.md` §29, `src/funsuite_bgc_np/resources/annotation_policies.yaml` P18 · the user, 2026-11-11: "We need a plan to name those
genes, based on scientific methods, ensure that this kind of genes will not be named "hypothetical protein"."

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11, base `aa160648`)

On the kept EBC batch (`~/funsuite-batch/starbase-curated-ebc-v0.2/`, FunSuite-BGC-NP v0.2.0, 368 curated Starships, 25,294 genes),
**17,630 genes (69.7 %) are named "hypothetical protein"**. P18 rule N6 was reproduced gene by gene with the package's own naming tables
(`product_names.load_rules()`) over the kept InterProScan rows (script: the session scratchpad's `a11/why_unnamed.py`; recompute it if the
scratchpad is gone). The genes fall into three groups:

| Group | Genes | Is "hypothetical protein" right? |
|---|---|---|
| No InterProScan match and no eggNOG group | 7,174 | Yes (guideline 3B, last bullet) |
| Only an eggNOG orthologous group: 5,264 genes only in eggNOG's own unnamed `UNK.*` groups; 1,218 in a group eggNOG labels with the Pfam domains its members carry (RVT_1 133, Exo_endo_phos_2 62, HTH_Tnp_Tc5 54, DDE_1 52, DUF3435 48, RNase_H 44, NACHT 38, JmjC 37), 113 of them only DUF labels | 6,482 | Yes: a group is a similarity transfer, not a signature (3B, first bullet). T287 (structure search) is their route |
| **A protein-signature match that N6 does not turn into a name** | **3,974** | **No: this card's target** |

Why N6 gives the 3,974 no name:

| Cause | Genes | Examples (InterPro entries on those genes) |
|---|---|---|
| Only homologous-superfamily entries (N6 never reads a superfamily), some with a repeat or conserved site | 1,063 | IPR036879 MADS-box superfamily (113), IPR011009 protein kinase-like (84), IPR011333 SKP1/BTB/POZ (63), IPR036770 ankyrin repeat-containing domain (164 with the ankyrin repeat IPR002110), IPR032675 LRR |
| Family entry under `product_family_min_coverage` (0.60) and no usable Domain entry | 731 | IPR052396 meiotic drive suppressor kinase, spore killer N-terminal domain |
| Signature of a member database InterPro has not integrated | 624 | PANTHER (283: "FILAMENT ASSOCIATED PROTEIN, PUTATIVE (AFU_ORTHOLOGUE AFUA_8G06630)-RELATED", "EXPRESSED PROTEIN", "AMELOGENIN"), CDD (86: "Basic leucine zipper (bZIP) domain of Yeast Activator Protein (YAP) and similar proteins"), PIRSR (84), CATH-Gene3D numeric ids (83), SUPERFAMILY (59), PROSITE profiles (44) |
| Family named after a toxin, a cluster or an organism, and no usable Domain entry | 550 | IPR052337 "Satratoxin biosynthesis SC1 cluster protein 4-like", IPR021264 "Subtelomeric hrmA-associated cluster protein AFUB_079030/YDR124W-like", IPR047655 "Transposase IS630-like" |
| Domain entry refused by the founding-member symbol test (built for reference names, N3) | 413 | IPR003347 JmjC (76), IPR062105 HrmB/C middle (60), IPR006600 HTH CenpB-type DNA-binding (51), IPR063679 HAC6 N-terminal |
| Name cleaned away entirely: InterPro's inverted, comma form | 397 | IPR001584 "Integrase, catalytic core" (88), IPR013103 "Reverse transcriptase, RNA-dependent DNA polymerase" (43), IPR007889 "DNA binding HTH domain, Psq-type"; 129 of these genes already have a role (mostly `te_derived`) and are still unnamed |
| Domain entry carrying a pathway or compound name | 131 | IPR059857 "Pneumocandin biosynthesis cluster protein B-like, C-terminal domain" (75), IPR031348 "Azaphilone pigments biosynthesis cluster protein L, N-terminal" (53) |
| Entry whose own name already says "domain-containing" (refused as "a name, not a stem") | 50 | IPR052035 "Zinc finger BED domain-containing" (41) |
| Repeat entries only | 12 | IPR008160 collagen triple helix repeat, IPR002110 ankyrin repeat |

Naming is evidence of what a protein carries, not of what it does: no role, class, level, flag or conflict reads a name (P18). This card changes
names only; the role of a named-family gene is card T777's.

## The scientific basis: International Protein Nomenclature Guidelines

The joint guidelines of EMBL-EBI, NCBI, PIR and SIB, read on 2026-11-11 at
https://www.ncbi.nlm.nih.gov/genome/doc/internatprot_nomenguide/ ("Last updated: 02-MAR-2020"). P18's cleaning rules already cite them.

- **3B, novel proteins of unknown function, domains, repeats or motifs:** "Use the format ‘xxx domain-containing protein’"; "avoid transferring
  ‘xxx domain-containing protein’ names based on a BLAST search. Use a protein signature search instead." InterProScan is a signature search.
- **3A d):** "Protein names can be based on a single domain which does not cover the full length protein"; "Be cautious when parsing domain
  names."
- **3B, family similarity:** "Avoid asserting the function of the family." "Use a general name such as 'XXXX family protein'." It is "an
  unspecific and temporary name that will be replaced when more specific annotation becomes available".
- **3A c):** "use XXX-like protein or XXX family protein"; the protein "may or may not have the same role and function as XXX".
- **2A, 2C, repeats:** "Avoid pluralization for names based on domain and repeat content" ("ankyrin repeat-containing protein"); with more than
  one item, "only use a hyphen for the last item preceding "containing"" ("ankyrin repeat and SAM domain-containing protein 6").
- **2D, HMM identifiers:** "Names based on a Hidden Markov Model (HMM) identifier similarly may be used to improve clarity." "These too must be
  qualified by the terms “family protein” or “domain-containing protein”." 3B: identifiers "are not stable and may change", so a name made
  from one records the signature's release.
- **2E:** "Avoid organism names"; "All use of locus tags in protein names is discouraged", with "The one exception is the use of a locus tag in
  combination with a “family” qualifier" ("BB3110 family autotransporter").
- **2C:** "Avoid use of commas except when their usage is part of accepted chemical names."
- **3B, last bullet:** "where no domain or motif is observed", "use the default name ‘hypothetical protein’ or ‘uncharacterized protein’ (all
  lowercase) with no further specifications." **2F** lists "conserved hypothetical" among phrases to avoid.
- Not addressed by the guidelines: superfamilies or folds, DUF names as such (2D's HMM-identifier rule covers them), structure-based names,
  transposable-element proteins.

So, by the guidelines, a gene whose own sequence matches a protein signature should carry a "domain-containing", "repeat-containing" or
"family" name, and only a gene with no signature match keeps "hypothetical protein".

## The plan

Every new name is made from the gene's own `interproscan_ingest` rows. It stays at rung N6 or below, so no name made by N0 to N5 changes. Each
rule below is a tested function with real cut-down rows from the batch as fixtures.

1. **Un-invert InterPro names; never clean one away** (2C; 397 genes). "Integrase, catalytic core" → "integrase catalytic core
   domain-containing protein"; "Zinc finger, RING-type" → "RING-type zinc finger domain-containing protein"; "DNA binding HTH domain, Psq-type"
   → "Psq-type HTH DNA-binding domain-containing protein"; "Rhodopsin domain, fungi" → "rhodopsin domain-containing protein" (2E: the organism
   word is dropped); "Reverse transcriptase, RNA-dependent DNA polymerase" → "reverse transcriptase domain-containing protein" (an appositive
   gloss is dropped). The patterns are data in `resources/naming/name_rules.yaml`, each with the real entries it was written for. An entry the
   patterns do not cover goes to the next rule, never to an empty name.
2. **Accept an entry whose name is already a guideline name** (3B; 50). "Zinc finger BED domain-containing" → "zinc finger BED
   domain-containing protein".
3. **Repeats** (2A, 2C; 12, and part of the 1,063). A Repeat entry gives "<repeat> repeat-containing protein". With a Domain entry beside it:
   "ankyrin repeat and BTB domain-containing protein", at most two items, ordered by coverage.
4. **Domain entries keep InterPro's curated domain name** (Q2; 413). The symbol test stays for Family entries and for N3's reference names. It
   no longer refuses a Domain entry: "JmjC domain-containing protein", "CENP-B-type HTH domain-containing protein".
5. **Homologous superfamilies from a signed table** (Q1; up to ~1,000). `resources/naming/superfamily_names.tsv`, `curation_status: proposed`,
   lists every superfamily entry the batch shows, each with the name it gives, or `none` with a reason. Examples: IPR011009 → "protein
   kinase-like domain-containing protein", IPR036770 → "ankyrin repeat-containing protein", IPR011333 → "BTB/POZ domain-containing protein",
   IPR036879 → "MADS-box domain-containing protein". Broad folds such as P-loop NTPase or ribonuclease H-like stay `none` unless the PI signs a
   name. A new rung, `N6b_superfamily_name`, so the product source says the name rests on a superfamily.
6. **Families named after a toxin, a cluster or an organism, with no domain** (Q3; 550). Use the guideline's identifier forms instead of an
   empty name: the locus-tag family form where the entry names one (2E: IPR021264 → "YDR124W family protein"), else the HMM identifier of the
   entry's member signature qualified as 2D requires ("PF11001 family protein"). A new rung, `N6c_signature_identifier`, records the signature
   and its release (3B: identifiers are not stable).
7. **Unintegrated member signatures** (Q4; 624). CDD domain names and PANTHER family names from one signed table, `cdd_panther_names.tsv`,
   each name written by hand from the model ("bZIP domain-containing protein", "reverse transcriptase family protein"), or `none` with a
   reason. PANTHER's own names are never copied: they are founding-member names ending "-RELATED", carry locus tags and include clearly wrong
   transfers ("AMELOGENIN" on fungal Starship genes, "EXPRESSED PROTEIN"), so those rows are signed `none`. PROSITE site profiles, PIRSR rules
   and numeric Gene3D ids give no name. The transcription-factor signatures among them (CDD bZIP, the fungal TF middle homology region,
   PANTHER's Zn(II)2Cys6 family) also give the role, card T779.
8. **Families under the coverage floor** (731) are reached by rules 1-6 through their Domain, repeat or superfamily entries. The 0.60 floor
   stays: a family that covers less than 60 % of a protein does not name the whole protein.
9. **What stays "hypothetical protein"** (Q5, Q6). A gene with no signature match. A gene whose only evidence is an eggNOG group, including the
   1,218 genes whose group carries a Pfam or DUF label: their own sequence matches no signature (the label is the members' domains), and 3B says a domain name comes from a signature search, not a similarity transfer. A gene whose only signature is one the
   signed tables say gives no name. "Uncharacterized protein" is not adopted: INSDC submissions use "hypothetical protein", and 3B allows both.
10. **The guarantee.**
    - Reconciliation counts the genes whose rows hold an InterPro Family, Domain or Repeat entry, a signed superfamily or a signed CDD entry and
      that still end as "hypothetical protein", each with the rule that refused the name, in `metadata.reconciliation.naming`.
    - A unit test runs real cut-down records, one for each cause above, and expects the name the plan gives.
    - A maintainer script `tests/benchmark/product_name_audit.py` reads a results tree, or a batch of them, and lists every
      signature-carrying gene named "hypothetical protein" with its cause. It is read-only: no tool runs, no tree is written. Its result on
      the 368-Starship batch goes in `## Outcome`, before and after.
    - **Done means the after count is zero, apart from the signatures the PI decided give no name, each listed with its decision.**

Expected effect, to be measured, not promised: up to 3,974 more named genes on the batch, about 3,350 under the first recommendations (the PANTHER,
PROSITE, PIRSR and numeric Gene3D cases unnamed), and up to about 300 more from the PANTHER names the PI signs. That takes "hypothetical protein" from 69.7 % to about 56 % of the batch's genes. The
rest needs evidence the pipeline does not have yet (card T287).

## Decided (the user, 2026-11-11)

The user: "I like the plan." Each question takes the recommendation given with it; after the corrected counts the user approved each again
(Q1-Q6 "approved", Q4 as the new recommendation: PANTHER's names go into the signed table with CDD's, and the CDD and PANTHER
transcription-factor signatures give the role, card T779; Q6 "no name from an eggNOG group"). The two tables of rules 5 and 7
(`superfamily_names.tsv`, `cdd_panther_names.tsv`) are written by the card with `curation_status: proposed` on every row and give a name only from a
row the PI has signed.

| # | Question | Decision |
|---|---|---|
| Q1 | Name genes from homologous-superfamily entries, through a table the PI signs entry by entry? | Yes, with its own rung (`N6b_superfamily_name`) |
| Q2 | Let a Domain entry keep InterPro's curated name when it looks like a gene symbol (JmjC, CENP-B, HAC6, HrmB/C)? | Yes: InterPro's Domain names are domain names. Keep the test for Family entries and reference names |
| Q3 | For a family named after a toxin, cluster or organism with no domain, use the guideline's identifier forms ("YDR124W family protein", "PF11001 family protein")? | Yes, rung `N6c_signature_identifier`, with the signature's release recorded |
| Q4 | Names from unintegrated member databases: CDD from a signed table; PANTHER, PROSITE site profiles, PIRSR and numeric Gene3D never? (95 genes carry CDD, 12 distinct CDD names; 295 carry PANTHER and no CDD, 80 distinct PANTHER names, some informative: REVERSE TRANSCRIPTASE 39, BTB DOMAIN-CONTAINING PROTEIN-RELATED 30, HET DOMAIN-CONTAINING PROTEIN 13) | Yes, and PANTHER's names go into the same signed table (`none` for the wrong ones); the TF signatures give the role (T779) |
| Q5 | Keep "hypothetical protein" (not "uncharacterized protein") for a gene with no signature? | Keep |
| Q6 | No name from an eggNOG group alone, including groups labelled with their members' Pfam or DUF domains (1,218 genes)? | No name (3B) |

## Task card

**T778 · Make N6 name every protein-signature match by the International Protein Nomenclature Guidelines** — M

Files:
- `src/funsuite_bgc_np/bgc_annotate/product_names.py`
- `src/funsuite_bgc_np/resources/naming/name_rules.yaml`, with the inversion patterns
- `src/funsuite_bgc_np/resources/naming/superfamily_names.tsv` (new)
- `src/funsuite_bgc_np/resources/naming/cdd_panther_names.tsv` (new)
- `src/funsuite_bgc_np/resources/annotation_policies.yaml`: P18's rungs, rule version and text
- `docs/bgc_annotate.md` §29 and `docs/features_and_rules.md` (the naming rules)
- `web/src/utils/annotationRecord.ts` `PRODUCT_RUNG_LABELS` and its test, for the two new rungs
- `tests/test_product_names_signatures.py` (new) with its fixture of real cut-down rows
- `tests/benchmark/product_name_audit.py` (new)

Do:
1. Read §29 and P18 first. Reproduce the "why" table above on a kept tree with the audit script before changing a rule (the base build first).
2. Rules 1-7 in the order above, each with its fixture. Rules 5-7 read only the signed tables; an unsigned row gives no name.
3. P18's rule version moves, so `reconciliation_version` moves with the policies. Mirror the two rungs in the web, and in the INSDC `/inference`
   templates (a superfamily name: "protein motif:InterPro:<IPR>"; an identifier name: the member signature's own template).
4. Measure: the audit before and after on the 368-Starship batch (the rules read kept rows only, so no tool runs). Also measure, on a tree with
   kept caches, every gene whose name changes and was not "hypothetical protein" before (rule 4 can change which Domain entry names a gene).

Verify:

```bash
python -m pytest -m "not integration" -q && ruff check src workflow tests
python tests/benchmark/product_name_audit.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results
npm --prefix web test && npm --prefix web run build
```

Done when: the audit's after count is zero apart from the signatures the PI decided give no name; every new name has a rung, an `/inference`
value and a fixture; no name made by N0-N5 changes; the measurements are in `## Outcome`.

Commit: `feat(annotation): name every protein-signature match by the international nomenclature guidelines`

## Outcome

(empty until the card is run)
