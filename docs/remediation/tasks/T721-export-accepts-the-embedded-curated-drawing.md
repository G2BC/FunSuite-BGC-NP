# T721 · `funsuite export` refused a merged dataset whose curated structures carry their drawing

**Status:** done (t721-export-accepts-the-embedded-curated-drawing; the two Starships it stopped need only `funsuite export` on their trees once EBC has the fix)

**Feature:** Final output (`funsuite export`) · Chemical Structure's curated structures (T602, T618)

## Problem

The curated Starbase batch on the EBC workstation (v0.2.0, ended 2026-11-06 13:29: 362 completed, 6 failed) recorded two Starships, SSB002279.1 and SSB001884.1 (both with the host
genome GCF_000002655.1), as "the job completed but wrote no final output". Every step of both jobs was complete; the web job's last step, the final output, stopped with

```
3 validation errors for ConsolidatedSampleReport
bgcs.0.structure_prediction.curated_structures.0.svg_content
  Extra inputs are not permitted [type=extra_forbidden, ...]
```

and the same error comes back from `funsuite export <tree>` on the kept tree.

## Cause

T618 made the server's merge (`merge_step_reports` → `_embed_curated_svgs`) embed the text of each curated structure's drawing as `curated_structures[].svg_content` in the merged
dataset, as T245 does for antiSMASH's hints. `svg_content` is on purpose not a field of the report (data dictionary, section Z `CuratedStructure`; `dataIngestion.test.mjs` lists it as the one key only the
server adds). `HintSmiles` ignores unknown keys, but `CuratedStructure` refuses them (`extra="forbid"`), and `write_final_genbank_and_gff3` validates the merged dataset with
`ConsolidatedSampleReport.model_validate` before it writes the final GenBank and GFF3, so every merged dataset with at least one drawn curated structure (an S1 or S2 match
with a structure PIKAChU drew) was refused. The unit tests of the final output build trees without a curated drawing, and the trees of `test_final_output.py` have no BGC Mining GenBank,
so the export returned before the validation there.

## Change

- `CuratedStructure` (`consolidation/models.py`) drops `svg_content` in a `model_validator(mode="before")` (the pattern of `PredictorCall._read_score_kind`): the key stays out of the
  model, so the join's report, the contract test and every dump are unchanged, and every other unknown key is still refused.
- `docs/data_dictionary.md` (section Z, `CuratedStructure`) says so.
- `tests/test_final_output_curated_drawing.py`: the key is dropped and another unknown key is still refused; a tiny tree with BGC Mining's GenBank whose merged dataset carries a drawing
  embedded by `_embed_curated_svgs` itself is exported (GenBank, GFF3, and the final JSON keeping the drawing). Both tests fail on the code before this card with the batch's error.

## Outcome

The two trees' merged datasets are complete, and `funsuite export <tree>` writes their final output in minutes with this fix. The batch's records do not follow a hand export:
`run_batch.sh --collect-only` reads each Starship's state from the events of `status.tsv`, so the two stay `failed` and out of `collected/`. Re-running them through the batch
(`--retry-failed --only SSB002279.1 SSB001884.1`) records them as completed and collects their tables (the earlier trees go to `attempts/`).
