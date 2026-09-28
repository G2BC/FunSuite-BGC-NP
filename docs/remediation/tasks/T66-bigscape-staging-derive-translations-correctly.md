# T66 · `bigscape.py`: derive staged CDS translations correctly; keep exon structure

Phase 2 · effort S · depends on: T15 · spec: C1.10(2) (follow-up split from T15)

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Why this card exists

T15 fixed translation derivation in `consolidation/genome_io.py` (exon order, `/codon_start`, no fabricated proteins) and made `stage_predicted_bgcs` skip CDS flagged `/pseudo` or lacking a `/translation`. The BiG-SCAPE staging still derives its own translations with `subseq.translate(to_stop=True)` and rebuilds every sliced CDS as a single `FeatureLocation(new_s, new_e)`: a multi-exon CDS loses its exon structure, a CDS clipped by the BGC window is translated out of frame, `/codon_start` is ignored, and `to_stop=True` silently truncates at the first internal stop. Those proteins are scrambled, not fabricated, but BiG-SCAPE's Pfam scan runs on them.

## Task card

**T66 · `bigscape.py`: derive staged CDS translations correctly** — S

Reviewed 2026-09-28 against `origin/main` `cb5c3ea`: still open. T48 (`4632db8`) changed staging names, dates and `gene_kind`, not translations. Line numbers below are current.

Files: `src/funsuite_bgc_np/bigscape.py:283-416` (`stage_predicted_bgcs`), `src/funsuite_bgc_np/consolidation/genome_io.py:330` (`derive_cds_translation`, read-only reference; `cassis.py` already uses it), `src/funsuite_bgc_np/consolidation/etl.py:517` (the only caller; it has the reporter), `tests/test_bigscape.py`, `docs/step_01_bgc_mining.md:141`, `README.md:442` (both say "only CDS with a `/translation`").
Do:
- Two branches call `translate(to_stop=True)`: `:342` (the candidate's own GenBank, `gbk_path`) and `:406` (the slice of the parent scaffold). Fix both.
- Slice branch: use Biopython record slicing (`parent_rec[s:e]`) so CompoundLocations are re-based and features crossing the window are dropped, not clipped. Today `:390-397` clips to one `FeatureLocation`, and `qualifiers=dict(feat.qualifiers)` at `:399` copies the parent's full-length `/translation` onto the clipped CDS.
- Replace `translate(to_stop=True)` with `derive_cds_translation`. Import it lazily: `consolidation/etl.py:12` imports `..bigscape` at module level, so a top-level import is a cycle.
- A CDS without a derivable translation is skipped. `stage_predicted_bgcs` has no reporter, so return the skipped count and let `etl.py` log it (and record it next to `metadata.bigscape.records_staged`).
- Tests (today only plus-strand single-span CDS, `tests/test_bigscape.py:107-180`): minus-strand two-exon CDS, window-clipped CDS not staged, `/codon_start=2` CDS, and the `gbk_path` branch.
Verify: `python -m pytest tests/test_bigscape.py tests/test_consolidation.py -q`; `ruff check src/funsuite_bgc_np/bigscape.py`; a real `funsuite bigscape` run (BiG-SCAPE 2.0.3 runs here in ~15 s) whose staged GenBanks pass the "Done when" check.
Done when: every `/translation` in `predicted_bgcs/*.gbk` equals `derive_cds_translation` of the same feature on the parent scaffold. That function strips the terminal `*` and rejects internal stops, so compare against it rather than against a raw `feature.translate`.
Commit: `fix(bigscape): stage CDS with exon structure and derived translations`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
