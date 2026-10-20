# T325 · Annotation: InterPro's pathway rows, every Reactome species or fewer? (decision card)

**Status:** todo (decided 2026-10-20, decision 41: option B, keep MetaCyc and the Reactome events of fungal species only)

**Feature:** BGC Annotate (Step 2)

BGC Annotate (Step 2) · effort S once decided · depends on: T268 (stacked below) · decisions 31, 38 · spec `docs/bgc_annotate.md` §4.1, §5, §12

**Order.** Before T279 (reconciliation reads every evidence row) and T280 (exports).

This file is self-contained. Read only this file, `AGENTS.md`/`CLAUDE.md`, `docs/bgc_annotate.md` §12 and the files listed under **Files**.

## Decided (the user, 2026-10-20, decision 41)

- Option B: "keep only fungal reactome pathways plus MetaCyc." The `interproscan_ingest` annotator (T268) writes a `pathway` row only for a MetaCyc pathway or a Reactome event of a fungal species; the rule (how a Reactome event's species is read and what counts as fungal) is written in the spec (§12) with its source, and the other cross-references are counted in the run summary, not dropped silently.

## Why this card exists

T268's `interproscan_ingest` writes one `pathway` row per pathway the InterPro entries of a protein's matches
cross-reference (`--pathways` of the genome-wide InterProScan run, decision 32), exactly as InterPro gives them. InterPro
cross-references an entry to MetaCyc pathways and to **Reactome events of every species Reactome projects them to**: one
entry lists the same Reactome event for human, mouse, rat, cow, zebrafish, fly, worm, *Dictyostelium*, *S. cerevisiae*,
*S. pombe* ... (`R-HSA-5423646`, `R-MMU-...`, `R-SCE-...`), so a fungal protein gets the human, mouse and rat copies of each.

Measured by T268 on Af293 chromosome 6 (NC_007199.1, the 177 genes of 9 consolidated BGCs, T267's tree):

| Rows of `interproscan_ingest` | Count |
| --- | ---: |
| every row | 58,722 (27 MB of TSV, a 46 MB cache chunk) |
| `pathway` | 56,309 on 117 genes (96 %) |
| of which Reactome | 54,882, over 16 species: human 13,720, mouse 8,748, rat 7,033, fly 4,133, cow 3,845, worm 3,568, *Dictyostelium* 2,537, zebrafish 2,290, *S. pombe* 2,195, *S. cerevisiae* 2,101, pig 1,401, chicken 1,290, *Xenopus* 942, dog 753, *Plasmodium* 273, *M. tuberculosis* 53 |
| distinct (gene, Reactome event number) | 14,435 |
| fungal species only (*S. cerevisiae*, *S. pombe*) | 4,296 |
| MetaCyc | 1,427 |

A whole genome's BGC genes (a few hundred to about a thousand) would give hundreds of thousands of pathway rows. They are
E3 hints, and no policy of spec §6.2 reads them yet (the primary-metabolism filter P4
reads eggNOG's KEGG orthologs, T271).

## Options

- **A. Keep every row (today).** Faithful to InterPro; the size above; T279 and T280 filter what they use.
- **B. Keep MetaCyc and the Reactome events of fungal species (`R-SCE-`, `R-SPO-`) only, count the others in the summary.**
  About 10 times fewer pathway rows (5,723 here). A FunSuite filter on upstream facts: the rows keep `method`
  `upstream:InterProScan@...`, and the filter is named in the qualifiers and the spec.
- **C. One row per Reactome event (its number), listing the species InterPro gives.** 14,435 + 1,427 rows here; the
  `feature_id` is no longer a Reactome stable id, so it needs a FunSuite id form and a contract note.

Recommendation: **B**, because the evidence is about fungal genes and the other species' copies of an event say nothing more
than the fungal copy (an event InterPro lists with no fungal copy is then dropped and counted); keep A if the user
prefers the raw cross-references and accepts the size.

## Files

`src/funsuite_bgc_np/bgc_annotate/interproscan_ingest.py`, `tests/test_annotation_interproscan.py`, `docs/bgc_annotate.md`
(§12), `docs/data_dictionary.md` (§8, if the qualifiers change).

## Outcome

(empty until the card is run)
