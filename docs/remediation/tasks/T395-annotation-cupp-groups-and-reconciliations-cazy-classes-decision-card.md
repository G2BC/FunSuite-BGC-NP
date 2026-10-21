# T395 · Annotation: should CUPP groups feed reconciliation's CAZy classes? (decision card)

**Status:** todo (decision needed: A, B or C below)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T339 (stacked below) · helps: T282, T348

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §5, §6.1, P8 of §6.2 and
§24 items 4 and 6, and the three CAZy classes of `src/funsuite_bgc_np/resources/annotation_class_map.yaml`.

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
