# T826 · BGC Annotate roles: seven new roles for genes whose function is known

**Status:** done (t826-new-roles-for-known-functions, stacked on t825-role-rules-enzymes-location-references, rebuilt on main 3c8e82f5 from the finished branch t818-new-roles-for-known-functions, commit 7a1647b6; renumbered from T818 because another session took T817 to T824 and policies 1.51.0 to 1.54.0 (vocabulary 1.27.0) while this card was being measured; all seven rules and the two rules added by the orchestrator are built; re-measured on the new main in the Outcome; not done: nothing of the card, see the open questions for the PI)

**Feature:** BGC Annotate · reconciliation (roles)

Python + web · effort L · depends on: T825 (the enzyme rule P20, the cluster-membership reading of P1, tailoring needs a detected cluster) · spec: `docs/bgc_annotate.md` §4.3 and §6, `docs/features_and_rules.md` BA-11 to BA-15, BA-49, BA-50

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists

The user, 2026-11-20: "New roles for important genes, specially in starships: kinases, NLR-like, spore killers, virulence/effectors, resistance, self resistance, if you found others, suggest me", then
"these need to be addressed: 'Unknown' is said of proteins whose function is known: 303 protein kinases, 182 NLR-like proteins and 99 spore-killer proteins on Starships, plus about 350 genes with a
characterized reference or an assigned KEGG ortholog that are not enzymes", then, on the orchestrator's proposal, "follow all recommendations". The recommendations they accepted are the rules below.

## The seven new roles

| role | meaning |
|---|---|
| `signaling` | a protein kinase (serine/threonine, tyrosine or histidine kinase) |
| `nonself_recognition` | an NLR-like protein, a heterokaryon-incompatibility (HET) protein or a HeLo / prion-forming-domain protein |
| `meiotic_drive` | a spore-killer (SPOK) protein |
| `virulence` | a gene whose virulence association is supported by a curated virulence family or a near-identical PHI-base reference |
| `stress_resistance` | a determinant of resistance to a toxic compound (arsenic, heavy metals, formaldehyde); NOT self-resistance to the cluster's own product |
| `dna_chromatin` | a chromatin or DNA-maintenance protein (histone modification and reading, DNA repair and replication) |
| `other_cellular` | a non-enzyme with a characterized reference or an assigned KEGG ortholog that fits no role above: its function is known and is not biosynthetic |

`resistance_immunity` already exists and is the self-resistance role. There is no `protein_turnover` role. Each new role has `mibig: []`; an older report loads unchanged.

## The rules

1. **Classes in the class map** (the ordinary class vote): `spore_killer`, `nlr_like`, `het_domain`, `helo_domain`, the stress-resistance classes, the chromatin and DNA classes and `protein_kinase`, in the
   precedence order the user's answers fix (starfish and scaffold classes and the two TE classes first; SPOK before the kinase class; the stress classes before the transport and tailoring classes;
   the kinase class after the transcription-factor class and before the `other_enzymatic` classes).
2. **`virulence`, from the virulence axis (P19).** After the role is decided, a gene whose `VirulenceAnnotation.association` is `supported` takes `virulence` when its role is on a list the policy holds as
   data. It never replaces a cluster role, `transport`, `regulation`, `starship_machinery`, `te_derived`, `meiotic_drive`, `nonself_recognition`, `stress_resistance` or `resistance_immunity`. This REVERSES
   the earlier rule that the axis changes no role.
3. **`resistance_immunity`, from a self-resistance candidate with a documented target family (P6).** `target_panel_status` `matched` gives the role over every role but `starship_machinery`,
   `te_derived` and `scaffold_biosynthesis`. This NARROWS the earlier guarantee that no row of the three resistance types can give the role: exactly this case, nothing else.
4. **Fallbacks for a gene with no role vote, in this order:** (a) a TF name (a confirmed E1 reference or a KofamScan-assigned KO) gives `regulation`; (b) an InterProScan GO term at or under protein
   kinase activity gives `signaling` (replaces T825's kinase exclusion); (c) T825's cluster-membership and enzyme rules; (d) a gene with no enzyme sign and a confirmed E1 reference or an informative
   KofamScan-assigned KO gives `other_cellular` (a gene whose transport vote P7 withheld is not moved).
5. **The hrmA-associated cluster families and five more `virulence_associated` families go into the virulence family table**, each with its Crossref-verified reference.

6. **Added by the orchestrator at the user's instruction of the same day (P1 and P4).** A gene that cluster membership (P1, rule B of T825) places as `tailoring` inside a detected cluster, that P4 would make
   `housekeeping_likely` at the edge of the cluster (a corroborated KofamScan KO), and that has an enzyme sign takes `other_enzymatic` and a P1 conflict that names both claims; T825's `p4_keeps_role` becomes the
   three-valued `P1.cluster_membership.p4_collision` (data). Intended: fumarylacetoacetase, homogentisate 1,2-dioxygenase and 2-dehydropantoate 2-reductase read `other_enzymatic`.
7. **Added by the orchestrator at the user's instruction of the same day (P13).** `membership_support_weak` reads DETECTED clusters only, as T825's rule D made P4 do (`P13.detected_clusters_only`): the
   whole-sequence BGC of a Gene Prediction input is no edge.

8. **A KofamScan KO counts for a role only at `rank_by_score` 1 (the user's approval of 2026-11-20).** Scoped to T826's own role claims: the KO identifiers of the new classes (`rank_by_score: [1]` in the class
   map) and P20's steps 4a and 4d (`P20.fallbacks.ko_rank`, `curation_status: proposed`); step 4c's enzyme signs, P4, P14, P17 and the product naming read every assigned KO as before.
9. **`nlr_like` declares no `ec_prefixes` (approved)**, so an accepted EC stays on an NLR-like protein; no gene's `ec` may differ from T825's.
10. **A starfish machinery call that outranks one of T826's new classes records no conflict (approved)**: `P5.expected_class_overrides` (data, `curation_status: proposed`), six class ids; every other P5 conflict, T621's included, stays.
11. **A transporter keeps the role `transport`; only enzymes are `stress_resistance` (approved)**: `arsenite_efflux_transporter`, `heavy_metal_atpase` and `chromate_transporter` give `transport` (before the generic transport classes, under P7's transport gate); ArsH, arsenate reductase, arsenite methyltransferase and the formaldehyde
   orthologs keep `stress_resistance`.

## Files

`annotation_vocab.yaml`, `consolidation/models.py`, `resources/annotation_class_map.yaml`, `resources/annotation_policies.yaml`, `bgc_annotate/reconcile.py`, `bgc_annotate/enzyme_role.py`,
`bgc_annotate/resistance_block.py`, `bgc_annotate/virulence_axis.py`, `resources/virulence/virulence_families.yaml`, `web/src/types/bgc.ts`, `web/src/utils/annotationRecord.ts`,
`web/src/utils/colorScales.ts`, `web/src/pages/AboutPage.tsx`, docs, tests.

## Outcome

All seven rules, the two the orchestrator added and the four the user approved on the report (rules 8 to 11) are built (vocabulary 1.28.0, policies 1.56.0, class map 1.17.0, virulence families 1.1.0; `bgc_annotate/enzyme_role.py` holds P20's
four steps and the KO rank gate, `virulence_axis.py` and `resistance_block.py` the two role moves, `reconcile.py` applies them and P5's expected overrides). Every new role has `mibig: []`; an older report loads unchanged (the seven keys of
`role_counts` read 0).

**Measured by a read-only replay of `runner._reconcile` on the kept runs** (the *Fusarium avenaceum* genome `GCA_012959155.1`, 1,685 genes; the 368 curated Starships, 25,294 genes; base = T825's dump), on the final tree.

| Role | Fusarium base | Fusarium new | Starships base | Starships new |
| :--- | ---: | ---: | ---: | ---: |
| `unknown_conserved` | 560 | 456 | 12,337 | 10,857 |
| `unknown` | 285 | 285 | 7,121 | 7,121 |
| `other_enzymatic` | 237 | 227 | 1,604 | 1,398 |
| `tailoring` | 297 | 293 | 85 | 85 |
| `transport` | 110 | 110 | 151 | 153 |
| `regulation` | 76 | 77 | 984 | 989 |
| `housekeeping_likely` | 22 | 21 | 3 | 3 |
| `te_derived` | 1 | 1 | 1,411 | 1,409 |
| `signaling` (new) | 0 | 11 | 0 | 526 |
| `nonself_recognition` (new) | 0 | 43 | 0 | 327 |
| `dna_chromatin` (new) | 0 | 6 | 0 | 312 |
| `other_cellular` (new) | 0 | 44 | 0 | 296 |
| `stress_resistance` (new) | 0 | 1 | 0 | 86 |
| `meiotic_drive` (new) | 0 | 1 | 0 | 134 |
| `virulence` (new) | 0 | 12 | 0 | 0 |
| `scaffold_biosynthesis`, `precursor_biosynthesis`, `starship_machinery` | 96, 1, - | 96, 1, - | 46, -, 1,552 | 46, -, 1,552 |

**Per-field differences against T825** (genes that differ): Fusarium role 122, level 0, class 63, subclass 2, **EC 0**, integrity 0, flags 2, conflicts 3, product 3; Starships role 1,688, level 0, class 1,417, subclass 88, **EC 0**, integrity 21, flags
16,617, **conflicts 0**, product 66. The 3 Fusarium conflicts are the P1 conflicts of rule 6; the 2 Fusarium flags and the 16,617 Starship flags are `membership_support_weak` (below); the 21 integrities are `not_applicable` to `not_assessed` (a class 9 TCDB
class that is `enzyme: false` is replaced by the kinase or NLR-like class).

Moves, Fusarium (122 genes): 44 `unknown_conserved` to `other_cellular` (step 4d), 40 to `nonself_recognition` (+ 2 `other_enzymatic`, 1 `housekeeping_likely`), 11 to `signaling`, 7 `other_enzymatic` and 5 `unknown_conserved` to `virulence` (the 12
genes whose association is `supported`: rule 2), 4 `other_enzymatic` and 2 `unknown_conserved` to `dna_chromatin`, 3 `tailoring` to `other_enzymatic` (rule 6), 1 `unknown_conserved` to `regulation` (HG530_007960, GliZ, step 4a), 1 to `meiotic_drive`, 1
`tailoring` to `stress_resistance` (the arsenite methyltransferase HG530_011503). Starships (1,688 genes): 524 `unknown_conserved` to `signaling` (+2 `other_enzymatic`), 323 to `nonself_recognition` (+2 `other_enzymatic`, 2 `te_derived`), 296 to
`other_cellular`, 196 `unknown_conserved` and 116 `other_enzymatic` to `dna_chromatin`, 134 to `meiotic_drive`, 86 `other_enzymatic` to `stress_resistance`, 5 to `regulation` (Gti1/Pac2, step 4a), 2 `unknown_conserved` to `transport`.

**By rule.** Rule 1 (classes): protein_kinase 11 and 505 genes (Fusarium and Starships), het_domain 23 and 34, nlr_like 19 and 284, helo_domain 1 and 11, spore_killer 1 and 134, dna_repair_replication_protein 6 and 99, chromatin_reader 0 and 86, histone_modifying_protein
0 and 127; the two enzyme classes 1 and 86; the three pump classes 1 and 51 (they give `transport`, rule 11). Rule 2 (`virulence`, supported): Fusarium 12 (5 `unknown_conserved`, 7 `other_enzymatic`), Starships 0 under no host; rule 3 (`resistance_immunity`): 0 genes on every kept run (no
panel match exists; unit tests only). Rule 4: 4a 1 and 5 genes, 4b 0 and 21 (+2 `other_enzymatic` kinases), 4c is T825's, 4d 44 and 296. Rule 5 (the 11 families; re-run on the final tree with the evidence tables of the kept runs read through the annotator's own functions; the kept batch declared no host, so this is how a declared host would read: under `unknown` 3 Starship genes carry a new row (PF09729, a `regulation` gene: no move) and 0 move; under `animal` 217 genes carry a new row, all `supported`, 212 take `virulence` (122 `unknown_conserved`, 90 `other_cellular`) and 5 stay (4 `regulation`, 1 scaffold); under `both` 225 and 220; the `virulence` role of the batch is 51 genes with the old table and 263 with the new under `animal`, 58 and 278 under `both`; no field but the role differs between the two tables; Fusarium: 0 genes move under `unknown` (12 and 12) and 1 under `animal` (HG530_003904, PF05792, `other_cellular` to `virulence`)). Rule 6 (the P4 collision): exactly 3 Fusarium genes (HG530_008569 fumarylacetoacetase,
HG530_008570 homogentisate 1,2-dioxygenase, HG530_011858 2-dehydropantoate 2-reductase), 0 Starship genes; HG530_004063, 004070, 008522 and 015713 keep `tailoring` with the flag `housekeeping_candidate` (their KO is not corroborated), and a gene with no enzyme
sign keeps `housekeeping_likely` (unit test). Rule 7 (P13 detected clusters only): `membership_support_weak` 17,051 to 434 on the Starships (16,617 dropped, none added by this rule); `housekeeping_candidate` 1,196 and 114 before and after.
**Rule 8 (KO rank 1):** exactly 2 Fusarium genes lose a role claim and 0 Starship genes (the other 321 KO-based claims are at rank 1): HG530_003832 (a dihydroxy-acid dehydratase that read `dna_chromatin` from K11274, Ctf4, ranked 4th) and HG530_010885 (step 4d, a
KO ranked 2nd, "putative hydrolase of the HAD superfamily"); each takes `unknown_conserved` again, what T825 gave it (HG530_003832 loses the class `dna_repair_replication_protein` too). **Rule 9 (`nlr_like` states no `ec_prefixes`):** EC differences 0 on both sets. Only two other classes of T826 state
`ec_prefixes` (the two transporters, `enzyme: false`, `["7."]`, as the generic transporters do): measured, they change no EC, so nothing else was changed. **Making the EC count 0 on the Starships needed one more thing**: with no prefix the NLR-like class allows every EC,
and a starfish NLR gene (SSB0005246.1_g00020) gained EC:3.1.4.- (T825 vetoes it because its own class states no EC); the EC consensus's class veto therefore does not read the classes of P5's expected overrides as classes of a gene P5 gave the role. **Rule 10 (P5 expected overrides):** the
conflicts of the Starships fall from 412 genes to 0 (the 406 new P5 conflicts and the 6 genes whose P5 conflict doubled: the extra one of those 6 came from an expected class too); the Fusarium conflicts are the 3 P1 ones (the P17 one went with rule 9); the classes listed are
`nlr_like`, `het_domain`, `helo_domain`, `protein_kinase`, `chromatin_reader` and `histone_modifying_protein` (the measured overrides of the batch's 412 genes: NLR-like 341, HET 78, HeLo 5, chromodomain 8, JmjC 2, some with two; the kinase class is listed because starfish's own kinase families exist); a spore killer, a stress or
a DNA-repair class, a reference's role, a core call and T621's primary-metabolism KO stay a conflict. **Rule 11 (transporters keep `transport`):** the 49 Starship genes and HG530_015178 (Fusarium) are `transport` again (110 and 151 as before) and `stress_resistance` is 86 genes and 1 (the arsenite methyltransferase,
an enzyme: it stays `stress_resistance`). **Two more Starship genes are `transport` (153, not 151):** SSB001884.1_g00100 and SSB002279.1_g00100, chromate transporters that T825 left `unknown_conserved` (their TCDB 2.A.51 row is a family row capped at E4 when no
TM source ran, so their TCDB class gave no role); the Pfam family of the new class `chromate_transporter` gives the role at E3 and P7's gate lets it through (a TCDB call with ConTP, flag `tm_unchecked` kept), as for any transport role. **The two Fusarium genes that gained `membership_support_weak`
persist** (628 to 630: HG530_011504 and HG530_011505): the arsenite methyltransferase HG530_011503 is an enzyme, stays `stress_resistance`, and so no longer anchors its cluster for P4 and P13 as `tailoring` did; reported, not hidden.

**What changed besides the role.** Fusarium: the class of 63 genes that gain one, the subclass of 2 and the product name of 3 (HG530_007018: the CAZy N4 name becomes the N6 name; HG530_011503 "SAM-dependent methyltransferase" becomes "arsenite methyltransferase"; HG530_015178 "P-type ATPase"
becomes "Cd2+-exporting ATPase"), the P1 conflict of the 3 rule-6 genes and the flag above. Starships: the class of 1,417 genes (1,415 with the role; 2 keep the scaffold role and gain the class `nlr_like`; 322 genes change role with no class: the fallbacks), the subclass of 88 and the name of 66 (the class's N4
name falls to N5 or N6: "ACR3 family arsenite transporter" to "arsenite transporter"), the integrity of 21 genes, and the flags above. Only the summary text changes where a role does.

**Decisions made while building, for the user's review**

* **The classes' flags.** Every new class is `enzyme: true` but the two transporters (`arsenite_efflux_transporter`, `chromate_transporter`: `enzyme: false`, `ec_prefixes: ["7."]`), so a gene that gains a class keeps `not_assessed` and its accepted ECs; `nlr_like` is
  `core_compatible: true`, so an NLR-like family on a gene a miner called a scaffold keeps the role (2 genes, no P10 conflict); `product_name` is null for all (the gene is named by the rungs below N4).
* **The order.** The new classes sit after `transcription_factor`, so a C2H2 or Zn2Cys6 regulator keeps `regulation` over a chromo, NLR or kinase family; `spore_killer` is right after the two TE classes and before the stress classes, which come before the tailoring and transport
  classes. HET and NLR before the kinase class (a gene with a kinase domain and a HET domain reads `nonself_recognition`: 2 Fusarium genes, 0 Starship genes).
* **The identifiers.** Each InterPro entry, Pfam family and PANTHER family of the classes was read in the installed InterPro 110.0 (`entries.json`: name, type, integration), and the KOs are KofamScan-assigned and rank 1 only (eggNOG's KO names no class). PANTHER families InterPro has not integrated are matched as
  `domain` ids. Left out on purpose: mercury (MerA is PIRSF000350, a glutathione reductase), UvrA K03701, K03593, RCC1 K11493, the PIF1-like helicase family PF05970, the GFA family K03396, copper, CTR, cupredoxin, CorA and CDF families.
* **P20.** Step 4d includes any confirmed E1 reference, MIBiG and FunBGCs included, and a rank-1 KofamScan KO whose definition the naming list and three patterns do not refuse; "aarF domain-containing kinase" is therefore `other_cellular`. Step 4a reads the NAME of a reference or the KO definition, with
  the patterns of `P20.fallbacks` (`curation_status: proposed`). A KofamScan row that records no `rank_by_score` is not at rank 1 (so a cache written before the rank existed loses the KO claims; every row since T492 has it).
* **P19 and P6.** `virulence` may stand at E5 (`ROLES_WITHOUT_A_LEVEL`), as `resistance_immunity` may; resistance is applied before virulence, and a gene with both is `resistance_immunity`. The loaders refuse a `from_roles` that holds a role the user keeps, a `role_move` for another association,
  and a `candidate_role` for any feature type but the candidate's, any status but `matched` or an `except_roles` that lacks the three.
* **P5.** The six classes of `expected_class_overrides` are the measured overrides plus `protein_kinase`; the loader refuses an id the class map lacks, a Starship class and a repeated id.
* **The T788 signatures** (CCHC, RNase H) are still outranked by any functional class, so the 2 Starship NLR genes with an RNase H domain are `nonself_recognition`, not `te_derived`.

**Open questions for the PI** (listed, nothing done)

* The Fic/Doc family (K07341, 25 Starship genes) has no class; chromo-only Starship genes may be retrotransposon fragments; JmjC genes (`histone_modifying_protein`) may be tailoring enzymes of a cluster; the GFA family (K03396), MerA, UvrA (K03701) and the PIF1-like helicase family (PF05970) are left out;
  the `other_cellular` set has genes that are not obviously cellular ("aarF domain-containing kinase").
* The rank gate is T826's alone: P4, P14, P17, step 4c's signs and the names still read an assigned KO at any rank (the same dihydroxy-acid dehydratase gene keeps its `unknown_conserved` role but its name is read from the lower-ranked KOs as before).
* The palette has twenty roles and some greens are close (`stress_resistance` green, `regulation` emerald, `housekeeping_likely` lime, `activation_processing` teal): a gene's chip and the legend carry the words.

**Gates on the new main (3c8e82f5 + T825 + this branch):** `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q tests`: 14,881 passed, 2 failed (the two Ctrl-C tests of `tests/test_starbase_batch.py`, which fail only in a backgrounded run; the three Ctrl-C tests pass with the default handler: `bash -c 'trap - INT; ... -k ctrl_c'` gives 3 passed); `npm --prefix web test` 4,868 tests, 4,850 pass, 0 fail, 18 skipped (after the one change to `integrityKinds.test.mjs` named above); `npm --prefix web run build` ok; no workflow file changed, so no snakefmt or snakemake dry run.

**Gates as first built (eda0da8e).** `python -m pytest -m "not integration" -q tests` (one run on the final tree): 14,776 passed, 2 failed (the two Ctrl-C tests of `tests/test_starbase_batch.py`, which only fail in a background run and pass in the foreground: 3 passed). `tests/test_new_roles.py` 125 unit tests + 1 integration
(every Pfam, InterPro and PANTHER id of the thirteen classes is in the installed InterProScan 6.0.3.0 with its name and type); the integration tests of the touched modules pass (3 + 3, with the installed GO, ENZYME and InterProScan); `ruff check src workflow tests` 0 findings; `npm --prefix web test` 4,822 tests, 4,804 pass, 0 fail, 18 skipped;
`npm --prefix web run build` ok. Rendered in headless Chrome 157 over a scratch copy of the *Fusarium avenaceum* tree whose BGC Annotate report the replay wrote: the genome dashboard, the BGC Annotate views of BGC_004 (virulence), BGC_010 (stress resistance) and BGC_043 (the heavy-metal pump) and the `Clusters` view's Annotation set, light and dark at 1280 px:
0 console errors, 0 sideways scroll, and the new role words with their fills (the dashboard's role legend reads Signaling 11, Nonself recognition 43, Meiotic drive 1, Virulence 12, Stress resistance 1, DNA and chromatin 6, Other cellular 44, the replay's numbers). A Starship tree (SSB002279.1) was rendered before the four approved fixes and not again.

## Rework on the new main (3c8e82f5), 2026-11-21

The card was built as T818 (stacked on T817) on `origin/main` eda0da8e and measured there. While it was measured another session merged T816 to T822 and T824 into `main` and took the card ids T817 to T824,
the policies versions 1.51.0 to 1.54.0 and the vocabulary version 1.27.0. This card is therefore **T826**, stacked on T825 (this branch's base, the old T817), rebuilt on `main` 3c8e82f5: policies **1.56.0**,
vocabulary **1.28.0** (main's 1.27.0 is T820's `integrity_kinds`), class map 1.17.0 (main's is 1.16.0: free). The rule ids BA-49 to BA-53 are free on main and kept. The cherry-pick of the old commit,
renumbered, had four conflicts, all version lines or paragraphs that both sides changed (CLAUDE.md, the data dictionary's vocabulary history, the vocabulary's and the policies' version notes), resolved by keeping both.

**Interactions with main's new work**

* **The integrity check (T820).** Main moved the label of a gene with no protein class to `not_applicable` (it was `not_assessed`) and gave a gene with a class and no covering rule `not_assessed`. A gene that gains one
  of this card's classes therefore changes `not_applicable` to `not_assessed`: **60 Fusarium and 1,300 Starship genes** (the card first recorded 0 and 21, measured when a class-less gene was `not_assessed`). The label
  carries no role, level, flag or name; it is the expected effect of T820's meaning, and the genes are those that gain a class from none (3 of the 63 and 117 of the 1,417 genes whose class changes already had one). **One decision for the user:** every new class is `enzyme: true`
  (its accepted ECs must stay allowed, `ec_prefixes` being empty), and T820 takes the check's kind from that flag (`integrity.no_verdict.enzyme_class`), so a gene of `nlr_like`, `het_domain`, `helo_domain`, `spore_killer` or `chromatin_reader` is shown as
  "Catalytic integrity: not assessed" (44 Fusarium and 549 Starship genes by the class counts below) although most are no enzymes in the sense of T820. No rule covers them, so nothing is claimed; a separate flag for the kind would need
  its own change in the class map, `reconcile.py` and the web.
* **The transcription-factor list (T816, T817 of main).** Step 4a's transcription-factor name fallback gives `regulation` to a gene with no `tf_candidate` row, and main's list now covers 19 more domains and the
  subfamilies, so fewer genes reach 4a. The replay reads the kept `tf_candidate` rows and cannot show it (4a moved 1 Fusarium and 5 Starship genes on the old main, and the same here).
* **T823 (a BGC exists only when a detector called it)** is decided, stacked on this card and not built; main has no other notion of a detected cluster than `BgcInput.whole_sequence`, which P13's detected-clusters-only
  reading uses as T825's rules C and D do. T823's item 8 removes both; its text names this card's rule by the old ids (T817, T818): they are T825 and T826.
* **T824 (PIRSR as integrity evidence)** and T821 and T822 (the best copy, the C2H2 rule): this card reads no integrity row; no interaction beyond the labels above.
* **A test of main pinned the vocabulary version.** `web/src/tests/integrityKinds.test.mjs` asserted that the live vocabulary file is 1.27.0, because its records (a replay of the integrity check made under 1.27.0) are
  "the contract of the new vocabulary". A vocabulary that grows (this card, 1.28.0) breaks that pin, so the test now asserts the records' own version (`-1.27.0`) and that the vocabulary is 1.27.0 or later; the
  fixture was not made again (that needs scratch copies of the kept trees, the InterProScan runs and the catalytic-integrity models; its genes' roles are not asserted).

**Re-measured on main 3c8e82f5** (same read-only replay, kept Fusarium genome and 368 Starships; base = T825 on the same main): roles change in **122 and 1,688 genes**, the same genes and counts as on the old main (the role
table above holds, row for row: Fusarium `unknown_conserved` 560 to 456, Starships 12,337 to 10,857); level 0, EC **0**, flags 2 and 16,617, conflicts 3 and 0, class 63 and 1,417, subclass 2 and 88, product 3 and 66 as
before; integrity 60 and 1,300 (the first bullet).

**Replay (read-only, no tool runs):** `ROLES_WT=<worktree> PYTHONPATH=<worktree>/src FUNSUITE_ENZYME_DIR=<main>/third_party/enzyme FUNSUITE_GO_DIR=<main>/third_party/go python replay_dump_wt.py <out.jsonl.gz> <tree> [<tree> ...]`
then `python cmp.py <base> <new> [fields to list]` (the scripts are in the session's scratchpad, `t818-work/`); the 368 Starships take about 45 seconds with three processes and the genome 25 seconds. The web views were rendered in headless Chrome 157 over scratch copies whose BGC Annotate report was written by the replay.
