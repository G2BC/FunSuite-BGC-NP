# T593 · eggNOG-mapper: a faster setting without changing the rows

**Status:** done (t593-eggnog-mapper-speed, this commit; measured on this Mac with the installed eggNOG-mapper 3.0.0-beta6, DIAMOND 2.1.24 and the eggNOG 7 data; unit tier and ruff green; unverified: a web job and a Snakemake run end to end with the new defaults, a host with another memory size, a genome that is not in eggNOG; the result-changing options and the Fungi-only database are measured and NOT adopted: decision card T594)

**Feature:** Step 2 · BGC Annotate · annotator `eggnog_mapper` · speed

Annotators · effort S · depends on: T271, T478

The user's request (2026-10-30): "eggnog_mapper is also slow. check it for a faster setting", and, later the same day, "is it possible to create a fungi only subset of eggNOG database to improve eggNOG-mapper speed?".

## Finding

The cost of the annotator is DIAMOND's search of the 21.6 G-letter database: `emapper.py`'s annotation phase is 78 s wall for 1,061 seeds (22 s to load the taxid cache, 32 s of setup of ten workers, 24 s at exit; `--cpu 2` is slower, 108 s) and beta6 has no `--dbmem`. The search is `diamond blastp --sensitive --iterate --algo 1` (query-indexed: `emapper.py` picks it for a query file under 5 MB); the ladder is `faster, fast, linclust-20, default, sensitive`, 50 passes (1 + 1 + 30 + 2 + 16 seed shapes) over each of 11 reference blocks of 2 G letters, and **each pass builds the block's reference seed array again, once per index chunk**. FunSuite fixed DIAMOND's own 4 index chunks (T271), which quadruples that work for nothing; the number of query proteins hardly matters (a search of 27 proteins costs as much as one of 1,065).

## Measured (Apple M5, 10 CPUs, 32 GB; other jobs ran at the same time, so CPU-s is the comparison; whole `emapper.py` run, user + system CPU-s)

| run | CPU-s | wall | peak memory | hits |
|---|---|---|---|---|
| 27 proteins of SSB000029.1, 4 chunks, block 2 (until T593) | 18,365 / 18,988 | 2,862 s (load 13) / 3,891 s (load 12-29) | 5.5 GB | 21 (the user's own job: the same 21) |
| same, **1 chunk, block 2** | **7,316** (7,110) | 1,093 s (load 4-12) | 5.5-8.0 GB | 22 |
| Af293's 1,065 BGC proteins, 1 chunk | 7,025 | 1,527 s (load 19-28) | 6.0 GB | 1,078, identical to the 4-chunk run |
| 5,000 proteins (those 1,065, the 27 and 3,908 more of Af293), 1 chunk | 9,136 | 1,375 s (load 15) | 5.6 GB | the two subsets' hits identical to their own runs |

The first pass alone (`--fast`, 27 proteins): 4, 2 and 1 chunks cost 301, 209 and 138 CPU-s at 2.8-3.1 GB; block sizes 2, 4, 6 and 8 at 1 chunk cost 138, 142, 146 and 152 CPU-s and 3.1, 5.4, 7.1 and 8.2 GB: a larger block only costs memory here (upstream's 32 GB rule, block 4 with 2 chunks, gives about 40 GB by its own formula). Not a lever: `--temp_dir` (1.4e-5 GB of temporary files), `--dmnd_top` (upstream's 1 is already `--top 0`), `--cpu`, `--dmnd_algo`. Not tried: `diamond makeidx` (a seed index of the database, far larger than it, and not an eggNOG-mapper option), `--dmnd_algo ctg` (upstream: a sensitivity trade-off), the MMseqs2 mode, `--query_cover` / `--subject_cover` (filters after the search).

**Identity.** At 1 chunk the four files of Af293's chunk (`.hits`, `.seed_orthologs`, `.annotations`, `.dropped`: 1,078, 1,061, 1,027 and 34 lines) are identical line for line to the 4-chunk run; a protein's hits are the same alone or among 5,000. **One difference:** the 27 proteins gain one weak seed (30.9 % identity, E-value 2.3e-9, found only by the last, `sensitive` step); the other 21 hits are identical. So the number of chunks decides a rare weak hit and **stays in the cache key** (a pure performance knob could not be kept out of it): a tree cached before T593 is searched once more, at 2.6 times less cost.

## Changed

- `defaults.py` `TOOL_DEFAULTS["eggnog_mapper"]["dmnd_index_chunks"]` 4 -> 1 (block size stays 2.0), the measurement in its comment; fixed constants, so a run does not depend on the host (a 16 or 24 GB host runs the same: DIAMOND's 3-8 GB).
- `bgc_annotate/eggnog.py` `chunk_size` 2,000 -> 5,000 (one search costs the same up to a few thousand proteins; three chunks of 2,000 cost three searches). `emapper.py` keeps the query-indexed search while the query file is under 5 MB (5,000 proteins of 500 residues: 2.6 MB), its double-indexed one above.
- The run record names the setting: `options` of the report's summary, the cache manifest and `funsuite eggnog`'s record carry `dmnd_block_size` and `dmnd_index_chunks`.
- Docs: `docs/bgc_annotate.md` §18 items 4 and 10, `CLAUDE.md`, `README.md`, the CLI help and the comments that named DIAMOND's own block size and index chunks. Tests: `tests/test_annotation_eggnog.py` (the options and arguments, the chunk size, and the index chunks in the cache key).

## Not adopted (they change rows)

`--dmnd_sensmode default` / `mid-sensitive` and `--dmnd_iterate no`, and a Fungi-only database: measured in this card, decided in **T594**.

## Verify

```
conda activate funsuite-bgc-np
python -m pytest tests/test_annotation_eggnog.py -m "not integration" -q
ruff check src workflow tests
# the search on a protein FASTA (a sample directory works too: funsuite eggnog results/<sample>):
funsuite eggnog --fasta proteins.faa --output out/eggnog --cpus 10
```
