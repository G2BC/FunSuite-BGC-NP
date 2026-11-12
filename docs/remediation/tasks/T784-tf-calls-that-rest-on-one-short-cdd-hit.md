# T784 · BGC Annotate: transcription-factor calls that rest on one short CDD hit

**Status:** closed (decided by the user on 2026-11-12: option A, CDD's own specific-hit threshold decides; nothing is built, and the three genes are listed as benchmark cases in T282)

**Feature:** BGC Annotate / the transcription-factor annotator · found by the combined replay of T776-T782 on the kept batch (2026-11-11)

Python · effort S once decided · depends on: T779 (the TF list reads CDD and PANTHER signatures) · spec: `docs/bgc_annotate.md` §6.2 P12
and P17, §15

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, the spec sections named above and the files listed under **Files**.

## Why this card exists (measured 2026-11-11, `main` `a39796ac`, the kept 368-Starship batch)

T779 made 95 genes `regulation` from CDD and PANTHER TF signatures the list did not read before. A read-only replay of the five merged cards
(report: `~/funsuite-batch/combined-replay-2026-11-11/REPORT.md`) found that some of these calls rest on one short CDD hit, with no other TF
evidence:

- **`SSB000430.1_g00420`.** An ankyrin-repeat protein (Pfam PF12796 at residues 204-296, E 7.5e-13; PANTHER PTHR46680 "NF-kappa-B inhibitor
  alpha"). Its TF call rests on CDD `cd14686` (bZIP) alone, residues 31-66, E 1.1e-3, bit score 34.8. Because the gene is now a
  `transcription_factor`, P17's class-prefix veto removes the EC it had accepted, EC:2.3.2.- (eggNOG-mapper's RING-type E3 EC:2.3.2.27 plus
  HIT-EC). This is the only EC the five cards changed.
- **`SSB002313.1_g00600` and `SSB002320.1_g00590`.** The same 151-residue protein on two Starships: disordered over most of its length
  (MobiDB-lite) and a coiled coil at 25-52 (COILS). Its TF call rests on `cd14686` at 22-54, E 7.5e-3. Both stay "hypothetical protein".
- 21 of the 95 genes have a best added-signature E-value worse than 1e-5.

**What upstream already filters.** InterProScan 6.0.3.0's CDD module runs `rpsblast -evalue 0.01`, then `rpsbproc -m std`, and keeps only the
hits rpsbproc calls `SPECIFIC` (`pipeline/modules/cdd/main.nf`). A specific hit is one that reaches the CDD model's own curated bit-score
threshold, so every row above already passed CDD's rule for that model. The question is whether one such hit, short and in a coiled or
disordered region, is enough for the class. The `sites` of these matches are empty: the bZIP model's basic region is not reported.

## Decision needed

- **A. Keep it as it is.** CDD's specific-hit threshold decides, as each member's own threshold does for every other signature. The three
  genes are kept as test cases for the benchmark (T282) and nothing is built.
- **B. A FunSuite floor for a TF call that rests on CDD alone.** When the gene has no other TF row, require an E-value or an aligned length
  above a floor (for example E <= 1e-5: 21 of the 95 genes have no added signature that good, so at most 21 calls would go, fewer where the gene has another TF row), as a `funsuite-heuristic`. The floor would be provisional
  until T282 calibrates it. The removed genes go back to `unknown_conserved`, and the EC of `SSB000430.1_g00420` returns.
- **C. Keep the call and flag it.** Add a review flag for a TF call that rests on one CDD hit with no other TF row. The flag changes no role,
  class or level, as T484's flags do. The EC stays vetoed.

Recommendation: **A**, with the three genes listed as benchmark cases. FunSuite takes every member database's own threshold as the rule, and
a floor of its own would be an uncalibrated number. If you want such calls visible before T282, C costs little.

## Decided (the user, 2026-11-12)

**A. Keep it as it is.** A CDD hit that rpsbproc calls `SPECIFIC` counts like any other member's hit, and FunSuite adds no floor of its own.
The EC of `SSB000430.1_g00420` stays vetoed. `SSB000430.1_g00420`, `SSB002313.1_g00600` and `SSB002320.1_g00590` are listed in T282's card
("Cases handed in by other cards") as cases for the held-out benchmark, which may reopen the question with a measured floor.

## Files (B or C; not built)

`src/funsuite_bgc_np/bgc_annotate/tf.py` (`rule_rows`), `src/funsuite_bgc_np/resources/annotation_policies.yaml` (P12),
`src/funsuite_bgc_np/annotation_vocab.yaml` (a new flag, for C), `tests/test_annotation_tf.py` and `tests/test_annotation_reconcile.py` (the
three real records, cut down), `docs/bgc_annotate.md` §15, `docs/features_and_rules.md`.

Verify: `python -m pytest -m "not integration" -q && ruff check src workflow tests`, and a read-only replay on the kept batch
with the method of `~/funsuite-batch/combined-replay-2026-11-11/` (`replay.py`): genes per role before and after.

## Outcome

(empty until the card is run)
