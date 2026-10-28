# T445 · Swiss-Prot experimental evidence is read per claim: only an experimentally evidenced activity gives E1

**Status:** in progress (code, patterns file, tests, validation sample, docs and the Af293 base/branch runs are done; remaining: the Outcome section with the final movement table and the 20 hand-read demotions, the doc numbers re-checked against the final run, the full gates (pytest, ruff), the final commit; worktree /private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/7df4fe53-ed65-4925-8ad3-36a9b7451302/scratchpad/wt-t445; scratch /private/tmp/claude-501/-Users-alexandre-Documents-work-dev-FunSuite-BGC-NP/7df4fe53-ed65-4925-8ad3-36a9b7451302/scratchpad/T445)

**Feature:** BGC Annotate

BGC Annotate (Step 2), `reference_homology` · effort M · audit issue C05 · plan section 2 row 6, section 7 "Q3" · decided: board decision 56 (2026-10-28) confirms Q3 as Claude Science gave it

## Why this card exists

- Audit C05 (`audit_2026-10-23/scientific_assessment_report.md`): `refhits_db.swissprot_reference` marks a Swiss-Prot entry `experimental` when *any* `ECO:0000269` sits on its `FUNCTION` text, on an `EC=` of the description or on a `CATALYTIC ACTIVITY`. The flag is per entry, not per claim, and 27 of the 44 Swiss-Prot E1s of Af293 rested on "part of the gene cluster that mediates ..." sentences, whose experimental evidence (a deletion that abolishes the metabolite) says the protein belongs to a cluster, not what it does.
- Rule (plan section 7, Q3, decision 56): only an **experimentally evidenced activity** gives E1. Membership and phenotype claims stay visible as E3 qualifiers.

## Decided (Q3 of the plan, board decision 56)

- **Categories** of a claim: `activity`, `pathway_membership`, `phenotype`, `localisation`, `other`; only `activity` gives E1.
- **An activity sentence** makes the protein the agent of a chemical transformation or of binding, judged from a reviewed verb list. A membership pattern wins unless the protein is the subject of "catalyzes". A hedge *inside* the activity clause gives `activity_hedged`, which supports E2 or E3 only. The patterns are versioned in `resources/refhits/function_sentence_patterns.yaml`.
- **Transporters:** a direct transport assay. **Regulators:** a DNA-binding or direct-control assay (EMSA, ChIP, reporter). A knockout phenotype is enough for neither.
- **Other sections:** `CATALYTIC ACTIVITY` with `ECO:0000269` is enough; an EC alone is not; a Rhea reference counts only on an experimental `CATALYTIC ACTIVITY` line.
- **Validation:** 150 or more randomly drawn sentences read by two annotators; the pass is `activity` precision of 0.90 or more. **The PI approves the verb and pattern lists.**
- **Rollout:** a policy-version bump, the movement table of the 72 Af293 E1 genes, 20 of the demotions read by hand.

## Outcome

### What was built

- **`src/funsuite_bgc_np/refhits_claims.py`** (no list of words in it) reads each claim of a Swiss-Prot entry on its own: one category per `FUNCTION` sentence (`activity`, `activity_hedged`, `pathway_membership`, `phenotype`, `localisation`, `other`), its evidence, and the `CATALYTIC ACTIVITY` lines (a Rhea id counts only from an experimental line; an EC number alone is never an activity claim). `refhits_db.swissprot_reference` makes `experimental` mean an experimentally evidenced activity; the claim categories with experimental evidence stay on the reference (`experimental_claims`, `activity_claims`), builder version 2 (the manifest records the patterns' version, sha256 and curation status; the pre-flight refuses version 1: **users re-run `funsuite setup --tools refhits`**, said in the README).
- **The format finding (the card said "per sentence after each CC FUNCTION sentence", the pinned file does not):** UniProt writes the evidence of a `FUNCTION` comment once, as a trailing group, and attributes the sentences inline (`(PubMed:149131)`, `(By similarity)`, `(Probable)`); 30,995 of 33,253 comments carry exactly one group, none a group in the middle, and UniProt's JSON keeps the union too. So a sentence's evidence is reconstructed from the PubMed ids it cites (four rules in the module's text; an uncited sentence has the evidence no other sentence cites; an id the group does not list gives none).
- **`resources/refhits/function_sentence_patterns.yaml`**, version 1.0.0, **`curation_status: proposed`: the PI's approval of the verb and pattern lists is pending** (decision 56). It holds the verbs by kind with their four forms, the transformation nouns, the membership, phenotype and localisation patterns, the hedges, negations, clause boundaries and subject forms; the loader refuses an unknown key, a verb without four forms, an exception verb that is no verb, a regex that does not compile and a YAML `no` (false). The rules as decided: a membership pattern wins unless the protein is the subject of "catalyzes"; a hedge inside the activity's own clause gives `activity_hedged` (E3 at most); a regulator needs a DNA-binding or direct-control statement and a transporter's knockout phenotype is never enough.
- **E1 and the policy version.** `reference_homology` (`ROWS_VERSION` 2) writes `e1_withheld` on a hit at the E1 thresholds whose reference has experimental evidence of other claims only (E3, with the reason, counted in the summary: `genes_with_e1_withheld`); reconciliation (`annotation_policies.yaml` **1.6.0**, P1) says it in the gene's summary, once, for a gene no other reference confirms. No vocabulary change (the qualifiers are free-form), no contract change.
- **Tests:** `tests/test_refhits_claims.py` (81 tests: the patterns file with 8 mutants, the evidence rules, a table of 41 real sentences, 12 whole real entries, the reference table, the E1 candidate, the validation sample and its held-out check), the old refhits tests rewritten (GliZ is no E1 candidate, Pyr4 is), the four fixture `refs/*.refs.tsv` regenerated from a rebuild of the pinned sources, one reconcile test.

### Validation sample (for the PI and a second annotator; the pass is not met until they read it)

- `tests/fixtures/annotation/claims/validation_sample.tsv`: 275 sentences drawn by a seeded hash (seed 445, stable under a change of patterns) from the 39,555 experimentally evidenced `FUNCTION` sentences of the pinned 2026_03 file: 150 that the patterns call `activity`, 125 of the other categories; `validation_sample.blind.tsv` has no category and no label for the second annotator; `README.md` there has the label definitions.
- **My own reading, provisional and clearly one annotator (the one who wrote the patterns), blind for all but 5 sentences:** 149 of the 150 sentences called `activity` are activities (**0.993**; the miss, "ice-nucleating protein that catalyzes ice formation", is a phase transition, noted in the file). The patterns were tuned on two earlier draws of this sample, so the number is optimistic. A fresh draw of 60 `activity` sentences with another seed (`heldout_activity_check.tsv`), read after the patterns were final, gave **57 of 60 (0.95)**: one is the RAD1-RAD10 complex as the agent (not fixed), two were fixed afterwards (biological, not enzymatic, activities; a by-phrase that belongs to another verb). Of the 160 sentences I called activity, the patterns call 149 (0.93): the misses are compound sentences where membership wins by the decided rule, plural subjects and "mediates the transport of".
- **Needed from the user/PI:** approve (or amend) the verb and pattern lists; a second annotator's `annotator2_label` on `validation_sample.blind.tsv`; then flip `curation_status` to `approved`.

### The Af293 rollout (policy 1.6.0, whole tree `GCF_000002655.1`, 1,066 genes)

Base and branch were both re-run on APFS-clone copies of `results/GCF_000002655.1` (the main tree untouched) with `bgc_annotate` from the runner's own cache, by a scratch script that calls `run_bgc_annotate` with the tree's own 13 annotators and refuses, instead of running, any annotator whose cache key did not match (InterProScan, eggNOG, dbCAN, CUPP, DeepLoc, MEROPS, TCDB). Reused: every one of those caches (0 chunks run). Run now: `context_ingest` (the tree's consolidated report had changed since its cache: seconds), `p450` (MMseqs2, seconds) and `reference_homology` (DIAMOND, three chunks); the branch against refhits databases rebuilt into scratch (`FUNSUITE_REFHITS_DIR`, by calling `bootstrap_refhits`, from the pinned downloads; 4,363 Swiss-Prot entries experimental, MIBiG 908 and MITE 493 unchanged). **The base run reproduces the tree's own report: E1 72, E2 9, E3 948, E5 37.**

| level, base to branch | genes |
| --- | --- |
| E1 to E1 | 31 |
| E1 to E2 | 5 (`AFUA_1G10310`, `AFUA_5G00120`, `AFUA_5G02620`, `AFUA_6G03470`, `AFUA_6G13940`) |
| E1 to E3 | 36 |
| E2 to E2, E3 to E3, E5 to E5 | 9, 948, 37 |

Totals E1 72 to 31, E2 9 to 14, E3 948 to 984, E5 37; 41 of the 72 E1 genes leave E1 (by base role: 12 of 15 regulators, all 18 transporters, 8 of 31 tailoring, 1 of 4 other enzymatic, 1 of 3 scaffold biosynthesis, the 1 unknown_conserved), no gene changes role, 13 genes lose their `reaction_class` and 2 change it. Of the 31 that stay, 24 rest on Swiss-Prot alone, 4 on MIBiG alone (3 on a knock-out only: **card T468**), 1 on MITE alone, 2 on MITE and Swiss-Prot. The reference hits of 123 genes at the E1 thresholds are withheld (258 genes had an E1 candidate, 149 have one now).

**20 demotions read by hand** (seeded draw, seed 445, of the 41; each entry's experimentally evidenced `FUNCTION` sentences as the patterns classified them):

| gene | reference | what its experimentally evidenced sentences say | verdict |
| --- | --- | --- | --- |
| `AFUA_2G01190` | cufA | "involved in resistance to high copper"; "plays a role in spore formation" | correct (phenotype, membership) |
| `AFUA_2G17490` | ktnD | the narrative of ktnS, ktnB, ktnC; "The function of ktnD within the pathway has not been determined yet" | correct, and a clear case: no function stated |
| `AFUA_3G02760` | atrC | "efflux transporter involved in the protection of the cells against ... toxic compounds" | correct by the decision (a transporter's knockout phenotype); arguable |
| `AFUA_3G03430` | ABC transporter 1, copC | "part of the gene cluster ..."; "probably involved in the excretion" | correct |
| `AFUA_3G03500` | mdr3 | "transporter that confers resistance to azoles" | correct (phenotype) |
| `AFUA_3G12940` | hasF | "Does not regulate the expression of the HAS biosynthetic genes" | correct (negated) |
| `AFUA_3G13670` | crmC, mirD-like | "part of the crm gene cluster"; "involved in ferrichrome uptake" | correct |
| `AFUA_3G14720` | sphD | "MFS-type transporter; part of the gene cluster" | correct |
| `AFUA_4G14712` | nsrM | "Transcriptional regulator; part of the gene cluster" | correct |
| `AFUA_5G02620`, `AFUA_5G02640`, `AFUA_5G02650` | xanG, xanE, xanD | the xanthocillin narrative; xanG "may involve" (hedged) | correct |
| `AFUA_5G02655` | xanC | "regulator that specifically up-regulates the gene cluster" | correct |
| `AFUA_5G02700` | paaT, NAG3/4 | transporters, membership | correct |
| `AFUA_6G03430`, `AFUA_6G03470` | fsqA, fsqE | regulator and ABC transporter of the fsq cluster, membership | correct |
| `AFUA_6G09680` | gliM | the gliotoxin narrative of the other enzymes | correct |
| `AFUA_6G09710` | gliA | "Efflux pump that provides the dual role of gliotoxin export and self-protection" | correct by the decision (no transport assay stated); arguable |
| `AFUA_6G12040` | fmqE | "Probably involved in fumiquinazolines metabolism and transport" | correct (hedged membership) |
| `AFUA_6G13940` | pyr3 | "pyr3 and pyr9 ... are involved in the conversion of deacetyl-pyripyropene E into pyripyropene A through several cycles of oxidation and acetylation" | correct by the decided rule ("involved in" is membership); arguable, a step-specific claim |

**False demotions found: none among the 20 at the end.** The first pass of the rollout (earlier patterns) showed one (`AFUA_5G10120`, "NRPS-like enzyme with an unusual domain architecture that converts back glycine betaine to choline": a real activity, refused by a noun-phrase guard that rejected "with"); it is fixed. Three of the 20 are arguable readings of the decided rule (atrC, gliA, pyr3); they are in the sample for the PI.

### What the rule as decided costs (for the PI to widen or keep)

- A membership pattern beats an activity in the same sentence unless the verb is "catalyzes": 432 experimentally evidenced sentences of the file have both (428 with another verb: "Binds X and is required for Y", "Dimethylates X and plays a role in Y"). `membership_exception_verbs` in the patterns file is the one line to widen.
- 8,361 of the 12,724 entries that were experimental stop being so (9 had an EC number only); 4,363 stay. Entries whose function is stated only through cluster narratives of other enzymes (gliM, xanE) are E3 even when the protein is a well-known enzyme: the text gives no experiment of its own activity.

### Not done / stays open

- The PI's approval of the lists and the second annotator's reading (above). Not run: `funsuite setup --tools refhits` in the main checkout (only a scratch rebuild, by calling the bootstrap function into `$SCRATCH`), a live Snakemake job, the web (no frontend change: the qualifiers are free-form and the E1 definition text of the vocabulary is unchanged).
- Split off: **T468** (a MIBiG gene function recorded by a knock-out alone is no activity assay: 632 of the 908 experimental MIBiG proteins; a decision card, recommendation A). Noticed and not carded: T276's known regulators were chosen by the same entry-level reading ("FUNCTION with `ECO:0000269` that describes a regulator"); their rows are E3 and never E1, so no level moves.
- `built_sha256["refs"]` of the Swiss-Prot source (the check of the release-archive route) is updated to the builder-2 value `d7dd5cbd...`; the archive route itself still cannot be exercised (2026_03's archive is not published).

### Run it

```bash
funsuite setup --tools refhits            # once: rebuilds the reference databases (builder version 2)
funsuite bgc-annotate results/NC_007199.1 --annotators reference_homology,catalytic_integrity,context_ingest
funsuite refhits results/NC_007199.1      # refhits.tsv now has experimental_claims and e1_withheld columns
python -m pytest tests/test_refhits_claims.py tests/test_annotation_refhits.py tests/test_annotation_reconcile.py -q
```
