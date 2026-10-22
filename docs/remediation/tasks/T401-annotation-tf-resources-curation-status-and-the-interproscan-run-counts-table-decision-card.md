# T401 · BGC Annotate: the TF resources' `curation_status` and the redundant `interproscan_run` counts table (decision card)

**Status:** done (t401-tf-te-table-confirmed-and-one-counts-table, <this commit>; decision 48 applied: `te_domains.tsv` is `confirmed` (147 rows, rebuilt by `build_tf_resources.py`, nothing else in a row changes), the 59 rule rows of `known_regulators.tsv` stay `auto`, the `interproscan_run` counts table is dropped from the annotator, its summary, the docs and the tests; verified by the unit tests, ruff and a real `NC_007199.1` A/B against T331's tip (87 of 89 files byte-identical, the other two differ only in the new `te_domains.tsv` sha256 and the dropped entry); unverified: the full `funsuite setup` into `third_party/`, a web job)

**Feature:** BGC Annotate (Step 2) / the transcription-factor annotator (T276, T331)

Annotation (`resources/tf/`, `bgc_annotate/tf.py`) · effort S once decided · found by T331 · spec: `docs/bgc_annotate.md` §15,
`docs/tf_list_validation.md` (its first section records what decisions 42 and 43 settled)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §15 and the files listed under **Files**.

## Decided (the user, 2026-10-22, decision 48)

Both questions answered as recommended:

1. **`te_domains.tsv` becomes `confirmed`** (option A for the TE table): decision 42's "stays as the query built it" stands for the PI's
   confirmation. **The 59 rule rows of `known_regulators.tsv` stay `auto`** (option B for them): the PI never reviewed the rule's choice of
   every characterized ortholog entry by entry, and the user kept them as built without confirming them. LovE's row (Q9Y7D3), added by
   decision 42, stays `confirmed`. `build_tf_resources.py` carries both as data (`TE_STATUS`, `RULE_REGULATOR_STATUS`) and the tables are
   rebuilt by it, never by hand. Only `te_domains.tsv`'s sha256 changes: `known_regulators.tsv` is untouched, so
   `funsuite setup --tools tf_known_regulators` is **not** rerun (the card's option A had assumed both files would change).
2. **The `interproscan_run` counts table is dropped** (option A): the annotator writes one counts table, `bgc_genes`;
   `metadata.annotator_summaries.transcription_factors.counts` loses its `interproscan_run` entry; the docs, the data dictionary and the
   tests that read the second table are updated. An output file a user may have scripted against disappears, so the docs say so and name
   the replacement (`bgc_genes.tsv`: same layout, same bytes).

## Why this card exists

T331 applied the user's decisions 42 (the six recommendations of the card accepted instead of waiting for the PI) and 43 (question 6:
the BGC-gene counts are enough, no genome-wide domain source). Two points were named in T331's `## Decided` sections as not said,
and the agent that ran the card could not ask (non-interactive), so both stayed as built:

1. **`curation_status` of `te_domains.tsv` and `known_regulators.tsv`.** `te_domains.tsv` (147 Pfam 38.2 families of a recorded name
   query) is `proposed`; the 59 rows of `known_regulators.tsv` the selection rule chose are `auto`; LovE's row (Q9Y7D3), added by
   decision 42, is `confirmed`; `tf_domains.tsv` is `confirmed` since decision 39. Decision 42 answered question 4 ("confirm the
   list, or name families to add or remove") with "stays as the query built it", which reads as a confirmation but does not say
   so; the card itself said the answer was not given.
2. **The `interproscan_run` counts table.** Since decision 41 (InterProScan on the BGC proteins only) the table
   `tables/transcription_factors.family_counts.interproscan_run.tsv` counts the same genes as `...bgc_genes.tsv` and is byte for
   byte equal to it (measured on `NC_007199.1`: 8 entries carried, T316). Decision 43 says the BGC-gene counts are enough; it does
   not say to drop the duplicate, and T331's card named "dropping the `interproscan_run` table" as something to ask first.

## The questions

1. Do `te_domains.tsv` and the rows of `known_regulators.tsv` become `confirmed` (the user's decision 42 standing for the PI's
   review), or do they stay `proposed` / `auto` until the PI reviews them?
   - **A.** Confirmed: `build_tf_resources.py` writes `confirmed` for both (and `docs/tf_list_validation.md` and the resources'
     README say who confirmed them). The files' sha256 change, so `funsuite setup --tools tf_known_regulators` rebuilds the database
     once.
   - **B.** Stay as they are.
   - Recommendation: **A** for `te_domains.tsv` (decision 42 kept it as built after being asked to confirm it); **B** for the 59 `auto`
     rows (the user kept them as built, but a rule's choice of every characterized ortholog is not something a person reviewed
     entry by entry).
2. Drop the `interproscan_run` table?
   - **A.** Yes: the annotator writes one counts table (`bgc_genes`), `metadata.annotator_summaries.transcription_factors.counts`
     loses its `interproscan_run` entry, the docs and the tests that read the second table are updated. Needs no genome-wide source.
   - **B.** Keep it (a stable file layout for anything that already reads it).
   - Recommendation: **A**: it is a duplicate the docs have to explain, and nothing in the web reads it.

## Files

`src/funsuite_bgc_np/resources/tf/build_tf_resources.py` (`te_rows`, `known_regulator_rows`), `src/funsuite_bgc_np/bgc_annotate/tf.py`
(the counts tables and the summary, `read_run`'s `run_counts`), `tests/test_annotation_tf.py` (`TestTheRun.test_the_counts_are_in_the_workbooks_layout`,
`test_the_summary_says_what_was_called_and_found`), `docs/bgc_annotate.md` §15.5 and §15.6, `docs/data_dictionary.md` (the derived
tables row), `README.md`, `docs/tf_list_validation.md` (generated).

Commit: `chore(annotation): confirm the TE families and keep one TF counts table (T401)`

## Outcome

Applied on `t401-tf-te-table-confirmed-and-one-counts-table` (off `origin/t331-tf-list-the-six-recommendations` `bf03fb67`), from the `## Decided` section.

| Point | Done |
|---|---|
| `te_domains.tsv` `confirmed` | `build_tf_resources.py`: `TE_STATUS = CONFIRMED`; the 147 rows rebuilt (offline, from T331's cache of the UniProt answers, the PI's pack, the InterProScan 6.0.3.0 install of the main checkout: no new network read); a diff of the file shows `curation_status` `proposed` to `confirmed` on 147 rows and no other cell |
| the 59 rule rows stay `auto` | `RULE_REGULATOR_STATUS = "auto"` replaces the literal; the rebuilt `known_regulators.tsv` and `tf_domains.tsv` are byte-identical to the base |
| the document | `docs/tf_list_validation.md` regenerated (rows 4 to 6 of its first table, the TE and known-regulator sections; a second build gives the same bytes) |
| the counts table | `bgc_annotate/tf.py`: `_RunReading.run_counts` and `run_genes_with_entry` and their counting in `read_run` are gone (`run_genes` stays: it is `interproscan.genes_in_run` and the log line); `finish` writes only `...family_counts.bgc_genes.tsv`; `counts` is `{bgc_genes, tables: [one]}` |
| docs | `docs/bgc_annotate.md` (section 2.1's table list, section 12's measurement, section 15 items 1, 4, 5, 8, 9 and the new 10, with the T401 A/B), `docs/data_dictionary.md` (the derived tables row), `README.md` (the annotator paragraph), the resources' README, the fixture's README, the `--annotators` help text, `step_reports.py`'s comment |
| tests | `tests/test_annotation_tf.py`: the TE families are `confirmed`; the rule rows stay `auto` (59 included, `auto` everywhere but LovE); a builder test for `te_rows` and the statuses; the counts test reads one table and fails if a second is written; the summary's `counts` is pinned whole; a table of an earlier run is removed by the next run; the cached re-run writes 3 files, not 4; the validation document says decision 48 |

No reader of the dropped file or the `interproscan_run` summary entry exists in `src/` (outside `tf.py`), `web/src`, the server, `workflow/` or the
exports (searched), so no other consumer needed a change. `te_domains.tsv` has a second consumer: the reconciliation (`reconcile.py`) reads its
accessions for the transposable-element class and puts its sha256 into the second half of `reconciliation_version`, so that version changes once
(no gene differs).

Measured, `NC_007199.1` (the cached tree of T331 cloned twice; base = T331's tip code `bf03fb67`, branch = this branch; ten of the twelve
default annotators, as T331: all but `eggnog_mapper` and `catalytic_integrity`; the 60-entry known-regulator database of T331; InterProScan and
SMIPS replayed from T316's chunk; the TF annotator and DIAMOND real): 89 files in both trees, **87 byte-identical** (every evidence table, the
exports, `bgc_genes.tsv`; 177 reconciled genes, none differs in role, level, class, flags, conflicts or summary). The other two,
`bgc_annotate.json` and the TF cache manifest, differ in the `te_domains.tsv` sha256 (the cache key and the annotator's database record), the TF
chunk's new key (its rows and the raw DIAMOND table are byte-identical), the reconciliation version, wall times, and the summary's `counts`
(the `interproscan_run` entry and the second table's path). The tree holds one file fewer: `...family_counts.interproscan_run.tsv`, which in
the base tree was byte for byte `bgc_genes.tsv` (9,725 bytes, 8 entries carried); the branch's run removed it from the cloned tree, as it
would from any tree written before.

Unverified: a web job end to end (the web runner calls the same runner; nothing in it reads the table), `funsuite setup` into `third_party/`
(never run here; `known_regulators.tsv` did not change, so there is nothing for it to rebuild), `eggnog_mapper` and `catalytic_integrity` in the A/B.
