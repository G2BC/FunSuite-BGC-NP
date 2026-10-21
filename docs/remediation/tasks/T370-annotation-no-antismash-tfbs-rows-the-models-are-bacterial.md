# T370 · Annotation: no antiSMASH TFBS rows (every model of antiSMASH 8.0.4's TFBS finder is bacterial)

**Status:** todo

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S · depends on: none (`origin/main`) · spec: decision 42 (C234), decision 35 (antiSMASH's 13
analysis toggles), `docs/bgc_annotate.md` §4.1 (the feature type), §5 and §6.2 (P15), §7 and §11 (the antiSMASH harvest),
`docs/data_dictionary.md` §8

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the decisions and
sections named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked the user to confirm, as built (T267, PR #234): "antiSMASH TFBS hits are BGC-level E5 rows.
Every antiSMASH 8.0.4 TFBS model is bacterial; a hit never sets a role." The user chose **"Change it"**, with the note:

> "remove TFBS hits, is bacterial."

As built (`origin/main` `5769ba7`): `antismash_harvest` reads the `antismash.modules.tfbs_finder` module (antiSMASH's `--tfbs`)
in `_tfbs` (`bgc_annotate/antismash_harvest.py`) and writes each binding-site hit of a region as a BGC row, feature type
`antismash_tfbs`, level hint E5; `bgc_annotate/antismash_module_map.yaml` gives the reason ("antiSMASH 8.0.4's TFBS finder holds
50 position weight matrices (modules/tfbs_finder/data/PWMs.json), every one of a bacterial regulator"), and reconciliation never
lets the rows inform a level or a role (`resources/annotation_policies.yaml`: `never_informs_level`, the P15 cap). On Af293
chromosome 6 they are 209 of the 1,097 BGC-level rows (`context_rows`; T350's measurement).

## Task card

Files: `src/funsuite_bgc_np/bgc_annotate/antismash_module_map.yaml` (the `antismash.modules.tfbs_finder` entry),
`src/funsuite_bgc_np/bgc_annotate/antismash_harvest.py` (`_tfbs`, `HARVEST_VERSION`), `src/funsuite_bgc_np/annotation_vocab.yaml`
(`antismash_tfbs`), `src/funsuite_bgc_np/resources/annotation_policies.yaml` (the entries that name `antismash_tfbs`),
`src/funsuite_bgc_np/bgc_annotate/reconcile.py` (its docstring), `web/src/utils/annotationRecord.ts` (the E5 sentence names
TFBS), `web/src/components/annotation/BgcEvidenceRows.tsx` (its comment), `tests/test_annotation_antismash_harvest.py` and its
fixture `tests/fixtures/annotation/antismash_harvest/`, `docs/bgc_annotate.md`, `docs/data_dictionary.md`.

Do:
1. The harvest writes no `antismash_tfbs` row. The map's rule is "Nothing is dropped": give the module a status that says it is
   read and not ingested, with the reason (bacterial PWMs), and count its hits in the harvest summary, so the report says how
   many TFBS hits were left out and why. Raise `HARVEST_VERSION` (it is in the cache key) so cached runs are made again.
2. Retire or keep the vocabulary term `antismash_tfbs`. Retiring it is a contract change (`annotation_vocab.yaml` and its
   version, spec §4 and §5, `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`,
   `web/src/tests/dataIngestion.test.mjs` and `tests/test_annotation_contract.py` together), and the policy entries that name it
   go with it. Say which in the Outcome.
3. **A separate choice, not made by this card:** whether the default antiSMASH profile `full` keeps running `--tfbs`
   (`mining.ANTISMASH_ANALYSIS_TOGGLES`). Decision 35 runs all 13 toggles; dropping `--tfbs` would amend it and change BGC
   Mining's antiSMASH run (its JSON and HTML lose the TFBS results antiSMASH shows), so it is the user's. Write it as a decision
   card, with antiSMASH's run time measured with and without `--tfbs` on `NC_007199.1`, and leave the profile as it is.
4. Measure on the T279 / T281 tree of `NC_007199.1` (every annotator from the cache but `antismash_harvest`), base against
   branch: the rows (209 BGC rows fewer expected), no gene's role, level or class changed (TFBS rows inform none), and the
   merged dataset's size.

Verify:

```bash
python -m pytest tests/test_annotation_antismash_harvest.py tests/test_annotation_contract.py tests/test_annotation_reconcile.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
```

Commit: `fix(annotation): leave antiSMASH's bacterial TFBS hits out of BGC Annotate`

## Outcome

(empty until the card is run)
