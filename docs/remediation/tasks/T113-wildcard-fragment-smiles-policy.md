# T113 · Wildcard `[*]` fragment SMILES from Step 2 are scored, sent to services and classified as if they were compounds (found in T85, T93)

Phase 4 · effort M · depends on: T101, T95 (Step 3/4 files and defaults); after T110 (`step2_structure_predictor.py`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

**Status: needs the user's decision.** This card cannot run until the user has decided (see **Decision needed**). Whoever picks it up first checks that the decision is recorded in `docs/remediation/README.md` (Decisions list); if it is not, stop and hand the question back instead of choosing.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859`)

- Step 2 keeps RAIChU's "no call" sentinels on purpose (`step2_structure_predictor.py:1639-1647`, repeated at `:1927`): an unassigned NRPS module stays `**Unknown**` and an unassigned PKS module `WILDCARD`, and RAIChU then draws a wildcard atom (`[*]`), because "an unassigned module is never filled with a monomer no predictor called". The SMILES it returns for such a BGC is therefore a fragment with a dummy atom, for example `OC(=O)C[*]` for NC_007194.1's BGC_008 (PKS). Nothing in `src` rejects or flags a SMILES with `*`; the only provenance is per module (`substrate_source: not_computed`, `:2137`).
- Everything downstream treats it as a compound. BGC-MAP: the SMILES is queued without any content check (`:2928` `predicted_smiles = raichu_res.get("smiles")`, `:2964`, `:2991`), and `bgc_mac_map.py:565-578` `canonical_smiles` accepts it (RDKit parses dummy atoms); that BGC_008 got a BGC-MAP score of 0.0196, a number with no meaning. ClassyFire fails with a misleading message: `classyfire.py:623-627` computes `Chem.MolToInchiKey(mol)` (an InChI has no wildcard), gets no key and raises "RDKit could not parse the SMILES, no InChIKey" although RDKit did parse it; the text ends up in `metadata.classyfire_warnings`. NPClassifier, ADMET-AI and Deep-PK receive the same string: a molecular weight, a QED or a toxicity endpoint of a fragment with a dummy atom is not a property of any compound, and Deep-PK sends it to a third-party server.
- The Step 2 report has no SMILES-level flag that says "incomplete structure".

## Decision needed

What should Steps 3 and 4 do with a Step 2 SMILES that contains a wildcard atom?

- **Option A (recommended): withhold it from every scorer and service, keep the fragment visible.** Step 2 keeps the SMILES in its output and adds a flag (`structure_completeness: "partial"` / `has_wildcard: true`, name to be settled in the contract). BGC-MAP, ClassyFire, NPClassifier, ADMET-AI and Deep-PK are not run on it; the fields stay `null` with a reason ("incomplete structure: unassigned module") that the web shows as an empty state, not a blank. Truthful, nothing meaningless is computed or sent to third parties. Cost: BGCs with unassigned modules (many PKS/NRPS BGCs) show fewer numbers and the empty state is common; a contract change in the three places (models.py, bgc.ts, dictionary) plus Step 3/4 views; a check that `funsuite setup`/tests cover no expectation of scores for those SMILES.
- **Option B: score it and flag it.** The same flag, but the scorers run and every value carries "computed on an incomplete structure". Keeps every number the pipeline produced so far. Cost: the flag must reach every view and export, or the numbers are read as compound properties; ADMET-AI/Deep-PK values for a fragment stay physically meaningless even when flagged; the fragment is still sent to the Deep-PK server (when the user enabled it).
- **Option C: split by destination.** Withhold from the third-party services (ClassyFire, NPClassifier, Deep-PK: nothing leaves the machine for a fragment) and from BGC-MAP (a cross-modal match of a fragment), but let the local ADMET-AI profile run with the flag, or the reverse. Cost: two rules to document and test; the local profile of a fragment is still not a property of a compound.

Whoever runs this card after the decision also settles the flag's name and where it lives, and changes models.py, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `web/src/tests/dataIngestion.test.mjs` together.

## Task card

**T113 · Wildcard SMILES policy (after the decision)** — M · spec — · depends T101, T95 (after T110)

Files: `src/funsuite_bgc_np/step2_structure_predictor.py` (where the SMILES and BGC-MAP input are produced, `:1639-1647`, `:2928-2991`), `src/funsuite_bgc_np/bgc_mac_map.py`, `src/funsuite_bgc_np/classyfire.py` (`:623-627`: the message must stop saying RDKit could not parse a SMILES it parsed), `src/funsuite_bgc_np/npclassifier.py`, `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py`, `src/funsuite_bgc_np/deeppk.py`, `src/funsuite_bgc_np/consolidation/models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`, `docs/step_02_structure_prediction.md`, `docs/step_03_chemical_classification.md`, `docs/step_04_bioactivity_and_properties.md`, `tests/test_step2.py`, `tests/test_step3.py`, `tests/test_step4.py`, `web/src/tests/dataIngestion.test.mjs`, and the Step 3/4 views' empty states. Over budget for one commit: do Step 2 (the flag) and the contract first, then the consumers.

Do (per the chosen option):
1. Step 2 detects a wildcard atom with RDKit (an atom of atomic number 0), never by looking for `*` in the string, records the flag next to the SMILES and `substrate_source`/`not_computed` reasons per module as today.
2. Each consumer applies the chosen rule at one place (a helper next to `canonical_smiles`), records the reason for a withheld value, and never swallows the case as a generic failure.
3. Views: a dual-theme empty state that names the reason, not a blank; no aggregate (counts, radar, charts) counts a withheld value as zero.
4. Tests: a `[*]` SMILES is flagged; every consumer does what the option says; the ClassyFire message is accurate.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step2.py tests/test_step3.py tests/test_step4.py tests/test_deeppk.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test && npm --prefix web run build
S="$(mktemp -d)" && cp -R results/NC_007194.1 "$S/" 2>/dev/null || true
funsuite structure "$S/NC_007194.1" --log-dir "$S/logs" && funsuite classify "$S/NC_007194.1" --log-dir "$S/logs" && funsuite bioactivity "$S/NC_007194.1" --log-dir "$S/logs"
jq '.predictions[] | select(.predicted_structure_smiles | tostring | contains("*")) | {bgc_id, predicted_structure_smiles}' "$S/NC_007194.1/structures/step2_predictions.json"
```

(render the Step 3/4 views in headless Chrome, light and dark, on a sample with wildcard structures; say so if only built and tested.)

Done when: a wildcard SMILES is flagged in Step 2, no scorer or service treats it as a compound unless the chosen option says so (and then labels it), the reason reaches every view, and the contract and docs match.

Commit: `fix(step2-4): handle wildcard fragment SMILES explicitly instead of scoring them as compounds`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
