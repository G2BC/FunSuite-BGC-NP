# Step 3: Chemical Classification

## 1. Overview & Architecture

Step 3 of **FunSuite-BGC-NP** consumes the predicted chemical monomer sequences and structures produced by Step 2 (`step2_predictions.json`), cross-references MIBiG homology and secondary metabolite classes from Step 1 (`fungi_bgc_consolidated.json`), and systematically classifies natural products into standardized chemical taxonomies.

```
          Step 2 Predicted Structures (step2_predictions.json)
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │          Step3ChemicalClassifier Engine          │
         │  • Monomer Composition & Scaffold Detection      │
         │  • ClassyFire Chemical Taxonomy Hierarchy        │
         │  • NPClassifier Natural Product Pathways         │
         │  • MIBiG Chemical Class & Scaffold Ontologies    │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
       [step3_classification.json]   [chemical_classification.tsv]
       • Full structured report      • High-throughput summary
       • Taxonomy & confidence       • 11 tabular columns
```

---

## 2. Chemical Taxonomies Supported

### 2.1 ClassyFire Hierarchy
[ClassyFire](http://classyfire.wishartlab.com/) is a hierarchical chemical taxonomy consisting of 5 main levels:
- **Kingdom**: `Organic compounds`
- **Superclass**: e.g., `Organic acids and derivatives`, `Phenylpropanoids and polyketides`, `Lipids and lipid-like molecules`, `Organoheterocyclic compounds`.
- **Class**: e.g., `Peptidomimetics`, `Macrolides and lactone polyketides`, `Prenol lipids`, `Indoles and derivatives`.
- **Subclass**: e.g., `Non-ribosomal peptides`, `Modular polyketides`, `Terpenoids`, `Prenylated indole alkaloids`.

### 2.2 NPClassifier Hierarchy
[NPClassifier](https://npclassifier.ucsd.edu/) is a deep-learning natural product taxonomy organizing secondary metabolites into:
- **Pathway**: `Non-ribosomal peptide`, `Polyketide`, `Terpenoid`, `Alkaloid`, `Hybrid`, `Other`.
- **Superclass**: e.g., `Oligopeptides`, `Macrolides`, `Polyketide-Non-ribosomal peptide`, `Fungal terpenoids`.
- **Class**: e.g., `Oligopeptide (N-mer)`, `Type I modular polyketide`, `Acyl-peptide / Peptidyl-polyketide`, `Sesquiterpene / Diterpene`.

### 2.3 MIBiG Chemical Class & Scaffold Family
- Direct resolution from MIBiG reference natural product standards (`NRP`, `Polyketide`, `Terpene`, `Alkaloid`, `Polyketide+NRP`).
- Structural scaffold classification: `Linear or cyclic non-ribosomal peptide`, `Polyketide-peptide hybrid`, `Polyketide macrolide`, `Aliphatic fatty-acyl polyketide`, `Polycyclic aromatic polyketide`, `Isoprenoid carbocycle`, `Indole-diketopiperazine`.

---

## 3. Classification Decision Matrix

| BGC Class | ClassyFire Superclass | NPClassifier Pathway | NPClassifier Superclass | Scaffold Family |
| :--- | :--- | :--- | :--- | :--- |
| `NRPS` | Organic acids and derivatives | Non-ribosomal peptide | Oligopeptides | Linear or cyclic NRP |
| `Hybrid PKS-NRPS` | Phenylpropanoids and polyketides | Hybrid | Polyketide-NRP | Polyketide-peptide hybrid |
| `PKS` / `T1PKS` | Phenylpropanoids and polyketides | Polyketide | Macrolides | Polyketide macrolide |
| `HR-PKS` | Phenylpropanoids and polyketides | Polyketide | Linear polyketides | Aliphatic fatty-acyl polyketide |
| `NR-PKS` | Phenylpropanoids and polyketides | Polyketide | Aromatic polyketides | Polycyclic aromatic polyketide |
| `Terpene` | Lipids and lipid-like molecules | Terpenoid | Fungal terpenoids | Isoprenoid carbocycle |
| `Indole` | Organoheterocyclic compounds | Alkaloid | Tryptophan-derived alkaloids | Indole-diketopiperazine |

---

## 4. Deliverables & Output Schema

On every execution, Step 3 exports two primary deliverables directly into `<sample_dir>/classification/`:

### 4.1 JSON Database: `step3_classification.json`
Top-level container conforming to `Step3ClassificationReport`:
```json
{
  "sample_id": "GCA_014839625.1",
  "created_at": "2026-09-16T12:04:12.313000+00:00",
  "total_classified_bgcs": 121,
  "classifications": [
    {
      "bgc_id": "BGC_020_WIWV01000068.1",
      "predicted_structure_smiles": null,
      "classyfire_kingdom": "Organic compounds",
      "classyfire_superclass": "Phenylpropanoids and polyketides",
      "classyfire_class": "Hybrid polyketide-peptides",
      "classyfire_subclass": "Peptidyl-polyketides",
      "npclassifier_pathway": "Hybrid",
      "npclassifier_superclass": "Polyketide-Non-ribosomal peptide",
      "npclassifier_class": "Acyl-peptide / Peptidyl-polyketide",
      "mibig_chemical_class": "Polyketide+NRP",
      "scaffold_family": "Polyketide-peptide hybrid",
      "confidence": 0.85,
      "metadata": {
        "consensus_class": "Hybrid PKS-NRPS",
        "monomer_count": 2,
        "monomers": ["Methylmalonyl-CoA", "3-ohLeu"]
      }
    }
  ],
  "classification_tsv_path": ".../classification/chemical_classification.tsv"
}
```

### 4.2 Tabular Summary: `chemical_classification.tsv`
Standardized 11-column tab-delimited file:
1. `bgc_id`
2. `classyfire_kingdom`
3. `classyfire_superclass`
4. `classyfire_class`
5. `classyfire_subclass`
6. `npclassifier_pathway`
7. `npclassifier_superclass`
8. `npclassifier_class`
9. `mibig_chemical_class`
10. `scaffold_family`
11. `confidence`

---

## 5. Command-Line Execution Reference

Step 3 is executed via the unified `funsuite` CLI entry point:

```bash
# Standard invocation on a sample results directory:
funsuite classify results/GCA_014839625.1

# With command aliases:
funsuite classify-chemical results/GCA_014839625.1
funsuite step3 results/GCA_014839625.1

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

