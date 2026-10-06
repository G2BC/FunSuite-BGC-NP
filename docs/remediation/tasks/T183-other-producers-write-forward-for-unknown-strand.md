# T183 · Data: four more producers outside the consolidation read an unknown strand as forward (`icsbgc.py`, `ripp.py`, Step 2's domain records), found in T176

Phase 4 · effort S · depends on: T176 · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. Do not read the audit report or other task files.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit. A card lists at most ~10 files; if the work grows beyond that, stop, split the remainder into a new card in `docs/remediation/tasks/`, and commit what is done and green.
3. Rules that apply to every card: never reimplement a wrapped tool's algorithm; a missing binary/package/weight is a loud preflight failure; any value not produced by upstream carries `method: funsuite-heuristic:<name>` (T01) or is `null`; anything marked *unverified* in the card is verified (read the code, run it) before it is coded, never guessed.
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the task's status set in `docs/remediation/README.md`.

## Why this card exists (state on 2026-10-02, after T176)

T176 made the consolidation (`merger.py`, the GFF3 reader of `genome_io.py`, the GFF3 export) write a strand it does not know as `0` ("not recorded", `.` in the GFF3) instead of forward, and made `derive_cds_translation` and the MIBiG query (`mibig_blast._feature_translation`) refuse to translate a CDS with a part on neither strand (`SeqFeature.extract` reads one forward). Reading every `strand` in `src/` for that card found the same pattern in four places the card did not own (its Files were the consolidation and its exports):

1. `src/funsuite_bgc_np/icsbgc.py`: `CDSAnnotation.strand` is typed `int  # 1 for forward, -1 for reverse` (line 448). The GenBank reader writes `int(feat.location.strand) if feat.location.strand else 1` (line 608: `None` and `0` become forward, and the protein is then derived with `feat.extract`, line 615), the FASTA+GFF3 reader writes `-1 if strand_s == "-" else 1` (line 669: a `.` or `?` becomes forward, translated at line 693), and the cluster GFF3 writer writes `"+" if feat.location.strand == 1 else "-"` (line 1141). The strand reaches the slice GenBank (line 1082) and the GFF that the `cassis.pl` step reads. `cassis.py` itself already skips a CDS that has no strand and counts it in a note (lines 1779-1802 and 2041-2084); this is the model to follow.
2. `src/funsuite_bgc_np/ripp.py` line 192: `"strand": int(feat.location.strand or 1)` for the annotated CDS of a smORF candidate.
3. `src/funsuite_bgc_np/step2_structure_predictor.py`: `harvest_domains` raises on an `aSDomain` with no single strand (line 351) but `harvest_module_domains`, the second reader of the same GenBank, writes `int(feat.location.strand or 1)` (line 2470); the A and AT domain entries of `harvest_domains` take `info.get("strand", 1)` (lines 470 and 529) when `info = gbk_domains.get(did, {})` finds no entry (line 416); `order_domain_dicts` takes `d.get("strand", 1)` (line 1955) and `collinear_order` reads `int(strand(i) or 1) < 0` (line 1934), so a domain with strand `0` is ordered as forward.
4. `src/funsuite_bgc_np/consolidation/models.py` line 198: `ADomainFeature.strand: int = 1`, a default that records forward for a record that carries no strand. Since T176 an `ADomainFeature` built from a consolidated gene (`strand=gene.strand`, `step2_structure_predictor.py` lines 995, 1062, 1086 and 1104) carries `0` when the gene's strand is not recorded, which is the truthful value; its order in the assembly line is still "forward" through `collinear_order`.

Not affected, read in T176: `consolidation/parsers/smips.py` line 319 (`-1 if strand == "-" else 1`) reads the `annotation.tsv` that `cassis.py` writes with `+` or `-` only; the starfish parser refuses a captain whose strand is not `+` or `-`; `mibig_blast.reference_strand` returns `None` for anything but `+` / `-`.

## Task card

**T183 · Do not read an unknown strand as forward in `icsbgc.py`, `ripp.py` and Step 2's domain records** — S · spec —

Files: `src/funsuite_bgc_np/icsbgc.py`, `src/funsuite_bgc_np/ripp.py`, `src/funsuite_bgc_np/step2_structure_predictor.py`, `src/funsuite_bgc_np/consolidation/models.py`, `tests/test_icsbgc.py`, `tests/test_ripp.py`, `tests/test_step2.py`, `docs/data_dictionary.md`, `web/src/types/bgc.ts` (only if the `ADomainFeature.strand` contract changes), `web/src/tests/dataIngestion.test.mjs` (same condition).

Do:
1. Decide per producer with the evidence, then say it in the module's docstring and in `docs/`: icsbgc skips a CDS with no strand and counts it in a note of the run record (as `cassis.py` does), or refuses it with a reason; it never writes it forward. The cluster GFF3 writer writes `.` for a strand that is not `1` / `-1`.
2. `ripp.py`: a candidate whose annotated CDS has no strand records `strand: null` (or is skipped with a note), not `1`.
3. Step 2: `harvest_module_domains` refuses a feature with no single strand as `harvest_domains` already does; the `info.get("strand", 1)` fallbacks and the `d.get("strand", 1)` default become "not recorded" (`0`), and `collinear_order` says in its docstring that a domain with no recorded strand is placed as forward only because the protein order of an unknown-strand gene is unknown (or leaves such a gene's domains in genomic order: pick one and test it).
4. `ADomainFeature.strand: int = 1`: decide between keeping the default (and documenting it) and `int = 0`; a change goes in `models.py`, `web/src/types/bgc.ts`, `docs/data_dictionary.md` and `dataIngestion.test.mjs` together. Old reports must still load.
5. Tests: a GenBank CDS with a mixed-strand `join()` and a GFF3 `.` through the icsbgc readers, the ripp annotated-CDS harvest and the Step 2 domain harvesters; each asserts the chosen behaviour. The default pipeline on real data (`NC_007199.1`) is unchanged: compare base and branch outputs byte for byte.

Verify:

```bash
python -m pytest -m "not integration" tests -q -k "icsbgc or ripp or step2"
ruff check src workflow tests
```

Done when: no producer in `src/` writes a forward strand it did not read, the docs say what each writes for an unknown one, and the tests pass.

Commit: `fix(icsbgc,ripp,step2): do not read an unknown gene strand as forward`

## Reporting

End with: the `Verify` output (honest, including failures), the docs you updated, the Conventional Commits message, and the status update in `docs/remediation/README.md`.
