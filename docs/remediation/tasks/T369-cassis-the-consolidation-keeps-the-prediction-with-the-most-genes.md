# T369 · CASSIS: where several predictions delimit one anchor, the consolidation keeps the one with the most genes

**Status:** done (t369-cassis-keeps-the-prediction-with-the-most-genes, <this commit>; the most-genes rule applied to antiSMASH's CASSIS predictions of an ICS anchor (icsbgc) and to the clusters cassis.pl reports for one standalone anchor (consolidation), recorded as funsuite-heuristic:most-genes with the rank; measured base vs branch on chr5, chr6 and GCF_000585535.1 trees: xanthocillin keeps 8 genes, no BGC span or gene count changes, CASSIS records 2->1, 8->6, 23->14, cassis_boundaries of 3 GCF BGCs move to the larger cluster; NOT applied to the rows of icsbgc's cassis.pl table (Fungal_ICSBGCs' first row), where it would grow xanthocillin from 8 to 31 genes: decision card T390)

**Feature:** Step 1: one run per tool (follow-up of T259 and T260)

BGC Mining · effort M · depends on: none (`origin/main`); T321 (decided A, decision 42) and T318 touch the same code and
words · spec: decision 35, decision 42 (C231), `docs/bgc_mining.md` "CASSIS once per anchor gene (T260, decision 35)",
`docs/data_dictionary.md` §2.A

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the decisions and
sections named above and the files listed under **Files**.

## Why this card exists (the user, 2026-10-21, decision 42)

The decision sheet of 2026-10-21 asked the user to confirm, as built (T260, PR #231): "An isocyanide anchor takes antiSMASH's
kept CASSIS prediction. Not its 'best' one, which would have shrunk xanthocillin from 8 genes to 2." The user chose
**"Change it"**, with the note:

> "keep the largest number of genes in the consolidation."

The case: on Af293 chromosome 5, antiSMASH's best (most abundant) CASSIS prediction for the xanthocillin anchor `AFUA_5G02660`
is the two genes `AFUA_5G02660`-`AFUA_5G02670`, which antiSMASH drops for the alternative it keeps, `AFUA_5G02610`-`AFUA_5G02670`
(T260; the docstring of `icsbgc.antismash_cassis_border`). T260 took the kept one, which there has more genes than the best
one. The user's rule is general: wherever several CASSIS boundary predictions exist for one anchor (antiSMASH's own CASSIS,
read since T259; `cassis.pl`, run once per anchor since T260), the consolidation keeps the one with the most genes.

## The choices in the code today (`origin/main` `5769ba7`; step 1 confirms and completes the list)

1. `icsbgc.antismash_cassis_border` (an ICS anchor that antiSMASH's `--cassis` already delimited, T260): the first prediction
   antiSMASH kept in its region (antiSMASH's order, most abundant first), else its first. antiSMASH keeps every prediction that
   no larger prediction of the same anchor contains (`filter_subregions`), so the largest one is always kept, but the first kept
   need not be the largest.
2. `icsbgc.cassis_boundary_from_predictions` (an ICS anchor that `cassis.pl` delimits): the first row of
   `<anchor>_all_predictions.csv`, the row upstream's `CassisToClusters.py` takes ("the best hit", the table sorted by motif
   score).
3. The standalone CASSIS tool (`consolidation/parsers/cassis.py`, `read_cassis_anchor_results`): each `<first>_to_<last>` result
   directory `cassis.pl` writes is one cluster and one `RawBGC`; `cassis.pl` reports the most abundant upstream and downstream
   borders, and less abundant ones only when every more abundant one is too short or spans contigs (the parser's docstring,
   `cassis.pl` lines 2024-2130), so one anchor can give more than one record.
4. `consolidation/merger.py` (`ConsensusMerger._synthesize_component`): `cassis_boundaries` is the span of the first `CASSIS`
   record of the group (T33); `cassis_boundary_evidence` lists every prediction of antiSMASH's CASSIS and of `cassis.pl` and is
   "never chosen between" (T259); the BGC's span is the union of its records' spans (`calculate_boundary_span`).
5. antiSMASH's region itself (`consolidation/parsers/antismash.py`): antiSMASH grows its region over the CASSIS predictions it
   keeps. That is upstream's rule, not a FunSuite choice, and stays.

## Task card

Files: `src/funsuite_bgc_np/icsbgc.py` (`antismash_cassis_border`, `antismash_border_note`, `cassis_boundary_from_predictions`),
`src/funsuite_bgc_np/consolidation/parsers/icsbgc.py` (the method texts), `src/funsuite_bgc_np/consolidation/parsers/cassis.py`,
`src/funsuite_bgc_np/consolidation/merger.py`, `tests/test_icsbgc.py`, `tests/test_cassis.py`, `tests/test_consolidation.py`,
`docs/bgc_mining.md`, `docs/data_dictionary.md` §2.A, `README.md` (the icsbgc and CASSIS outputs).

Do:
1. Confirm the list above against the code and find any other place that picks one CASSIS prediction among several for an
   anchor (search `in_antismash_region`, `predictions[0]`, "first row", `cassis_boundaries`); list each in the Outcome with its
   file and function.
2. At each, keep the prediction with the most genes, counted in the annotation the prediction was made on (antiSMASH's record
   for antiSMASH's CASSIS, `cassis.pl`'s annotation for `cassis.pl`); among predictions with the same number of genes keep
   upstream's own order, so nothing changes where upstream's choice already has the most genes. This departs from upstream
   (Fungal_ICSBGCs' first row, antiSMASH's ranking, `cassis.pl`'s most abundant borders), so the record says so:
   `boundary_method` keeps the tool that made the borders (`upstream:cassis@<commit>`, `upstream:antismash-cassis@<version>`),
   and the choice is named `funsuite-heuristic:<name>` in `boundary_note` and the metadata, with the number of predictions and
   the upstream rank of the one kept. Every prediction stays in `cassis_boundary_evidence` (T259).
3. For a standalone CASSIS anchor with several result directories, apply the same rule to the record consolidation takes (the
   others stay as boundary evidence) and say it in `docs/bgc_mining.md`.
4. Measure base against branch on the host's trees (xanthocillin on Af293 chromosome 5, T260's measurement; Af293 chromosome 6
   `NC_007199.1` with antiSMASH's `full` profile and icsbgc; an anchor with more than one prediction of each kind): per anchor
   its predictions, the one each build keeps, and the genes of each consolidated BGC. Xanthocillin keeps its 8 genes.

Verify:

```bash
python -m pytest tests/test_icsbgc.py tests/test_cassis.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

Commit: `feat(consolidation): keep the CASSIS prediction with the most genes for each anchor`

## Outcome

Built on `origin/main` `9815f9a6` (T259, T260, T321 merged). The rule is one constant and one function,
`consolidation/parsers/cassis.MOST_GENES_SELECTION = "funsuite-heuristic:most-genes"` and `most_genes_index` (the
largest count, the first of equal ones in the producer's order; `None`, never a guess, when a count is missing).

**Step 1, the places that choose among CASSIS predictions of one anchor** (searched `in_antismash_region`,
`predictions[0]`, "first row", `cassis_boundaries`, `best hit`, `most abundant`, `.predictions.get(`; nothing else picks
one: `bgc_annotate/antismash_harvest._cassis` reads every prediction as facts, `etl.py` / `genome_io.py` only export
`cassis_boundaries`, `cassis.split_anchors_by_antismash` only counts):

1. `icsbgc.antismash_cassis_border` (an ICS anchor antiSMASH's `--cassis` delimited): **changed.** Was the first
   prediction antiSMASH kept in its region; now the one with the most genes as antiSMASH counted them (its `genes`
   qualifier, `ClusterPrediction.genes` of `antismash/detection/cassis/cluster_prediction.py`, read from the installed
   antiSMASH 8.0.4 source), ties to antiSMASH's order. `AntismashCassisBorder` gains `rank`, `gene_count`, `problem`; a
   prediction without a gene count leaves the anchor-only locus with a note. The locus records `boundary_selection`
   (`funsuite-heuristic:most-genes`) and `boundary_rank` (two new summary columns after `cassis_predictions`, read into
   the icsbgc evidence `metadata`), and a new `boundary_note`; `BOUNDARY_RULE_ANTISMASH` says the rule. The run options
   gain `antismash_cassis_selection` when an antiSMASH output is read, so a T260 output is not reused.
2. `icsbgc.cassis_boundary_from_predictions` (an ICS anchor `cassis.pl` delimits, icsbgc's own run or T321's reuse of the
   standalone run): **not changed, decision card T390.** The table holds one row per MEME motif, not alternative results;
   its row with the most genes is the first in 3 of the host's 22 non-empty tables, and xanthocillin's is row 38 of 83,
   31 genes (`AFUA_5G02460`-`AFUA_5G02760`) against the published 8 of the first row: the literal rule would grow
   xanthocillin from 8 to 31 genes whenever icsbgc delimits it with `cassis.pl`, the opposite of what the note protected.
   Loci keep the first row and now record `boundary_rank` 1 (`boundary_selection` empty).
3. `consolidation/parsers/cassis.py` (standalone CASSIS, `read_cassis_anchor_results`): **changed.** One `CASSIS`
   `RawBGC` per anchor (was one per result directory): the cluster with the most genes of `annotation.tsv` inside its
   span (`annotation_gene_count`), ties to `cassis.pl`'s own order (`rank_cassis_clusters`: border abundance, then the
   first table row naming the border, which is how `cassis.pl` orders its stdout results table; checked equal to the
   printed table on 29 real runs, 11 with 2 to 4 clusters). `metadata.boundary_selection` lists every cluster (genes,
   abundances, rank); every cluster stays a `CassisBoundaryEvidence` with the kept record's `source_id`; a
   `tool_runs["CASSIS"].notes` sentence names the clusters that are evidence only.
4. `consolidation/merger.py` (`cassis_boundaries`, the first `CASSIS` record): code unchanged; since an anchor now has one
   record it is that anchor's cluster with the most genes, and a second record would be another anchor's (a choice
   between anchors, asked as T390's second question).
5. `consolidation/parsers/antismash.py` (antiSMASH's region): unchanged, antiSMASH's own rule.

**Measured, base `origin/main` `9815f9a6` against this branch** (APFS clones in `scratchpad/T369/live`; `funsuite
consolidate --skip-mibig-blast --skip-bigscape --cpus 2`, code path asserted per side; for chromosome 5 `funsuite icsbgc
--antismash-dir` rerun per side with MEME 4.11.2 from the T257 scratch env, no `cassis.pl` run):

- Af293 chr5 `NC_007198.1`, xanthocillin `AFUA_5G02660`: antiSMASH's 2 predictions hold 2 genes (best, dropped) and 8
  (kept). Both builds: 685,654-700,845, `AFUA_5G02610`-`AFUA_5G02670`, **8 genes**; branch adds `boundary_selection`,
  `boundary_rank` 2 and the new note. With T260's `cassis.pl` run of the anchor placed as a standalone CASSIS output:
  CASSIS predictions 2 to 1 (kept `AFUA_5G02610_to_AFUA_5G02690`, 9 genes, rank 2, over the 2-gene rank 1); 9 BGCs,
  same spans, genes, tools, tiers; GenBank exports lose the 2-gene `cand_cluster`, TSV and GFF3 identical.
- chr6 `NC_007199.1`, T260's composed tree (six standalone anchors): CASSIS predictions 8 to 6 (`AFUA_6G03480` keeps
  the 5-gene rank 2 over the 1-gene rank 1; `AFUA_6G08560` its 15-gene rank 1); 9 BGCs, same spans, genes, tools, tiers,
  `cassis_boundaries`; TSV and GFF3 identical. T260's current tree: byte-identical exports.
- GCF_000585535.1 (16 standalone anchors, T366's tree): CASSIS predictions 23 to 14 (5 anchors with 2 or 4 clusters); 45
  BGCs, same spans, genes, tools, tiers; `cassis_boundaries` / TSV `cassis_refined_bounds` moves to the cluster with the
  most genes in 3 BGCs: `BGC_007` 2,897,629-2,921,051 to 2,897,629-2,927,504 (`A1O5_01018`, 11 to 13 genes), `BGC_008`
  3,407,420-3,439,760 to 3,407,420-3,446,146 (`A1O5_01207`, 8 to 11), `BGC_019` 1,173,091-1,191,760 to 1,173,091-1,197,619
  (`A1O5_05448`, 10 to 14); GenBank exports lose 9 `cand_cluster` features. Place 1 does not apply (antiSMASH ran no
  `--cassis` on this genome).
- **No BGC's span or gene count changed** on any tree: an anchor's cluster with the most genes contains its others here,
  so the merger's old union was that cluster.

Verified: the card's tests (570 passed in the three files), the full non-integration suite, ruff (0), the web suite
(docs read by `dataIngestion.test.mjs`), and 5 mutants (first-kept, ties to the last, `cassis.pl`'s first cluster,
clusters by name, no missing-count check) each fail 2 to 5 tests. Not verified: a live `cassis.pl` run (none needed: the
outputs existed), a Snakemake or web run (no workflow or web change; the parser and icsbgc are shared by all paths).
