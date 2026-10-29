# T485 · Transporter calls: a subject-coverage floor, a capped call when no TM source ran, and TC class 9 as putative

**Status:** done (t485-transporter-calls-coverage-tm-class9, this commit; unit tier, ruff, web tests and build green; Af293 A/B run on the cached tree; acceptance 1 NOT met by the card's floor of 0.40, see Outcome, which the user accepted on 2026-10-29: 0.40 stays, provisional until T282 calibrates it, board decision 61, card T523; no web render)

**Feature:** BGC Annotate · `tcdb` (T274), reconciliation P7 · annotation pack 2026-10-28, lane Families, position 2

Python · effort M · depends on: none · spec §21, §6.2 P7 · comparison rows B13, B16, B17, B15

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections it names and the files under
**Files**. Board protocol as for every card: one task = one branch = one commit in its own worktree; never touch the main checkout,
`~/funsuite-demo/`, `third_party/` or port 8080; no download or configuration at run time (`funsuite setup` does all of it); a missing
binary, package, weight or database is a loud pre-flight failure, never a silent fallback; an upstream value carries
`method: upstream:<tool>@<version>`, a FunSuite rule `method: funsuite-heuristic:<name>`; every number lives in
`TOOL_DEFAULTS["bgc_annotate"]` or `annotation_policies.yaml`, and a change bumps the policy version; reports written before the
card load unchanged; a card lists about ten files, and if the work grows beyond that, split it; set this file's `**Status:**` line.

## Decided (the user, 2026-10-28; board decision 58)

- **U1** The improvement package WP1–WP9 of the comparison report (`FunSuite_Step2_vs_Redulis_Methods_comparison.md` v3) is accepted.

## Why this card exists

- **No subject-coverage floor.** A TC family is transferred at identity ≥ 0.25 and query coverage ≥ 0.60. On Af293 a P450 (AFUA_6G09760) reaches 2.A.57 at target coverage 0.568.
- **No TM evidence required when no TM tool ran.** A provisional replay of FunSuite's thresholds on *R. edulis* best hits: 1,285 of 2,135 pass, 601 of those without any TM segment, and 197 are class-9 hits of which 107 would become "transport" at E3.
- *R. edulis* required query and subject coverage ≥ 40% plus TM evidence for weaker hits.

## Evidence (comparison table `FunSuite_Step2_vs_Redulis_comparison_rows.tsv`, Claude Science, 2026-10-28)

Measured on the existing Af293 Step 2 output (`results/GCF_000002655.1/bgc_annotate`, 23 Oct 2026; policies 1.5.1, sha256 equal
to HEAD `6121227e`) and on the *R. edulis* NMJ514 Methods Report v2. Re-check every line number before editing.

- **B13 · TCDB family-level thresholds (no subject coverage).** FunSuite today: Family transferred from the best hit at identity >= 0.25 and query coverage >= 0.60, no target coverage. Subfamily needs identity >= 0.40 and both coverages >= 0.70; substrates identity >= 0.60 and both coverages >= 0.80.
  Measured: Replay (provisional; FunSuite thresholds applied to the R. edulis best-hit table, same tcdb.fasta of 2025-08-04, not a FunSuite run): 1,285 of 2,135 best hits pass FunSuite's family rule; 62 of them have subject coverage < 40 %; 509 of the 1,285 were not GenBank-eligible in the report; 601 have no TMbed TM helix or strand. FunSuite Af293 chr6 (§21.8): a P450 (AFUA_6G09760) reaches 2.A.57 at target coverage 0.568.
  Code: src/funsuite_bgc_np/defaults.py:93-98; src/funsuite_bgc_np/bgc_annotate/tcdb.py:102-110; docs/bgc_annotate.md:2503-2512
- **B16 · TM evidence requirement when no TM predictor ran.** FunSuite today: P7 checks TC rows against DeepTMHMM2 (then Phobius). Per the spec there is "no check when neither ran". TMbed is not a FunSuite TM source (decision 41, card T329).
  Measured: Replay (provisional): 601 R. edulis proteins pass FunSuite's TC family thresholds with no TMbed TM segment. R. edulis could not run DeepTMHMM2 in practice (§11).
  Code: docs/bgc_annotate.md:599-603 (P7); src/funsuite_bgc_np/resources/annotation_policies.yaml:295-297; docs/bgc_annotate.md:969
- **B17 · TC classes 4, 8, 9 (enzymes, accessory factors, incompletely characterized).** FunSuite today: tcdb_transport_system (role transport) matches tc_class 1, 2, 3, 4, 5, 9; tcdb_accessory_factor (class 8) gives no role; P7 membrane classes 1-5 and 9. Enzymes TCDB holds (4.C.1 acyl-CoA ligases) keep their domain class by precedence.
  Measured: Replay (provisional): 197 R. edulis class-9 best hits pass FunSuite's family thresholds; 107 have a TMbed TM segment and would be "transport" E3 in FunSuite, while the report gave none of them a GenBank call. FunSuite Af293 run: 12 of 16 BGC genes with class-9 rows are tcdb_transport_system/transport; all 4 class-4 genes stay adenylate_forming_enzyme; class-8 genes are accessory factor (no role) or keep their enzyme class.
  Code: src/funsuite_bgc_np/resources/annotation_class_map.yaml:438-454; src/funsuite_bgc_np/resources/annotation_policies.yaml:133; docs/bgc_annotate.md:603-609
- **B15 · TCDB 1.A.115 (Ayr1) attracting SDR oxidoreductases.** FunSuite today: short_chain_dehydrogenase (PF00106, PF13561; role tailoring) precedes tcdb_transport_system in the class map, so an SDR keeps its class. P7 at family level (reconcile_p7_family_level true) adds a conflict and takes the transport class away from a protein with no TM segment.
  Measured: Computed here: 59 R. edulis best hits in 1.A.115 (39 to a Pseudomonas SDR entry), mean identity 29.6 %, all 59 carrying PF00106 or PF13561 in the Pfam 38.2 GA search, TMbed helices mean 0.12 (max 2); none GenBank-eligible. Replay: 44 pass FunSuite's family thresholds and all would keep the SDR class. FunSuite Af293 run: 10 BGC SDRs with 1.A.115 rows, all short_chain_dehydrogenase/tailoring with a P7 conflict (DeepTMHMM2 ran, tm_count 0).
  Code: src/funsuite_bgc_np/resources/annotation_class_map.yaml:245-252; src/funsuite_bgc_np/resources/annotation_class_map.yaml:438-446; src/funsuite_bgc_np/defaults.py:113; docs/bgc_annotate.md:599-611 (P7); docs/bgc_annotate.md:2573-2580

## Task

1. **Subject-coverage floor.** `tcdb_family_min_t_coverage` (0.40) in `TOOL_DEFAULTS`. The family level then needs both coverages at or above their floors. T282 calibrates it.
2. **No TM source, capped call.** When no `tm_count` source ran, P7 caps transport from TCDB family rows at E4 and flags `tm_unchecked` (switch `reconcile_p7_require_tm_source: true`).
3. **TC class 9 as putative.** Split class 9 into a class-map entry `tcdb_putative_transport_system` (role transport, label "putative transport system"), capped at E4 unless a TC subfamily is reached.
4. **SDR regression test (B15).** An SDR with a 1.A.115 row, `tm_count` 0 and no TM source keeps class `short_chain_dehydrogenase`.
5. **Policy and class-map version bumps.** The Outcome reports the Af293 changes.

## Files

`src/funsuite_bgc_np/bgc_annotate/tcdb.py` · `src/funsuite_bgc_np/defaults.py` · `src/funsuite_bgc_np/resources/annotation_class_map.yaml` · `src/funsuite_bgc_np/resources/annotation_policies.yaml` · `src/funsuite_bgc_np/bgc_annotate/reconcile.py` (P7) · `tests/test_tcdb.py` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` §21, §6.2 P7

## Verify

```bash
python -m pytest tests/test_tcdb.py tests/test_annotation_reconcile.py -q
funsuite bgc-annotate <Af293 run dir>
```

## Acceptance

- AFUA_6G09760 no longer gets a TC family.
- The 12 Af293 class-9 transport genes are capped at E4 unless a subfamily is reached.

Commit: `feat(bgc-annotate): transporter subject coverage, TM check and class 9 (T485)`

## Outcome

Built on `round14-tip`; policies 1.18.0, class map 1.4.0, vocabulary 1.11.0 (the card wrote its reserved 1.19.0 and 1.12.0; renumbered at merge after T480, which took vocabulary 1.10.0 and no policies version).

- `tcdb_family_min_t_coverage` 0.40 in `TOOL_DEFAULTS["bgc_annotate"]`; `tcdb.levels_reached` needs it for the family; `ROWS_VERSION` 2 and the thresholds are in the cache key, so a cached tree runs the TCDB DIAMOND search again (seconds; nothing else re-runs).
- P7 `family_caps` (data in `annotation_policies.yaml`, applied in `reconcile.py` by `_p7_unchecked_rows` / `_p7_family_caps`): a TC **family** row counts at most E4 when it is of TCDB class 9 and, with `reconcile_p7_require_tm_source` (true), when it is of a membrane class and no TM source (DeepTMHMM2, Phobius) ran; the gene then carries the new flag `tm_unchecked` (vocabulary, `AnnotationFlagName`, `bgc.ts`, `annotationRecord.ts`, dictionary, spec §4.5). A subfamily row is never capped. At E4 a class gives no role (`role_giving_max_level` E3).
- The class map splits class 9 off as `tcdb_putative_transport_system` ("putative transport system", role transport); `tcdb_transport_system` keeps 1-5. The P7 membrane list is still 1-5 and 9.
- Tests: `tests/test_annotation_reconcile.py::TestP7TransporterCaps` (class 9, subfamily lifting, no TM source, switch off, B15 SDR with and without a TM source, load-time checks, 4 source mutants), `tests/test_annotation_tcdb.py` (the floor, the cache key). Pins of exact versions or whole `TOOL_DEFAULTS` dicts were updated; version pins are now "at least". The card names `tests/test_tcdb.py`, which does not exist: the file is `tests/test_annotation_tcdb.py`.
- **Acceptance 1 is not met by the card's own number.** `AFUA_6G09760` aligns to 0.568 of its TCDB fusion entry, above the floor of 0.40, so it keeps its `2.A.57` row (as a P450 with a P7 conflict and no transport role, as before). Dropping it needs a floor above 0.568, which on Af293 would also drop 20 family rows in all, among them real transporters (the 12-helix MFS `AFUA_6G06730` at 0.423, the ABC `AFUA_3G03430` at 0.577); a number for T282 and the user (spec §21 item 10 has the distribution).
- Acceptance 2: the 12 Af293 class 9 genes called `transport` are now `tcdb_putative_transport_system`: 3 reach a TC subfamily and stay E3 `transport`, 9 are `unknown_conserved` (the gene level stays E3 on their other rows; the class and role are what the cap lowers). Af293 A/B (1,066 genes): `transport` 106 to 97, six genes lose their only TC row to the floor, four P7 conflicts and one P17 conflict go; with no TM source 150 genes are flagged `tm_unchecked` and 35 change. Details in `docs/bgc_annotate.md` §21 item 10.
- Not done: no web render of the new flag (a name in a list and a class label; `npm test` 1863 passed, build green).

**Decided (the user, 2026-10-29; board decision 61; applied by card T523).** `tcdb_family_min_t_coverage` stays **0.40** (option A), decided by
the user as **provisional until T282 calibrates it**. `AFUA_6G09760` therefore keeps its `2.A.57` row and acceptance 1 stays unmet by his
decision. The user also gave a new transporter rule; it is card T522's, and P7 was not touched by this record.

**Calibrated (card T538, 2026-10-29).** The floors were measured on held-out fungal proteins: `tcdb_family_min_t_coverage` stays **0.40** (a higher
floor removes the P450 fusion hits of acceptance 1 but also real transporters of the target clade, Af293's `AFUA_6G06730`, `AFUA_3G03430`,
`AFUA_8G02460` and `AFUA_8G06410` among them), and the identity and query-coverage floors went from 0.25 and 0.60 to 0.20 and 0.40, so
`AFUA_6G00440` keeps its TC family. Spec §21 item 11.
