# T195 · The TSV, GFF3 and GenBank exports say nothing about the nearest candidate captain, so its distance, side and orientation exist in the JSON only (found in T192; a proposal, not a user request)

**Status:** done (t195-exports-carry-the-nearest-captain, the tip of that branch: one commit, not pushed; unit tier 2830 passed (base 2823, +7), ruff 0, snakefmt, snakemake -n, web tests 665 pass + 17 skip (682 with a demo report), vite build; real-data A/B on the two demo samples at the default 1000 bp and at `--captain-max-distance-bp 100000000` against a `git archive` of origin/main: the first 17 TSV columns byte-identical on all four runs, the five new columns empty at the default and filled for all 10 BGCs at 100,000,000 (5 same / 5 opposite), GFF3 lines and GenBank identical except the appended attributes / 50 added qualifier lines, JSON identical but `created_at`; the GenBank re-read with Biopython and every export value cross-checked against the JSON record of its BGC (20 BGC runs); 8 distinct hand mutants caught; not verified: IGV, Artemis or Geneious reading the new GFF3 attributes and GenBank qualifiers, NCBI-style strict validation (the 23-character `captain_strand_relation` is past the INSDC 20-character name limit, see Outcome))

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

## Outcome

Done as decided, plus one small extension and two findings.

- **What changed.** `consolidation/models.py` holds `CAPTAIN_EXPORT_FIELDS` (the five names, in column order) and `captain_export_facts(proximity)`, the one place that turns a `CaptainProximity` into the exported text: the recorded values only, nothing for no captain, no orientation for a record written before T192 (`captain_strand` `None`) and no first gene when none is recorded. `etl.py` appends the five TSV columns after the original 17 (empty cells, never `0` or `None`) and the attributes to the `gene_cluster` line of the GFF3 (values percent-escaped by `gff3_attribute_value`); `genome_io.py` writes the qualifiers on the `region` feature. Tests: `TestCaptainFactsInTheExports` (7 tests, on a four-BGC report: full record, overlap with `0`, a pre-T192 record, no captain), the TSV, GFF3 and GenBank assertions of `TestOneLocusOneScaffoldSpelling` and `TestStarfishCaptainReport` (the test that pinned "the GenBank carries no captain qualifier" now pins the qualifiers), and a dictionary check in `web/src/tests/dataIngestion.test.mjs`. Docs: data dictionary §4.C (new) and §11, `docs/step_01_bgc_mining.md` §4.3 and §6, `README.md`.
- **Extension of the card.** The first gene's locus tag is exported too (`captain_first_gene`: a fifth TSV column, a fifth GFF3 attribute and the fifth GenBank qualifier), because the Decided section lists it for the GenBank and a reader who filters on `captain_strand_relation` needs the gene it was read against; the card's item 2 listed four GFF3 attributes.
- **GFF3 escaping.** The GFF3 writer never percent-escaped anything (`tools=a,b`, `function=...` are written as they are): only the new values go through `gff3_attribute_value`, which follows the specification (control characters, `%`, `;`, `=`, `&`, `,`). Escaping the older attributes is not part of this card.
- **GenBank qualifier name length.** `captain_strand_relation` has 23 characters; the INSDC Feature Table Definition allows 20. Biopython writes and re-reads it unchanged and antiSMASH's own region files carry 24- and 25-character names, so the name the decision lists was kept in all three exports; renaming it for the GenBank alone (for instance `captain_orientation`, 19) is a one-line change if the user prefers a valid name there.
- **Found, not fixed: T217.** Biopython breaks a qualifier value of more than about 40 unbroken characters and a reader joins the halves with a blank (`/standard_name` of `BGC_001_NODE_12_length_123456_cov_45.678901` reads back with a trailing blank, on the base too). No demo ID is near it.
