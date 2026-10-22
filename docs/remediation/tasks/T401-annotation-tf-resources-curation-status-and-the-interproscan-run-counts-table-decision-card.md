# T401 · BGC Annotate: the TF resources' `curation_status` and the redundant `interproscan_run` counts table (decision card)

**Status:** todo (decision needed: two small points that T331's decisions 42 and 43 did not settle; see "The questions")

**Feature:** BGC Annotate (Step 2) / the transcription-factor annotator (T276, T331)

Annotation (`resources/tf/`, `bgc_annotate/tf.py`) · effort S once decided · found by T331 · spec: `docs/bgc_annotate.md` §15,
`docs/tf_list_validation.md` (its first section records what decisions 42 and 43 settled)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §15 and the files listed under **Files**.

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

## Outcome

(empty until the card is decided and run)
