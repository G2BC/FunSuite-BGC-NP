# T106 · `mibig_chemical_class` reads a key no producer writes, so it is `null` in every report (found in T87)

Phase 4 · effort S · depends on: T101 (same file, `step3_chemical_classifier.py`; run after it), T102 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files. If the card says "spec: C1.3", the task file already embeds that paragraph.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source (fetch it) before it is coded, never guessed; a wrapper that cannot run on this host is marked unverified in its docstring and README.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's checkbox ticked in `docs/remediation/README.md`.
5. Statuses in `docs/remediation/README.md`: `todo` / `in-progress (branch)` / `done (commit)` / `blocked (why)`.

## Standing rules

never reimplement a wrapped tool's core algorithm; a missing binary/package/weight is a loud preflight failure, never a silent fallback; any value not produced by the upstream tool says so in its `method`/provenance field; a wrapper that cannot be exercised on this host is marked **unverified pending an environment where the real tool is present**. Efforts: S < 1 day, M 1–3 days, L 3–7 days, XL > 1 week.

## Why this card exists (state on 2026-09-29, tip `322d859` of the stacked chain)

- `src/funsuite_bgc_np/step3_chemical_classifier.py:191`: `raw_mibig_class = mibig_hit.get("product_class") or mibig_hit.get("class")`, stored as `mibig_chemical_class` (`:260`; the module docstring says so at `:23`). No producer writes either key. The antiSMASH parser's KnownClusterBlast records (`consolidation/parsers/antismash.py:41`) and FunSuite's own `kcb_hit_record` (`mibig_blast.py:759`) write `cluster_type`; the FunBGCeX "Similar BGC" hit (`consolidation/parsers/funbgcex.py:92-99`) carries accession, description, similarity and method only. So the field is `null` in every real report.
- The Step 2-input path builds `"mibig_hit": None` (`step3_chemical_classifier.py:576`: a Step 2 report has no MIBiG field). Only the consolidated path passes the hit (`:591`, `bgc.get("mibig_top_hit")`), and there the key is wrong.
- Docs and tests agree with the wrong key: `tests/test_step3.py:663-669,887-890` feed a synthetic `product_class: "Polyketide"` no producer writes; `docs/data_dictionary.md:363` and `docs/step_03_chemical_classification.md:11,60` say `mibig_top_hit.product_class`, while the same dictionary documents `cluster_type` for the hit at `:219` ("MIBiG biosynthetic class as the KnownClusterBlast database writes it (e.g., `NRPS:Type I`, `terpene`)").
- What `cluster_type` is: the fourth column of KnownClusterBlast's `clusters.txt` (`mibig_blast.py:372`, `tabs[3]`). In `third_party/antismash/databases/knownclusterblast/4.0/clusters.txt` on this host its 2432 rows use MIBiG's *biosynthetic* class strings: `PKS` (475), `NRPS:Type I` (455), `other:other` (304), `NRPS:Type I+PKS` (198), `ribosomal:RiPP` (125), `terpene` (122), `saccharide` (122), `ribosomal:RiPP:Lanthipeptide` (81), ... That is a biosynthetic vocabulary. No table from these strings to chemical classes (ChemOnt, NPClassifier) ships with the databases or is known to exist upstream, and a mapping written here would be a FunSuite heuristic dressed as MIBiG's call. So this card copies the string verbatim and maps nothing (the field's own documented rule: "copied verbatim, never inferred").
- Consumers: web `ChemotaxonomyTree.tsx:156` shows it under the label "MIBiG Secondary Metabolite Category"; `DiscoveryPage.tsx:137,236`; `step4_bioactivity_properties.py:206` uses it as the last fallback of an `or` chain that yields Step 4's `consensus_class` (`consensus_class`, `funsuite_rule_based_class`, `mibig_chemical_class`, then "Unknown"). Today that term never fires; once the field is filled it would start injecting a MIBiG string (`PKS`, `terpene`, ...) where Step 4 expects a FunSuite consensus class.

## Task card

**T106 · Fill `mibig_chemical_class` from the hit's `cluster_type`** — S · spec — · depends T101, T102

Files: `src/funsuite_bgc_np/step3_chemical_classifier.py`, `src/funsuite_bgc_np/step4_bioactivity_properties.py` (the fallback at `:206`), `tests/test_step3.py`, `tests/test_step4.py`, `docs/data_dictionary.md`, `docs/step_03_chemical_classification.md`, `web/src/components/classification/ChemotaxonomyTree.tsx` (label text only, if the docs change the wording), `web/src/tests/dataIngestion.test.mjs` (only if the contract text it pins changes).

Do:
1. Read `cluster_type` from the MIBiG hit and drop `product_class` / `class`. Copy the string unchanged; `None` when the hit has none (a FunBGCeX hit has no `cluster_type`: no class is inferred from its accession).
2. Step 2-input path: take the hit from the sample's Step 1 report by `bgc_id`, the way `Step3ChemicalClassifier._consolidated_records` already reads that report for the region lookup (T102), instead of `"mibig_hit": None`. When the Step 1 report is absent the field stays `null` and the report says why (the T102 reason strings are the pattern); never a silent null.
3. `step4_bioactivity_properties.py:206`: check what Step 4 does with `consensus_class` and remove the `mibig_chemical_class` term from that `or` chain unless the value is only displayed; a MIBiG biosynthetic-class string is not a FunSuite consensus class. State what you found in the commit message.
4. Docs: the dictionary and the Step 3 page say the field holds the MIBiG *biosynthetic* class string exactly as KnownClusterBlast writes it (with the vocabulary above), not a ChemOnt or NPClassifier class; every `product_class` mention goes. Keep the field name: renaming it is a data-contract change (models.py → bgc.ts → dictionary → every consumer) and is not part of this card; if it looks wanted, record it as a note for the board, not as a change.
5. Tests: replace the synthetic `product_class` with `cluster_type` values that occur in the real `clusters.txt` (the tracked excerpt in `tests/fixtures/mibig/`); a hit without `cluster_type` gives `None`; the Step 2-input path picks the class up from a Step 1 report and reports a missing report.

Verify:

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_step3.py tests/test_step4.py -q
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web test
# a copy of a completed sample (the runs below write into the sample directory)
S="$(mktemp -d)" && cp -R results/GCA_014839625.1 "$S/"
funsuite classify "$S/GCA_014839625.1" --log-dir "$S/logs"
jq '[.classifications[] | .mibig_chemical_class] | group_by(.) | map({class: .[0], n: length})' "$S/GCA_014839625.1/classification/step3_classification.json"
grep -rn "product_class" src docs web/src tests   # nothing left
```

Done when: on a real consolidated sample every BGC whose MIBiG hit carries a `cluster_type` has `mibig_chemical_class` set to it and only the others are `null`; the Step 2-input path gives the same values; Step 4's `consensus_class` no longer takes a MIBiG string; no doc, test or code names `product_class`.

Commit: `fix(step3): read the MIBiG hit's cluster_type for mibig_chemical_class`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
