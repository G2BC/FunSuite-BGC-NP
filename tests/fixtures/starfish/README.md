# Real starfish fixture: *A. fumigatus* Af293, single-genome Gene Finder chain

Genuine output of the upstream starfish toolkit, driven by the FunSuite wrapper
`funsuite starfish` (T30), not a hand-written approximation. The parser in
`src/funsuite_bgc_np/consolidation/parsers/starfish.py` (T31) and `tests/test_starfish_parser.py`
are bound to it. Two runs on the same assembly cover the two file sets `annotate` can write:

| directory | input | `annotate` set | what it exercises |
| --- | --- | --- | --- |
| `.` (this one) | the GenBank file, with 9,823 gene models | `filt_intersect` | `consolidate`; YR genes lifted over to input gene models (`gene_origin: existing`) |
| `no_gene_models/` | the FASTA alone | `filt` | `annotate` without `-g`, `consolidate` skipped, `sketch` on annotate's own `.filt.gff`; every captain `predicted` |

## Provenance

| item | value |
| --- | --- |
| tools | `starfish` 1.1.0 (conda `egluckthaler::starfish-1.1.0-py38_0`), `metaeuk` 6.a5d39d9 (`bioconda::metaeuk-6.a5d39d9-pl5321h6a68c12_4`), HMMER 3.3.2 (`bioconda::hmmer-3.3.2-hdbdd923_4`), bedtools 2.30.0 (`bioconda::bedtools-2.30.0-h468198e_3`), perl 5.32.1 (conda-forge). The manifest records the same versions from `starfish version`, `conda-meta/starfish-*.json`, `metaeuk version`, `hmmsearch -h` and `bedtools --version` |
| env | `conda create -y -n starfish -c egluckthaler -c conda-forge -c bioconda python=3.8 starfish=1.1.0` (the command the wrapper's pre-flight prints). FunSuite ran from `src/` of commit `966d48b` in a separate python 3.12 env holding the core dependencies of `pyproject.toml` |
| host | **linux/amd64 container on a macOS/arm64 machine**: Docker Desktop engine 29.7.2, image `condaforge/miniforge3:latest` (digest `sha256:3a41fcca7d6740df102951d9f122bf1a5f81170fdba234243060f72eb4891901`, Ubuntu 24.04.4, kernel `7.0.12-linuxkit`), x86-64 instructions emulated by Rosetta. No native Linux host was used |
| genome | `data/genomes/GCF_000002655.1/`: `GCF_000002655.1.gbff` for this run (the `.fna` and `.gff` next to it are ignored and listed in the manifest); `GCF_000002655.1_ASM265v1_genomic.fna` alone, copied into a folder named `GCF_000002655.1`, for `no_gene_models/`. 8 contigs, genomeID `GCF0000026551` |
| command | `PATH=/opt/conda/envs/starfish/bin:$PATH python -m funsuite_bgc_np.cli starfish /repo/data/genomes/GCF_000002655.1 --output-dir /work/results --threads 8 --sketch-merge-bp 10000 --log-dir /work/logs` (`/repo` = this repository, mounted read-only; `no_gene_models/`: `… starfish /work/fastaonly/GCF_000002655.1 --output-dir /work/fastaonly_run/results …`). The four commands it ran, with their argv, are in each `funsuite_starfish_run.json` |
| run date / runtime | 2026-09-24; 44 s (`.`) and 37 s (`no_gene_models/`) with 8 threads |
| result | 15 candidate captains on 7 of the 8 chromosomes (none on `NC_007195.1`), 15 `sketch` neighbourhoods `s00001`–`s00015` with one captain each. Families (best of 183 profile hits, all at E ≤ 0.001): `galacticaFam` 5, `prometheusFam` 5, `enterpriseFam` 2, `hephaestusFam` 2, `tardisFam` 1. In `.`, 9 captains carry the name of the input gene model they overlap and 6 keep the metaeuk name (`tyr4`, `tyr6`, `tyr7`, `tyr8`, `tyr11`, `tyr14`). Neighbourhood `s00002` also holds `AFUA_1G01080` and `AFUA_1G01090`, two input genes inside the span of captain `AFUA_1G01070`. `no_gene_models/` finds the same 15 metaeuk genes (byte-identical `.filt.old2new.ids`), named `tyr1`–`tyr15` |

No expected count was set before the run. These records are candidate captains, not Starships:
no element boundary exists in a single-genome run.

## Files (verbatim as starfish, hmmsearch and the wrapper wrote them)

| file | writer | what it is |
| --- | --- | --- |
| `funsuite_starfish_run.json` | wrapper | run manifest: `scope: "single-genome"`, `genome_id`, `separator`, the argv, start and end of each command, tool versions, `method: upstream:starfish@1.1.0`, and the output paths the parser follows (relative to the run directory; the absolute `/repo` and `/work` paths are the container's) |
| `input/contig_map.tsv` | wrapper | `starfish_contig`, `contig`: the 8 contigs |
| `input/gene_map.tsv` | wrapper | `starfish_gene`, `gene_id`, `contig`, `start`, `end`, `strand`: the 9,823 input gene models (header only in `no_gene_models/`) |
| `geneFinder/GCF0000026551_tyr.filt_intersect.{gff,fas,ids}` (`.filt.*` in `no_gene_models/`) | `annotate` | the 15 YR genes: `mRNA` rows with metaeuk coordinates and `Name=<gene>`, their proteins, and `gene<TAB>tyr` |
| `geneFinder/GCF0000026551_tyr.filt_intersect.new2overlap.ids` | `annotate` | `<ome>_tyr<N><TAB><ome>_<input gene>`: the 9 renamed genes |
| `geneFinder/GCF0000026551_tyr.filt.old2new.ids` | `annotate` | `<metaeuk ID><TAB><ome>_tyr<N>`: every gene metaeuk predicted |
| `geneFinder/GCF0000026551.bed` | `sketch` | 17 rows (15 in `no_gene_models/`), 15 tagged `tyr` |
| `geneFinder/GCF0000026551.mat` | `sketch` | occupancy matrix, one row per neighbourhood |
| `geneFinder/GCF0000026551_tyr_vs_YRsuperfams.out` | `hmmsearch --tblout` | 183 hits of the 15 captains against the 14 `YRsuperfams.p1-512.hmm` profiles |

Omitted because the parser never reads them: `input/GCF0000026551.fasta` (29.8 MB) and
`input/GCF0000026551.gff3` (1.3 MB, both rebuilt from the genome), the consolidated GFF
(1.3 MB), the `ome2*.txt` control files (absolute container paths), annotate's intermediates
(`<ome>_tyr.{fas,gff}`, `.hmmout`, `.hmmout.ids`, `.intersect.gff`, `metaeukData/`,
`.metaeuk.log`), `.filt.{gff,fas,ids}` of the annotated run (superseded by `.filt_intersect.*`)
and the run log under `logs/`. Total committed: about 810 KB.

## Layouts pinned against these files

- **`sketch` BED is 1-based inclusive.** Columns 2 and 3 are the GFF columns 4 and 5 copied
  verbatim (`Print_bed` in `main/sketch`), not UCSC's 0-based start: every `tyr` row equals the
  `mRNA` row of the same `Name=` in the annotate GFF. Columns: contig, begin, end, gene, tags
  (`tyr` or `.`), strand (`+`/`-`), neighbourhood `<ome>_s<NNNNN>`, annotations. Column 8 is `.`
  on every row: it holds `field=value` pairs only with `sketch -a`, which FunSuite never passes.
- **`.mat` rows are one field wider than the header**: `sketch` prints `<hood>\t` and then
  `\t<count>` (`Print_matrix`), so the second field of every data row is empty. `size.bp` equals
  the neighbourhood span the parser computes from the BED (end − begin + 1).
- **`.ids`, `new2overlap.ids`, `old2new.ids`** are 2-column TAB tables with no header.
- **`hmmsearch --tblout`** is space-aligned. Column 1 is the captain, 3 the profile, 5 and 6 the
  full-sequence E-value and bit score. `#` lines open and close the table.
- The tutorial's family pipeline (`perl -p -e 's/ +/\t/g' | cut -f1,3,5 | grep -v '#' |
  sort -k3,3g | awk '!x[$1]++'`, with `LC_ALL=C`) gives byte-identical output with GNU `sort` 9.4
  (the container) and macOS `sort` 2.3-Apple, on this table and on synthetic ties.

## Also checked on this host (no file kept)

- **2026-10-30, T569 (board decision 65, U28: the latest MetaEuk, HMMER and bedtools in both steps):** `funsuite starfish` through a toolkit with MetaEuk 7.bba0d80, HMMER 3.4 and bedtools 2.31.1 (the recipe of the 1.1.0 package replayed, osx-64 under Rosetta 2) on the same genome gave the same 15 candidate captains with and without gene models: `.filt_intersect.gff`, `.filt.old2new.ids` and the BED identical, `.ids`, `.new2overlap.ids` and `.fas` identical up to line order (Perl's hash order), the parsed captains (`gene_id`, contig, coordinates, strand, origin, family, E-value) identical, and one family bit score 0.1 apart (`AFUA8G06132`, tardisFam, 554.1 against 554.2). The committed files above are the MetaEuk 6.a5d39d9 / HMMER 3.3.2 run and stay the fixture.

- `hmmsearch` 3.3.2 exits 1 on an empty FASTA ("Sequence file … is empty or misformatted"), which is
  why the wrapper skips the family search at zero captains.
- `tests/test_starfish.py -m integration` (T30's live-chain tests): 3 passed in the container.
- `tests/test_starfish_parser.py`: passes in the container (GNU `sort`, `mawk`, perl 5.38) and on
  macOS.

## Reproduce

From the repository root, on any host with Docker (x86-64 natively, or emulated on arm64):

```bash
mkdir -p "$HOME/funsuite-starfish-work"
docker run -d --name funsuite-starfish --platform linux/amd64 \
  -v "$PWD":/repo:ro -v "$HOME/funsuite-starfish-work":/work condaforge/miniforge3:latest sleep infinity
docker exec funsuite-starfish conda create -y -n starfish -c egluckthaler -c conda-forge -c bioconda python=3.8 starfish=1.1.0
docker exec funsuite-starfish conda create -y -n funsuite -c conda-forge python=3.12 pip
docker exec funsuite-starfish /opt/conda/envs/funsuite/bin/pip install "biopython>=1.78" "numpy>=1.26" "pandas>=2.0" \
  "PyYAML>=6.0" "huggingface-hub>=0.24" "tqdm>=4.66" "pyhmmer>=0.8.1" "pygustus>=0.8.3" \
  "natsort>=8.4" "pydantic>=2.0"
docker exec funsuite-starfish bash -c 'cd /work && export PATH=/opt/conda/envs/starfish/bin:$PATH PYTHONPATH=/repo/src PYTHONDONTWRITEBYTECODE=1 &&
  /opt/conda/envs/funsuite/bin/python -m funsuite_bgc_np.cli starfish /repo/data/genomes/GCF_000002655.1 \
    --output-dir /work/results --threads 8 --sketch-merge-bp 10000 --log-dir /work/logs'
```

A re-run changes the manifest timestamps and the row order of `.filt_intersect.{fas,ids}`,
`.new2overlap.ids` and hence of the `hmmsearch` table: `annotate` writes them while iterating a
Perl hash (`main/annotate:290`). The captain set, coordinates, names and hits stay the same.
