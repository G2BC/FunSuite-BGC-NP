# Step 2: Chemical Structure Prediction (Tier A Tractability Gate & MASPR)

## 1. Overview & Architecture

Step 2 of **FunSuite-BGC-NP** consumes the consolidated BGC dataset produced by Step 1 (`fungi_bgc_consolidated.json`) and initiates algorithmic chemical structure prediction for natural products.

```
       Step 1 Consolidated Dataset (fungi_bgc_consolidated.json)
                                  │
                                  ▼
                 ┌────────────────────────────────┐
                 │       TRACTABILITY GATE        │
                 │   (Biological Routing Engine)   │
                 └────────────────┬───────────────┘
                                  │
         ┌────────────────────────┴────────────────────────┐
         │                                                 │
         ▼                                                 ▼
[Tier A: Collinear Assembly Lines]              [Bypassed: Non-Collinear Pathways]
• NRPS (Non-Ribosomal Peptide Synthetase)       • Terpene (Cyclases / Terpene synthases)
• T1PKS (Modular Type I PKS)                    • Indole (Prenyltransferases)
• Hybrid PKS-NRPS                               • HR-PKS (Iterative Highly Reducing PKS)
         │                                      • NR-PKS (Iterative Non-Reducing PKS)
         ▼                                      • Saccharide, RiPP, PKS-Other
┌────────────────────────────────┐                         │
│ BaseTierATool Plugin Engine    │                         │
│ • MASPR (A-Domain Specificity) │                         │
│ • RAIChU (Tailoring - future)  │                         │
└────────────────┬───────────────┘                         │
                 │                                         │
                 ▼                                         ▼
   predicted_monomer_sequence               status: "Bypassed - Non-tractable
   ["D-Phe", "Pro", "Val", ...]                     assembly line"
                 │                                         │
                 └────────────────┬────────────────────────┘
                                  │
                                  ▼
                     [Step2StructureReport]
                     step2_predictions.json
```

---

## 2. The Tractability Gate (Biological Routing Logic)

### 2.1 Biological Collinearity vs. Iterative Recycling
Algorithmic structure prediction in natural products relies fundamentally on **collinear assembly-line logic**:
- **Tractable Assembly Lines (Tier A)**: In modular NRPS and modular Type I PKS enzymes, the spatial sequence of catalytic domains along the protein sequence directly dictates the sequence of monomers incorporated into the chemical scaffold. The enzymatic architecture functions as a biochemical conveyor belt.
- **Non-Tractable / Iterative Pathways (Bypassed)**: 
  - **Iterative Fungal PKS (HR-PKS and NR-PKS)**: Unlike modular bacterial PKS, fungal polyketide synthases are overwhelmingly **iterative single enzymes** that reuse their active sites cyclically to produce diverse chain lengths and folding patterns without collinear domain order.
  - **Terpenes, Indoles, and Alkaloids**: Biosynthesis is catalyzed by cyclases, prenyltransferases, and decorating monooxygenases acting on central precursors (IPP, DMAPP, tryptophan), lacking modular domain assembly lines.

### 2.2 Routing Decision Table

| Input Consensus Class | Tractability Status | Rationale | Action |
| :--- | :--- | :--- | :--- |
| `NRPS` | **Tier A Eligible** | Collinear adenylation domain assembly line | Route to `MasprRunner` |
| `T1PKS` / `Type I PKS` | **Tier A Eligible** | Collinear modular acyltransferase / KS line | Route to Tier A tools |
| `Hybrid PKS-NRPS` | **Tier A Eligible** | Mixed collinear peptide-polyketide assembly line | Route to `MasprRunner` & Tier A |
| `Terpene` | **Bypassed** | Non-collinear cyclization cascade | Tag bypassed, monomers `[]` |
| `Indole` | **Bypassed** | Prenylation / tailoring cascade | Tag bypassed, monomers `[]` |
| `HR-PKS` | **Bypassed** | Iterative enzyme recycling active sites | Tag bypassed, monomers `[]` |
| `NR-PKS` | **Bypassed** | Iterative enzyme recycling active sites | Tag bypassed, monomers `[]` |
| `RiPP` | **Bypassed** | Ribosomal precursor peptide cleavage | Tag bypassed, monomers `[]` |
| `Saccharide` | **Bypassed** | Glycosyltransferase networks | Tag bypassed, monomers `[]` |

---

## 3. Strategy Pattern / Plugin Architecture

Step 2 is built with a strictly decoupled Strategy Pattern:

### 3.1 Abstract Base Class (`BaseTierATool`)
All Tier A structure prediction engines inherit from `BaseTierATool`:
```python
class BaseTierATool(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...

    @property
    @abstractmethod
    def version(self) -> str: ...

    @property
    @abstractmethod
    def supported_classes(self) -> set[str]: ...

    @abstractmethod
    def extract_features(self, bgc: ConsolidatedBGC) -> list[Any]: ...

    @abstractmethod
    def predict(
        self,
        bgc: ConsolidatedBGC,
        features: list[Any],
        tool_output_path: Path | None = None,
    ) -> TierAStructurePrediction: ...
```

### 3.2 Extensibility
Future engines (e.g., RAIChU for enzymatic tailoring and macrocyclization, RODEO for RiPPs, or PRISM) plug into `Step2StructurePredictor` without modifying routing or orchestration logic:
```python
predictor = Step2StructurePredictor()
predictor.register_tool(RaichuTailoringRunner())
```

---

## 4. MASPR Integration (`MasprRunner`)

MASPR (Machine Learning A-domain Specificity Predictor) predicts amino acid substrate specificity for NRPS Adenylation (A) domains.

### 4.1 Adenylation Domain Isolation
`MasprRunner.extract_features` scans each gene within the cluster:
1. **Pfam Domain Signatures**: Inspects gene `domains` and `pfam` annotations for `AMP-binding`, `PF00501`, or `A-domain`.
2. **Positional Ordering**: Preserves genomic start/end coordinates and strand orientation to maintain true assembly-line sequence.
3. **Core Enzyme Fallbacks**: Recovers core NRPS synthetases via product descriptor heuristics if domain sub-annotations are missing.

### 4.2 Specificity Parsing & Monomer Synthesis
1. Parses MASPR output files in TSV, CSV, or JSON format.
2. Extracts predicted substrates (e.g., `D-Phe`, `L-Pro`, `Val`, `Leu`), confidence scores, and 10-residue Stachelhaus specificity binding pocket codes.
3. Maps predictions back to the corresponding `ADomainFeature` and synthesizes the collinear `predicted_monomer_sequence`.

### 4.3 Tabular TSV Deliverable (`maspr_predictions.tsv`)
On every execution of `funsuite structure`, the pipeline automatically exports `maspr_predictions.tsv` directly into `<sample_dir>/structures/`:
- Contains one row per detected Adenylation (A) domain across all Tier A eligible clusters.
- Detailed columns: `bgc_id`, `locus_tag`, `domain_id`, `gene_name`, `start`, `end`, `strand`, `predicted_substrate`, `confidence`, `stachelhaus_code`, `alternative_substrates`, `tool`.

---

## 5. Command-Line Execution Reference

FunSuite-BGC-NP standardizes all pipeline operations through the unified `funsuite` CLI entry point.

### 5.1 Basic Execution (Default Routing & Domain Extraction)
To evaluate the Tractability Gate and isolate A-domains for a sample results folder:
```bash
# Pass the sample directory directly (automatically resolves consolidated/fungi_bgc_consolidated.json)
funsuite structure results/GCA_014839625.1
```

Or target the consolidated JSON explicitly:
```bash
funsuite structure results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json \
    --output results/GCA_014839625.1/structures/step2_predictions.json
```

### 5.2 Execution with External MASPR Specificity Output
To map pre-computed MASPR specificity predictions (TSV, CSV, or JSON) onto the assembly lines:
```bash
funsuite structure results/GCA_014839625.1 \
    --maspr-output path/to/maspr_predictions.tsv
```

*Note: Command aliases `funsuite predict-structure` and `funsuite step2` are also supported.*

### 5.3 Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor

predictor = Step2StructurePredictor()
report = predictor.process_sample(
    input_path=Path("results/sample/consolidated/fungi_bgc_consolidated.json"),
    output_path=Path("results/sample/structures/step2_predictions.json"),
    maspr_file=Path("path/to/maspr_predictions.tsv"),
)

print(f"Total BGCs: {report.total_bgcs}")
print(f"Tier A Eligible: {report.tier_a_eligible_count}")
print(f"Bypassed: {report.tier_a_bypassed_count}")
```

