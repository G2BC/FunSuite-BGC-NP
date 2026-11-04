# T217 · The consolidated GenBank breaks a long unbroken qualifier value with a blank, so `/standard_name` of a long scaffold name and a long captain ID read back changed (found in T195)

**Status:** todo

**Feature:** Consolidated exports

Phase 5 · effort S · depends on: T195 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Data contract & coordinates") apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: a value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` or is `null`; anything marked *unverified* is reproduced before it is coded.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`).

## Why this card exists (state on 2026-10-07, T195 done)

`export_consolidated_genbank` (`consolidation/genome_io.py`) hands its qualifier values to Biopython's GenBank writer. Biopython 1.81 wraps a line at 80 columns, and for a value with no blank in it that means a break in the middle of the token: the file then holds the token on two lines, and every reader (Biopython's own, and any INSDC reader: a break inside free text is a blank) joins the two halves with a **blank**. Probed on 2026-10-07 (`SeqIO.write` then `SeqIO.parse`): a qualifier whose key length plus value length is 56 or more does not come back as written (`/nearest_captain` with a 41-character value, `/captain_first_gene` with 38, `/captain_strand_relation` with 33; each read back with a trailing blank).

It was already there before T195, for the qualifiers that carry a consolidated ID (`BGC_NNN_<scaffold>`): a SPAdes-style scaffold such as `NODE_12_length_123456_cov_45.678901` gives the 43-character ID `BGC_001_NODE_12_length_123456_cov_45.678901`; its `/region_id` fits and reads back as written, its `/standard_name` (a longer key) breaks and reads back as `'BGC_001_NODE_12_length_123456_cov_45.678901 '`, and the CDS `/cluster` and the `cand_cluster`'s `/parent_cluster` break from 49 and 42 characters (`/region_id` from 47). No ID of the demo genome is near it (`NC_007199.1` gives `BGC_001_NC_007199.1`, 19 characters; the captain IDs seen are `AFUA_6G09300` and `tyr1`), so no result seen is wrong; a genome assembled into contigs with long names would show it.

## Task card

**T217 · Write an unbroken qualifier value on one line so it reads back as written** — S · spec —

Files: `src/funsuite_bgc_np/consolidation/genome_io.py` (`export_consolidated_genbank`, `_write_genbank`), `tests/test_consolidation.py` (`TestCaptainFactsInTheExports`, `TestGenbankExport`), `docs/data_dictionary.md` §4.C and §11.

Do:
1. Reproduce: write a report whose scaffold is `NODE_12_length_123456_cov_45.678901`, export it, re-read it with `SeqIO.parse` and compare each qualifier value of the `region`, `cand_cluster` and CDS features to what was written (the probe above).
2. Decide the fix. Candidates: (a) a small `GenBankWriter` subclass whose qualifier writer leaves a value with no blank on one over-long line (Biopython's parser reads a line longer than 80 columns; verify the round trip and that Artemis-style readers accept it: the INSDC definition has no length limit for a line it does not wrap); (b) keep Biopython's wrap and say in the dictionary that the value of a long unbroken token reads back with a blank (what §4.C says today). The user decides if (a) is wanted: it replaces a library behaviour for the whole file.
3. Whatever is chosen, a test writes IDs of 20, 41 and 120 characters and pins what a reader gets back.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_consolidation.py && ruff check src workflow tests
```

Done when: a qualifier value of the consolidated GenBank is read back as it was written at any length, or the dictionary says exactly when it is not and the user chose that.

Commit: `fix(consolidation): the consolidated GenBank writes an unbroken qualifier value on one line so it reads back as written`

## Board review (2026-11-04)

Still open, and wider: besides `export_consolidated_genbank` (`genome_io.py`), Biopython's writer now also writes `final_output.py`'s `<sample>.gbk`, `gene_prediction/outputs.py`, `server/final_output_files.py` (the per-BGC cut) and the annotated per-BGC GenBanks, whose `/fs_*` values join items without blanks and may meet the same wrap. The user still chooses (a) a writer subclass or (b) keep Biopython's wrap and document it.
