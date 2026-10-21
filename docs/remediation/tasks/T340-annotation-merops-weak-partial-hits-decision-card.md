# T340 · Annotation: a MEROPS family from a weak partial hit (decision card)

**Status:** todo (decided 2026-10-21, decision 42: option B, a 0.5 unit-coverage floor through `reconcile_merops_min_unit_coverage`)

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
