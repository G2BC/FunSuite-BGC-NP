# T379 · BGC Mining: should the default antiSMASH profile `full` keep running `--tfbs`? (decision card)

**Status:** todo (decided 2026-10-21, decision 43: option B widened: drop `--tfbs` and every other bacteria-only option from the `full` profile; amends decision 35)

**Feature:** BGC Mining (Step 1), antiSMASH

BGC Mining (Step 1) · effort S (option B) · depends on: T370 (stacked below: BGC Annotate no longer writes TFBS rows) · spec:
decision 35 (antiSMASH's 13 analysis toggles), decision 42 (C234), `docs/bgc_mining.md` (the `full` profile),
`docs/bgc_annotate.md` §11 item 2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, decisions 35 and 42 and the sections named above.

## Decided (the user, 2026-10-21, decision 43)

- Against the recommendation (A, keep it). The user's words: "drop --tfbs from full and other options that are only related to bacteria."
- So option B applies, widened: `--tfbs` leaves the `full` profile, and so does every other option of that profile whose models, databases or rules serve bacterial genomes only. This amends decision 35 (the default antiSMASH profiles).
- The card's task (only for option B) applies, extended. First list every option of the `full` profile and, for each, read in the installed antiSMASH 8.0.4 source or its documentation what it runs on, citing the file. Remove only those that are bacterial only. An option that also serves fungal genomes, or whose scope cannot be read from a source, stays, and the card says why. Existing antiSMASH outputs are reused whatever their options, so only new samples change; say so in the docs.

## Why this card exists

The user's note on C234 (decision 42, 2026-10-21) was "remove TFBS hits, is bacterial." T370 did what the card asked of BGC
Annotate: the `antismash_harvest` annotator reads antiSMASH's `tfbs_finder` output, counts the hits and writes no row
(`antismash_tfbs` retired in vocabulary 1.3.0). antiSMASH itself still runs `--tfbs`, because decision 35 runs all 13 analysis
toggles in the default profile `full` (`mining.ANTISMASH_ANALYSIS_TOGGLES`). Whether it should stop amends decision 35 and
changes BGC Mining's antiSMASH run, so it is the user's choice, kept out of T370.

What `--tfbs` is, read in the `funsuite-antismash` env (antiSMASH 8.0.4) on 2026-10-21: the module reads one matrix file,
`antismash/modules/tfbs_finder/data/PWMs.json` (`PWM_PATH` in `tfbs_finder.py`); its `run_on_record` calls
`run_tfbs_finder(record, options.tfbs_pvalue, options.tfbs_range)` with no taxon and the option takes no other file. The file
holds 50 position weight matrices with 24 species strings, every one a bacterium's (16 Streptomyces coelicolor, 6 E. coli
K-12 MG1655, then Pseudomonas, Mycobacterium, Caulobacter, Geobacter, Bacillus, Vibrio, Listeria, Lactococcus, Shewanella,
Corynebacterium, Salmonella and Streptococcus entries). On a fungal genome every hit is a bacterial regulator's motif.

## What `--tfbs` costs, measured without a new antiSMASH run

antiSMASH writes each module's run time into its JSON (`timings`). The two 13-toggle runs on this host (cards T258 and T260,
`--taxon fungi`, profile `full`, `--cpus 4`; the wall time from the run logs' start and exit lines):

| Run | `tfbs_finder` | All modules | Share | Run wall time | Hits | `tfbs_finder` in the JSON |
|---|---|---|---|---|---|---|
| NC_007199.1 (Af293 chromosome 6, 6 regions) | 0.64 s | 4,343.5 s (CASSIS 3,989.4 s) | 0.015 % | 72 min 41 s | 209 | 65,440 of 14,624,042 bytes (0.45 %) |
| NC_007198.1 (Af293 chromosome 5, 9 regions) | 0.86 s | 3,016.6 s | 0.029 % | 50 min 35 s | 241 | 75,438 of 16,200,338 bytes (0.47 %) |

The hits also become `misc_feature`s ("TFBS match to DmdR1, Iron(II)-dependent repressor, confidence: weak, score: 24.27") in
antiSMASH's GenBank files (209 in `NC_007199.1.gbk`, 30 to 66 per region file) and a TFBS panel per region in its HTML. The
time of writing those outputs is not timed separately; it is in the run's last seconds with every other output.

## Options

- **A. Keep `--tfbs` in `full` (decision 35 unchanged).** antiSMASH's own output stays complete for the options it was given:
  its HTML, JSON and GenBank show the bacterial TFBS matches, as any 13-toggle antiSMASH run does. BGC Annotate counts them and
  writes no row (T370). Cost: under 1 s and about 0.5 % of the JSON per chromosome. Nothing changes.
- **B. Drop `--tfbs` from `full` (12 toggles; amends decision 35).** antiSMASH's output no longer holds the bacterial matches
  (no TFBS panel, no `misc_feature`, no `tfbs_finder` module: the harvest summary then lists it `absent`). Saves under 1 s per
  chromosome. Work: `mining.ANTISMASH_ANALYSIS_TOGGLES` and the `full` profile's help (`cli.py`), `config/config.yaml`'s comment,
  `tests/test_mining.py` (it pins `--tfbs` in `full`), `README.md`, `docs/bgc_mining.md`, `docs/bgc_annotate.md` §9 and §11, and
  the "13 toggles" wording (25 lines in 12 files of `src/`, `docs/` outside the board, `README.md` and `config/`). A sample whose antiSMASH output is
  already complete keeps it: BGC Mining reuses a completed antiSMASH directory whatever its options (`mining.py`,
  `is_antismash_complete`), so only new samples, or ones whose antiSMASH output is removed, run without `--tfbs`.
- **C. Keep `--tfbs` only in the old `comprehensive` profile.** Not a real option: `comprehensive` never ran it (9 toggles,
  decision 35).

## Recommendation

**A.** The user's request concerned the evidence BGC Annotate builds on, and T370 meets it: no TFBS row reaches a gene, a BGC
summary, the dataset or the web. Keeping `--tfbs` costs under 1 s per chromosome and keeps decision 35's rule simple ("every
analysis toggle of antiSMASH 8.0.4"), and antiSMASH's HTML labels each match with the bacterial regulator and species it
comes from. Choose B if antiSMASH's own HTML and GenBank should not show bacterial TFBS matches to the people who open them.

## Task (only for option B)

Files: `src/funsuite_bgc_np/mining.py` (`ANTISMASH_ANALYSIS_TOGGLES`, the `full` docstring), `src/funsuite_bgc_np/cli.py` (the
`--annotation-profile` help), `config/config.yaml`, `tests/test_mining.py`, `README.md`, `docs/bgc_mining.md`,
`docs/bgc_annotate.md` (§9, §11), `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (the module's `option`).
Verify: `python -m pytest -m "not integration" -q`, `ruff check src workflow tests`, and one real `funsuite antismash` run of
`NC_007199.1` with `full` whose command and JSON hold no `--tfbs` / `tfbs_finder`.

Commit (option B): `feat(mining): the full antiSMASH profile runs 12 analysis toggles, without the bacterial TFBS finder`

## Outcome

(empty until the card is decided and run)
