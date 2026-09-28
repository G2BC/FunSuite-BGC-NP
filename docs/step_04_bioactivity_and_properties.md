# Step 4: Bioactivity and Properties

## 1. Overview & Architecture

Step 4 is the last pipeline step. It reads the Step 3 classification report (`classification/step3_classification.json`; it falls back to `structures/step2_predictions.json` and then to `consolidated/fungi_bgc_consolidated.json`) and writes one `BioactivityProperties` record per BGC.

**What it computes.** Two upstream tools, each labelled per field in `metadata.provenance`:

1. **`molecular_weight`, PIKAChU.** For every BGC that carries a predicted SMILES (RAIChU, Step 2) the SMILES is parsed with PIKAChU (Terlouw et al., *J. Cheminform.* 2022, DOI: [10.1186/s13321-022-00616-5](https://doi.org/10.1186/s13321-022-00616-5); `pikachu.general.read_smiles`, explicit hydrogens) and the average molecular mass is the sum of PIKAChU's `element_to_amu` table over the parsed atoms. PIKAChU 1.x has no dedicated mass function, so this summation is the only PIKAChU-derived descriptor. It is an average mass (not a monoisotopic one), labelled `upstream:pikachu-chem@<version>`. A SMILES PIKAChU cannot parse (or that yields no atoms) leaves `molecular_weight` `null` with the reason in `metadata.molecular_weight_error`.
2. **`logp`, `tpsa`, `hbd`, `hba`, `qed`, `lipinski_violations`, ADMET-AI (T40).** ADMET-AI (Swanson et al. 2024, *Bioinformatics* 40(7): btae416, DOI: [10.1093/bioinformatics/btae416](https://doi.org/10.1093/bioinformatics/btae416); source [swansonk14/admet_ai](https://github.com/swansonk14/admet_ai), PyPI `admet_ai` 2.0.1) is a set of Chemprop ensembles trained on the Therapeutics Data Commons ADMET datasets. Step 4 writes the unique predicted SMILES of the sample to `bioactivity/admet_ai/admet_ai_input.csv`, runs the upstream command `admet_predict --data_path admet_ai_input.csv --save_path admet_ai_predictions.csv --smiles_column smiles` once, and parses the CSV it writes (`src/funsuite_bgc_np/admet_ai.py`; the verified contract is in [§5](#5-verified-upstream-contract-admet_ai-201)). The RDKit physicochemical block of that row fills the six fields: `logp` = `logP` (Crippen), `tpsa`, `hba` / `hbd` (RDKit counts as integers), `qed`, and `lipinski_violations` = `4 - Lipinski` (ADMET-AI reports how many of the four rule-of-five conditions are *satisfied*). Everything else in the row is kept verbatim in `metadata.admet_ai`: ADMET-AI's own `molecular_weight` (RDKit `MolWt`), `stereo_centers`, the `PAINS_alert` / `BRENK_alert` / `NIH_alert` match counts (`physchem`), the 41 TDC ADMET endpoint predictions (`admet`: `AMES`, `BBB_Martins`, `hERG`, `Caco2_Wang`, `Clearance_Hepatocyte_AZ`, …) and their DrugBank-approved percentiles (`drugbank_percentiles`). Provenance is `upstream:admet-ai@2.0.1`. A SMILES RDKit rejects is dropped by ADMET-AI before prediction; its record keeps `null` in the six fields with the reason in `metadata.admet_ai_error`. Nothing is computed in FunSuite: no descriptor, filter catalogue or model is reimplemented.

**What it does not compute.** `rotatable_bonds` (ADMET-AI has no such column and no other descriptor tool is wired), the five bioactivity propensity scores (`antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score`) and `predicted_targets` are `null` / empty and declared `not_computed` in `metadata.provenance`. Earlier releases filled these and the six ADMET-AI fields with hand-written approximations (an ad-hoc atom-count logP presented as Wildman-Crippen, an Ertl-like TPSA table, a QED-like penalty), monomer-table and per-class guesses (`MonomerFallback`, `ClassFallback`) and constant per-class bioactivity scores and target lists; none came from an upstream tool, so they were removed in T11. No Deep-PK or Riedling et al. model is wired yet; both are planned (remediation tasks T91 and T92).

**Record-level `method`.** `upstream:admet-ai@<version>` when ADMET-AI predicted the SMILES (the tool behind the drug-likeness profile), else `upstream:pikachu-chem@<version>` when only the molecular weight was computed, else `not_computed`. `metadata.provenance` states the source of every field.

```
     Step 3 classification report (or Step 2 structures / Step 1 consolidated JSON)
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────────────────┐
         │             Step4BioactivityPropertiesPredictor              │
         │  • unique SMILES → admet_ai/admet_ai_input.csv               │
         │    admet_predict (upstream CLI, admet_ai 2.0.1) → preds CSV  │
         │    → logp / tpsa / hbd / hba / qed / lipinski_violations     │
         │      (method = upstream:admet-ai@2.0.1), raw row in          │
         │      metadata.admet_ai                                       │
         │  • PIKAChU: parse SMILES, sum element_to_amu →               │
         │    molecular_weight (upstream:pikachu-chem@<version>)        │
         │  • rotatable_bonds, bioactivity scores, targets: null,       │
         │    not_computed                                              │
         └─────────────────────────────┬────────────────────────────────┘
                                       │
                    ┌──────────────────┴──────────────────┐
                    ▼                                     ▼
         [step4_bioactivity.json]             [bioactivity_predictions.tsv]
         • one record per BGC                 • 16 columns, N/A where not computed
         • per-field provenance               [admet_ai/admet_ai_input.csv]
         • raw ADMET-AI row per SMILES        [admet_ai/admet_ai_predictions.csv]
```

**Environment.** ADMET-AI's stack (torch ≥ 2.8, chemprop ≥ 2.2.2, lightning, rdkit ≥ 2025.9.5) never enters the root `environment.yml`: it lives only in `workflow/envs/admet_ai.yaml` (conda env `funsuite-admet-ai`), which also installs the funsuite package with the `structure` extra (PIKAChU). The Chemprop ensembles and the DrugBank reference set ship inside the `admet_ai` wheel, so `funsuite setup` downloads nothing for it; it only verifies. rdkit must be the PyPI wheel in that environment: chemprop depends on `cuik_molmaker_pin`, a compiled extension linked against the libraries bundled inside the PyPI rdkit wheel, which the conda-forge build does not ship (verified 2026-09-23). `funsuite setup` stores the environment's prefix as `FUNSUITE_ADMET_AI_ENV` in every funsuite environment (T86). When it is set, `admet_predict` is taken from that environment's `bin/` only (never from `PATH`), runs with that `bin/` first on `PATH` and without the caller's `PYTHONPATH`, and the version and packages are probed with that environment's interpreter, so `funsuite bioactivity`, `funsuite admet-ai` and the web runner run ADMET-AI from the root environment. Unset, the running environment must carry `admet_predict` (inside `funsuite-admet-ai`). The Snakemake rule `step4_bioactivity_and_properties` declares `conda: "../envs/admet_ai.yaml"`.

**Pre-flight.** `required_tools_for_step(4)` is `["bioactivity", "admet_ai"]`: `pikachu-chem`, then the `admet_predict` binary (in the `bin/` of `FUNSUITE_ADMET_AI_ENV` when it is set), the `admet_ai` / `chemprop` / `rdkit` / `torch` / `lightning` packages and the bundled `resources/models/admet_{classification,regression}/*.pt` and `resources/data/*.csv` files, all probed in that environment's interpreter. `funsuite bioactivity`, the web runner and the Snakemake `onstart:` pre-flight verify them before any work starts and abort with a message naming `workflow/envs/admet_ai.yaml` when something is missing; nothing is downloaded or installed at run time. `--skip-admet-ai` (Snakemake: `step4.admet_ai.enabled: false`) removes `admet_ai` from the gate and leaves its six fields `null`; it is the only way to run Step 4 without ADMET-AI. Inside the step a missing binary raises `AdmetAiUnavailableError` and a missing `pikachu-chem` raises `PikachuUnavailableError`; neither is ever a silent empty result.

---

## 2. Output Fields and Provenance

| Field | Value | Provenance (`metadata.provenance.<field>`) |
| :--- | :--- | :--- |
| `predicted_structure_smiles` | SMILES from Step 2 (RAIChU), copied through | inherited from Step 2 |
| `molecular_weight` | PIKAChU average mass (g/mol, 2 decimals) when a SMILES parses; else `null` | `upstream:pikachu-chem@<version>` or `not_computed` |
| `logp` | ADMET-AI `logP` (RDKit Crippen `MolLogP`) | `upstream:admet-ai@<version>` or `not_computed` |
| `tpsa` | ADMET-AI `tpsa` (RDKit `CalcTPSA`, Å²) | idem |
| `hbd`, `hba` | ADMET-AI `hydrogen_bond_donors` / `hydrogen_bond_acceptors` (RDKit `CalcNumHBD` / `CalcNumHBA`), as integers | idem |
| `qed` | ADMET-AI `QED` (RDKit `QED.qed`) | idem |
| `lipinski_violations` | `4 - Lipinski`, ADMET-AI's count of satisfied rule-of-five conditions (MolWt ≤ 500, logP ≤ 5, HBA ≤ 10, HBD ≤ 5) | idem |
| `rotatable_bonds` | always `null` (ADMET-AI has no such column) | `not_computed` |
| `antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score` | always `null` | `metadata.provenance.bioactivity_scores = not_computed` |
| `predicted_targets` | always `[]` | `not_computed` |
| `method` | `upstream:admet-ai@<version>` when ADMET-AI predicted the SMILES, else `upstream:pikachu-chem@<version>` when `molecular_weight` was computed, else `not_computed` | record-level label |

`metadata` also carries `source`, `chemoinformatics_engine` (`pikachu-chem@<version>` or `null`), `admet_ai` (the raw ADMET-AI row: `method`, `physchem`, `admet`, `drugbank_percentiles`; `null` when ADMET-AI did not predict the SMILES), `consensus_class` and `monomer_count` (traceability only; they drive no value) and, on failure, `molecular_weight_error` / `admet_ai_error`.

---

## 3. Deliverables & Output Schema

On every execution, Step 4 exports into `<sample_dir>/bioactivity/`:

### 3.1 JSON Database: `step4_bioactivity.json`
Top-level container conforming to `Step4BioactivityReport` (values below are from a live run of admet_ai 2.0.1 on the Gly-Ala dipeptide, 2026-09-23):
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-23T07:29:58.412000+00:00",
  "total_evaluated_bgcs": 121,
  "predictions": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "NCC(=O)NC(C)C(=O)O",
      "molecular_weight": 146.15,
      "logp": -1.4656,
      "tpsa": 92.42,
      "hbd": 3,
      "hba": 3,
      "rotatable_bonds": null,
      "qed": 0.4531041896404298,
      "lipinski_violations": 0,
      "antibacterial_score": null,
      "antifungal_score": null,
      "cytotoxic_anticancer_score": null,
      "antiviral_score": null,
      "immunosuppressive_score": null,
      "predicted_targets": [],
      "method": "upstream:admet-ai@2.0.1",
      "metadata": {
        "source": "Step4BioactivityPropertiesPredictor",
        "chemoinformatics_engine": "pikachu-chem@1.1.6",
        "admet_ai": {
          "method": "upstream:admet-ai@2.0.1",
          "physchem": {
            "molecular_weight": 146.146, "logP": -1.4656, "hydrogen_bond_acceptors": 3.0,
            "hydrogen_bond_donors": 3.0, "Lipinski": 4.0, "QED": 0.4531041896404298,
            "stereo_centers": 1.0, "tpsa": 92.42, "PAINS_alert": 0.0, "BRENK_alert": 0.0, "NIH_alert": 0.0
          },
          "admet": {"AMES": 0.1, "BBB_Martins": 0.4, "hERG": 0.05, "Caco2_Wang": -5.9, "...": "41 TDC endpoints"},
          "drugbank_percentiles": {"AMES_drugbank_approved_percentile": 8.5, "...": "one per prediction column"}
        },
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "provenance": {
          "molecular_weight": "upstream:pikachu-chem@1.1.6",
          "logp": "upstream:admet-ai@2.0.1",
          "tpsa": "upstream:admet-ai@2.0.1",
          "hbd": "upstream:admet-ai@2.0.1",
          "hba": "upstream:admet-ai@2.0.1",
          "rotatable_bonds": "not_computed",
          "qed": "upstream:admet-ai@2.0.1",
          "lipinski_violations": "upstream:admet-ai@2.0.1",
          "bioactivity_scores": "not_computed",
          "predicted_targets": "not_computed"
        }
      }
    }
  ],
  "bioactivity_tsv_path": ".../bioactivity/bioactivity_predictions.tsv",
  "metadata": {
    "source_file": ".../classification/step3_classification.json",
    "chemoinformatics_engine": "pikachu-chem@1.1.6",
    "admet_ai": {
      "enabled": true,
      "version": "2.0.1",
      "method": "upstream:admet-ai@2.0.1",
      "command": "/.../envs/funsuite-admet-ai/bin/admet_predict --data_path .../admet_ai/admet_ai_input.csv --save_path .../admet_ai/admet_ai_predictions.csv --smiles_column smiles",
      "input_csv": ".../bioactivity/admet_ai/admet_ai_input.csv",
      "output_csv": ".../bioactivity/admet_ai/admet_ai_predictions.csv",
      "smiles_submitted": 12,
      "smiles_predicted": 12,
      "failures": {}
    },
    "raichu_structures_profiled": 12,
    "molecular_weights_computed": 12,
    "admet_ai_profiles": 12,
    "not_computed": ["rotatable_bonds", "antibacterial_score", "antifungal_score",
                     "cytotoxic_anticancer_score", "antiviral_score", "immunosuppressive_score",
                     "predicted_targets"]
  }
}
```
With `--skip-admet-ai`, `metadata.admet_ai` is `{"enabled": false, "smiles_submitted": 0, "smiles_predicted": 0, "failures": {}, "reason": "skipped (...)"}`, every record's `admet_ai` is `null`, the six fields are `null` / `not_computed` and `not_computed` lists all seven physicochemical fields. A SMILES ADMET-AI could not parse appears in `metadata.admet_ai.failures` and in that record's `metadata.admet_ai_error`.

### 3.2 Tabular Summary: `bioactivity_predictions.tsv`
Standardized 16-column tab-delimited file. `molecular_weight`, `logp`, `tpsa`, `hbd`, `hba`, `qed` and `lipinski_violations` hold a value when the corresponding tool produced one; `rotatable_bonds` and columns 11-16 are always `N/A`. The TSV does not carry provenance; consult the JSON record.
1. `bgc_id`
2. `predicted_structure_smiles`
3. `molecular_weight`
4. `logp`
5. `tpsa`
6. `hbd`
7. `hba`
8. `rotatable_bonds`
9. `qed`
10. `lipinski_violations`
11. `antibacterial_score`
12. `antifungal_score`
13. `cytotoxic_anticancer_score`
14. `antiviral_score`
15. `immunosuppressive_score`
16. `predicted_targets`

### 3.3 Raw ADMET-AI files: `admet_ai/`
`admet_ai_input.csv` (one `smiles` column, the unique SMILES submitted) and `admet_ai_predictions.csv` (the upstream output, unchanged: SMILES, 11 physicochemical columns, 41 ADMET endpoints, 52 DrugBank percentile columns) are kept next to the reports for reproducibility.

---

## 4. Command-Line Execution Reference

**Environment.** `funsuite setup` creates the ADMET-AI environment (`funsuite-admet-ai`, from `workflow/envs/admet_ai.yaml`) during installation and stores its prefix as `FUNSUITE_ADMET_AI_ENV` in the root environment, which reaches ADMET-AI through it (activate the root environment again after setup):

```bash
funsuite setup --tools bioactivity                            # installation: creates funsuite-admet-ai (admet-ai==2.0.1, weights in the wheel), stores FUNSUITE_ADMET_AI_ENV
conda activate funsuite-bgc-np
funsuite setup --check-only --tools admet_ai                  # verification only, through FUNSUITE_ADMET_AI_ENV
conda run -n funsuite-admet-ai admet_predict --help          # the upstream CLI (flags verified 2026-09-23)
```

**Pre-flight.** `funsuite bioactivity` verifies `pikachu-chem` and (unless `--skip-admet-ai`) ADMET-AI before any work and aborts with a `funsuite setup` / `workflow/envs/admet_ai.yaml` instruction if something is missing. The web runner and the Snakemake `onstart:` pre-flight apply the same gate (`step4.admet_ai.enabled: false` in `config/config.yaml` drops it and passes `--skip-admet-ai`).

Step 4 accepts a sample results directory or one of the Step 1/2/3 JSON reports. There is no "feature file" mode: any other input is rejected with a usage error (and `funsuite_bgc_np.prediction.predict_bioactivity` raises `ValueError`).

```bash
# Standard invocation on a sample results directory (root environment; ADMET-AI through FUNSUITE_ADMET_AI_ENV):
funsuite bioactivity results/GCA_014839625.1

# With command aliases:
funsuite predict results/GCA_014839625.1
funsuite predict-bioactivity results/GCA_014839625.1
funsuite step4 results/GCA_014839625.1

# Direct custom paths:
funsuite bioactivity results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/bioactivity/step4_bioactivity.json \
    --output-tsv results/GCA_014839625.1/bioactivity/bioactivity_predictions.tsv

# Without ADMET-AI (no funsuite-admet-ai env, offline hosts): PIKAChU molecular weight only,
# logp/tpsa/hbd/hba/qed/lipinski_violations stay null (not_computed).
funsuite bioactivity results/GCA_014839625.1 --skip-admet-ai

# Standalone ADMET-AI on one SMILES or on any Step 1/2/3 report (JSON to stdout or --output):
funsuite admet-ai --smiles "NC(Cc1ccccc1)C(=O)O"
funsuite admet-ai --input results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/bioactivity/admet_ai_results.json --workdir results/GCA_014839625.1/bioactivity/admet_ai

# Snakemake (the rule creates the environment from workflow/envs/admet_ai.yaml):
snakemake --use-conda --cores 4 results/GCA_014839625.1/bioactivity/step4_bioactivity.json
```

The `funsuite admet-ai` payload lists one entry per unique SMILES (`smiles`, `method`, `physchem`, `admet`, `drugbank_percentiles`) plus `failures` (SMILES RDKit rejected, with the reason), the `admet_ai` version, the exact command and the CSV paths; the process exits 1 when no SMILES could be profiled.

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step4_bioactivity_properties import Step4BioactivityPropertiesPredictor

predictor = Step4BioactivityPropertiesPredictor()          # skip_admet_ai=True to leave the ADMET-AI fields null
report = predictor.process_sample(
    input_path=Path("results/GCA_014839625.1"),
)

print(f"BGCs processed: {report.total_evaluated_bgcs}")
print(f"PIKAChU molecular weights: {report.metadata['molecular_weights_computed']}")
print(f"ADMET-AI profiles: {report.metadata['admet_ai_profiles']} ({report.metadata['admet_ai'].get('version')})")
```

---

## 5. Verified upstream contract (admet_ai 2.0.1)

Checked on 2026-09-23 against the wheel (`admet_ai/admet_predict.py`, `admet_model.py`, `physchem.py`, `utils.py`), `admet_predict --help` in `workflow/envs/admet_ai.yaml`, and one live prediction:

- `admet_predict` is a `tapify` command over `admet_ai.admet_predict.admet_predict`: `--data_path <csv>` (required), `--save_path <csv>` (default: overwrite the input), `--smiles_column <name>` (default `smiles`), `--models_dir`, `--drugbank_path`, `--atc_code`, `--num_workers` (data-loader workers, 0 on CPU), `--include_physchem` (boolean, default true). Rows without a SMILES are dropped and the SMILES becomes the index, so the output starts with the SMILES column.
- Output columns, in order: `smiles`; the physicochemical block computed with RDKit (`molecular_weight`, `logP`, `hydrogen_bond_acceptors`, `hydrogen_bond_donors`, `Lipinski`, `QED`, `stereo_centers`, `tpsa`, `PAINS_alert`, `BRENK_alert`, `NIH_alert`; there is no rotatable-bonds column); 41 TDC ADMET endpoints (`AMES`, `BBB_Martins`, `Bioavailability_Ma`, `CYP*`, `Carcinogens_Lagunin`, `ClinTox`, `DILI`, `HIA_Hou`, `NR-*`, `PAMPA_NCATS`, `Pgp_Broccatelli`, `SR-*`, `Skin_Reaction`, `hERG`, `Caco2_Wang`, `Clearance_Hepatocyte_AZ`, `Clearance_Microsome_AZ`, `Half_Life_Obach`, `HydrationFreeEnergy_FreeSolv`, `LD50_Zhu`, `Lipophilicity_AstraZeneca`, `PPBR_AZ`, `Solubility_AqSolDB`, `VDss_Lombardo`); then one `<column>_drugbank_approved_percentile` per prediction column (52 in total): 105 columns.
- A SMILES RDKit cannot parse is filtered out before prediction (`ADMETModel._filter_valid_molecules`, with a "invalid molecules removed" warning on stdout) and its row comes back with every prediction column empty; FunSuite reports it as a failure and fills nothing.
- Live run (Gly-Ala, `NCC(=O)NC(C)C(=O)O`): `molecular_weight` 146.146, `logP` -1.4656, HBA 3, HBD 3, `Lipinski` 4, `QED` 0.4531, `stereo_centers` 1, `tpsa` 92.42, no PAINS / BRENK / NIH alert; PIKAChU's mass for the same SMILES is 146.15.
- ADMET-AI v2 uses Chemprop v2 models retrained from scratch; the upstream README states that its predictions do not exactly match the ADMET-AI v1 models behind the paper and the public web server.
