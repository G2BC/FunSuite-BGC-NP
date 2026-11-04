# T454 · A predicted structure without tailoring is a "core scaffold", and "complete" says only "no wildcard atom"

**Status:** todo (written in the board review of 2026-11-04, decision 77; the plan's T454, decided in decision 56 as Q9.2, never carded)

**Feature:** Chemical Structure (wording of what a structure is)

Python + web · effort S-M · depends on: none · findings CHEM-04, CHEM-06 of `docs/remediation/audit_2026-10-23/`

## Why

`structure_completeness.status` is `complete` or `partial` (`structure_completeness.py`, `STATUS_COMPLETE`), and "complete" means only that the
SMILES has no wildcard atom. No assembled structure models tailoring (`tailoring_modelled` is false for every Af293 record), yet NPClassifier,
BGC-MAP and ADMET-AI score it as if it were the metabolite. Decision 56 (Q9.2): `wildcard_status` (`no_wildcards` / `has_wildcards`) beside a
`structure_scope` (`core_scaffold` / `tailored_product`) carried into every derived record; the scaffolds still go to NPClassifier, BGC-MAP and
ADMET-AI with the label; physicochemical values say "of the predicted core scaffold, not of the final metabolite". Also from the plan: a class-only
locus still harvests its A-domain evidence (gliP had 0 domains harvested on 2026-10-23: check first whether T453 or T617 changed that).

## Task

1. Add `wildcard_status` and `structure_scope` (additive; `status` kept for older readers until the next minor version), wired `models.py` ->
   `bgc.ts` -> `docs/data_dictionary.md` -> `dataIngestion.test.mjs`, and carry the scope into Chemical Classification's and Bioactivity &
   Properties' records like `carried_route` (`tool_scope.py`).
2. The words "core scaffold" where a structure, a class or a property of an untailored structure is shown (web, exports), through the existing
   one-reader helpers (`utils/structureRoute.ts`, `utils/structureCompleteness.ts`).
3. Check the gliP case and say in the Outcome whether it still holds.

## Verify

`python -m pytest -m "not integration" -q -k "completeness or scope or carried"` · `npm --prefix web test` · `npm --prefix web run build`

## Outcome

*Written by the session that runs this card.*
