# T217 · The consolidated GenBank breaks a long unbroken qualifier value with a blank, so `/standard_name` of a long scaffold name and a long captain ID read back changed (found in T195)

**Status:** done (t330-t217-t470-t748-backend-follow-ups, commit `T217` of this branch; option A built: `FunSuiteGenBankWriter` leaves a token whole, wraps everything else as Biopython does; reproduced first on 41/43/120-character IDs, pinned at 20, 41, 43 and 120 characters end to end in `export_consolidated_genbank`, byte-for-byte equality with Biopython's wrapping over 300 random values; the INSDC rule checked on insdc.org (below); not checked: an Artemis-style reader or a strict 80-column parser, none is installed here)

**Feature:** Consolidated exports

Phase 5 · effort S · depends on: T195 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Data contract & coordinates") apply to every line of this card.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: a value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` or is `null`; anything marked *unverified* is reproduced before it is coded.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`).

## Decided (the user, 2026-11-07, board decision 84)

- "A": a small Biopython `GenBankWriter` subclass whose qualifier writer leaves a value with no blank on one over-long line, so it reads back as written.

## Outcome

- **Reproduced first** (Biopython 1.81, `SeqIO.write` then `SeqIO.parse`): the first break of a qualifier lands mid-token when no blank lies in columns 23-80; the value then reads back with a blank. Shortest broken value per key: `/region_id` 47 characters, `/standard_name` 43 (the scaffold `NODE_12_length_123456_cov_45.678901` gives the 43-character `BGC_001_...`), `/parent_cluster` 42, `/cluster` 49, `/nearest_captain` 41, `/captain_first_gene` 38, `/captain_strand_relation` 33 (the card's numbers). A 120-character ID breaks in every qualifier, and a `/note` that holds a long token followed by blanks breaks inside the token too.
- **The fix:** `src/funsuite_bgc_np/genbank_writer.py`, `FunSuiteGenBankWriter(GenBankWriter)` replaces `_write_feature_qualifier` only. It makes Biopython's own choice of the place to break (the last blank in columns 23-80); where there is none it no longer cuts the token at column 80: it breaks at the next blank after column 80, and a value with no blank at all stays on one line. `/translation` keeps Biopython's wrapping (its reader, `FeatureValueCleaner`, removes every blank, and a mid-token break at column 80 is the form translations are written in). A value that has a blank in the window wraps byte for byte as before (a test compares 300 random values with Biopython's writer). `write_genbank(records, target)` is `SeqIO.write(..., "genbank")` with that writer; `genome_io.py` (the consolidated file, its slices and BGC Annotate's per-BGC files, `_write_genbank`), `final_output.py`, `server/final_output_files.py` and `gene_prediction/outputs.py` use it. The GenBank files written as another tool's input (`bigscape.py`, `chamois.py`, `icsbgc.py`) and the NCBI cut of `ncbi_nuccore.py` keep Biopython's writer.
- **INSDC rule, checked 2026-11-07 on the Feature Table definition (insdc.org/submitting-standards/feature-table; read in two parts, the answers summarised by a small model, so the quotation is the page's as it reported it):** it says "Qualifier information that cannot be contained on one line continues on the following continuation lines as necessary" (section 4.2) and "Any necessary continuation lines begin in the same column" (3.3.2); it states **no maximum line length** (the 22-80 location columns of section 4.3 imply the 80-column layout without a sentence that forbids more) and **no rule for a break inside a word or for how a continuation is joined**. So a line the writer does not wrap is not against the definition; a reader that enforces 80 columns is not promised (the files are not INSDC submissions, `docs/data_dictionary.md` section 4.C). On the reading side, Biopython's parser has no line limit and joins continuation lines with a blank except for `/translation`, which it joins without any (`Bio/GenBank/utils.py`).
- **Tests:** `tests/test_genbank_writer.py` (19: lengths 20-400, the card's scaffold read back changed by Biopython and whole by the subclass, a long token inside a value with blanks, 400 random values read back as written, byte equality with Biopython's wrapping, `/translation`, integers and value-less qualifiers, the rest of the file, one method replaced), `tests/test_consolidation.py` `TestGenbankExport::test_a_long_consolidated_id_is_read_back_as_it_was_written` (IDs of 20, 41, 43 and 120 characters through `export_consolidated_genbank`; fails on 43 and 120 with Biopython's writer).
- Docs: `docs/data_dictionary.md` section 4.C (the paragraph that said a long ID reads back with a blank) and section 12, `CLAUDE.md`.
- Not done: the COMMENT block (`##FunSuite-Data##`) has its own Biopython wrapping that merges a long value into its neighbour (`final_output.py` keeps its values short); it is not a qualifier and is unchanged.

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
