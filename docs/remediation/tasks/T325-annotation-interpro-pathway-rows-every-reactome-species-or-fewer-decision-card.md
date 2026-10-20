# T325 · Annotation: InterPro's pathway rows, every Reactome species or fewer? (decision card)

**Status:** done (t325-annotation-fungal-pathways-only, this commit; option B built: `interproscan_ingest` writes a `pathway` row for every MetaCyc pathway and every Reactome event of a fungal species, read from the stable id against a pinned table of Reactome's species codes, and counts every other cross-reference in its summary; verified by 64 unit tests of the annotator, the full unit tier (4,504 passed), ruff 0, an integration test on the installed InterPro 110.0 and a live `funsuite bgc-annotate` on T316's real tree with T316's InterProScan and `smips.pl` outputs replayed (56,309 pathway rows to 5,723; every other row and table byte-identical); not verified: a fresh real InterProScan run with the new cache key, which by design runs InterProScan again, 82 min here; follow-up card T333)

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

Built on `t316-interproscan-on-bgc-proteins-in-bgc-annotate` (b017f65), 2026-10-20.

**The rule** (`funsuite-heuristic:fungal-pathways`, spec §12.3 "The pathway rule", with its sources):

- *How an event's species is read.* InterProScan's JSON (`pathwayXRefs`: `name`, `databaseName`, `id`) and InterPro's own
  `data/interpro/110.0/pathways.json` (id -> database code and name) give no species, so it is read from the stable id.
  Reactome's FAQ "Explain the identifiers associated with entities and events"
  (https://reactome.org/documentation/faq/37-general-website/201-identifiers): `R-<three-letter species code>-<DB_ID>`,
  the code of a manually annotated event being the species in which it occurs and that of a computationally inferred
  event the model organism's.
- *The pinned table* (`REACTOME_SPECIES` in `interproscan_ingest.py`, with `REACTOME_SPECIES_SOURCE`): Reactome Content
  Service release 97, read 2026-10-20: the 16 species of `/data/species/main` (exactly the 16 codes of the 14,022
  Reactome events in InterPro 110.0's `pathways.json`) and the two fungal species of `/data/species/all`, `CAL`
  (*Candida albicans*) and `PCH` (*Penicillium chrysogenum*), which have no event in release 97
  (`/data/pathways/top/<taxon>` is 404). Reactome's data is CC0.
- *What counts as fungal:* NCBI Taxonomy lineage under Fungi (taxid 4751), read from NCBI E-utilities the same day:
  `SCE` 4932, `SPO` 4896, `CAL` 5476, `PCH` 5076 (`DDI`, Amoebozoa, and `PFA` are not fungi). Every top-level pathway of
  *S. cerevisiae* and *S. pombe* is `isInferred` in release 97 (orthology projections of human events): written in the
  spec, the rows stay E3 hints.
- *Counted, never dropped silently:* `metadata.annotator_summaries.interproscan_ingest.pathways` gives every cross-reference
  (`cross_references` = `kept` + `left_out`, per locus tag as the table counts rows) and `by_group` per `MetaCyc` /
  `Reactome:<code>` / other database (kept, species, NCBI taxon, fungal, cross-references, genes, why). A code the table
  does not hold, an id that is no Reactome stable id or another database is also a note (`bgc_annotate_warnings`).
- *Qualifiers:* a kept row is InterPro's, unchanged (`upstream:InterProScan@<version>`, same `evidence_id`), plus
  `selected_by` and, for Reactome, `species_code`, `species`, `ncbi_taxon` (spec §12.1).

**Cache.** The runner's cache key is one key for the tool run and its reading (§2.1), so `INGEST_VERSION` goes to 3 and
the rule's text and fungal codes are in the parameters: rows made by another rule are never served (a test patches the
table and sees the chunk run again). The cost: a tree annotated before T325 runs InterProScan once more on every BGC
protein (82 min on Af293 chromosome 6). Follow-up card **T333** (decision card) proposes a reading key so a change of
reading re-reads the kept raw files instead.

**Measured** (Af293 chromosome 6, `NC_007199.1`, a copy of T316's real tree, 177 BGC proteins; `funsuite bgc-annotate`
with the five annotators and the worktree's code; InterProScan's and `smips.pl`'s processes replayed from T316's cached
chunk of the same proteins into the chunk the new cache key names, everything else real: a script that replaces
`interproscan_ingest.run_interproscan_on_proteins` and `cassis.run_smips_on_interproscan_run` by a copy of that chunk's
files and calls `cli.main(["bgc-annotate", ...])`):

| | T316 | T325 |
|---|---:|---:|
| `interproscan_ingest` rows | 58,735 (27.2 MB TSV, 46.2 MB cache chunk) | 8,149 (4.9 MB, 7.8 MB) |
| `pathway` rows | 56,309 on 117 genes | 5,723 on 109 genes |
| MetaCyc | 1,427 (42 genes) | 1,427 |
| Reactome *S. pombe* / *S. cerevisiae* | 2,195 / 2,101 (100 genes each) | 2,195 / 2,101 |
| Reactome, 14 other species | 50,586 (human 13,720, mouse 8,748, rat 7,033, fly 4,133, cow 3,845, worm 3,568, *Dictyostelium* 2,537, zebrafish 2,290, pig 1,401, chicken 1,290, *Xenopus* 942, dog 753, *Plasmodium* 273, *M. tuberculosis* 53) | 0 rows, all 50,586 counted in `pathways.by_group` |

The 2,426 rows of the other feature types are T316's byte for byte, and each kept pathway row differs from T316's only by
the added qualifiers. The tables of `antismash_harvest`, `context_ingest`, `localization` and `transcription_factors`,
the two derived tables and `bgc_annotate/interproscan/` are byte-identical (the assembled record but for the chunk's name,
which the cache key gives). No note (every cross-reference placed). The run: 7.7 s, 0.41 GB, cache 1 chunk run, 0 reused
(T316's chunk, key `dba4a4de...`, was not served; new key `85c2ac96...`); a cached re-run 4.3 s, 0 chunks, no tool call,
every file byte-identical. 11,941 of the 14,435 (gene, Reactome event) pairs have no fungal copy; 8 genes keep no pathway
row (AFUA_6G03375, AFUA_6G07220, AFUA_6G08630, AFUA_6G09505, AFUA_6G09745, AFUA_6G11970, AFUA_6G11980, AFUA_6G13890).

**Not verified:** a real InterProScan run under the new key (by design the same tool run; it would take 82 min here).
