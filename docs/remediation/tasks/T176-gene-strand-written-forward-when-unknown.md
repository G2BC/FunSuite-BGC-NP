# T176 · Data: three producers write a forward strand for a gene whose strand is unknown, and the GFF3 export writes `+` for strand 0 (found in T165)

Phase 4 · effort S · depends on: T165 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified (read the code, run it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, after T165)

T165 made the web views stop inventing an orientation: a gene whose report carries a strand other than `1` / `-1` is drawn as a plain box and worded "strand not recorded" (`web/src/utils/geneStrand.ts`). While deciding whether the model type should be `Literal[1, -1]` (the card's other option), T165 read what each producer writes for an unknown strand; none writes `0`, so the type stayed `int` and the UI handles the value, but three producers write a **forward** strand for what they do not know, and one exporter writes `+` for `0`:

1. `src/funsuite_bgc_np/consolidation/merger.py` line 308: `strand = feat.location.strand if feat.location.strand is not None else 1`. Biopython 1.81 gives `location.strand = None` for a CDS whose parts lie on both strands (`join(complement(10..30),50..90)`, `order(10..30,complement(50..90))`: measured, a scratch GenBank record), so such a gene is written forward.
2. `src/funsuite_bgc_np/consolidation/genome_io.py` line 478 (the GFF3 reader): `strand = -1 if strand_s == "-" else 1`, so a `.` or `?` column becomes forward (GFF3 allows `.` for "not stranded"; a CDS should be stranded, but a file in the wild may not be).
3. `src/funsuite_bgc_np/consolidation/etl.py` line 1025 (the GFF3 writer): `g_strand = "+" if g.strand >= 0 else "-"`: a gene with `strand` `0` is written `+` (GFF3's own symbol for it is `.`).

The GenBank writer already treats a strand that is not `1` / `-1` as unknown (`genome_io.py` lines 963 and 979-980: `FeatureLocation(..., strand=None)` and `mark_translation_unavailable(feat, "strand unknown")`), and `models.py` line 84 types the BGC gene's strand as `int` while the starfish captain's is `Literal[1, -1]` (line 123), so the model already allows an unknown strand and the contract text (`docs/data_dictionary.md`, GeneFeature `strand`) says since T165 what a consumer does with it. The remaining question is what the producers write.

## Task card

**T176 · Write an unknown strand as unknown (`0`), never as forward, in the consolidation and its GFF3 export** — S · spec —

Files: `src/funsuite_bgc_np/consolidation/merger.py`, `src/funsuite_bgc_np/consolidation/genome_io.py`, `src/funsuite_bgc_np/consolidation/etl.py`, `tests/` (the merger, genome_io and etl tests; find them with `grep -rln "genome_io\|merger\|etl" tests`), `docs/data_dictionary.md`.

Do:
1. Decide with the evidence, then record it in the dictionary: either (a) an unknown strand is `0` in the report and `.` in the GFF3 (the web app is ready for it, T165), so `merger.py` writes `0` when the CDS location has no single strand and the GFF3 reader keeps `0` for `.`/`?`, or (b) a gene without a single strand is refused with a reason (`ValueError` naming the locus), never written forward. Do not keep the silent forward.
2. `etl.py` writes `.` for a gene whose strand is neither `1` nor `-1`.
3. Check what else reads `gene.strand` assuming ±1 (`grep -rn "\.strand" src`), notably the CDS translation in `genome_io.py` (a gene with no strand must stay "translation unavailable", as the GenBank writer already does) and the BGC-MAC/BGC-MAP and BiG-SCAPE inputs.
4. Tests: a record with a mixed-strand `join()` through the merger (the synthetic record of this card's reproduction, built in the test), a GFF3 with a `.` strand through the reader, and the GFF3 writer on a gene with strand `0`; each asserts the chosen behaviour. Old reports on disk must still load.

Verify:

```bash
python -m pytest -m "not integration" tests -q -k "merger or genome_io or etl"
ruff check src workflow tests
```

Done when: no producer writes a forward strand it did not read, the GFF3 export writes `.` for an unknown one, the dictionary says which, and the tests pass.

Commit: `fix(consolidation): write an unknown gene strand as unknown, not forward`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
