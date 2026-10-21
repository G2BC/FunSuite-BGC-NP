# T369 · CASSIS: where several predictions delimit one anchor, the consolidation keeps the one with the most genes

**Status:** todo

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

(empty until the card is run)
