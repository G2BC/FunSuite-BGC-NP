# Real KnownClusterBlast fixtures

Inputs and the expected result for `tests/test_mibig_blast.py`, which checks that
`src/funsuite_bgc_np/mibig_blast.py` ranks MIBiG reference clusters exactly as antiSMASH's
KnownClusterBlast does. Nothing here is hand-written.

## Provenance

| item | value |
| --- | --- |
| region | *Aspergillus fumigatus* Af293 `NC_007199.1` region 4, the gliotoxin locus: `tests/fixtures/antismash/NC_007199.1.region001.gbk` (0-based `[2309537:2410042]` of the chromosome, 32 CDS) |
| database | antiSMASH KnownClusterBlast `4.0` (`antismash/databases/knownclusterblast/4.0/` in the `funsuite-bgc-np` env, installed by `download-antismash-databases`) |
| search | DIAMOND 2.2.6, `diamond blastp --compress 0 --max-target-seqs 10000 --evalue 1e-05 --outfmt 6 --threads 4 --ignore-warnings`, built by `mibig_blast.diamond_command` |
| expected ranking | antiSMASH 8.0.4 run on the whole Af293 assembly (`results/GCF_000002655.1/antismash/GCF_000002655.1.json`, record `NC_007199.1`, `knowncluster.results[region_number == 4]`, `data_version` 4.0) |
| generated | 2026-09-24 |

## Files

- `gliotoxin_region_diamond.m8`: the DIAMOND output, **verbatim** (2 680 rows). Query ids
  are `gliotoxin___<locus_tag>`, the form `mibig_blast.extract_bgc_cds_proteins` writes.
- `clusters.txt`: the 13 rows of the database's `clusters.txt` that the scoring looks up,
  **verbatim**. Only reference clusters with at least one hit passing antiSMASH's
  thresholds (identity > 45 %, query coverage > 40 %) are looked up; the other 987
  reference clusters the DIAMOND rows name are never read, so their rows were left out.
- `gliotoxin_region_antismash_kcb.json`: antiSMASH's own ranking of the region, all 10
  references (`total_hits` 10). Kept per reference: `accession`, `cluster_label`,
  `description`, `cluster_type`, the score parts antiSMASH serialises (`hits`,
  `core_gene_hits`, `core_bonus`, `synteny_score`, `blast_score`, `similarity`) and its
  scored pairings as `[query CDS name, query index, reference locus tag]`, with
  `subject_positions` (T164) beside them: for each pairing, in the same order, the
  `start`, `end` and `strand` (`"+"` / `"-"`) of antiSMASH's own `pairings[].subject`, verbatim
  (the reference gene's position in its reference cluster, 27 pairings). The ranking and the
  pairings were checked equal to region 4 of the NC_007199.1 antiSMASH 8.0.4 run (same
  database 4.0, `knowncluster.results[region_number == 4]`) before the positions were copied.
  The slice run in `tests/fixtures/antismash/` reports the same top 3.

## Regenerating

In the `funsuite-bgc-np` env, with the antiSMASH databases installed:

```bash
conda activate funsuite-bgc-np
python - <<'EOF'
import subprocess, tempfile
from pathlib import Path
from types import SimpleNamespace
from funsuite_bgc_np.mibig_blast import diamond_command, extract_bgc_cds_proteins, find_mibig_database, resolve_binary

region = SimpleNamespace(gbk_path=Path("tests/fixtures/antismash/NC_007199.1.region001.gbk"))
queries = extract_bgc_cds_proteins("gliotoxin", region)
dmnd, _, _ = find_mibig_database()
with tempfile.TemporaryDirectory() as tmp:
    fasta = Path(tmp) / "q.faa"
    fasta.write_text("".join(f">{q}\n{s}\n" for q, s in queries))
    subprocess.run(diamond_command(resolve_binary("diamond"), fasta, dmnd,
                                   Path("tests/fixtures/mibig/gliotoxin_region_diamond.m8"), Path(tmp)), check=True)
EOF
```

`clusters.txt` is then the subset of the database's rows whose `<accession>_<cluster_label>`
appears in `mibig_blast.group_hits_by_bgc(...)["gliotoxin"]`.
