# BGC-MAC / BGC-MAP ground-truth fixtures (T43)

A real antiSMASH region and the CSVs that the **unmodified** upstream script
`experiment/predict_new.py` (EvoCatalysis/BGC_annotation, clone commit `d611981`) wrote for it.
That is the commit `funsuite setup` checks out and the pre-flight requires since T297
(`bgc_mac_map.BGC_MAC_MAP_PINNED_SHA`), so the clone these tests run is the one that wrote them.
`tests/test_bgc_mac_map.py::test_driver_equals_upstream_predict_new_csvs` requires the batch
driver (`run_bgc_mac_map_batch`, run with the interpreter of `FUNSUITE_BGC_MAC_MAP_ENV`, T85) and
`test_in_process_equals_upstream_predict_new_csvs` the runner itself (`BgcMacMapRunner`, inside
`funsuite-bgc-mac-map`) to reproduce these numbers on any host where `funsuite setup` installed
the assets. On 2026-09-28 the driver and the in-process runner gave identical results on this
region in a scratch env built from `workflow/envs/bgc_mac_map.yaml` (torch 2.13.0, fair-esm
2.0.0, rdkit 2026.3.6, pandas 3.0.6).

## Files

| file | what it is |
| --- | --- |
| `KV441386.1.region001.gbk` | antiSMASH 8.0.4 region GenBank of *Pseudogymnoascus destructans* 20631-21 (GCA_001641265.1), scaffold `KV441386.1`, region 1 (`/product="terpene"`, 31 585 bp, 8 CDS, 2 `aSDomain` features). Verbatim as antiSMASH wrote it under `results/GCA_001641265.1/antismash/`. |
| `MAC_KV441386_2026-09-23_07-14.csv` | BGC-MAC output, verbatim. Header `,NRP,Other,Polyketdie,RiPP,Saccharide,Terpene` (upstream's typo), probabilities rounded to two decimals by upstream. |
| `MAP_KV441386_2026-09-23_07-22.csv` | BGC-MAP output, verbatim, for the SMILES `CC1=CCC2CC1C2(C)C` (alpha-pinene). Header `,Gbk_file,Prospective Product,Probability`. |

## How the CSVs were produced

Run on 2026-09-23 on a CPU-only macOS host (conda env `funsuite-bgc-np`: torch 2.13.0,
fair-esm 2.0.0, rdkit 2026.03.6, biopython 1.81, pandas 2.3.3), with the assets md5-verified
against Zenodo 20688675 (`MAC_default.ckpt` a310297405b44a4c2ac5e8a92c1273dd,
`MAP_default.ckpt` 9b369317e9e59859ad1a33b72e690c8b) and Zenodo 7566741
(`esm2_t33_650M_UR50D.pt` ba6d997e29db07a2ad9dca20e024b102,
`esm2_t33_650M_UR50D-contact-regression.pt` 743354dd846c9460fd2fe50892033543):

```bash
cd <clone>/experiment                     # the BGC-MAC/BGC-MAP clone (bgc_mac_map_root())
export PYTHONPATH=$PWD/..:<shim dir>      # shim dir holds the sitecustomize.py described below
python predict_new.py --gbk <repo>/tests/fixtures/bgc_mac/KV441386.1.region001.gbk --ckpt MAC_default --output <out>
python predict_new.py --gbk <repo>/tests/fixtures/bgc_mac/KV441386.1.region001.gbk --ckpt MAP_default \
    --smiles "CC1=CCC2CC1C2(C)C" --output <out>
```

This is exactly what `funsuite bgc-mac --upstream-cli` / `funsuite bgc-map --upstream-cli`
(`run_upstream_predict`) do. Two environment shims were needed, neither touches the upstream
files or the numbers (see the `bgc_mac_map.py` module docstring):

- `sitecustomize.py` registers `tensorboard.compat.notf` (tensorboard's documented opt-out) so
  that `experiment/trainer.py`'s `torch.utils.tensorboard` import does not load the TensorFlow
  wheel present in the same environment, which segfaults next to torch on this host.
- The same `sitecustomize.py` defaults `torch.load(map_location=...)` to `"cpu"` on hosts
  without CUDA, because `predict_new.py` opens the CUDA-saved MAP checkpoint without a
  `map_location` (its MAC branch passes one). This is what torch's own error message prescribes.

`--ckpt MAP_default` is required for MAP: the script's default `--ckpt` is `MAC_default` in
both modes (the upstream README's examples pass it too).

## Expected values

| model | value |
| --- | --- |
| MAC | NRP 0.01, Other 0.20, Polyketide 0.15, RiPP 0.00, Saccharide 0.00, Terpene 0.89 |
| MAP | P(alpha-pinene \| region) = 0.274773 |
