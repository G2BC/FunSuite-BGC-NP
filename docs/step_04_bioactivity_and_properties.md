# Step 4: Bioactivity and Properties

## 1. Overview & Architecture

Step 4 is the functional and pharmacological culmination of **FunSuite-BGC-NP**. It ingests the predicted chemical structures from Step 2 (`step2_predictions.json`) and the chemical taxonomies from Step 3 (`step3_classification.json`), executing dual computational profiling:
1. **Physicochemical & ADMET Profiling**: Calculates molecular weight, lipophilicity (LogP), polar surface area (TPSA), hydrogen bond parameters, drug-likeness (QED), and Lipinski Rule-of-Five compliance.
2. **Bioactivity Propensity Scoring**: Estimates bioactivity potential across five major therapeutic axes (antibacterial, antifungal, cytotoxic/anticancer, antiviral, immunosuppressive) and infers putative cellular target mechanisms.

```
          Step 2 Structures + Step 3 Chemical Classifications
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │       Step4BioactivityPropertiesPredictor        │
         │  • Physicochemical & Drug-Likeness Engine        │
         │    (MW, LogP, TPSA, HBD, HBA, QED, Lipinski)     │
         │  • Therapeutic Bioactivity Propensity Model      │
         │    (Antibacterial, Antifungal, Cytotoxic, etc.)  │
         │  • Cellular Target Category Inference            │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
         [step4_bioactivity.json]     [bioactivity_predictions.tsv]
         • Full structured database   • High-throughput screening table
         • ADMET & target details     • 15 tabular columns
```

---

## 2. Calculated Physicochemical & ADMET Properties

| Property | Symbol / Key | Description | Drug-Likeness Ideal Range |
| :--- | :--- | :--- | :--- |
| **Molecular Weight** | `molecular_weight` | Calculated from assembled monomers and condensation units (g/mol). | $150 \le MW \le 500$ (small molecule) |
| **Lipophilicity** | `logp` | Calculated octanol-water partition coefficient. | $-0.4 \le \text{LogP} \le 5.0$ |
| **Polar Surface Area** | `tpsa` | Topological polar surface area ($\text{Å}^2$). | $\text{TPSA} \le 140\ \text{Å}^2$ (oral bioavailability) |
| **Hydrogen Bond Donors** | `hbd` | Count of NH and OH hydrogen bond donor groups. | $\text{HBD} \le 5$ |
| **Hydrogen Bond Acceptors** | `hba` | Count of nitrogen and oxygen acceptor atoms. | $\text{HBA} \le 10$ |
| **Rotatable Bonds** | `rotatable_bonds` | Number of free-rotating single bonds. | $\le 10$ |
| **Drug-Likeness Score** | `qed` | Quantitative Estimate of Drug-likeness ($0.0 \le \text{QED} \le 1.0$). | $\ge 0.50$ (high drug-likeness) |
| **Lipinski Violations** | `lipinski_violations` | Total count of violations of Lipinski's Rule of Five ($0 \le N \le 4$). | $0$ or $1$ |

---

## 3. Therapeutic Bioactivity Propensity Profiling

Each predicted natural product is scored across five primary bioactivity domains on a normalized scale ($0.0 \le score \le 1.0$):

### 3.1 Therapeutic Axes
- **Antibacterial Score (`antibacterial_score`)**: Propensity to inhibit bacterial growth, enriched in cyclic and non-ribosomal peptide scaffolds.
- **Antifungal Score (`antifungal_score`)**: Propensity for antifungal activity against competitor mold or yeast pathogens.
- **Cytotoxic / Anticancer Score (`cytotoxic_anticancer_score`)**: Propensity for antiproliferative or apoptotic cellular activity, prominent in polyketide macrolides, hybrid polyketide-peptides, and prenylated indole alkaloids.
- **Antiviral Score (`antiviral_score`)**: Propensity for envelope glycoprotein or viral replication disruption, characteristic of complex fungal terpenoids.
- **Immunosuppressive Score (`immunosuppressive_score`)**: Propensity for calcineurin or cyclophilin pathway interaction, characteristic of cyclosporin-like cyclic non-ribosomal peptides.

### 3.2 Putative Target Mechanisms (`predicted_targets`)
Infers candidate cellular target systems:
- Bacterial cell wall peptidoglycan synthesis
- Cell membrane lipid bilayer integrity
- Bacterial 70S / eukaryotic 80S ribosome elongation
- 20S / 26S proteasome catalytic core
- Microtubule tubulin polymerization
- DNA Topoisomerase II

---

## 4. Deliverables & Output Schema

On every execution, Step 4 exports two primary deliverables into `<sample_dir>/bioactivity/`:

### 4.1 JSON Database: `step4_bioactivity.json`
Top-level container conforming to `Step4BioactivityReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-16T12:04:14.642000+00:00",
  "total_evaluated_bgcs": 121,
  "predictions": [
    {
      "bgc_id": "BGC_020_WIWV01000068.1",
      "predicted_structure_smiles": null,
      "molecular_weight": 203.25,
      "logp": 0.2,
      "tpsa": 78.0,
      "hbd": 3,
      "hba": 5,
      "rotatable_bonds": 4,
      "qed": 0.85,
      "lipinski_violations": 0,
      "antibacterial_score": 0.8,
      "antifungal_score": 0.75,
      "cytotoxic_anticancer_score": 0.85,
      "antiviral_score": 0.2,
      "immunosuppressive_score": 0.15,
      "predicted_targets": [
        "Bacterial ribosome",
        "Eukaryotic translation elongation",
        "Proteasome"
      ],
      "metadata": {
        "consensus_class": "Hybrid PKS-NRPS",
        "monomer_count": 2
      }
    }
  ],
  "bioactivity_tsv_path": ".../bioactivity/bioactivity_predictions.tsv"
}
```

### 4.2 Tabular Summary: `bioactivity_predictions.tsv`
Standardized 15-column tab-delimited file:
1. `bgc_id`
2. `molecular_weight`
3. `logp`
4. `tpsa`
5. `hbd`
6. `hba`
7. `rotatable_bonds`
8. `qed`
9. `lipinski_violations`
10. `antibacterial_score`
11. `antifungal_score`
12. `cytotoxic_anticancer_score`
13. `antiviral_score`
14. `immunosuppressive_score`
15. `predicted_targets`

---

## 5. Command-Line Execution Reference

Step 4 is executed via the unified `funsuite` CLI entry point:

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

print(f"Total evaluated natural products: {report.total_evaluated_bgcs}")
```

