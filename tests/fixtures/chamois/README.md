# CHAMOIS fixture

Real output of CHAMOIS 0.2.2 (bioconda `chamois-0.2.2-pyhdfd78af_0`, source tag `v0.2.2` =
commit `aabd6250df21934d870fcd3f6b49b08270441d1d`, https://github.com/zellerlab/CHAMOIS;
Larralde & Zeller 2025, doi:10.1101/2025.03.13.642868), produced through the FunSuite wrapper
(`funsuite_bgc_np.chamois.run_chamois_payload`) on 2026-09-28, osx-arm64, in a throwaway
environment built from `workflow/envs/chamois.yaml` (python 3.12.14, anndata 0.9.2, pyhmmer
0.12.3, gb-io 0.3.8, numpy 2.2.6).

Input: the two real antiSMASH regions already in `tests/fixtures/`, in this order:

1. `../antismash/NC_007199.1.region001.gbk` (*A. fumigatus* Af293, gliotoxin region, 32 CDS)
2. `../bgc_mac/KV441386.1.region001.gbk` (*P. destructans*, terpene region, 8 CDS)

Command, run from this directory (`FUNSUITE_CHAMOIS_ENV` naming that environment):

```python
from pathlib import Path
from funsuite_bgc_np.chamois import run_chamois_payload
run_chamois_payload([Path("../antismash/NC_007199.1.region001.gbk"),
                     Path("../bgc_mac/KV441386.1.region001.gbk")], Path("."))
```

which staged both records under the names `rec00001` and `rec00002` and ran

```
<env>/bin/chamois --no-color predict --cds --input chamois_input.gbk --output chamois_predictions.hdf5
<env>/bin/python -I -c <chamois._EXPORT_PROBE> chamois_predictions.hdf5 chamois_predictions.json
```

Files:

| file | what |
| --- | --- |
| `chamois_predictions.hdf5` | the AnnData file `chamois predict` wrote (2 records x 539 ChemOnt classes; `uns["chamois"]` records version 0.2.2 and the model's sha256 `3ea553ff...a0bc`) |
| `chamois_predictions.json` | that file as the wrapper exports it (`uns`, `observations`, `classes`, `probabilities`) |
| `chamois_results.json` | the `funsuite chamois` payload (the JSON printed by `run_chamois_payload`), **as the wrapper writes it since the floor of probability 0.9** (the user's decision of 2026-11-08): the 2026-09-28 payload with each record's `classes` cut to the classes at or above 0.9 (5 for the gliotoxin region, 3 for the terpene region), `probability_threshold` 0.9 and the run's `upstream_threshold` 0.5. Every other byte is the recorded run's; `chamois_predictions.json` and the HDF5 file are the raw output and still hold every class's probability. |

Left out: `chamois_input.gbk` (the two fixture regions with their LOCUS names replaced by the
keys; nothing else changes) and the run log.

What the run gave (raw output; at the floor of 0.9 the parser keeps 5 and 3 of these classes): the gliotoxin region 12 classes above 0.5 (information content 2.913, e.g.
Organooxygen compounds 0.979, Organonitrogen compounds 0.937, Carboxylic acids and derivatives
0.813), the terpene region 8 (information content 0.995, e.g. Hydrocarbon derivatives 0.974,
Lipids and lipid-like molecules 0.656). The terpene region's probabilities are bit-identical to
those of a direct `chamois predict --cds -i KV441386.1.region001.gbk` run (checked on
2026-09-28), so renaming the records changes nothing.

Tests: `tests/test_chamois.py` parses `chamois_predictions.json` (unit tier) and, with a CHAMOIS
environment, re-exports the HDF5 file and reruns CHAMOIS on both regions (integration tier).
