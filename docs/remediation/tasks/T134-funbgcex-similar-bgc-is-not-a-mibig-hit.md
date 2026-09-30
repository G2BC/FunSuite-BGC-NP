# T134 · FunBGCeX's "Similar BGC" is a FunBGCs-database entry, not a MIBiG hit: keep it out of `mibig_top_hit` and search every BGC that has no MIBiG hit (decision 25; found in T109)

Phase 4 · effort M · depends on: T109 (consolidation lane: after T133, before T113 and T127, which edit `models.py` too) · spec: — · **decided: decision 25, option A (2026-09-30)**

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-09-30, after T109)

T109 made the MIBiG search auditable (`search.diagnostics` in `<sample>_mibig_blast.json`) and answered T62's question "why 0 MIBiG hits on Af293" (`docs/step_01_bgc_mining.md` §5.1). The answer is that the search is correct (antiSMASH 8.0.4's own scoring code gives the same result on the same DIAMOND rows) and that **most of the FunBGCeX BGCs were never searched**:

- `consolidation/parsers/funbgcex.py` (`FunBGCeXParser.parse`, the `similar_bgc` block) stores FunBGCeX's `Similar BGC` / `Similarity score` / `Metabolite from similar BGC` columns as `RawBGC.mibig_top_hit = {accession, description, similarity, method}`.
- Those accessions are not MIBiG accessions. FunBGCeX 1.0.1's own report (`funbgcex/HTMLgenerator.py`) links each one to `http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html`: they are entries of the FunBGCs database (`FBGC#####`, and `FPROT#####` for proteins). On the real Af293 run (`allBGCs.csv`, 57 BGCs) 43 rows carry one: 41 `FBGC#####` and 2 `FPROT#####`.
- `mibig_blast.annotate_raw_bgcs_with_mibig` skips every BGC whose parser set a `mibig_top_hit` with an accession ("antiSMASH already has a verified top hit"). So 43 of 57 FunBGCeX BGCs are not searched against MIBiG, and their `mibig_top_hit` (shown as the MIBiG hit in the web app, the Synteny tab, `mibig_chemical_class` of Step 3 through `cluster_type`, the novelty rule `isNovelCandidate`, the GenBank/GFF3/TSV exports) is a FunBGCs entry that the `MibigHit` schema documents as a MIBiG accession.
- Measured (scratch run, no code change: those 43 hits cleared before the search): **27 of the 43 receive a MIBiG ranking** from FunSuite's search, for example BGC11 (fumigaclavine C, BGC0000811.3, similarity 100), BGC16 (hexadehydroastechrome, BGC0000372.5, 100), BGC28 (helvolic acid, BGC0000686.3, 100), BGC48 (pyripyropene A, BGC0000129.3, 100). The FunBGCeX + icsbgc sample of T62 therefore reports 0 MIBiG hits while 27 of its BGCs have one.

## Decision (user, 2026-09-30)

**Option A, the card's recommendation, recorded as decision 25** ("T134 e T135 follow recommendation"): the parser stops writing a non-MIBiG accession into `mibig_top_hit` and records FunBGCeX's own reference in its own optional field (name settled in the contract, for example `funbgcs_similar_bgc: {accession, description, similarity, method}`, `method` staying `upstream:funbgcex@<version>`); `mibig_top_hit` then only ever holds a MIBiG accession (antiSMASH's KnownClusterBlast or FunSuite's search); the MIBiG search covers every BGC that has no MIBiG hit, and its skip rule keeps its meaning ("a MIBiG hit is already set"). The contract changes in three places (`models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`) plus `web/src/tests/dataIngestion.test.mjs`, and old reports must still load (their `FBGC#####` `mibig_top_hit` stays readable and the web labels it as a FunBGCs entry; the new field is optional).

Not taken: **B** (skip only when the accession is a MIBiG one) is the smallest change, but the FunBGCs entry then disappears from the exported fields and a BGC whose search finds nothing still shows an FBGC accession as its "MIBiG hit"; **C** (relabel only) leaves the search skipping 43 of the 57 Af293 BGCs.

Constraints: do not change the KnownClusterBlast thresholds or scoring (they mirror antiSMASH 8.0.4), and keep the `upstream:` labelling: the FunBGCs entry stays `upstream:funbgcex@<version>`.

## Task card

**T134 · Stop calling FunBGCeX's FunBGCs entry a MIBiG hit** — M · spec — · depends T109 (decision 25 applied)

Files: `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py`, `src/funsuite_bgc_np/consolidation/parsers/base.py`, `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/models.py`, `src/funsuite_bgc_np/mibig_blast.py` (only the skip rule's comment and docstring), `web/src/types/bgc.ts`, `web/src/components/inspector/SyntenyTab.tsx`, `web/src/utils/novelty.ts`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_consolidation.py` / `tests/test_mibig_blast.py`, `docs/data_dictionary.md`, `docs/step_01_bgc_mining.md` (§2.2, §5.1).

Do:
1. `FunBGCeXParser.parse` (the `similar_bgc` block) no longer writes `RawBGC.mibig_top_hit`; it fills the new optional field with FunBGCeX's `Similar BGC`, `Similarity score` and `Metabolite from similar BGC` columns (`RawBGC.metadata["similar_bgc"]` keeps the raw columns as today).
2. `merger.py`: the merged BGC picks `mibig_top_hit` (its `mibig_hit_score` comparison) among MIBiG hits only, and carries the FunBGCs entry from the FunBGCeX record.
3. `mibig_blast.annotate_raw_bgcs_with_mibig`: the skip rule and its docstring say "a MIBiG hit is already set"; it now applies to every BGC without a MIBiG hit (43 of the 57 FunBGCeX BGCs of Af293 were skipped before).
4. Contract in the three places plus the ingestion test; old reports still load, and a `mibig_top_hit` whose accession matches `FBGC\d+` or `FPROT\d+` in an old report is shown as a FunBGCs entry, never as a MIBiG link.
5. Web: the Synteny tab shows the FunBGCs entry as such, with its link (`http://staffweb1.cityu.edu.hk/ymatsuda/funbgcs/funbgcs/<id>.html`, as FunBGCeX's own report links it), apart from the MIBiG hit; `utils/novelty.ts` (`isNovelCandidate`, which reads `mibig_top_hit`) must keep meaning "no MIBiG hit": read it in the code and test what a BGC with only a FunBGCs entry now counts as (say so in the docs if the novelty rule changes for those BGCs).
6. Step 3's `mibig_chemical_class` (T106) reads `cluster_type` of the BGC's MIBiG hit: check that the BGCs the search now ranks get their class through it, and that a FunBGCs entry (no `cluster_type`) gives none (no class is inferred).

Verify (a real Af293 FunBGCeX + icsbgc sample, ~2-3 min for FunBGCeX, seconds for icsbgc; recipe in `docs/step_01_bgc_mining.md` §5.1 and the T107/T109 notes):

```bash
conda activate funsuite-bgc-np
python -m pytest tests/test_consolidation.py tests/test_mibig_blast.py -q -m "not integration"
python -m pytest -m "not integration" -q
ruff check src workflow tests
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
funsuite mibig-blast results/GCF_000002655.1 --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"
jq '.search.diagnostics | {outcome, bgcs, diamond: (.diamond | {raw_rows, rows_kept, references_ranked})}' <summary>.json
```

Done when: the 43 FunBGCeX BGCs of Af293 are searched (`bgcs.skipped_parser_hit.count` is 0 on a FunBGCeX + icsbgc sample), 27 of them are ranked as in the scratch run, `mibig_top_hit.accession` is a MIBiG accession or `null` on every BGC, the FunBGCs entry is in its own field and shown as such, old reports still load, and the frontend and the dictionary say where FunBGCeX's own entry is.

Commit: `fix(funbgcex): keep the FunBGCs entry out of mibig_top_hit and search every BGC without a MIBiG hit`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
