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
         │  • Ingests RAIChU Synthesized SMILES & Macrocycles│
         │  • PIKACHU Chemoinformatics Engine               │
         │    (Exact isotopic MW, LogP, TPSA, HBD, HBA, QED)│
         │  • Rotatable Bond Analysis (Excludes Rings)      │
         │  • Therapeutic Bioactivity Propensity Model      │
         │    (Antibacterial, Antifungal, Cytotoxic, etc.)  │
         │  • Cellular Target Category Inference            │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
         [step4_bioactivity.json]     [bioactivity_predictions.tsv]
         • Full structured database   • High-throughput screening table
         • ADMET & target details     • 16 tabular columns (incl. SMILES)
```

---

## 2. Calculated Physicochemical & ADMET Properties

Step 4 utilizes the **PIKACHU** chemoinformatics library to compute exact structural descriptors directly from RAIChU synthesized SMILES representations:

| Property | Symbol / Key | Description | Calculation Engine | Drug-Likeness Ideal Range |
| :--- | :--- | :--- | :--- | :--- |
| **SMILES** | `predicted_structure_smiles` | Complete synthesized SMILES representation of the natural product. | RAIChU Assembly / Cyclisation | Linear or Macrocyclic structure |
| **Molecular Weight** | `molecular_weight` | Exact molecular weight in g/mol calculated from elemental isotopic masses. | `pikachu` exact AMU summation | $150 \le MW \le 500$ (small molecule) |
| **Lipophilicity** | `logp` | Calculated octanol-water partition coefficient (CLogP / Wildman-Crippen). | Atom-contribution LogP | $-0.4 \le \text{LogP} \le 5.0$ |
| **Polar Surface Area** | `tpsa` | Topological polar surface area ($\text{Å}^2$). | Ertl polar fragment algorithm | $\text{TPSA} \le 140\ \text{Å}^2$ (oral bioavailability) |
| **Hydrogen Bond Donors** | `hbd` | Count of NH and OH hydrogen bond donor groups. | Explicit hydrogen/heteroatom graph | $\text{HBD} \le 5$ |
| **Hydrogen Bond Acceptors** | `hba` | Count of nitrogen and oxygen acceptor atoms. | Heteroatom valence inspection | $\text{HBA} \le 10$ |
| **Rotatable Bonds** | `rotatable_bonds` | Number of free-rotating single non-ring bonds. | `pikachu.cycles` ring exclusion | $\le 10$ |
| **Drug-Likeness Score** | `qed` | Quantitative Estimate of Drug-likeness ($0.0 \le \text{QED} \le 1.0$). | Multimodal desirability metric | $\ge 0.50$ (high drug-likeness) |
| **Lipinski Violations** | `lipinski_violations` | Total count of violations of Lipinski's Rule of Five ($0 \le N \le 4$). | Threshold violations | $0$ or $1$ |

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
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
      "molecular_weight": 303.36,
      "logp": 1.20,
      "tpsa": 138.5,
      "hbd": 3,
      "hba": 6,
      "rotatable_bonds": 3,
      "qed": 0.85,
      "lipinski_violations": 0,
      "antibacterial_score": 0.85,
      "antifungal_score": 0.70,
      "cytotoxic_anticancer_score": 0.30,
      "antiviral_score": 0.20,
      "immunosuppressive_score": 0.65,
      "predicted_targets": [
        "Bacterial cell wall synthesis",
        "Cell membrane integrity",
        "Calcineurin / Cyclophilin"
      ],
      "metadata": {
        "source": "Step4BioactivityPropertiesPredictor",
        "chemoinformatics_engine": "PIKACHU_SMILES",
        "consensus_class": "NRPS",
        "monomer_count": 2
      }
    }
  ],
  "bioactivity_tsv_path": ".../bioactivity/bioactivity_predictions.tsv"
}
```

### 4.2 Tabular Summary: `bioactivity_predictions.tsv`
Standardized 16-column tab-delimited file:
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

## 5. Command-Line Execution Reference

**Pre-flight.** `funsuite bioactivity` verifies the chemoinformatics stack (`pikachu-chem`) before any work and aborts with a `funsuite setup` instruction if it is missing. The web runner and the Snakemake `bioactivity` pre-flight apply the same gate. `pikachu-chem` ships in the `structure` extra of `pyproject.toml` (`pip install -e ".[structure]"`), which the root `environment.yml` installs (`-e .[ml,structure,web,dev]`); the Snakemake `step4_bioactivity_and_properties` rule runs in that environment by name (`conda: "funsuite-bgc-np"`).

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

