# T66 · `bigscape.py`: derive staged CDS translations correctly; keep exon structure

Phase 2 · effort S · depends on: T15 · spec: C1.10(2) (follow-up split from T15)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Why this card exists

T15 fixed translation derivation in `consolidation/genome_io.py` (exon order, `/codon_start`, no fabricated proteins) and made `stage_predicted_bgcs` skip CDS flagged `/pseudo` or lacking a `/translation`. The BiG-SCAPE staging still derives its own translations with `subseq.translate(to_stop=True)` and rebuilds every sliced CDS as a single `FeatureLocation(new_s, new_e)`: a multi-exon CDS loses its exon structure, a CDS clipped by the BGC window is translated out of frame, `/codon_start` is ignored, and `to_stop=True` silently truncates at the first internal stop. Those proteins are scrambled, not fabricated, but BiG-SCAPE's Pfam scan runs on them.

## Task card

**T66 · `bigscape.py`: derive staged CDS translations correctly** — S
Files: `src/funsuite_bgc_np/bigscape.py:131-260` (`stage_predicted_bgcs`), `src/funsuite_bgc_np/consolidation/genome_io.py` (`derive_cds_translation`, read-only reference), `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md` (BiG-SCAPE section), `README.md` (BiG-SCAPE section).
Do: slice with Biopython record slicing (`parent_rec[s:e]`) so CompoundLocations are re-based and features crossing the window are dropped instead of clipped; replace `translate(to_stop=True)` with `derive_cds_translation` (import lazily or move the helper to a module without the `consolidation` package cycle); a CDS without a derivable translation is skipped and counted in the reporter log; add tests: minus-strand two-exon CDS staged with the same protein as `feature.translate`, window-clipped CDS not staged, `/codon_start=2` CDS.
Verify: `pytest tests/test_bigscape.py tests/test_consolidation.py -q`; `ruff check src/funsuite_bgc_np/bigscape.py`.
Done when: every `/translation` in `predicted_bgcs/*.gbk` equals Biopython's `feature.translate` of the same feature on the parent scaffold.
Commit: `fix(bigscape): stage CDS with exon structure and derived translations`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
