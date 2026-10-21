# T340 · Annotation: a MEROPS family from a weak partial hit (decision card)

**Status:** done (t340-merops-hits-under-the-unit-coverage-floor-are-e4, this commit; `reconcile_merops_min_unit_coverage` = 0.5 and a summary sentence for a capped family; verified by the unit suite (5,125 passed), 7 of 7 mutants killed, the web suite (1,075 passed, 18 skipped) and a cached `funsuite bgc-annotate` A/B on a real NC_007199.1 tree (1 of 5 MEROPS rows under the floor, no gene level, role, class or flag changed, one summary sentence added); not verified: the whole-proteome effect through reconciliation, and a web render (no web file changed))

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: T273 (stacked below) · helps: T279, T282

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md` and `docs/bgc_annotate.md` §5, §7 (the two
MEROPS rows) and §20 items 3, 4 and 8.

## Decided (the user, 2026-10-21, decision 42)

- Option B, as the sheet worded it: set `TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"]` to `0.5` now.
  That is T279's switch: a MEROPS family from a hit whose unit coverage (`t_coverage`) is under 0.5 counts at most E4, applied by
  reconciliation alone, so the `peptidase_family` rows are unchanged. T282 calibrates the floor. The Task's route (a hint in
  `bgc_annotate/merops.py` and `TOOL_DEFAULTS["merops"]`) was written before T279 built the switch; the switch the sheet named
  replaces it.
- Files: `src/funsuite_bgc_np/defaults.py`; the tests that pin the switch at `None` (`tests/test_annotation_reconcile.py`,
  `tests/test_annotation_tf.py`, `tests/test_pipeline_runner.py`); `docs/bgc_annotate.md` §20 and §23 item 9;
  `docs/data_dictionary.md` §1.C (a web job records the value). The reconciliation version changes with it (the switch is one of
  `reconcile.THRESHOLD_KEYS`). AFUA_6G09520's `S09` row (22.9 % of its unit) is the measured case.

## Why this card exists

T273's card says "Best hit → `peptidase_family`" with `diamond blastp --sensitive --evalue 1e-5 --max-target-seqs 5
--max-hsps 1` and no other threshold, and T273 built exactly that: every protein with a DIAMOND hit to a MEROPS peptidase
or inhibitor unit gets one row, E3, with its identity and both coverages recorded. MEROPS's own batch BLAST called a match
"significant" at "an E value of e-04 or less" and applied no coverage rule either.

Measured by T273 (2026-10-21, MEROPS 12.5 `meropsscan.lib`, DIAMOND 2.2.8):

- On the 177 BGC proteins of Af293 chromosome 6, one of the five rows is a weak partial match: `S09` (prolyl oligopeptidase
  family, clan SC) on AFUA_6G09520, an alpha/beta-hydrolase (Pfam PF07859, Abhydrolase_3), at E 3.39e-8, bit score 52.4,
  37.1 % identity over 62 residues, covering 7.3 % of the protein and 22.9 % of the unit (`Mername-AA240 putative
  peptidase`, S09.068, mouse). No InterProScan member calls a peptidase domain on it, eggNOG gives it no EC 3.4 number,
  and T277 labels its PF07859 domain `truncated_model`. Clan SC is the alpha/beta-hydrolase fold, so the match is real
  homology, but it says little about a peptidase family. The other four rows cover 89 % to 100 % of their unit.
- On the whole Af293 proteome (9,823 proteins), 33 of the 302 rows cover less than half of their unit.

Spec §5 makes a MEROPS family E3 and, with a T277 integrity `competent` for that family, E2; reconciliation (T279) reads
the rows, and T282 calibrates thresholds on the gold set. A weak partial row that reaches reconciliation as an E3 peptidase
family could give a hydrolase a protease class.

## Options

- **A (as built):** keep every best hit as a row; the coverages are in the row (`q_coverage`, `t_coverage`) and the
  second-best target in its qualifiers; reconciliation (T279) and the benchmark (T282) decide how much a partial match
  counts. No code change.
- **B (recommended):** keep the row but hint it E4 when the unit's coverage (`t_coverage`) is below a floor in
  `TOOL_DEFAULTS["merops"]` (for instance 0.5, T282 to calibrate), with a qualifier saying why; a contract-free change
  (level hints are the annotator's proposal, spec §5), its rows version raised so every protein is annotated again.
- **C:** write no row below the floor (the hit stays in DIAMOND's table under `raw/merops/`, counted in the summary).
  Loses evidence that T279 might use; the card asked for the best hit.

## Task

Record the answer in a `## Decided` section here; for B or C, make the change in `bgc_annotate/merops.py` and
`defaults.py` with its tests (the fixture already holds AFUA_6G09520's real hit), and update spec §20 and the data
dictionary §1.C (the web job records `TOOL_DEFAULTS["merops"]`).

## Outcome

Done on 2026-10-21 (branch `t340-merops-hits-under-the-unit-coverage-floor-are-e4`, off `origin/main` `b1bac33a`).

- **The switch.** `TOOL_DEFAULTS["bgc_annotate"]["reconcile_merops_min_unit_coverage"]` is `0.5` (was `None`). T279's
  `reconcile.row_level` already applied it: a `peptidase_family` row whose `t_coverage` is under the floor counts at most
  E4 (a row at the floor, or with no unit coverage recorded, is not capped; a row hinted E4 or E5 keeps its level), so it
  gives no role and is never P16's E2 source. The rows are unchanged (the annotator still hints E3), so no annotator's
  cache key moves; the reconciliation version changes (the switch is one of `THRESHOLD_KEYS`). A web job records the
  value in `metadata.parameters.bgc_annotate.thresholds` (from `TOOL_DEFAULTS`, nothing retyped).
- **One addition the switch did not have:** the gene's template summary now says why a family counts at most E4, e.g.
  "MEROPS family S09 counts at most E4: its best hit covers 22.9 % of its MEROPS unit, under the floor of 0.5 (card
  T340)." (`reconcile.call_protein`, like T342's P7 note). Without it, a gene whose only evidence is the capped row read
  "Unknown, conserved (E4). Class: peptidase (S09)." with no reason given.
- **Tests.** `tests/test_annotation_reconcile.py` (the autouse fixture starts each test at 0.5; the floor caps a partial
  hit with the sentence, not a hit at the floor, with no coverage, of another feature type or already E4/E5; `None` gives
  E3 and a role back; a capped S09 with PF00326 `competent` stays E3, E2 without the floor; the switch enters the
  version), `tests/test_annotation_merops.py` (on the real fixture rows, AFUA_6G09520 is E4 `unknown_conserved` with the
  sentence and the other six genes keep E3), and the pins of `tests/test_annotation_tf.py` and
  `tests/test_pipeline_runner.py` (two lines, 0.5). Seven mutants of the switch, the comparison, the guard, the feature
  type and the sentence: 7 killed.
- **Measured** (cached A/B, `docs/bgc_annotate.md` §23 item 10): a copy of a fully annotated NC_007199.1 tree (T354's,
  with T345's DeepLoc cache; catalytic integrity re-run once by `origin/main`), every annotator served from its cache,
  `origin/main` `b1bac33a` against this branch, about 9 s and 0.42 GB a side, network denied. The five MEROPS rows: S10 on
  AFUA_6G00310 (96.6 % of its unit), M03 on AFUA_6G08640 (94.7 %), M20 on AFUA_6G09600 (89.3 %), M19 on AFUA_6G09650
  (100 %) and S09 on AFUA_6G09520 (22.9 %, the only one under the floor). **No gene's level, role, class, flags or
  conflicts change**: AFUA_6G09520 stays E3 `tailoring`, class alpha/beta hydrolase (its PF07859 domain and the rest of
  its 49 informative rows), and only its summary gains the sentence; the 176 other gene records, the 9 BGC summaries and
  every evidence table are byte-identical; `reconciliation_version`, `metadata.reconciliation` (`thresholds`, `switches`,
  the policies' sha256: the header comment of `annotation_policies.yaml` now says T340 is decided) and the exports (the
  GFF3, the gene table and BGC_007's GenBank, by that summary alone) change. On the merops-only fixture the same protein
  goes from E3 `other_enzymatic` (class peptidase) to E4 `unknown_conserved`.
- **Docs.** `docs/bgc_annotate.md` §5 (E4 definition, rule 2), §6.1 rule 3, §6.2 P16 (the decided rule), §7 (the MEROPS
  and S8/S9 rows), §20 items 3 and 8, §23 items 9 and 10; `docs/data_dictionary.md` §1.C; `CLAUDE.md` (the switches'
  sentence). `docs/remediation/README.md` and the feature index are not edited (board rule).
- **Not verified.** The whole-proteome effect through reconciliation (T273 counted 33 of 302 Af293 rows under half of
  their unit; no annotated whole-proteome tree exists); no web render (no web file changed; the web suite passed).
  T282 calibrates the floor.
