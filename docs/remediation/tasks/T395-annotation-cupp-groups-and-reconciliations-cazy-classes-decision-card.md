# T395 · Annotation: should CUPP groups feed reconciliation's CAZy classes? (decision card)

**Status:** done (t395-cazy-class-by-tool-consensus, this commit; decision 45's consensus built and measured on NC_007199.1 against T339's tip, with and without `--cupp`: class, role, level, subclass, integrity and flags identical on all 177 genes, 10 and 5 genes' summaries and evidence ids change, CUPP run for real, eggNOG-mapper's rows re-made from its kept output; AFUA_6G00520 stays `unknown_conserved` because eggNOG-mapper names no CAZy family for it; not verified: a re-search by eggNOG-mapper itself (37 min), a browser render (no UI change), a host other than this one)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T339 (stacked below) · helps: T282, T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §5, §6.1, P8 of §6.2 and
§24 items 4 and 6, and the three CAZy classes of `src/funsuite_bgc_np/resources/annotation_class_map.yaml`.

## Decided (the user, 2026-10-22, decision 45, PR #288)

The user chose **none of options A, B or C**: "consensus between dbcan, cupp and eggnog mapper". Asked to make it precise, the
user chose:

1. A CAZy family gives the gene its CAZy class (the class map's `glycosyltransferase` GT, role `tailoring`;
   `carbohydrate_active_enzyme` GH/CE/PL and `cazy_auxiliary_activity` AA, role `other_enzymatic`; and P8's `sm_overlap` for
   AA1/AA3/AA7) when **at least two** of dbCAN, CUPP and eggNOG-mapper name the **same family**.
2. **dbCAN alone still gives it, as today** (its `cazy_family` row, made by dbCAN's own two-of-three-methods rule): the
   consensus only ADDS classes and never removes one dbCAN gives now.
3. eggNOG-mapper's `CAZy` column (T271 read it and wrote no row: "Not turned into rows: CAZy (dbCAN, T272)") becomes evidence
   so that it can vote.

## Why this card exists

T339 (decision 42, option A) added CUPP as an opt-in annotator: one `cupp_group` row (E3, `sequence_model_match`) per
annotation CUPP 4.0.0 marks significant, with the CAZy family in its qualifiers. Reconciliation's class map
(`curation_status: proposed`, card T348) gives a CAZy class only from `cazy_family` rows (dbCAN's): `glycosyltransferase`
(GT, role `tailoring`), `carbohydrate_active_enzyme` (GH, CE, PL, role `other_enzymatic`) and `cazy_auxiliary_activity`
(AA, role `other_enzymatic`); P8 (`sm_overlap`, AA1/AA3/AA7 never override an SM oxidoreductase class) reads `cazy_family`
rows too. T339 changed neither (a policy change is the user's), so today a CUPP row is family evidence at E3 and names no
class: a gene CUPP alone annotates is `unknown_conserved`.

Measured by T339 on NC_007199.1 (177 BGC proteins, `docs/bgc_annotate.md` §24.6): CUPP's 11 significant groups agree with
dbCAN's families on 10 genes; on the eleventh, AFUA_6G00520 (BGC_001), CUPP says GT31 (GT31:36.1, score 197.9) where
dbCAN's dbCAN-sub says GT31 and its DIAMOND GT0, so dbCAN's two-method rule keeps no `cazy_family` row; the gene is
`unknown_conserved` at E3 with or without CUPP. No gene's role or level changed when CUPP ran.

## Options

- **A (recommended):** the class map's three CAZy classes also match `cupp_group` rows by the family prefix of the group
  (`GT31:36.1` -> GT), and P8 also reads a `cupp_group` row of AA1, AA3 or AA7 (the annotator then writes `sm_overlap` on
  them, as `dbcan` does); `subclass_from` stays `cazy_family`. Why: CUPP's own significance flag is the upstream tool
  standing behind the call, the reading dbCAN's two-method rule and TCDB's best-hit family already get; on NC_007199.1
  CUPP's calls matched dbCAN's on every gene both annotate. Expected effect there (to be measured by the card, CUPP being
  opt-in): AFUA_6G00520 becomes `glycosyltransferase`, role `tailoring`, E3; every other gene unchanged. A run without
  `--cupp` is unchanged except the class map's sha256 in `reconciliation_version`.
- **B:** leave it as built: CUPP is supporting family evidence and gives no class or role on its own.
- **C:** A, but a CUPP family gives the class only when one of dbCAN's methods names the same family (needs dbCAN's
  single-method family names on its rows or a new reading of its raw tables; more work, and a gene with no dbCAN hit could
  never get a class from CUPP).

## Task

Record the answer in a `## Decided` section here; for A or C, change the class map (and P8 for A), the `cupp` annotator's
`sm_overlap`, their tests and `docs/bgc_annotate.md` §6, §23 and §24, and measure the role and level changes on NC_007199.1
with `--cupp` against the T339 tree (a reconciliation-only re-run, seconds).

## Outcome

What was built (spec `docs/bgc_annotate.md` §4.1, §5 rule 6, §6.2 P8 and P14, §18.5, §23.11, §24.4; data dictionary §8):

- **The vote of eggNOG-mapper**: a new feature type `orthology_cazy` (vocabulary 1.5.0, owner T271, `orthology_transfer`, E3):
  one row per family of its `CAZy` column (`GH3|Glycoside Hydrolase Family 3.`, `feature_id` `GH3`, the description its label,
  `confidence` recorded and never read), the seed ortholog's alignment as every row. It is E3 because §5 lists "eggNOG
  orthology" among the E3 family assignments and it is a transfer, not a model match with a verified site (so not E2) and not
  an ML or heuristic call (so not E4). It names no class alone: no `feature` identifier of the class map names it or
  `cupp_group`. eggNOG rows version 2 (a cached eggNOG run is searched again once), CUPP rows version 2.
- **The consensus**: P8's `consensus` block (`annotation_policies.yaml` 1.4.0 after the rebase onto T392's 1.3.0: `min_annotators` 2, the three sources) and the
  `cazy_consensus` identifier of the three CAZy classes (`annotation_class_map.yaml` 1.1.0), applied by
  `reconcile.cazy_consensus`: families compared at the family level (`GH5_7` is `GH5`; the class map tells GT, GH, CE, PL and AA
  apart and nothing finer), one vote per annotator, the agreeing annotators' rows in the class's evidence and named in the
  summary, the subclass taken from the consensus family where no dbCAN row names it. dbCAN alone keeps its `feature`
  identifier. A class the consensus would add while dbCAN's own family already gives the gene a CAZy class of another kind is
  held back and is a P8 conflict (the one reading of "never removes one" that needed a choice: the gene's class cannot move
  because of the consensus). An AA1/AA3/AA7 family of the consensus is a P8 label (conflict with an SM oxidoreductase class);
  CUPP's and eggNOG-mapper's AA1/AA3/AA7 rows carry `sm_overlap` as dbCAN's. P14 counts a CAZy family two annotators name as
  one support item. `metadata.reconciliation.cazy_consensus` reports what it found.
- **The shared reading** of a family name and the P8 label moved to `bgc_annotate/cazy_families.py` (no annotator imports
  another: an import of `cazy.py` from `eggnog.py` had changed the registry order).
- Tests: the eggNOG fixture grew from 10 to 13 real proteins (the three of the run's five with a `CAZy` value that the other
  fixtures do not hold; `trim_eggnog_fixture.py` reproduces the first ten byte for byte), `TestP8CazyConsensus` and the
  resource-refusal cases in `tests/test_annotation_reconcile.py`, the `cazy_values` and `sm_overlap` cases, the contract and
  runner version checks.

Measured (2026-10-22, this host; T339's NC_007199.1 tree, 177 genes; base T339's tip `78bd3a5e`; scripts in the session
scratchpad `T395/`): with `--cupp` and without, **no gene's class, role, level, subclass, integrity or flags changes and the
consensus adds no class**; with `--cupp` 10 genes (dbCAN with CUPP on 5, all three on 5) and without it the 5 genes whose
family eggNOG-mapper names beside dbCAN change their summary sentence and class evidence. **AFUA_6G00520** (CUPP GT31) stays
`unknown_conserved` at E3: eggNOG-mapper has no CAZy value for it and dbCAN-sub's single-method GT31 is no `cazy_family` row.
The table of the three tools gene by gene is §23.11. A follow-up question this raises, card T399 (not started).

Rebased onto `main` after T392 (P4's class vote, decision 44) and T339's merge: the two conflicting policy versions (both 1.3.0)
became 1.4.0, with both cards' rules; `ProteinCall.class_vote` is built from the class chosen after the consensus, so a consensus
class at E3 is a class that gives its role and P4 keeps it (new test `test_p4_keeps_the_role_a_consensus_class_gives_at_a_bgc_edge`).
Re-measured on the same two trees by reconciliation alone (T343's cache key forbids the CLI without an InterProScan run): against
this card's earlier report only T392's 15 P4 genes differ; against T392's report only the consensus's own changes (spec §23.11).

Not verified: eggNOG-mapper's own re-search with the new rows version (the rows were re-made by the new code from the kept
`.emapper.*` files of the 2,220 s run, which are its output unchanged); the web job and the launcher (no UI file changed:
`npm --prefix web test` 1075 pass and `npm --prefix web run build` ran against the new vocabulary and dictionary).
