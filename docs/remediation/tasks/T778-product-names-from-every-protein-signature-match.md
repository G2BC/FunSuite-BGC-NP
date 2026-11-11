# T778 · Product names: no gene with a protein-signature match is named "hypothetical protein"

**Status:** done (branch t778-product-names-from-every-signature-match; every protein-signature match names the gene by rungs N6, N6a, N6b and N6c; the PI still has to sign the two tables, 301 proposed rows; 268 genes whose only signature is a Family entry under the coverage floor stay unnamed, card T780 asks; verified by the unit tier, ruff, the web tests and build, the audit and a full re-run of reconciliation on the 368-Starship batch; no tree with caches exists, so a run that reuses caches is unverified)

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
   stays: a family that covers less than 60 % of a protein does not name the whole protein. *(T780, the user's decision of 2026-11-11: such a family names the part it matches,
   "<name> domain-containing protein", when no Domain or Repeat entry names the gene; the floor stays for "xxx family protein".)*
9. **What stays "hypothetical protein"** (Q5, Q6). A gene with no signature match. A gene whose only evidence is an eggNOG group, including the
   1,218 genes whose group carries a Pfam or DUF label: their own sequence matches no signature (the label is the members' domains), and 3B says a domain name comes from a signature search, not a similarity transfer. A gene whose only signature is one the
   signed tables say gives no name. "Uncharacterized protein" is not adopted: INSDC submissions use "hypothetical protein", and 3B allows both.
10. **The guarantee.**
    - Reconciliation counts the genes whose rows hold an InterPro Family, Domain or Repeat entry, a signed superfamily or a signed CDD entry and
      that still end as "hypothetical protein", each with the rule that refused the name, in `metadata.reconciliation.naming`.
    - A unit test runs real cut-down records, one for each cause above, and expects the name the plan gives.
    - A maintainer script `tests/benchmark/product_name_audit.py` reads a results tree, or a batch of them, and lists every
      signature-carrying gene named "hypothetical protein" with its cause. It is read-only: no tool runs, no tree is written. Its result on
      the 368-Starship batch goes in `## Outcome

**What was built** (policy P18 rule version 4, policies 1.45.0, `name_rules.yaml` 1.1.0; spec `docs/bgc_annotate.md` §29 item 15, §6.2 P18; rules BA-24):

- Rung N6 (rules 1 to 4 of the plan): `interpro_entries` rules in `name_rules.yaml` put an InterPro entry's inverted name in the Guidelines' order (each rule lists the real entries it was
  written for; 12 rules), a name that already ends "domain-containing" is accepted, a Repeat entry gives "<repeat> repeat-containing protein", a Domain and a Repeat entry give
  "<a> and <b>-containing protein", and a **Domain entry keeps InterPro's curated name** (the symbol test stays for Family entries and reference names).
- Rung N6a (`N6a_signed_member_name`, a third new rung the card did not list: a CDD or PANTHER name is neither a superfamily nor an identifier), N6b (`N6b_superfamily_name`) and
  N6c (`N6c_signature_identifier`: the locus tag the entry names, else the Pfam/NCBIfam/SMART/PIRSF/HAMAP/PANTHER identifier, with the signature's release recorded). N6a and N6b
  read two signed tables (`bgc_annotate/signature_names.py`): a name comes only from a row the PI has signed.
- The guarantee: `metadata.reconciliation.product_names.signatures` (the genes that stay unnamed although they carry a signature, by the rule that refused each; the signatures that wait for
  the PI's signature; the identifier names with their release) and `tests/benchmark/product_name_audit.py`. Placed inside the existing `product_names` block, not a new `naming` key.
- Web: the three rung labels (`PRODUCT_RUNG_LABELS`); the INSDC `/inference` templates for a CDD or PANTHER row with no InterPro accession (`without_qualifier: interpro`, so an integrated row is
  still cited by its InterPro entry and no existing `/inference` changes).

**What the PI must sign** (`status` `signed`, `signed_by`, `signed_on`; a row is `proposed` now, so the tables give no name today):

| File | Rows | Proposed name | Proposed `none` |
|---|---|---|---|
| `src/funsuite_bgc_np/resources/naming/superfamily_names.tsv` | 139 | 93 | 46 (broad folds and gene-symbol entries) |
| `src/funsuite_bgc_np/resources/naming/cdd_panther_names.tsv` | 162 (30 CDD, 132 PANTHER) | 84 | 78 (PANTHER's own text is never copied: wrong transfers, locus tags, gene symbols) |

**Measured** (`python tests/benchmark/product_name_audit.py ~/funsuite-batch/starbase-curated-ebc-v0.2/results`; 368 Starships, 25,294 genes; the kept trees hold no `z_work` caches and
there is no reconcile-only command, so the audit reads the kept InterProScan rows and calls the package's own `product_names.signature_outcome`; a second measurement re-runs
`reconcile()` itself on every kept evidence table with the base commit and with this branch):

| | Genes named "hypothetical protein" | Of all genes |
|---|---|---|
| Before (kept trees, v0.2.0) | 17,630 | 69.7 % |
| After, as built (unsigned tables give no name) | 15,603 (1,558 named by N6, 469 by N6c) | 61.7 % |
| After, if the PI signed every proposed row | 14,521 (N6 1,558, N6a 437, N6b 727, N6c 387) | 57.4 % |

Of the 14,521: **268 carry a signature and stay unnamed, all for one reason: a Family entry under the 0.60 coverage floor** (94 signatures; card **T780** asks whether to name them "domain-containing
protein"); 359 are left unnamed by a `none` row (the PI's decision once signed); the rest carry no signature that names them (an eggNOG group alone, Q6; or only PIRSR 72, numeric
CATH-Gene3D 148, SUPERFAMILY 52, PROSITE profiles 44, Pfam 14, PRINTS 8, which give no name by Q4). **The card's Done ("the after count is zero apart from the signatures the PI decided give no name") is met except for those 268.**

*Names that change.* Re-running `reconcile()` on all 25,294 kept genes: the base commit reproduces every kept predicted name and rung (25,294 of 25,294); between base and branch **0 of the 3,719
names made by N0 to N5 change and 0 of 25,294 genes differ in role, level or class**. **301 of the 3,945 genes named by N6 before change name**: 218 where another Domain entry now wins the
longest coverage (an inverted name put in order or a symbol no longer refused: `SET domain-containing protein` -> `JmjC domain-containing protein`; `protein kinase domain-containing protein` ->
`spore killer domain-containing protein`), 47 where a Family entry whose inverted name was cleaned away now names the gene (`DUF6606 domain-containing protein` -> `OTU deubiquitinase A20 cezanne
and trabid family protein`, a name that carries two gene names), 36 where a repeat joins the domain (`F-box domain-containing protein` -> `ankyrin repeat and F-box domain-containing protein`).

*The tree with kept caches.* The EBC batch keeps no `z_work`; the Mac's partial batch (`~/funsuite-batch/starbase-curated-mac-partial`, 138 trees, 3,352 genes) does. The same re-run of `reconcile()` (which does not read the caches) there: the base reproduces 3,352 of 3,352 kept predicted names; the branch names 184 more genes by N6 and 111 by N6c, changes 31 N6 names and **no name of N0 to N5, no role, level or class**.

**Unverified.** A run that reuses BGC Annotate's caches through the annotators (it needs the installed tools; no annotator's rows change); the web page of the new rungs beyond the unit tests (the label is a table; the page was not rendered).

**New card.** T780 (a decision for the user: the Family entries under the coverage floor).

## Decided (the user, 2026-11-11)

Asked after this card's measurement, and recorded here because the card built the code they concern (no code changed for the first two):

1. **Domain entries keep InterPro's curated names, organism and virus words included.** The toxin / cluster / organism word test stays on Family names only, as built (rule 4: the symbol test no longer refuses a Domain entry; a Family entry named
   after a toxin, a cluster or an organism still gives way to the Domain name, else to rung N6c).
2. **No list for refusing an InterPro entry name is added.** An N6 name follows InterPro's curated entry name and the cleaning rules; only the two signed tables (`superfamily_names.tsv`, `cdd_panther_names.tsv`) are the PI's, and they name
   signatures InterPro gives no usable name. The earlier wording that the PI "may refuse in the same table" a Family name such as `OTU deubiquitinase A20 cezanne and trabid family protein` (a name that carries two gene names)
   was wrong: no table lists InterPro entries, and the user decided not to add one. `docs/bgc_annotate.md` section 29 item 15 is corrected.
3. **T780 = option B**: a Family entry (or a PANTHER family with a "family protein" name) under the coverage floor names the gene "<name> domain-containing protein"; built by card T780 (policy P18 rule version 5).
