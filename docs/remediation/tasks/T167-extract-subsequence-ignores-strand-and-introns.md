# T167 · `_extract_subsequence` slices a gene's protein by nucleotide offsets that ignore the strand and the introns (found in T150)

Phase 4 · effort S · depends on: T150 (the harvested coordinates are scaffold coordinates now, so the slice can be reached with real numbers) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified against the named upstream source before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-01, after T150)

`StachelhausNnRunner._extract_subsequence(gene, start, end)` (`src/funsuite_bgc_np/step2_structure_predictor.py`) gives a domain its `sequence` when the domain record has none: `gene.annotations["translation"][(start - gene.start) // 3 : (end - gene.start + 1) // 3]`, only when `start`/`end` lie inside the gene, else the whole translation. Two things are wrong with the slice, by reading the code:

- it counts the offset from the gene's genomic **left** end, so for a minus-strand gene (the N-terminus is at the right end) it returns the mirror-image residues;
- it divides a **genomic** distance by 3, so any intron before the domain shifts it (fungal genes have introns).

It was practically unreachable for antiSMASH-harvested domains: the harvest passed region-relative coordinates, which fall outside the gene, so the whole translation came back, and every real `aSDomain` carries its own `/translation` (53 of 53 on the demo sample, `NC_007199.1`), so `h["sequence"]` is never empty. T150 made the harvested coordinates scaffold coordinates (inside the gene), so a harvested domain **without** a translation would now be sliced by the rule above instead of getting the whole protein. No such domain exists in the data checked (the Step 2 reports of base and T150 are identical apart from `start` / `end`), but nothing prevents one (a GenBank cut by hand, another antiSMASH version).

The other caller is the Step 1 domain path of `extract_features` (`gene.domains`: `d_start = int(dom.get("start", gene.start))`, `sequence = dom.get("sequence") or self._extract_subsequence(...)`). **Unverified**: which Step 1 tools write `domains[].start/end` and in which coordinate system (scaffold or gene-relative); read the parsers (`consolidation/parsers/`) before deciding.

## Task card

**T167 · A domain's sequence is its own translation or nothing, never a slice that can be the wrong residues** — S · spec — · depends T150

Files: `src/funsuite_bgc_np/step2_structure_predictor.py`, `tests/test_step2.py`, `docs/step_02_structure_prediction.md`, `docs/data_dictionary.md` (only if the meaning of `ADomainFeature.sequence` changes).

Do:
1. Decide, from what the Step 1 parsers write, between (a) returning `None` (no sequence) when the domain record has none, and (b) slicing correctly (CDS location from the gene's GenBank feature, strand and exons), which needs the CDS structure the consolidated `GeneFeature` may not carry. Prefer (a) unless (b) needs nothing new. Say why.
2. Whichever is chosen, a record whose sequence is not its own translation says so (`metadata` key), and the whole-gene fallback (`return full_seq`) is no longer presented as the domain's sequence.
3. Tests: a minus-strand gene and a gene with an intron, each with a domain that has no translation.
4. Run Step 2 on a scratch copy of the demo sample (`~/funsuite-demo/results-full/NC_007199.1`, read-only source): `sequence` of every domain is unchanged (all carry antiSMASH's own).

Verify: the tests above; `ruff check src workflow tests`; `python -m pytest -m "not integration" -q`.

Done when: no `ADomainFeature.sequence` is a slice computed from nucleotide offsets that ignore strand and introns.

Commit: `fix(step2): a domain without its own translation gets no sequence instead of a slice that ignores strand and introns`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
