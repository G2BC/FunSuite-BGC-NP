# T594 · eggNOG-mapper: a lower DIAMOND sensitivity or a Fungi-only database for another 2 to 6 times (decision card)

**Status:** decided 2026-10-30 (option E with B + D: an opt-in fast preview); build pending

**Feature:** Step 2 · BGC Annotate · annotator `eggnog_mapper` · speed · touches T593

This is a decision card. Nothing in it is decided until the user answers. A decision card changes no code.

## Finding

After T593 (1 DIAMOND index chunk, 5,000-protein chunks: 2.6 times less CPU, rows unchanged but one weak seed in 27 proteins) a search costs about 7,000 CPU-s (about 18 minutes on this Mac, 10 CPUs). Two further levers exist; both change rows. Measured on the 27 proteins of SSB000029.1 and on Af293's 1,065 BGC proteins (CPU-s of the whole `emapper.py` run; the reference is T593's setting: 7,316 and 7,025):

| setting | CPU-s (27 / Af293) | what changes |
|---|---|---|
| `--dmnd_sensmode default` (ladder `faster, fast, linclust-40, default`) | 2,607 / 3,235 | 27 proteins: 21 of the 22 hits (the weak 30.9 %-identity seed is lost; the 4-chunk run of T271 did not find it either). Af293: the same 1,061 seeds, 2 with another best hit, 1 protein's orthologous groups differ, no KEGG ortholog, GO term or EC |
| `--dmnd_sensmode mid-sensitive` | 4,141 / 4,255 | the same rows as `default` on both sets |
| `--dmnd_iterate no` (one pass at `sensitive`) | 2,275 / 5,328 | 27 proteins: 22 hits, 4 with another and higher-scoring best hit (the iterated search stops at the first level that aligns a query, so its seed is not always the best); Af293: 9 of 1,061 seeds change, 1-3 of 1,027 proteins differ in orthologous groups, KEGG ortholog, GO, EC, name, COG category or pathway |
| **Fungi-only database** | 1,156 / 1,204 | see below |

**Fungi-only database.** Upstream has no tool for it on eggNOG 7: eggNOG-mapper 3.0.0-beta6's `create_dbs.py` is the v2 script (it downloads eggNOG 5's `e5.proteomes.faa`, 9 GB, and `e5.taxid_info.tsv`, whose protein ids are not the integer ids of eggNOG 7's database), and eggNOG 7's data release ships no proteome FASTA or taxid table. A scratch build (not upstream's tool): `diamond getseq` of the installed `eggnog_proteins.dmnd`, kept for the proteins whose taxid `eggnog.db`'s `protein_names` table puts under Fungi (taxid 4751 in `eggnog.taxa.db`), then `diamond makedb`; ids unchanged, so `emapper.py --dmnd_db` annotates as before. Build 116 s + 63 s (load 20), 7,004,677 proteins (11.8 %), 3.15 G letters (14.6 %), **3.3 GB against 23.2 GB**; search 5.8-6.3 times less CPU, 339-385 s wall at a load of 20-33 (the 78 s annotation phase is unchanged and becomes a fifth of the run). Results against the whole database: Af293 (a fungus well covered by eggNOG): the same 1,061 seeds, 14 of them another fungal protein at the same identity, 1 protein's orthologous groups differ, no KEGG ortholog, GO term or EC lost. SSB000029.1: the same 22 seeds, 2 changed; **one protein whose best seed in the whole database is a bacterium (56.2 % identity) takes a fungal seed at 52.1 % and loses its 9 KEGG orthologs and 24 GO terms**, so 1 of 22 proteins loses function transferred from a non-fungal ortholog (the bacterial-like enzymes of BGCs are the proteins at stake; the E-values are those of the smaller database, lower, so a hit near the 0.001 cut-off can appear). The derived file would be a new setup step (`funsuite setup --tools eggnog`, pinned by the sha256 of the FASTA the installed database yields), a new `--dmnd_db`, and a change of the cache key.

## Options

- **A (T593 as built):** keep `sensitive` + `--iterate` on the whole database. Most sensitive; about 18 minutes per search.
- **B:** `--dmnd_sensmode default`: 2.2-2.7 times less. Loses the weakest seeds (1 of 22 here); Af293 is a best case, the unknown genomes (T441's held-out set) are where weak hits live, so measure it there first.
- **C:** `--dmnd_iterate no`: better-scoring seeds, but 4 of 22 seeds change; the saving is 3.1 times on 27 proteins and only 1.3 on Af293.
- **D:** a Fungi-only database: about 6 times less and the least memory; loses transfers from non-fungal orthologs (the case above) and needs the derived file at setup. Combined with B the search would take about a minute.
- **E:** B or D only for a fast "preview" run, the full database for the reported rows (two cache keys).

## Recommendation

A for the reported rows; D (or B) as an opt-in fast mode only after T441's held-out genomes show how many proteins lose a non-fungal seed. The user decides.

## Decided

The user's answer of 2026-10-30: **option E, with `--dmnd_sensmode default` and the Fungi-only database together** ("Option E --dmnd_sensmode default + Fungi DB").

- The default, and every reported row, stays option A (T593's setting: `sensitive` with `--iterate`, the whole eggNOG 7 database).
- A fast preview is opt-in: eggNOG-mapper searches the Fungi-only database (derived at setup from the installed `eggnog_proteins.dmnd`, kept to the proteins `eggnog.db` places under Fungi, taxid 4751, pinned by sha256) at `--dmnd_sensmode default` (about a minute a search instead of about 18).
- The preview has its own cache key, and its rows and run record say that they come from the preview (Fungi-only database, lower sensitivity), so a preview is never taken for, or served as, the reported rows; it loses function transferred from non-fungal orthologs (1 of 22 proteins of SSB000029.1 lost 9 KEGG orthologs and 24 GO terms).

## Task (after the answer)

Record `## Decided`; build the chosen option in `TOOL_DEFAULTS["eggnog_mapper"]` (and, for D, a setup step), keep the options in the cache key, update `docs/bgc_annotate.md` §18 item 10.
