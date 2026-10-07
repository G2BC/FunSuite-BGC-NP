# T195 · The TSV, GFF3 and GenBank exports say nothing about the nearest candidate captain, so its distance, side and orientation exist in the JSON only (found in T192; a proposal, not a user request)

**Status:** todo (decided 2026-10-07: yes, the captain facts go in the TSV, GFF3 and GenBank exports)

Phase 5 · effort S · depends on: T192 (`CaptainProximity.captain_strand` / `first_gene_id` / `first_gene_strand` / `strand_relation`, `metadata.captain_max_distance_bp`) · spec: —

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, and the files listed under **Files**. `AGENTS.md` and `CLAUDE.md` ("Data contract & coordinates") apply to every line of this card.

## Decided (the user, 2026-10-07)

**Yes: add the captain facts to the exports.** The user followed the card's proposal, so "Do not start it without the user's yes" in "Why this card exists" below is lifted. One extension of the card as written: the user named three exports, **the TSV, the GFF3 and the GenBank**. Items 1 and 2 cover the TSV and the GFF3; item 3 says the GenBank "stays without them" and is **superseded**: `export_consolidated_genbank` (`consolidation/genome_io.py`, now in the Files list) writes the same facts (`nearest_captain`, `captain_distance_bp`, `captain_side`, `captain_strand_relation`, and the first gene's id) as qualifiers of the BGC's `region` feature, only when a captain lies within the threshold, with the GFF3 attribute names reused and documented in `docs/data_dictionary.md`. T127 took the GenBank branch out because it wrote constants (`is_starship_linked`, `starship_element`, `starship_distance`) that read the same on every BGC; these values come from a real record and are absent, never `0`, when there is no captain. The test that pins "the GenBank carries nothing" is replaced by one that pins the qualifiers and their absence. Everything else in the card stands: the TSV columns are appended AFTER the existing 17, empty cells, no Starship wording.

## Protocol

1. Start a fresh session. Load **only**: `AGENTS.md`/`CLAUDE.md` (auto), this task file, and the files the card lists. Do **not** read the audit report, its journals, or other task files.
2. Budget: one task = one branch = one commit.
3. Rules that apply to every card: any value not produced by an upstream tool carries `method: funsuite-heuristic:<name>` or is `null`; the data contract is changed in `models.py` -> `web/src/types/bgc.ts` -> `docs/data_dictionary.md` + `web/src/tests/dataIngestion.test.mjs` together where a model field changes (an export column changes none of them but the dictionary).
4. Every task ends with: its `Verify` commands run and their output reported honestly; docs touched in the card updated; the Conventional-Commits message printed (commit only when asked); the card's `**Status:**` line set in this file (never edit `docs/remediation/README.md`: it is an index and the decisions, see its "How the board works").

## Why this card exists (state on 2026-10-06, T192 done)

T192 gave `bgc.mobilome.nearest_captain` a distance threshold (`captain_max_distance_bp`, default 1000) and the captain's orientation against the BGC's first gene (`strand_relation`). Those facts are in `fungi_bgc_consolidated.json` and, once T193 lands, in the interface. `fungi_bgc_consolidated.tsv` (17 columns), `fungi_bgc_consolidated.gff3` and the consolidated GenBank carry nothing about captains (data dictionary §4, `docs/step_01_bgc_mining.md` §4.3: "`nearest_captain` is in the JSON only"), so a user who filters BGCs in a spreadsheet or R, or loads the GFF3 in a genome browser, cannot select "BGCs with a captain within the threshold oriented like their first gene" without parsing the JSON. T127 removed three constant element columns from the TSV and noted that a reader that finds columns by position must shift: any new column is appended AFTER the existing ones so nobody shifts.

Nothing in the card is requested by the user: it is proposed here because the criterion the user asked to see highlighted ("oriented in the direction of the first BGC gene") is the kind users sort and filter on. Do not start it without the user's yes.

## Task card

**T195 · Append the nearest captain's distance, side and orientation to the TSV and GFF3 `gene_cluster` line** — S · spec —

Files (expected): `src/funsuite_bgc_np/consolidation/etl.py` (`_export_tsv`, `_export_gff3`), `src/funsuite_bgc_np/consolidation/genome_io.py` (`export_consolidated_genbank`, the `region` feature; added by the 2026-10-07 decision), `tests/test_consolidation.py` (`TestOneLocusOneScaffoldSpelling.TSV_COLUMNS` and the export tests), `docs/data_dictionary.md` (the TSV and GFF3 sections), `docs/step_01_bgc_mining.md` §4.3, `README.md`.

Do:
1. TSV: five columns appended at the end, in this order: `nearest_captain` (the captain's `gene_id`, empty when none), `captain_distance_bp`, `captain_side` (`overlaps` / `3prime` / `5prime`), `captain_strand_relation` (`same` / `opposite` / `undetermined`), `captain_first_gene`. Empty cells (never `0`, never `None`) for a BGC with no captain within the threshold; the threshold itself is a metadata comment of the report, not a column.
2. GFF3: attributes `nearest_captain`, `captain_distance_bp`, `captain_side`, `captain_strand_relation` on the BGC's `gene_cluster` line, only when there is a captain; no new feature line (a candidate captain is not an element, T127).
3. ~~The GenBank branch stays without them (T127 removed it for a reason): a test pins that.~~ Superseded by the user's decision of 2026-10-07 (see `## Decided` above): the GenBank `region` feature carries the same facts, and a test pins them.
4. Wording: a distance and an orientation, never "Starship-linked"; keep the heuristic label in the dictionary row.

Verify:

```bash
python -m pytest -m "not integration" -q tests/test_consolidation.py && ruff check src workflow tests
# real data, scratch copy of a demo sample: with --captain-max-distance-bp 100000000 the demo BGCs have captains
funsuite consolidate <scratch>/NC_007199.1 --skip-bigscape --skip-mibig-blast --captain-max-distance-bp 100000000 --assembly data/genomes/NC_007199.1/NC_007199.1.gbk
head -3 <scratch>/NC_007199.1/consolidated/fungi_bgc_consolidated.tsv | cut -f1,18-
```

Done when: the TSV, GFF3 and GenBank carry the captain facts of every BGC that has one, the first 17 TSV columns are byte-identical to the base's, the tests pin the column order and the empty cells, and the docs say it.

Commit: `feat(consolidation): append the nearest candidate captain's distance, side and orientation to the TSV, GFF3 and GenBank exports`

## Reporting

End with: the `Verify` output (honest, including failures), the diff of the first 17 TSV columns against the base, the docs you updated, the Conventional Commits message, and the `**Status:**` update in this file (never `docs/remediation/README.md`). Do not edit `AGENTS.md`.
