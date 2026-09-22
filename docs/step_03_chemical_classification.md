# Step 3: Chemical Classification

## 1. Overview & Architecture

Step 3 of **FunSuite-BGC-NP** consumes the predicted chemical monomer sequences and structures produced by Step 2 (`step2_predictions.json`), cross-references MIBiG homology and secondary metabolite classes from Step 1 (`fungi_bgc_consolidated.json`), and systematically classifies natural products into standardized chemical taxonomies.

```
          Step 2 Predicted Structures (step2_predictions.json with RAIChU SMILES)
                                   │
                                   ▼
         ┌──────────────────────────────────────────────────┐
         │          Step3ChemicalClassifier Engine          │
         │  • Ingests RAIChU Synthesized SMILES & Macrocycles│
         │  • Monomer Composition & Scaffold Detection      │
         │  • ClassyFire Chemical Taxonomy Hierarchy        │
         │  • NPClassifier Natural Product Pathways         │
         │  • MIBiG Chemical Class & Scaffold Ontologies    │
         │  • Refines Diketopiperazines & Cyclic Peptides   │
         └─────────────────────────┬────────────────────────┘
                                   │
                    ┌──────────────┴──────────────┐
                    ▼                             ▼
       [step3_classification.json]   [chemical_classification.tsv]
       • Full structured report      • High-throughput summary
       • Taxonomy & confidence       • 12 tabular columns (incl. SMILES)
```

---

## 2. Chemical Taxonomies Supported

### 2.1 ClassyFire Hierarchy
[ClassyFire](http://classyfire.wishartlab.com/) is a hierarchical chemical taxonomy consisting of 5 main levels:
- **Kingdom**: `Organic compounds`
- **Superclass**: e.g., `Organic acids and derivatives`, `Phenylpropanoids and polyketides`, `Lipids and lipid-like molecules`, `Organoheterocyclic compounds`.
- **Class**: e.g., `Peptidomimetics`, `Diketopiperazines`, `Macrolides and lactone polyketides`, `Prenol lipids`, `Indoles and derivatives`.
- **Subclass**: e.g., `Non-ribosomal peptides`, `Cyclic peptides`, `Linear peptides`, `Modular polyketides`, `Terpenoids`, `Prenylated indole alkaloids`.

### 2.2 NPClassifier Hierarchy
[NPClassifier](https://npclassifier.ucsd.edu/) is a deep-learning natural product taxonomy organizing secondary metabolites into:
- **Pathway**: `Non-ribosomal peptide`, `Polyketide`, `Terpenoid`, `Alkaloid`, `Hybrid`, `Other`.
- **Superclass**: e.g., `Oligopeptides`, `Macrolides`, `Polyketide-Non-ribosomal peptide`, `Fungal terpenoids`.
- **Class**: e.g., `Cyclic peptide (Diketopiperazine)`, `Cyclic peptide (N-mer)`, `Linear peptides`, `Type I modular polyketide`, `Acyl-peptide / Peptidyl-polyketide`, `Sesquiterpene / Diterpene`.

### 2.3 Structural Refinement via RAIChU Chemical Structures
When Step 2 synthesizes structures via RAIChU:
- **Cyclic Dipeptides**: Ingests cyclic 2-mer SMILES and classifies into ClassyFire `Diketopiperazines` / `Cyclic peptides` and NPClassifier `Cyclic peptide (Diketopiperazine)`.
- **Cyclic Oligopeptides**: Ingests macrocyclized SMILES (`is_cyclic=True`) and assigns `Cyclic peptides` and `Cyclic peptide (N-mer)`.
- **Macrolactones / Macrolactams**: Ingests cyclized polyketide and hybrid products, mapping to `Macrolides and lactone polyketides` or `Peptidyl-polyketide macrolactams`.
- **Linear Peptides**: Identifies uncyclized assembly lines and classifies as `Peptidomimetics` / `Linear peptides`.

### 2.4 MIBiG Chemical Class & Scaffold Family
- Direct resolution from MIBiG reference natural product standards (`NRP`, `Polyketide`, `Terpene`, `Alkaloid`, `Polyketide+NRP`).
- Structural scaffold classification: `Linear or cyclic non-ribosomal peptide`, `Cyclic non-ribosomal peptide (Diketopiperazine)`, `Polyketide-peptide hybrid`, `Polyketide macrolide`, `Aliphatic fatty-acyl polyketide`, `Polycyclic aromatic polyketide`, `Isoprenoid carbocycle`, `Indole-diketopiperazine`.

### 2.5 BGC-MAC Attention Ensemble Classification (`BgcMacMapRunner`)
Integrated into Step 3 via `BgcMacMapRunner`, **BGC-MAC** (Biosynthetic Gene Cluster Multi-Attention Classifier; *J. Chem. Inf. Model.* 2026, [DOI: 10.1021/acs.jcim.5c02082](https://doi.org/10.1021/acs.jcim.5c02082)) predicts biosynthetic class probabilities across 6 primary natural product classes directly from regional GenBank features:
- **6 Biosynthetic Classes**: `NRP`, `Other`, `Polyketide`, `RiPP`, `Saccharide`, `Terpene`.
- **ESM-2 650M Multi-Head Attention**: Passes full BGC protein and domain sequences through Meta's ESM-2 650M transformer, generating 1280-dimensional sequence embeddings. A multi-head cross-attention mechanism queries learned class embeddings against the cluster's enzymatic representations.
- **9-Model Ensemble Calibration**: Averages sigmoid activation probabilities across 9 independently trained models in the checkpoint ensemble to provide robust, well-calibrated class probabilities (`bgc_mac_probabilities`) and identify the top class (`bgc_mac_prediction`).

---

## 3. Classification Decision Matrix

| BGC Class | ClassyFire Superclass | NPClassifier Pathway | NPClassifier Superclass | Scaffold Family |
| :--- | :--- | :--- | :--- | :--- |
| `NRPS` (Cyclic 2-mer) | Organic acids and derivatives | Non-ribosomal peptide | Oligopeptides | Cyclic NRP (Diketopiperazine) |
| `NRPS` (Cyclic N-mer) | Organic acids and derivatives | Non-ribosomal peptide | Oligopeptides | Cyclic non-ribosomal peptide |
| `NRPS` (Linear) | Organic acids and derivatives | Non-ribosomal peptide | Oligopeptides | Linear non-ribosomal peptide |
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
      "bgc_id": "BGC_013_WIWV01000006.1",
      "predicted_structure_smiles": "CC([C@H](NC(=O)CNC(=O)[C@@H](N2)Cc1ccccc1)C2=O)C",
      "classyfire_kingdom": "Organic compounds",
      "classyfire_superclass": "Organic acids and derivatives",
      "classyfire_class": "Diketopiperazines",
      "classyfire_subclass": "Cyclic peptides",
      "npclassifier_pathway": "Non-ribosomal peptide",
      "npclassifier_superclass": "Oligopeptides",
      "npclassifier_class": "Cyclic peptide (Diketopiperazine)",
      "mibig_chemical_class": "NRP",
      "scaffold_family": "Cyclic non-ribosomal peptide (Diketopiperazine)",
      "confidence": 0.95,
      "bgc_mac_prediction": "NRP",
      "bgc_mac_probabilities": {
        "NRP": 0.9657,
        "Other": 0.0124,
        "Polyketide": 0.0089,
        "RiPP": 0.0012,
        "Saccharide": 0.0008,
        "Terpene": 0.0110
      },
      "metadata": {
        "source": "Step3ChemicalClassifier",
        "consensus_class": "NRPS",
        "monomer_count": 2,
        "monomers": ["Phe", "Val"],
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

### 4.2 Tabular Summary: `chemical_classification.tsv`
Standardized 14-column tab-delimited file:
1. `bgc_id`
2. `predicted_structure_smiles`
3. `classyfire_kingdom`
4. `classyfire_superclass`
5. `classyfire_class`
6. `classyfire_subclass`
7. `npclassifier_pathway`
8. `npclassifier_superclass`
9. `npclassifier_class`
10. `mibig_chemical_class`
11. `scaffold_family`
12. `confidence`
13. `bgc_mac_prediction`
14. `bgc_mac_probabilities`

---

## 5. Command-Line Execution Reference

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

