# BiG-SCAPE 2.0.3 fixture

Real output of four BiG-SCAPE 2.0.3 runs (`python -m big_scape cluster`, launched by
`funsuite_bgc_np.bigscape.run_bigscape`) that share one output directory and one
database, as the consolidation's `results/<sample>/bigscape/` does. `tests/test_bigscape.py`
parses it and checks every family against the database filtered on `family.cutoff`,
`family.bin_label` and `family.run_id`.

## Inputs

Seven records staged by `stage_predicted_bgcs` (`predicted_bgcs/<tool>_<scaffold>_<id>.gbk`):

| Record | Source | antiSMASH product |
|---|---|---|
| `antiSMASH_8_NC_007197.1_region002` | *A. fumigatus* Af293 (GCF_000002655.1) antiSMASH 8.0.4 region | isocyanide |
| `antiSMASH_8_WIWV01000194.1_region001` | *P. ucsense* (GCA_014839625.1) antiSMASH 8.0.4 region | isocyanide |
| `antiSMASH_8_NC_007198.1_region004` | Af293 region, xanthocillin locus (AFUA_5G02660) | isocyanide |
| `antiSMASH_8_WIWV01000053.1_region001` | *P. ucsense* region | isocyanide |
| `antiSMASH_8_NC_007194.1_region004` | Af293 region | terpene-precursor |
| `antiSMASH_8_WIWV01000232.1_region001` | *P. ucsense* region | terpene-precursor |
| `assembly_slice_NC_007198.1_666714_729049` | slice of Af293 chromosome 5 over the same locus as `NC_007198.1_region004`, staged without a GenBank file (a non-antiSMASH record: BiG-SCAPE reads it with `--force-gbk`) | none |

Two genomes are mixed on purpose so that real families form; a consolidation stages the
candidates of one sample only.

The records were staged on 2026-09-24, before T66: the `assembly_slice` record then carried
every CDS as one span (exons merged) and `AFUA_5G02570`, which crosses the slice's left
boundary, clipped to it. Since T66 staging keeps the exons and leaves that CDS out, so a
rebuild may change the slice's distances as well as the run labels. The parsing tests read
only the output files and the database, so they do not depend on it.

## Runs

| Run label | Command options | Families |
|---|---|---|
| `funsuite_candidates_2026-09-24_11-15-30` | `--classify category --gcf-cutoffs 0.3`, all 7 records | bin `other`: the two isocyanide regions `NC_007197.1_region002` + `WIWV01000194.1_region001` (distance 0.26) |
| `funsuite_candidates_2026-09-24_11-15-34` | same records, `--gcf-cutoffs 0.7` | bin `other`: that pair and `NC_007198.1_region004` + `WIWV01000053.1_region001` (0.68); bin `terpene`: the terpene-precursor pair (0.39) |
| (cache hit) | the first call again | no new run: the FunSuite manifest and the database's `run.end_time` matched |
| `funsuite_mix_2026-09-24_11-15-36` | `--classify none --mix --gcf-cutoffs 0.3` | bin `mix`: the isocyanide pair, and the assembly slice with `NC_007198.1_region004` (distance 0.00) |
| `funsuite_candidates_2026-09-24_11-15-39` | `--classify category --gcf-cutoffs 0.3`, without `WIWV01000232.1_region001` (other input hash, so a new run) | bin `other`: the isocyanide pair again, as a new family |

Under `category` the slice is alone in upstream's `Categoryless` bin (product `other`, no
category) and is culled as a singleton: upstream compares a non-antiSMASH record with antiSMASH regions
only under `--mix`.

## Files

- `bigscape.db`: BiG-SCAPE's database (`<output dir name>.db`) after the four runs. The
  only edit: `gbk.path` held the absolute scratch path of each input and was rewritten to
  `predicted_bgcs/<file>`; then `VACUUM`.
- `output_files/<run label>_c<cutoff>/<bin>/<bin>_clustering_c<cutoff>.tsv` and
  `<bin>_c<cutoff>.network`: copied unchanged. The HTML viewer, logs,
  `record_annotations.tsv`, `*_full.network` and the FunSuite manifests were not kept.

## Rebuild

Needs the `funsuite-bgc-np` env (big_scape 2.0.3 and antiSMASH's Pfam-A.hmm), the
git-ignored antiSMASH results of GCF_000002655.1 and GCA_014839625.1 under `results/`,
and `data/genomes/GCF_000002655.1/GCF_000002655.1.gbff`. About 15 s on 8 cores:

```bash
conda run -n funsuite-bgc-np python tests/fixtures/bigscape/build_fixture.py /tmp/bigscape-fixture-work
```

The run labels carry the start time, so a rebuild changes them and the `RUN_*` constants
at the top of `tests/test_bigscape.py` must be updated. `.gitignore` ignores `*.tsv`:
add the clustering files with `git add -f`.
