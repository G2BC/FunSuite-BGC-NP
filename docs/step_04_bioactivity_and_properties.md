# Step 4: Bioactivity and Properties

## 1. Overview & Architecture

Step 4 is the last pipeline step. It reads the Step 3 classification report (`classification/step3_classification.json`; it falls back to `structures/step2_predictions.json` and then to `consolidated/fungi_bgc_consolidated.json`) and writes one `BioactivityProperties` record per BGC.

**What it computes.** One value: `molecular_weight`, for every BGC that carries a predicted SMILES (RAIChU, Step 2). The SMILES is parsed with PIKAChU (Terlouw et al., *J. Cheminform.* 2022, DOI: [10.1186/s13321-022-00616-5](https://doi.org/10.1186/s13321-022-00616-5); `pikachu.general.read_smiles`, explicit hydrogens) and the average molecular mass is the sum of PIKAChU's `element_to_amu` table over the parsed atoms. PIKAChU 1.x has no dedicated mass function, so this summation is the only PIKAChU-derived descriptor. It is an average mass (not a monoisotopic one) and is labelled `upstream:pikachu-chem@<version>` in `method` and in `metadata.provenance.molecular_weight`. A SMILES PIKAChU cannot parse (or that yields no atoms) leaves `molecular_weight` `null` with the reason in `metadata.molecular_weight_error`.

**What it does not compute (T11).** `logp`, `tpsa`, `hbd`, `hba`, `rotatable_bonds`, `qed`, `lipinski_violations`, the five bioactivity propensity scores (`antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score`) and `predicted_targets` are `null` / empty and declared `not_computed` in `metadata.provenance`. Earlier releases filled them with hand-written approximations (an ad-hoc atom-count logP presented as Wildman-Crippen, an Ertl-like TPSA table, a QED-like penalty), monomer-table and per-class guesses (`MonomerFallback`, `ClassFallback`) and constant per-class bioactivity scores and target lists. None of these came from an upstream tool, so they were removed; the schema keys are kept so older outputs still load and the frontend contract is stable.

**Planned upstream sources.** The physicochemical/ADMET columns are to come from ADMET-AI (Swanson et al. 2024, *Bioinformatics*, doi:10.1093/bioinformatics/btae416), tracked as remediation task T40. No ADMET-AI, Deep-PK or Riedling et al. model is wired today, and no pipeline tool card claims they ran (T53 decides whether they ever will).

```
     Step 3 classification report (or Step 2 structures / Step 1 consolidated JSON)
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │       Step4BioactivityPropertiesPredictor        │
         │  • PIKAChU: parse predicted SMILES, sum          │
         │    element_to_amu → molecular_weight             │
         │    (method = upstream:pikachu-chem@<version>)    │
         │  • every other field: null, not_computed         │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
         [step4_bioactivity.json]     [bioactivity_predictions.tsv]
         • one record per BGC         • 16 columns, N/A where not computed
         • per-field provenance
```

**Pre-flight.** `pikachu-chem` is the only runtime dependency. `funsuite bioactivity`, the web runner and the Snakemake rule verify it before any work starts (`required_tools_for_step(4)`); a missing package fails upfront with a `funsuite setup` instruction. Inside the step a missing package raises `PikachuUnavailableError`; it is never a silent empty result.

---

## 2. Output Fields and Provenance

| Field | Value today | Provenance (`metadata.provenance.<field>`) |
| :--- | :--- | :--- |
| `predicted_structure_smiles` | SMILES from Step 2 (RAIChU), copied through | inherited from Step 2 |
| `molecular_weight` | PIKAChU average mass (g/mol, 2 decimals) when a SMILES parses; else `null` | `upstream:pikachu-chem@<version>` or `not_computed` |
| `logp`, `tpsa`, `hbd`, `hba`, `rotatable_bonds`, `qed`, `lipinski_violations` | always `null` | `not_computed` |
| `antibacterial_score`, `antifungal_score`, `cytotoxic_anticancer_score`, `antiviral_score`, `immunosuppressive_score` | always `null` | `metadata.provenance.bioactivity_scores = not_computed` |
| `predicted_targets` | always `[]` | `not_computed` |
| `method` | `upstream:pikachu-chem@<version>` when `molecular_weight` was computed, else `not_computed` | record-level label; equals `provenance.molecular_weight` |

`metadata` also carries `source`, `chemoinformatics_engine` (`pikachu-chem@<version>` or `null`), `consensus_class` and `monomer_count` (traceability only; they drive no value) and, on parse failure, `molecular_weight_error`.

---

## 3. Deliverables & Output Schema

On every execution, Step 4 exports two deliverables into `<sample_dir>/bioactivity/`:

### 3.1 JSON Database: `step4_bioactivity.json`
Top-level container conforming to `Step4BioactivityReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-22T12:04:14.642000+00:00",
  "total_evaluated_bgcs": 121,
  "predictions": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
      "molecular_weight": 303.36,
      "logp": null,
      "tpsa": null,
      "hbd": null,
      "hba": null,
      "rotatable_bonds": null,
      "qed": null,
      "lipinski_violations": null,
      "antibacterial_score": null,
      "antifungal_score": null,
      "cytotoxic_anticancer_score": null,
      "antiviral_score": null,
      "immunosuppressive_score": null,
      "predicted_targets": [],
      "method": "upstream:pikachu-chem@1.1.6",
      "metadata": {
        "source": "Step4BioactivityPropertiesPredictor",
        "chemoinformatics_engine": "pikachu-chem@1.1.6",
        "consensus_class": "NRPS",
        "monomer_count": 3,
        "provenance": {
          "molecular_weight": "upstream:pikachu-chem@1.1.6",
          "logp": "not_computed",
          "tpsa": "not_computed",
          "hbd": "not_computed",
          "hba": "not_computed",
          "rotatable_bonds": "not_computed",
          "qed": "not_computed",
          "lipinski_violations": "not_computed",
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
    "raichu_structures_profiled": 12,
    "molecular_weights_computed": 12,
    "not_computed": ["logp", "tpsa", "hbd", "hba", "rotatable_bonds", "qed", "lipinski_violations",
                     "antibacterial_score", "antifungal_score", "cytotoxic_anticancer_score",
                     "antiviral_score", "immunosuppressive_score", "predicted_targets"]
  }
}
```

### 3.2 Tabular Summary: `bioactivity_predictions.tsv`
Standardized 16-column tab-delimited file. Only `bgc_id`, `predicted_structure_smiles` and `molecular_weight` can hold a value; columns 4-16 are `N/A` on every row until a real predictor is wired. The TSV does not carry provenance; consult the JSON record.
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

---

## 4. Command-Line Execution Reference

**Pre-flight.** `funsuite bioactivity` verifies `pikachu-chem` before any work and aborts with a `funsuite setup` instruction if it is missing. The web runner and the Snakemake `bioactivity` pre-flight apply the same gate. `pikachu-chem` ships in the `structure` extra of `pyproject.toml` (`pip install -e ".[structure]"`), which the root `environment.yml` installs (`-e .[ml,structure,web,dev]`); the Snakemake `step4_bioactivity_and_properties` rule runs in that environment by name (`conda: "funsuite-bgc-np"`).

Step 4 accepts a sample results directory or one of the Step 1/2/3 JSON reports. There is no "feature file" mode: any other input is rejected with a usage error (and `funsuite_bgc_np.prediction.predict_bioactivity` raises `ValueError`).

```bash
# Standard invocation on a sample results directory:
funsuite bioactivity results/GCA_014839625.1

# With command aliases:
funsuite predict results/GCA_014839625.1
funsuite predict-bioactivity results/GCA_014839625.1
funsuite step4 results/GCA_014839625.1

# Direct custom paths:
funsuite bioactivity results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/bioactivity/step4_bioactivity.json \
    --output-tsv results/GCA_014839625.1/bioactivity/bioactivity_predictions.tsv
```

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step4_bioactivity_properties import Step4BioactivityPropertiesPredictor

predictor = Step4BioactivityPropertiesPredictor()
report = predictor.process_sample(
    input_path=Path("results/GCA_014839625.1"),
)

print(f"BGCs processed: {report.total_evaluated_bgcs}")
print(f"PIKAChU molecular weights: {report.metadata['molecular_weights_computed']}")
```
