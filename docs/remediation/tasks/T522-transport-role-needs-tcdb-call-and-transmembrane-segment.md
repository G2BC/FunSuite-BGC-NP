# T522 · A transport role needs both a TCDB call and a transmembrane segment (the user's rule, board decision 61)

**Status:** done (t522-transport-needs-tcdb-and-tm, this commit; unit tier 7,699 passed / 0 failed, ruff 0, web tests 2,031 passed / 0 failed and build; Af293 cached-tree A/B base main `6d5bba36` against this branch: `transport` 97 to 89, the 8 genes that lose it have no TCDB row, nothing else changes; the unknown-topology path ("keep the role, flagged") is covered by unit tests only, no Af293 gene has one; no web render)

**Feature:** BGC Annotate · reconciliation P7 (T279, T342, T485, T501) · annotation pack, lane Families

Python + web contract · effort M · depends on: T485, T501 · spec `docs/bgc_annotate.md` §6.2 P7, §21, §23

## Decided (the user, 2026-10-29; board decision 61)

- The rule: "Transporters must be covered by TCDB AND contain transmembrane."
- His answer to the one open reading (a TC subfamily whose transmembrane topology is unknown: no TM source ran on it, or DeepTMHMM2 gave no
  full-length topology and nothing else answered, T485 / T501): **"Keep the role, flagged"**. The gene keeps `transport` with `tm_unchecked`,
  exactly as before this card. Everything else of the rule stands: no TCDB row gives no transport role (the class is kept, the flag
  `transport_role_withheld` says "no TCDB call"); a TCDB row on a protein a TM source assessed and found no segment in gives none (P7, as
  today); a family-only TCDB row with an unknown topology stays under T485's cap (no role).

## Task

1. A gene gets the role `transport` (from a class of the class map or a characterized reference's category) only when (a) a TCDB row
   (`transporter_tc`, family or subfamily, of a membrane transport class, as T485's floors already filter them) and (b) at least one
   transmembrane segment from a TM source that assessed the protein (`tm_count` >= 1, or a segment of a partial DeepTMHMM2 prediction, T501).
2. With either half missing the protein keeps its protein class, the role is not `transport` (it falls to what the rest of the evidence gives,
   `unknown_conserved` where nothing else does) and the gene carries the new flag `transport_role_withheld` (P7) whose reason names the
   missing half ("no TCDB call ..." / "no transmembrane segment" / "not assessed").
3. A switch `reconcile_transport_requires_tcdb_and_tm` (`TOOL_DEFAULTS["bgc_annotate"]`, default true) restores the earlier behaviour.
4. Contract: `models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `dataIngestion.test.mjs`, `annotationRecord.ts` (`FLAG_NAMES`, `FLAG_SET_BY`).
5. Versions: policies 1.27.0, vocabulary 1.17.0 (the orchestrator renumbers).
6. Af293 A/B on the cached tree (`$SCRATCH/T522/tree-base`, `tree-branch`): `transport` genes base to branch, each gene that loses the role and which half is missing.

## Files

`src/funsuite_bgc_np/bgc_annotate/reconcile.py` · `resources/annotation_policies.yaml` · `annotation_vocab.yaml` · `defaults.py` · `consolidation/models.py` ·
`web/src/types/bgc.ts` · `web/src/utils/annotationRecord.ts` · `tests/test_annotation_reconcile.py` · `docs/bgc_annotate.md` · `docs/data_dictionary.md`

## Outcome

Built on origin/main `6d5bba36` (merged); policies 1.24.0, vocabulary 1.15.0, class map unchanged (1.5.0). The versions are renumbered at merge.

- *Rule* (`reconcile._transport_gate`, `TransportGate`, P7 `transport_role` in `annotation_policies.yaml`): a vote for the role `transport`,
  from a class of the class map or a characterized reference's category, is cast only with (a) a `transporter_tc` family or subfamily row of
  `membrane_tc_classes` (class 8 is no call; `tcdb` not run is said) and (b) a TM source that assessed the protein found a segment (`tm_count`
  >= 1, or a segment of a partial DeepTMHMM2 prediction, T501). Otherwise the vote is withheld, the class and level stay, the role is what the
  rest gives (`unknown_conserved` where nothing else does) and the gene carries `transport_role_withheld` (P7; a flag and not a conflict: no
  evidence contradicts another) with the missing half in its reason, in a summary note and in `role_source`. The user's answer "keep the role,
  flagged" (a TC subfamily with an unknown topology keeps `transport` with `tm_unchecked`) is built; a family-only call with an unknown
  topology stays capped and gets no role.
- *Switch:* `reconcile_transport_requires_tcdb_and_tm` (`TOOL_DEFAULTS["bgc_annotate"]`, true; in `THRESHOLD_KEYS`, `SWITCH_CARDS`, so in the
  reconciliation version and the run summary); independent of `reconcile_p7_require_tm_source`.
- *Contract:* vocabulary flag, `models.AnnotationFlagName`, `bgc.ts`, `annotationRecord.ts` (`FLAG_NAMES`, `FLAG_SET_BY`; the flag's words are
  the recorded reason), `data_dictionary.md`, `dataIngestion.test.mjs`, `annotationRecord.test.mjs`. A report written before loads unchanged.
- *Tests:* `TestTransportRoleNeedsTcdbAndTm` (every case above, the load-time checks, 8 source mutants); the T342 / T485 / T501 / summary tests
  that gave the role without a TCDB call or a segment were updated, each saying why. Pins of the new switch.
- *Af293 A/B* (`$SCRATCH/T522`, the T468 tree reconciled on its caches by main `6d5bba36` and by this branch, no tool searching; DeepTMHMM2 ran on
  every protein, Phobius is not installed): `transport` 97 to 89 genes; the 8 genes that lose it keep class and level, carry the flag and have
  5 to 13 helices and no TCDB row (reason "no TCDB call"): `AFUA_3G02610`, `AFUA_3G15300`, `AFUA_4G00260`, `AFUA_4G01480`, `AFUA_5G10140`,
  `AFUA_7G00220`, `AFUA_8G00140` (MFS_1) and `AFUA_6G00440` (the cation diffusion facilitator: its best TCDB hit `2.A.4` misses T485's
  coverage floors, so under the rule a real transporter is withheld; the floors are T282's). No other gene, level, class, conflict or flag
  changes (8 role changes in all). By hand, the MFS genes read right by the rule: all have an MFS_1 domain and 5 to 13 helices and none a TCDB row.
  No gene has an unknown topology on this tree, so the "keep the role, flagged" path is covered by the unit tests only.
- *Not verified:* a real protein DeepTMHMM2 gave no topology (none on Af293); a run with a TM source missing; no web render (a flag name in a
  list; `npm test` and the build are green).

**Commit:** `feat(bgc-annotate): a transport role needs a TCDB call and a transmembrane segment (T522)`
