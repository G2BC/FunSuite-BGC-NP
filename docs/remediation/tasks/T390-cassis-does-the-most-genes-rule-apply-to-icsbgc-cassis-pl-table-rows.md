# T390 · CASSIS: does the most-genes rule apply to the rows of icsbgc's `cassis.pl` table?

**Status:** done (decided 2026-10-21, decision 44: option A, keep cassis.pl's first table row; T369 already keeps it, nothing to change)

**Feature:** Step 1: one run per tool (follow-up of T369)

BGC Mining · effort S once decided · depends on: T369 · spec: decision 42 (C231), `docs/bgc_mining.md` "The CASSIS
prediction with the most genes (T369, decision 42)"

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `.claude/rules/backend.md`, the section named
above and the files listed under **Files**.

## Decided (the user, 2026-10-21, decision 44)

- Option A, keep the first row (the recommendation): icsbgc keeps Fungal_ICSBGCs' first-row rule for `cassis.pl`'s per-motif table, so xanthocillin stays 8 genes. T369 left that rule unchanged, so nothing changes. The optional second question (`cassis_boundaries` taking the record with the most genes when one BGC holds records of different anchors) was not put to the user and stays open here.

## Why this card exists

The user's note of 2026-10-21 (decision 42, C231) on "an isocyanide anchor takes antiSMASH's kept CASSIS prediction, not
its 'best' one, which would have shrunk xanthocillin from 8 genes to 2": **"keep the largest number of genes in the
consolidation."** T369 applied it where FunSuite chooses among the *results* a tool reports for one anchor: antiSMASH's
CASSIS predictions of an ICS anchor (`icsbgc.antismash_cassis_border`) and the clusters `cassis.pl` reports for one
anchor of standalone CASSIS (`consolidation/parsers/cassis.py`). Measured on the host, it changes no BGC span or gene
count, and xanthocillin keeps its 8 genes.

T369 did **not** apply it to the third place its card listed, because the result there contradicts the note's own
example: `icsbgc.cassis_boundary_from_predictions`, the borders of an ICS anchor `cassis.pl` delimits (when antiSMASH
did not, i.e. the anchor is not an antiSMASH core gene, or antiSMASH ran a profile without `--cassis`, or none ran;
also the standalone run's table that icsbgc reuses since T321). Fungal_ICSBGCs (`CassisToClusters.py`) takes the
**first row** of `<anchor>_all_predictions.csv`. That table is not a list of alternative results: it holds **one row per
MEME motif** that passed the frequency filter, the island that one motif gives, sorted by motif score. `cassis.pl`'s
own result is the most abundant borders over all rows (the `CLUSTER/<first>_to_<last>/` directories). The row with the
most genes is a single motif's widest island.

Measured on the host's 22 non-empty tables (2026-10-21; xanthocillin's in icsbgc's run of Af293 chromosome 5, the six
chromosome 6 anchors of T260's composed standalone run, the 14 of GCF_000585535.1's standalone run and its icsbgc anchor
`A1O5_06849`): the first row has the most genes in 3. Examples, genes of the first row, of the row with the most genes,
and of `cassis.pl`'s own result directories:

| Anchor | Rows | First row (Fungal_ICSBGCs) | Row with the most genes | `cassis.pl`'s clusters (most abundant borders) |
| --- | --- | --- | --- | --- |
| `AFUA_5G02660` (xanthocillin, chr5, icsbgc) | 83 | 8 (`AFUA_5G02610`-`AFUA_5G02670`, the published locus) | 31, row 38 (`AFUA_5G02460`-`AFUA_5G02760`, motif `+6_-12`, E = 4,500) | 2 (rank 1), 9 (rank 2) |
| `A1O5_05364` (GCF_000585535.1, icsbgc) | 72 | 6 | 19, row 18 | 12 |
| `A1O5_06849` (GCF_000585535.1, icsbgc) | 2 | 10 | 11, row 2 | four: 7, 10, 11 and 14 |
| `AFUA_6G09660` (gliotoxin, chr6) | 79 | 16 | 23, row 32 | 17 |
| `AFUA_6G07240` (chr6) | 108 | 19 | 34, row 69 | 6 |
| `AFUA_6G12050` (chr6) | 34 | 9 | 29, row 12 | 17 |

(Gene counts: the genes of the run's `annotation.tsv` wholly inside the span, `parsers/cassis.annotation_gene_count`.
Script: `scratchpad/T369/scripts/survey_tables.py` of the session that ran T369.)

## Decision needed (the user)

- **A (recommended): keep Fungal_ICSBGCs' first row.** The rows are per-motif candidates, not alternative results; the
  user's rule stays where a tool offers alternative results (antiSMASH's predictions, `cassis.pl`'s result directories),
  and icsbgc keeps reproducing the published loci (xanthocillin 8 genes). Nothing to build: close this card and drop the
  "card T390" mentions from the code and docs.
- **B: the row with the most genes** (T369's card read literally). Xanthocillin grows from 8 genes to 31 whenever icsbgc
  delimits it with `cassis.pl`; most ICS loci delimited by `cassis.pl` grow (6 to 19, 16 to 23, ...), each a deviation
  from Fungal_ICSBGCs recorded in `boundary_selection` / `boundary_note`.
- **C: the result directory with the most genes**, the rule standalone CASSIS follows since T369: icsbgc would read
  `cassis.pl`'s own result (most abundant borders) instead of the first row, then keep its cluster with the most genes
  (`rank_cassis_clusters` + `most_genes_index`). Xanthocillin becomes 9 genes (`AFUA_5G02610`-`AFUA_5G02690`), one more
  than the published locus; icsbgc and standalone CASSIS then give one anchor the same borders. A deviation from
  Fungal_ICSBGCs, recorded.

A second, smaller question, answer only if wanted: `ConsolidatedBGC.cassis_boundaries` is the span of the *first*
`CASSIS` record of a BGC (`merger.py`). Since T369 an anchor has one record, so a second record is another anchor's
(none on the host's trees). Should it be the record with the most genes instead of the first? Recommendation: yes, the
same rule, a one-line change with a test.

## Task card (after the decision)

Files: `src/funsuite_bgc_np/icsbgc.py` (`cassis_boundary_from_predictions`, `_apply_cassis_boundary`, module docstring),
`src/funsuite_bgc_np/consolidation/parsers/icsbgc.py` (`BOUNDARY_RULE`), `src/funsuite_bgc_np/consolidation/merger.py`
(second question only), `tests/test_icsbgc.py`, `tests/test_consolidation.py`, `docs/bgc_mining.md`,
`docs/data_dictionary.md` §2.A and §6, `README.md` (icsbgc).

Do (B or C): apply the chosen rule in `cassis_boundary_from_predictions` with `most_genes_index` (counts with
`annotation_gene_count` on the gene table the table names: icsbgc's own `boundaries/annotation.tsv`, or the standalone
run's), set `boundary_selection` / `boundary_rank` and a `boundary_note` stating the deviation; add
`icsbgc_selection` to `icsbgc_run_options` so outputs made with the first-row rule are not reused; measure on the
host's trees (the xanthocillin table in `scratchpad/T260/chr5/base/.../icsbgc/boundaries`, GCF_000585535.1's
`A1O5_05364` / `A1O5_06849` in `scratchpad/T366/tree2`), base against branch, every locus's genes before and after.

Do (A): remove the "card T390" sentences (`grep -rn T390 src docs README.md CLAUDE.md`), keep the text that the
first-row rule is Fungal_ICSBGCs'.

Verify:

```bash
python -m pytest tests/test_icsbgc.py tests/test_consolidation.py -q
python -m pytest -m "not integration" -q && ruff check src workflow tests
```

Commit: `feat(icsbgc): <the chosen rule> for an anchor cassis.pl delimits` (B/C) or `docs(icsbgc): keep Fungal_ICSBGCs' first row for cassis.pl tables` (A)

## Outcome

(empty until the card is run)
