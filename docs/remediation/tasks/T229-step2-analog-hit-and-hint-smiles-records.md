# T229 · Step 2 records the closest characterised cluster (name only) and antiSMASH's core structure as two separate objects

**Status:** todo (blocked until T226 is approved)

**Feature:** Structure routing

Structure routing phase 1c · effort S · depends on: T228 · spec: `docs/step_02_structure_routing.md` §3.2, §7.2

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/step_02_structure_routing.md` and the files listed under **Files**.

## Decided (the user, 2026-10-08)

**D4**: record the **hit only**, no analog SMILES: a separate object with the reference accession, name and similarity from the MIBiG KnownClusterBlast top hit and the FunBGCeX Similar BGC (both are names only; `funsuite setup` downloads no MIBiG structures). A later card may add structures; BGC-MAP candidate ranking for the B routes is deferred. **D15**: the antiSMASH `region_predictions` core structure is recorded as `hint_smiles` with `collinearity_assumed = true`; never scored, never shown as predicted; wildcard fragments flagged (T113); not given to BGC-MAP, NP-Classifier, ClassyFire or ADMET-AI.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, `docs/step_02_structure_routing.md` (the design; read the sections this card names) and the files the card lists. Do **not** read the audit report, its journals, or other task files (except a dependency card this one names, and only the section it cites).
2. Budget: one task = one branch = one commit, in its own git worktree off the branch of the card it depends on; never touch the main checkout, `~/funsuite-demo/` (read-only), `third_party/` or port 8080.
3. Rules that apply to every card: no downloads at run time; the running frontend never shows mock data; anything marked *unverified* is measured, never guessed (reproduce on the base build first); a data-contract change goes in `consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together, and old reports on disk must still load; `ruff check src workflow tests` stays at 0 findings.
4. Every task ends with: its `Verify` commands run and their output reported honestly; the docs the card names updated (`AGENTS.md` documentation rule); the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-08, after T225)

The two records are what a `B_*` or `REVIEW` locus offers in place of a structure (design section 3.2). Their sources already exist and nothing reads them. The consolidated BGC carries `mibig_top_hit` (KnownClusterBlast: one hit per BGC above 45 % identity and 40 % query coverage, a compound **name**, no SMILES) and `funbgcs_similar_bgc` (`models.py:369`: an id, a metabolite name, a similarity; a report written before T134 stores that entry in `mibig_top_hit` instead, `models.py:363`). The antiSMASH JSON holds `modules["antismash.modules.nrps_pks"].region_predictions` (`git grep region_predictions src` finds nothing). On the 116 BGCs: 37 have a region prediction (12 with at least one whole SMILES, 25 only a wildcard fragment such as `C([*])C(-O)`), and of the 37 BGCs on a `B_*` route (strict reading) 9 carry an analog hit in their stored report (4 with a MIBiG accession, 5 with a FunBGCs entry only).

## Task card

**T229 · Record `analog_hit` and `hint_smiles` as separate objects on the Step 2 record** — S · spec §3.2, §7.2 —

Files (9): `src/funsuite_bgc_np/routing_evidence.py` (read `region_predictions`, key it to the BGC's region), `src/funsuite_bgc_np/consolidation/models.py` (`AnalogHit`, `HintSmiles`), `src/funsuite_bgc_np/structure_completeness.py` (reuse `completeness_from_record` / `split_wildcard`; add nothing if the existing helpers suffice), `src/funsuite_bgc_np/step2_structure_predictor.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_routing_analog_hint.py` (new), `docs/step_02_structure_prediction.md`.

Do:
0. Check T226 `done` and T228 merged; re-verify references.
1. `analog_hit`: a list of `{source, accession, name, similarity, similarity_basis, scope, structure}`: from `mibig_top_hit` when its accession is a MIBiG one, from `funbgcs_similar_bgc` or, in an older report, from a `mibig_top_hit` whose accession `is_funbgcs_accession` (`consolidation/models.py:359`: `FBGC#####`, `FPROT#####`). `scope` is `cluster` (neither source is per core); `structure` is always `null`. Attach it to every route that has a hit, `B_*` and `REVIEW` included; it never fills `predicted_structure_smiles`.
2. `hint_smiles`: a list of `{smiles, polymer, region, source, collinearity_assumed, structure_completeness, method}` read from the antiSMASH JSON for the BGC's region (the region number is in the region GenBank's file name and `ToolEvidence.original_id`); `collinearity_assumed` is always `true`; the wildcard check runs on the parsed structure (T113, never a search for `*`); `method` is `upstream:antismash@<version>`. Record it for every route that has one; it is never offered to BGC-MAP, NP-Classifier, ClassyFire, ADMET-AI, Deep-PK or the PIKAChU mass, and `metadata.withheld` says so for the consumer.
3. A JSON that cannot be read is a `step2_warnings` entry (stage `routing-evidence`), not a crash.
4. Models, TypeScript, dictionary and the ingestion test together; older reports load unchanged.
5. Tests: the demo's region 6 (`C([*])C(-O)`, wildcard), region 4 (`(Phe - Ser) + (D-Trp)`, whole), a BGC with a FunBGCs entry only, a pre-T134 report, a BGC with neither.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_routing_analog_hint.py tests/test_step2.py
python -m pytest -m "not integration" -q && ruff check src workflow tests
npm --prefix web ci && npm --prefix web test
funsuite structure "$COPY/NC_007199.1" --skip-bgc-map --log-dir "$(mktemp -d)"     # COPY = a copy of ~/funsuite-demo/results-full
jq -r '.predictions[] | [.bgc_id, (.analog_hit|length), (.hint_smiles|length)] | @tsv' "$COPY/NC_007199.1/structures/step2_predictions.json"
# on the four samples: 37 BGCs with a hint_smiles (12 whole, 25 wildcard); 9 of the 37 B_* BGCs with an analog hit
```

Done when: the counts above are reproduced on the four samples, no `hint_smiles` or `analog_hit` ever reaches a scorer or `predicted_structure_smiles`, and the gates pass.

Commit: `feat(step2): record the closest characterised cluster and antiSMASH's core structure as separate objects`

## Outcome

(empty until the card is done)

## Reporting

The final report carries: the branch and the commit hash; what changed per file group; each `Verify` command and its result with counts (pre-existing failures named as such); the base-against-branch evidence this card asks for; what stayed unverified and why; the exact copy-pasteable commands to run and test the feature; the commit message as committed; and any open question of `docs/step_02_structure_routing.md` section 11 that the work touched, with what was found.
