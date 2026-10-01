# T159 · the MIBiG synteny tab draws reference genes at coordinates it makes up (found in T142)

Phase 4 · effort S · depends on: T142 (the tab's colours were just changed; this card changes its geometry) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T142)

`AGENTS.md` ("Frontend Data Integrity & Mock Data Rule"): the running frontend must never render synthetic values or placeholders as if they were data. The inspector's MIBiG synteny tab (`web/src/components/inspector/SyntenyTab.tsx`) draws a query track (the BGC's real genes at their real coordinates), a reference track and trapezoids joining them. The reference track is invented:

- `rx1 = qx1 + (idx % 2 === 0 ? 10 : -10)` and `rx2 = qx2 + (idx % 2 === 0 ? 15 : -5)` (about lines 191-193 and 310-312, under the comment "Synteny reference coordinates simulated proportionally"): each reference gene box sits at its query gene's x position, shifted by a fixed number of pixels that depends only on the parity of its index. The ribbons therefore look like an alignment with real positions, orientation and spacing; they are not.
- `bgc.genes.find((g) => g.locus_tag === pair.source_locus) || bgc.genes[idx]`: when a pair's `source_locus` is not among the BGC's genes, the tab silently pairs it with the idx-th gene of the BGC, a different gene (the same fallback feeds `syntenyLocusTags`).
- The data contract has no reference coordinates to draw: `synteny_genes` holds `source_locus` (query CDS), `target_locus` (reference locus tag) and `identity` (DIAMOND percent identity), in KnownClusterBlast's scoring order (`docs/data_dictionary.md`, the `MibigHit` table). So the geometry cannot be made true from the report as it stands.

The tab is part of the default demo (the MIBiG tab of the BGC inspector), so a reader can take the picture for a real synteny alignment.

## Task card

**T159 · Draw only what the report holds in the synteny tab** — S · spec —

Files: `web/src/components/inspector/SyntenyTab.tsx`, `web/src/tests/frontendGuidelines.test.mjs` (a scan that the tab has no `idx % 2` offsets and no `|| bgc.genes[idx]` fallback), `web/src/tests/dataIngestion.test.mjs` (only if a field is added), `docs/data_dictionary.md` (only if a field is added), `README.md`/`docs/step_01_bgc_mining.md` (the tab description, if they describe the ribbons).

Decide with the evidence, in this order of preference, and write the choice in the commit message:

- **A (recommended). Draw the pairs as what they are: a ladder of matched genes in scoring order.** The query gene (real coordinates, real strand) on one side, the reference locus tag on the other, one connector per pair with the identity, no reference x positions, and a caption "reference positions are not recorded: pairs are shown in KnownClusterBlast scoring order, not to scale". A pair whose `source_locus` is not in the BGC's genes is listed as "query gene not in this BGC" and drawn nowhere else (no `|| bgc.genes[idx]`).
- B. Record the real reference coordinates (needs the MIBiG GenBank's feature positions for `target_locus`, read by `mibig_blast.py` from the MIBiG data it already downloads at setup; a new field in `MibigHit.synteny_genes`, so `models.py`, `bgc.ts`, the dictionary and `dataIngestion.test.mjs` change together) and draw true positions. Larger: only if the data are verified to be there (read the MIBiG record format before coding).

Do:
1. Remove the fabricated offsets and the index fallback (A), or replace them by recorded coordinates (B).
2. The empty and partial states say what is missing in words (dual-theme, at least 12.33px, 4.5:1), never a placeholder geometry.
3. Tests: the static scan; a pair with an unknown `source_locus` is not drawn against another gene (extract the pairing into a pure helper in `utils/` and test it with `node:test`).
4. Rendering check (the static tests render nothing): serve a scratch copy of `~/funsuite-demo/results/NC_007199.1` (a BGC with a MIBiG hit), open the BGC's MIBiG tab, light and dark, 1280 and 390 px, before and after; report the numbers (contrast, overflow) and screenshots.

Verify:

```bash
npm --prefix web ci && npm --prefix web test && npm --prefix web run build
# rendering: funsuite view <scratch copy of the results> --host 127.0.0.1 --port <not 8080> --no-browser ; open #/bgcs/<id> and the MIBiG tab
```

Done when: the synteny tab draws no coordinate that is not in the report, a pair without its query gene is named and never matched to another gene, and a test keeps both true.

Commit: `fix(web): the synteny tab draws only the pairs and positions the report records`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
