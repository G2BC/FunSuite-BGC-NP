# Step 3: Chemical Classification

## 1. Overview & Architecture

Step 3 of **FunSuite-BGC-NP** consumes the Step 2 predictions (`structures/step2_predictions.json`, or the Step 1 `consolidated/fungi_bgc_consolidated.json` when Step 2 output is absent) and writes one `ChemicalClassification` record per BGC. Only three labels are ever filled in; every other field is left `null` and declared as such in `metadata.provenance`:

| Field(s) | Producer | Provenance |
| :--- | :--- | :--- |
| `bgc_mac_prediction`, `bgc_mac_probabilities` | BGC-MAC ensemble (`BgcMacMapRunner`) on the BGC's regional GenBank file | BGC-MAC model output; `null` with `--skip-bgc-mac` or when no GenBank file is found |
| `mibig_chemical_class` | Copied verbatim from the Step 1 `mibig_top_hit.product_class` | Step 1 KnownClusterBlast; `null` when the BGC has no MIBiG hit |
| `funsuite_rule_based_class` | `rule_based_class()`: a string rule over the Step 1 consensus class | `method: funsuite-heuristic:class-rule`; `null` (`not_computed`) outside the rule |
| `classyfire_kingdom` / `_superclass` / `_class` / `_subclass` | none | always `null`; `metadata.provenance.classyfire = not_computed` |
| `npclassifier_pathway` / `_superclass` / `_class` | none | always `null`; `metadata.provenance.npclassifier = not_computed` |
| `scaffold_family`, `confidence` | none | always `null`; `metadata.provenance.scaffold_family = not_computed` |

**No external chemical-taxonomy service is called by Step 3.** Earlier versions filled the ClassyFire and NPClassifier fields from an if/elif table keyed on the consensus class and attached hard-coded confidence values; that output was not produced by either tool and has been removed. The fields remain in the schema so that real REST adapters can populate them later without a schema change.

```
   Step 2 predictions (step2_predictions.json)   or   Step 1 consolidated report
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │          Step3ChemicalClassifier                 │
         │  • BGC-MAC ensemble on the regional GenBank      │
         │  • MIBiG top-hit class copied from Step 1        │
         │  • FunSuite rule-based class (consensus string)  │
         │  • ClassyFire / NPClassifier slots: not_computed │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
       [step3_classification.json]   [chemical_classification.tsv]
       • Full structured report      • 16 tabular columns (incl. `method`)
```

---

## 2. Labels Assigned by Step 3

### 2.1 FunSuite rule-based class (`funsuite_rule_based_class`)
A string rule over the Step 1 consensus label (`rule_based_class` in `step3_chemical_classifier.py`). It never inspects monomers or SMILES and never echoes an unrecognised class back as a label.

| Consensus class contains | `funsuite_rule_based_class` |
| :--- | :--- |
| `NRPS` and not `PKS` | `NRP` |
| `HYBRID`, or both `PKS` and `NRPS` | `Polyketide+NRP` |
| `PKS` or `POLYKETIDE` | `Polyketide` |
| `TERPENE` | `Terpene` |
| `INDOLE` or `ALKALOID` | `Alkaloid` |
| anything else (`RiPP`, `Saccharide`, `Other`, `Unknown`, ...) | `null` |

A record whose rule fired carries `method: funsuite-heuristic:class-rule`; otherwise `method: not_computed`.

### 2.2 MIBiG hit class (`mibig_chemical_class`)
Copied from `mibig_top_hit.product_class` (or `class`) of the Step 1 consolidated record. It is only available when Step 3 reads the consolidated report; it is never inferred from the consensus class, so a BGC without a MIBiG hit has `mibig_chemical_class: null`.

### 2.3 Taxonomy slots that are not computed
`classyfire_kingdom`, `classyfire_superclass`, `classyfire_class`, `classyfire_subclass`, `npclassifier_pathway`, `npclassifier_superclass`, `npclassifier_class`, `scaffold_family` and `confidence` are `null` in every record and are listed as `not_computed` in `metadata.provenance`. Consumers must read them as "not run", not as "unclassified".

### 2.4 BGC-MAC Attention Ensemble Classification (`BgcMacMapRunner`)
Integrated into Step 3 via `BgcMacMapRunner`, **BGC-MAC** (Biosynthetic Gene Cluster Multi-Attention Classifier; Lu et al., *J. Chem. Inf. Model.* 2026, 66(1): 138–151, [DOI: 10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082)) predicts biosynthetic class probabilities across 6 primary natural product classes directly from regional GenBank features:
- **6 Biosynthetic Classes**: `NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`.
- **ESM-2 650M Multi-Head Attention**: Passes full BGC protein and domain sequences through Meta's ESM-2 650M transformer, generating 1280-dimensional sequence embeddings. A multi-head cross-attention mechanism queries learned class embeddings against the cluster's enzymatic representations.
- **9-Model Ensemble Calibration**: Averages sigmoid activation probabilities across 9 independently trained models in the checkpoint ensemble to provide robust, well-calibrated class probabilities (`bgc_mac_probabilities`) and identify the top class (`bgc_mac_prediction`).

---

## 3. Deliverables & Output Schema

On every execution, Step 3 exports two primary deliverables directly into `<sample_dir>/classification/`:

### 3.1 JSON Database: `step3_classification.json`
Top-level container conforming to `Step3ClassificationReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-16T12:04:12.313000+00:00",
  "total_classified_bgcs": 121,
  "classifications": [
    {
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
      "classyfire_kingdom": null,
      "classyfire_superclass": null,
      "classyfire_class": null,
      "classyfire_subclass": null,
      "npclassifier_pathway": null,
      "npclassifier_superclass": null,
      "npclassifier_class": null,
      "mibig_chemical_class": null,
      "funsuite_rule_based_class": "NRP",
      "scaffold_family": null,
      "confidence": null,
      "bgc_mac_prediction": "NRP",
      "bgc_mac_probabilities": {
        "NRP": 0.9657,
        "Other": 0.0124,
        "Polyketide": 0.0089,
        "RiPP": 0.0012,
        "Saccharide": 0.0008,
        "Terpene": 0.0110
      },
      "method": "funsuite-heuristic:class-rule",
      "metadata": {
        "source": "Step3ChemicalClassifier",
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "monomers": ["Phe", "Val"],
        "provenance": {
          "classyfire": "not_computed",
          "npclassifier": "not_computed",
          "scaffold_family": "not_computed",
          "funsuite_rule_based_class": "funsuite-heuristic:class-rule"
        },
        "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
        "is_cyclic": true,
        "raichu_details": {
          "source_mode": "antismash_region",
          "cyclisation_type": "condensative"
        }
      }
    }
  ],
  "classification_tsv_path": ".../classification/chemical_classification.tsv"
}
```

### 3.2 Tabular Summary: `chemical_classification.tsv`
Standardized 16-column tab-delimited file. Columns 3-9, 12 and 13 are `N/A` in every row until the corresponding service adapters exist; they are kept so the layout stays stable.
1. `bgc_id`
2. `predicted_structure_smiles`
3. `classyfire_kingdom` (`N/A`)
4. `classyfire_superclass` (`N/A`)
5. `classyfire_class` (`N/A`)
6. `classyfire_subclass` (`N/A`)
7. `npclassifier_pathway` (`N/A`)
8. `npclassifier_superclass` (`N/A`)
9. `npclassifier_class` (`N/A`)
10. `mibig_chemical_class`
11. `funsuite_rule_based_class`
12. `scaffold_family` (`N/A`)
13. `confidence` (`N/A`)
14. `bgc_mac_prediction`
15. `bgc_mac_probabilities`
16. `method`

---

## 4. Command-Line Execution Reference

**Pre-flight.** Unless `--skip-bgc-mac` is given, `funsuite classify` verifies the BGC-MAC assets (`bgc_mac_map`: checkpoints, ESM-2 650M weights, packages) before any work and aborts with a `funsuite setup` instruction if they are missing; nothing is downloaded at run time. The web runner and the Snakemake `classify` pre-flight apply the same gate. The packages are the `ml` extra of `pyproject.toml` (`pip install -e ".[ml]"`), which is what `workflow/envs/bgc_mac_map.yaml` installs.

Step 3 is executed via the unified `funsuite` CLI entry point:

```bash
# Standard invocation on a sample results directory (with automatic BGC-MAC inference):
funsuite classify results/GCA_014839625.1

# With command aliases:
funsuite classify-chemical results/GCA_014839625.1
funsuite step3 results/GCA_014839625.1

# Skip deep-learning BGC-MAC ensemble classification:
funsuite classify results/GCA_014839625.1 --skip-bgc-mac

# Standalone BGC-MAC prediction on any regional GenBank file:
funsuite bgc-mac results/GCA_014839625.1/antismash/WIWV01000021.1.region001.gbk

# Direct input from Step 2 JSON output:
funsuite classify results/GCA_014839625.1/structures/step2_predictions.json \
    --output results/GCA_014839625.1/classification/step3_classification.json \
    --output-tsv results/GCA_014839625.1/classification/chemical_classification.tsv
```

### Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step3_chemical_classifier import Step3ChemicalClassifier

classifier = Step3ChemicalClassifier()
report = classifier.process_sample(
    input_path=Path("results/GCA_014839625.1"),
)

print(f"Total classified BGCs: {report.total_classified_bgcs}")
```

