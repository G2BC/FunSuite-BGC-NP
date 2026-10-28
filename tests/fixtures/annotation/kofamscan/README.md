# Real KofamScan output for the KofamScan annotator (T492)

Genuine KofamScan 1.3.0 output on a **synthetic** KOfam-format database, so that it holds no KEGG data. It exists so that
`kofamscan` (`src/funsuite_bgc_np/bgc_annotate/kofamscan.py`) and the setup tool `kofamscan` (`src/funsuite_bgc_np/kofamscan.py`,
spec `docs/bgc_annotate.md` §27) are tested against what the real `exec_annotation` writes: its detail table with an assigned
hit, a hit below its KO's threshold, a hit of a KO that has no threshold, a quote in a definition, a protein hit by two profiles and
a protein with no hit at all.

## Provenance

| item | value |
| --- | --- |
| tool | KofamScan 1.3.0 (bioconda `kofamscan` 1.3.0, tag `v1.3.0`, commit `62cee39`), HMMER 3.4, Ruby 3.4.8, GNU parallel 20260922, in a scratch build of `workflow/envs/kofamscan.yaml` (2026-10-28) |
| database | `profiles/K99901.hmm` ... `K99904.hmm`: four profile HMMs built by the real `hmmbuild` (HMMER 3.4) from a 160-residue segment (residues 30-189) of `AFUA_6G00500` (twice, with 10 % and 35 % substitutions in the copies), `AFUA_6G03570` and `AFUA_6G09790` and three substitution-only copies of each (a fixed seed). The KO names are invented, not KEGG's. `ko_list` has the four lines KofamScan reads, with thresholds chosen from `hmmsearch -T 0` scores of the four proteins |
| queries | `proteins.faa`: `AFUA_6G00500`, `AFUA_6G03570`, `AFUA_6G09790` and `AFUA_6G00380` (the last has no hit), the RefSeq proteins of the dbCAN fixture (`../dbcan/proteins.fasta`), named by locus tag |
| run | `exec_annotation -f detail-tsv -o expected_detail.tsv -p profiles -k ko_list --cpu 2 --tmp-dir <tmp> proteins.faa` |
| built by | `PATH=<kofamscan env>/bin:$PATH python tests/fixtures/annotation/kofamscan/make_tiny_kofam.py` (profiles and `proteins.faa`; the same seed gives the same HMMs); `ko_list` is written by hand |

## What each protein shows

| protein | hits (KofamScan's detail table) | rows |
| --- | --- | --- |
| `AFUA_6G00500` | `K99901` 363.4 at threshold 300 (assigned, `full` score) and `K99904` 325.7 at threshold 800 (a hit at 0.41 of its threshold) | `kegg_ko` K99901 (E3) and `kegg_ko_candidate` K99904 (E4, under half of the threshold) |
| `AFUA_6G03570` | `K99902` 347.1 at threshold 500 (`domain` score; the definition holds a quote and two EC numbers) | `kegg_ko_candidate` (0.69 of the threshold) |
| `AFUA_6G09790` | `K99903` 430.1, a KO with no threshold (`-` in `ko_list`): KofamScan never assigns it | `kegg_ko_candidate` with `threshold` and `score_ratio` null |
| `AFUA_6G00380` | none | none (searched, no row) |

`expected_detail.tsv` is the table as KofamScan wrote it (header lines, `*` marks, `""` for a quote). The integration test runs
the real tool on `profiles/`, `ko_list` and `proteins.faa` and compares its table with this file byte for byte (the same query
file gives the same HMMER E-values).

## Licences

KofamScan is MIT and HMMER BSD-3-Clause; the proteins are RefSeq's (NCBI, no restriction). The profiles and `ko_list` are
FunSuite's own synthetic data, built from those proteins: they contain nothing of KOfam or KEGG (`docs/third_party_licenses.md`
§3.1). Cite KofamKOALA (Aramaki et al. 2020, *Bioinformatics* 36:2251, doi:10.1093/bioinformatics/btz859) and HMMER (Eddy 2011,
PLoS Comput. Biol. 7:e1002195).
