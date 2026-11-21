# T825 · BGC Annotate roles: an enzyme with no role is `other_enzymatic`, tailoring needs a cluster, a Swiss-Prot reference can place a gene in a cluster

**Status:** done (t825-role-rules-enzymes-location-references, rebuilt on main 3c8e82f5 from the finished branch t817-role-rules-enzymes-location-references, commit 9f5f689e; renumbered from T817 because another session took T817 to T824 and policies 1.51.0 to 1.54.0 while this card was being measured; all five rules built; a read-only replay of the kept Fusarium genome and 368 Starships on the new main changes the roles of 176 and 1,389 genes, the same genes as on the old main; gates in the Outcome; not run: no page was rendered in a browser, and the replay reads the kept `tf_candidate` rows, so main's 19 added transcription-factor domains are not applied to it)

**Feature:** BGC Annotate · reconciliation (roles)

Python · effort M · depends on: nothing (base `origin/main` 3c8e82f5 after the rework; first built on eda0da8e) · spec: `docs/bgc_annotate.md` §6 (the role rules and the policies), `docs/features_and_rules.md` BA-11 to BA-15

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists

BGC Annotate's reconciliation gives each gene one of 13 roles. A replay at main eda0da8e on the kept runs gave `unknown_conserved` to 52.3 % of the
25,294 genes of the 368 kept Starships and to 43.4 % of the 1,685 cluster genes of the *Fusarium avenaceum* genome, many of them with clear evidence
(an accepted EC number, a characterised reference that shows an activity, a KofamScan ortholog with an EC in its definition, an InterPro2GO
catalytic-activity term). The user reviewed this on 2026-11-20 and decided:

1. **Enzyme rule.** A gene with evidence that it is an enzyme and no role takes `other_enzymatic`. Protein kinases can get a role of their own
   **later**: a gene that carries a protein-kinase GO term is left out of this rule and stays as it is today.
2. **Tailoring outside a cluster. Yes.** A gene whose role would be `tailoring` and that lies in no detected cluster takes `other_enzymatic`.
3. **Swiss-Prot references. Yes.** A confirmed E1 Swiss-Prot reference with an experimental claim that the protein is part of a biosynthetic gene
   cluster gives `tailoring` to an enzyme inside a detected cluster.

The review also recommended two rules under "build now" that the user did not refuse. They are built here and **named as the orchestrator's
recommendation** so the user can drop them at review: **4.** P4's `housekeeping_likely` only at the edge of a **detected** cluster; **5.** an enzyme
class decides over a transcription-factor call that has no DNA-binding domain.

## The rules

A **detected cluster** is a BGC that lists the gene and is not the whole-sequence BGC of a Gene Prediction input (`BgcInput.whole_sequence`; a genome
has none, so every annotated gene of a genome is in a detected cluster).

* **A, the enzyme rule (new policy P20).** For a gene that would otherwise end `unknown_conserved` (no role vote, no captain row, level below E5): it
  takes `other_enzymatic` when at least one sign holds: **A1** an accepted consensus EC (`GeneAnnotation.ec`, P17); **A2** a confirmed E1
  characterised reference with a reaction class; **A3** a KofamScan `kegg_ko` row whose definition names an EC; **A4** an InterProScan
  `go_term` row (not eggNOG-mapper's, which is a bulk orthology transfer) that is current, untagged and a descendant of `GO:0003824` catalytic
  activity, less the terms that are too generic to mean "an enzyme" (`GO:0003824` itself and the NTPase terms of the policy). **Kinase exclusion:** a gene
  that carries an InterProScan GO term at or under `GO:0004672` protein kinase activity is not moved, whatever its other signs. The GO sign needs
  the pinned ontology; where it is not handed to reconciliation A4 is not assessed and the summary does not claim it. The level does not change.
* **B, cluster membership (extends P1).** A gene rule A moves, inside a detected cluster, that has a **confirmed E1** `ref_hit` of Swiss-Prot Fungi
  whose `experimental_claims` has `pathway_membership` and whose `function` text matches one of the policy's cluster-membership patterns takes
  `tailoring`; the role sentence names the reference. Never for a gene with a class vote, never outside a detected cluster. No database or row
  version changes: no DIAMOND search runs.
* **C, tailoring needs a cluster.** A `tailoring` role (from a class, a MIBiG or MITE reference or a syntenic vote) on a gene that lies in no detected
  cluster becomes `other_enzymatic`; class, level, reaction class and EC are unchanged and the sentence says why. Only `tailoring` moves.
* **D, P4 on detected clusters only.** P4's edge test reads "every BGC that lists the gene"; the whole-sequence BGC is a unit of analysis, not a
  cluster, so a gene whose only BGC is that one is never an edge gene and never `housekeeping_likely`. `housekeeping_candidate` and P13's
  `membership_support_weak` are unchanged.
* **E, a TF call without a DNA-binding domain against an enzyme class (P12).** When the transcription-factor class rests on `tf_candidate` rows whose
  `tf_basis` is `tf_specific_non_dbd` alone and the gene also matches an enzyme class with a role at E3 or stronger, the enzyme class is the gene's
  class and gives the role; a P12 conflict records the TF call; the review flag stays.

Order: E decides the class; the votes as today; A and B for a gene with no vote; C on a `tailoring` result; D inside P4's block. P5 (Starship
machinery) still wins over everything. `te_derived`, P6, P7's transport gate and P19 are untouched.

## Acceptance

* A read-only replay of `runner._reconcile` on the kept *Fusarium avenaceum* genome and the 368 kept Starships changes the roles of the genes the
  rules name and nothing else (level, protein class but for rule E, EC, integrity, flags but for the P4 and E ones, product names): before and after tables and the
  per-rule counts are in the Outcome.
* Unit tests for each rule and its limits; the policy loader validates the new data; the features-and-rules document, the specification, the data
  dictionary and `CLAUDE.md` say the new rules; `ruff` at 0 findings; the unit tier and the web tests are green.

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py`, `runner.py`, `src/funsuite_bgc_np/resources/annotation_policies.yaml`, `src/funsuite_bgc_np/annotation_vocab.yaml`
(the meaning of `other_enzymatic`), `web/src/utils/annotationRecord.ts` and `web/src/pages/AboutPage.tsx` (the mirrored meaning), `docs/features_and_rules.md`,
`docs/bgc_annotate.md`, `docs/data_dictionary.md`, `CLAUDE.md`, `tests/test_role_enzyme_rules.py`, and the unit tests' GO excerpt (`tests/fixtures/go/`) and the six existing tests the rules change.

## Outcome

All five rules are built (policies 1.55.0; `bgc_annotate/enzyme_role.py` is the pure rule, `reconcile.py` applies it, the runner hands it the pinned Gene Ontology and `BgcInput.whole_sequence`). Rules 4 and 5
are the orchestrator's recommendation, not asked for by the user: each is a data switch (`P4.detected_clusters_only`, `P12.yield_to_enzyme_class`) the user can turn off at review.

**Measured by a read-only replay of `runner._reconcile` on the kept runs** (the *Fusarium avenaceum* genome `GCA_012959155.1`, 1,685 genes; the 368 curated Starships, 25,294 genes; base main eda0da8e). A second,
independent implementation of rule A over the base dump's evidence digests (`t817-work/crosscheck.py`, no package code) moves exactly the same genes: 171 and 892, with 12 and 357 left out as protein kinases.

| Role | Fusarium base | Fusarium new | Starships base | Starships new |
| :--- | ---: | ---: | ---: | ---: |
| `unknown_conserved` | 731 (43.4 %) | 560 (33.2 %) | 13,222 (52.3 %) | 12,337 (48.8 %) |
| `other_enzymatic` | 80 | 237 | 226 | 1,604 |
| `tailoring` | 278 | 297 | 503 | 85 |
| `regulation` | 78 | 76 | 984 | 984 |
| `housekeeping_likely` | 25 | 22 | 78 | 3 |

Moves (base to new): Fusarium: 155 `unknown_conserved` to `other_enzymatic` (rule A), 16 `unknown_conserved` to `tailoring` (A then B), 3 `housekeeping_likely` to `tailoring` (B, kept by P4: fumarylacetoacetase and
homogentisate dioxygenase of the pyomelanin cluster, a ketoisovalerate reductase), 2 `regulation` to `other_enzymatic` (rule E: HG530_008508 GH2, HG530_012240 GH76); 0 for rule C (a genome has no whole-sequence
BGC). Starships: 888 `unknown_conserved` to `other_enzymatic` (A), 4 to `tailoring` (A then B), 422 `tailoring` to `other_enzymatic` (C), 68 `housekeeping_likely` to `other_enzymatic` (D, then A), 7
`housekeeping_likely` to `unknown_conserved` (D), 0 for rule E. By sign (a gene may have several): Fusarium A1 48, A2 25, A3 77, A4 173; Starships A1 117, A2 16, A3 238, A4 878; protein kinases left out 12 and 357.
Rule D: 75 genes of the batch, all on Starships with no detected cluster (as the review found).

**Nothing else changed:** on the Starships level, class, subclass, EC, integrity, reaction class, flags, conflicts and product names differ in 0 of 25,294 genes; on Fusarium level, EC, reaction class and flags differ in 0
and class, subclass, integrity, product and the P12 conflict in the 2 rule-E genes alone (the class becomes the CAZy class, its integrity `not_assessed`, its name the family name instead of N5's KO name). Only the
summary text changes where a role does (188 and 2,366 genes) and the 21 and 3 genes P4 still takes at a cluster edge.

**Decisions made while building, for the user's review**

* P4 keeps rule B's `tailoring` at a cluster edge, like a class's role (`P1.cluster_membership.p4_keeps_role`, true): without it 3 Fusarium genes (those above) would be `housekeeping_likely` over an experimental
  statement that they are cluster members. P4 still takes a gene the enzyme rule moved (the roles of 21 Fusarium and 3 Starship genes): `housekeeping_likely` wins over `other_enzymatic`.
* A gene anchors its BGC for P4 and P13 by what its own rows give, not by the role its place gives afterwards: a rule-B gene does not anchor, and rule C does not take an anchor away. Anchoring them moved the
  `membership_support_weak` flag of 8 Fusarium genes and 4,053 Starship genes (the whole-sequence BGCs), which "nothing else may change" forbids; the flags are unchanged. Whether a rule-B gene should anchor is open.
* The B patterns (`P1.cluster_membership.patterns`, `curation_status: proposed`) read the three wordings found in the 3,404 references of the kept runs that carry the claim: "part of the (gene) cluster(s) that
  mediate(s) the biosynthesis of", "part of the ... cluster involved in the biosynthesis of", "part of the gene cluster that produces". "part of the L-tyrosine degradation gene cluster that mediates the
  biosynthesis of pyomelanin" matches, by the rule as written. A detoxification, catabolism or "formation of infectious structures" cluster does not.
* A gene with an InterProScan protein-kinase GO term is left out of every sign and of rule B, and its summary says so; the other three signs decide alone where the ontology is not handed over (record: `go_sign.assessed`).
* P13's `membership_support_weak` still reads the edge over every BGC, so it is still raised for genes at the edge of a whole-sequence BGC (the same artefact as P4's): a follow-up if the user wants it.
* `GO:0016787` hydrolase activity and its kin are catalytic terms that count (only the NTPase terms the review named are generic). One Starship gene whose transport role is withheld (P7) takes `other_enzymatic`.

**Test fixtures:** `tests/fixtures/go/go-basic.excerpt.obo` gains the 13 verbatim stanzas of the policy's GO terms and their ancestors (181 to 194 terms; the integration check that it is verbatim passes against the installed release), because reconciliation now refuses a pinned ontology that lacks a term the policy names; `test_go_hygiene.py` states the new counts.

**Gates on the new main (3c8e82f5 + this branch):** `ruff check src workflow tests` 0 findings; `python -m pytest -m "not integration" -q tests`: 14,744 passed, 2 failed (the two Ctrl-C tests of `tests/test_starbase_batch.py`, which fail only in a backgrounded run, SIGINT being ignored there; the three Ctrl-C tests pass with the default handler: `bash -c 'trap - INT; ... -k ctrl_c'` gives 3 passed); `npm --prefix web test` 4,866 tests, 4,848 pass, 0 fail, 18 skipped; `npm --prefix web run build` ok.

**Gates as first built (eda0da8e):** `ruff check src workflow tests` 0 findings; `tests/test_role_enzyme_rules.py` 72 unit tests + 1 integration (the installed GO release holds every id the policy names); `tests/test_annotation_reconcile.py` 511 pass
(6 tests adapted to the user's decision: the policy count in two, a real RNase H gene that now is an enzyme, and the three T788 reference cases); `npm --prefix web test` 4,802 pass, 0 fail, 18 skipped;
`npm --prefix web run build` ok. The browser was not opened: no page changed but the mirrored words of one role meaning and the policy titles.

## Rework on the new main (3c8e82f5), 2026-11-21

The card was built as T817 on `origin/main` eda0da8e and measured there. While it was measured another session merged T816 and T817 (the regulator-family list), T820 to T822 and T824
(the integrity check of two kinds, a domain's best copy, positive-only PIRSR integrity) into `main`, taking the card ids T817 to T824 and the policies versions 1.51.0 to 1.54.0. This card was
therefore renumbered T825, rebuilt on `main` 3c8e82f5 (one cherry-pick, two conflicts: the policies version line and the BA-14 paragraph, both resolved by keeping both sides) and the policies
version is **1.55.0**. The vocabulary version is unchanged (this card only rewords the meaning of `other_enzymatic`). The rule ids BA-49 and BA-50 are free on main and kept.

**Interactions with main's new work**

* The transcription-factor list (T816, T817 of main): the 19 domains the review added and the transcription-factor subfamilies reach reconciliation as `tf_candidate` rows, which this card's P12
  `yield_to_enzyme_class` reads through `tf_basis == tf_specific_non_dbd` (a call that rests on the fungal-specific domains alone). The mechanism is unchanged and now covers the review's families too,
  because main flags them `tf_specific_non_dbd`. The replay reads the kept `tf_candidate` rows, so it cannot apply the new list; an upper bound from the kept domain rows: 12 Fusarium genes and 274
  Starship genes carry a kept InterProScan domain row of one of the 19 new accessions (or of the two entries their match lists add), and one of them (a Fusarium cytochrome P450) has an enzyme class, so rule E can newly meet at most that one gene.
* The integrity check (T820 to T822, T824): this card does not read `integrity`. The two rule-E genes' integrity label no longer differs from main (it was `not_assessed` against `not_applicable` on the old
  main; main's two kinds now give the CAZy class the same label), so the replay differs in integrity in 0 genes where the card first recorded 2.
* T823 (a BGC exists only when a detector called it) is a decided card that is **not built and not on main**; main has no notion of a detected cluster other than `BgcInput.whole_sequence`, which this card
  already reads. Rules C and D (and P4 `detected_clusters_only`, `BgcContext.whole_sequence`) stay as built; T823's item 8 removes them when it builds.

**Re-measured on main 3c8e82f5** (same read-only replay, kept Fusarium genome and 368 Starships; the main base dump is new): the roles change in **176 and 1,389 genes**, the same genes, moves and counts as on
the old main (155 + 16 + 3 + 2 and 888 + 422 + 68 + 7 + 4); level, EC, flags and subclass differ in 0 genes; class, subclass, product and the P12 conflict differ in the 2 rule-E genes alone; on the Starships class,
integrity, conflicts and product differ in 0. Main's own changes moved nothing of the roles on the kept sets (old main against new main: roles, level, class, EC, flags and conflicts differ in 0 genes), only the
integrity label (1,188 and 22,763 genes: T820's two kinds) and the product of 8 and 344 transcription-factor genes (T821 and T822's C2H2 rule).

**Replay (read-only, no tool runs):** `ROLES_WT=<worktree> PYTHONPATH=<worktree>/src FUNSUITE_ENZYME_DIR=<main>/third_party/enzyme FUNSUITE_GO_DIR=<main>/third_party/go python replay_dump_t817.py <out.jsonl.gz> <tree> [<tree> ...]`
(the scripts are in the session's scratchpad, `roles/` and `t817-work/`).
