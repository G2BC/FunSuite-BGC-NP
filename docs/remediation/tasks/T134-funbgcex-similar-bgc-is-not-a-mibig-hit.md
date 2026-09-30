# T134 · FunBGCeX's "Similar BGC" is a FunBGCs-database entry, not a MIBiG hit, yet it is stored as `mibig_top_hit` and switches the MIBiG search off for that BGC (found in T109)

Phase 4 · effort M (S for option B) · depends on: T109 · spec: — · **needs a decision (options below)**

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

## Options

- **A. (recommended) Keep FunBGCeX's own hit in its own field and search every BGC that has no MIBiG hit.** The parser stops writing a non-MIBiG accession into `mibig_top_hit` and records it as FunBGCeX's own reference (a `funbgcs_similar_bgc` object, or `ToolEvidence` detail); `mibig_top_hit` then only ever holds a MIBiG accession (antiSMASH's KnownClusterBlast or FunSuite's search). The skip rule keeps its meaning ("a MIBiG hit is already set"). Cost: the contract changes in three places (`models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md`) plus `web/src/tests/dataIngestion.test.mjs`, the merger's `mibig_hit_score` comparison, the web Synteny tab (show the FunBGCs entry as such, with its link), and old reports must still load (their FBGC `mibig_top_hit` stays readable; the new field is optional).
- **B. Skip only when the accession is a MIBiG one.** `annotate_raw_bgcs_with_mibig` treats a hit as "already set" only when `accession` matches `BGC\d{7}(\.\d+)?`; FunBGCeX rows are searched, and a MIBiG ranking replaces `mibig_top_hit` while the FunBGCeX entry stays in `RawBGC.metadata["similar_bgc"]` (already kept by the parser). Smallest change, but the FunBGCs entry then disappears from the exported fields, and a BGC whose search finds nothing still shows an FBGC accession as its "MIBiG hit".
- **C. Leave the behaviour and relabel it.** Document in the schema and show in the UI that FunBGCeX's hit is a FunBGCs entry. The search keeps skipping 43 of 57 BGCs.

Whatever is chosen, do not change the KnownClusterBlast thresholds or scoring (they mirror antiSMASH 8.0.4), and keep `funsuite-heuristic`/`upstream:` labelling: the FunBGCs entry stays `upstream:funbgcex@<version>`.

## Task card

**T134 · Stop calling FunBGCeX's FunBGCs entry a MIBiG hit** — M · spec — · depends T109 (decision needed first)

Files (option A): `src/funsuite_bgc_np/consolidation/parsers/funbgcex.py`, `src/funsuite_bgc_np/consolidation/parsers/base.py`, `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/models.py`, `src/funsuite_bgc_np/mibig_blast.py` (only the skip rule's comment and docstring), `web/src/types/bgc.ts`, `web/src/components/inspector/SyntenyTab.tsx`, `web/src/utils/novelty.ts`, `web/src/tests/dataIngestion.test.mjs`, `tests/test_consolidation.py` / `tests/test_mibig_blast.py`, `docs/data_dictionary.md`, `docs/step_01_bgc_mining.md` (§2.2, §5.1).

Verify (a real Af293 FunBGCeX + icsbgc sample, ~2-3 min for FunBGCeX, seconds for icsbgc; recipe in `docs/step_01_bgc_mining.md` §5.1 and the T107/T109 notes):

```bash
funsuite mibig-blast results/GCF_000002655.1 --output-dir "$(mktemp -d)" --log-dir "$(mktemp -d)"
jq '.search.diagnostics | {outcome, bgcs, diamond: (.diamond | {raw_rows, rows_kept, references_ranked})}' <summary>.json
```

Done when (option A or B): the 43 FunBGCeX BGCs of Af293 are searched (`bgcs.skipped_parser_hit.count` 0 on a FunBGCeX + icsbgc sample), 27 of them are ranked as in the scratch run, `mibig_top_hit.accession` is a MIBiG accession or `null` on every BGC, and the frontend and the dictionary say where FunBGCeX's own entry is. Option C: the dictionary and the UI label it, and this card records why the search stays skipped.

Commit: `fix(funbgcex): keep the FunBGCs entry out of mibig_top_hit and search every BGC without a MIBiG hit`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
