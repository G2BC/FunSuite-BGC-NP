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
• T1PKS / PKS (Modular Type I PKS)              • Indole (Prenyltransferases)
• Hybrid PKS-NRPS (Interleaved Assembly)        • HR-PKS (Iterative Highly Reducing PKS)
         │                                      • NR-PKS (Iterative Non-Reducing PKS)
         ▼                                      • Saccharide, RiPP, PKS-Other
┌──────────────────────────────────────────┐                   │
│ BaseTierATool Plugin Engine              │                   │
│ • MASPR (A-Domain Specificity & ESM-2)   │                   │
│ • AntiSmashHarvester (A & AT Specificity)│                   │
│ • Hybrid Collinear Monomer Assembler     │                   │
│ • RAIChU (Tailoring - future)            │                   │
└────────────────────┬─────────────────────┘                   │
                     │                                         │
                     ▼                                         ▼
       predicted_monomer_sequence               status: "Bypassed - Non-tractable
  ["Malonyl-CoA", "Phe", "Methylmalonyl-CoA"]           assembly line"
                     │                                         │
                     └────────────────┬────────────────────────┘
                                      │
                                      ▼
                         [Step2StructureReport]
                         step2_predictions.json
                         maspr_predictions.tsv
```

---

## 2. The Tractability Gate (Biological Routing Logic)

### 2.1 Biological Collinearity vs. Iterative Recycling
Algorithmic structure prediction in natural products relies fundamentally on **collinear assembly-line logic**:
- **Tractable Assembly Lines (Tier A)**: In modular NRPS, modular Type I PKS, and Hybrid PKS-NRPS enzymes, the spatial sequence of catalytic domains along the protein sequence directly dictates the sequence of monomers incorporated into the chemical scaffold. The enzymatic architecture functions as a biochemical conveyor belt.
- **Non-Tractable / Iterative Pathways (Bypassed)**: 
  - **Iterative Fungal PKS (HR-PKS and NR-PKS)**: Unlike modular bacterial PKS, fungal polyketide synthases are overwhelmingly **iterative single enzymes** that reuse their active sites cyclically to produce diverse chain lengths and folding patterns without collinear domain order.
  - **Terpenes, Indoles, and Alkaloids**: Biosynthesis is catalyzed by cyclases, prenyltransferases, and decorating monooxygenases acting on central precursors (IPP, DMAPP, tryptophan), lacking modular domain assembly lines.

### 2.2 Routing Decision Table

| Input Consensus Class | Tractability Status | Catalytic Domains Targeted | Action |
| :--- | :--- | :--- | :--- |
| `NRPS` | **Tier A Eligible** | Adenylation (A) domains (`AMP-binding`) | Route to `MasprRunner` / `AntiSmashHarvester` |
| `T1PKS` / `Type I PKS` / `PKS` | **Tier A Eligible** | Acyltransferase (AT) domains (`PKS_AT`) | Route to `AntiSmashHarvester` (Minowa/ATSignature) |
| `Hybrid PKS-NRPS` / `NRPS-PKS` | **Tier A Eligible** | Interleaved A and AT domains | Collinear assembly across A & AT domains |
| `Terpene` | **Bypassed** | None | Tag bypassed, monomers `[]` |
| `Indole` | **Bypassed** | None | Tag bypassed, monomers `[]` |
| `HR-PKS` | **Bypassed** | None (iterative mono-enzyme) | Tag bypassed, monomers `[]` |
| `NR-PKS` | **Bypassed** | None (iterative mono-enzyme) | Tag bypassed, monomers `[]` |
| `RiPP` | **Bypassed** | None | Tag bypassed, monomers `[]` |
| `Saccharide` | **Bypassed** | None | Tag bypassed, monomers `[]` |

---

## 3. Strategy Pattern & Domain Architecture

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
        antismash_dir: Path | None = None,
        engine: str = "ensemble",
    ) -> TierAStructurePrediction: ...
```

### 3.2 Dual Domain Support: Adenylation (A) & Acyltransferase (AT)
`ADomainFeature` models both NRPS Adenylation and PKS Acyltransferase domains:
- `domain_type`: `"A"` for Adenylation, `"AT"` for Acyltransferase.
- `signature_code`: 10-residue Stachelhaus active-site code for A-domains (e.g., `DVLFAGGVAK`), or 24-residue ATSignature for AT-domains (e.g., `QWETDYSQQAGHSSGRDVAYHSNV`).
- `predicted_substrate`: Amino acid monomer (e.g., `Phe`, `Leu`, `Cys`, `Pro`, `nDodec`) or polyketide extender unit (`Malonyl-CoA`, `Methylmalonyl-CoA`, `Methoxymalonyl-CoA`, etc.).

### 3.3 Collinear Monomer Assembly
For multi-domain NRPS, modular PKS, and Hybrid PKS-NRPS clusters, domains are sorted along the genomic scaffold by start position (and coding orientation), producing a true collinear precursor chain:
- **NRPS Example (`BGC_053`)**: `['Trp', 'Leu', 'Cys', 'Leu', 'Lys']`
- **Hybrid PKS-NRPS Example (`BGC_020`)**: `['Methylmalonyl-CoA', '3-ohLeu']`
- **Multi-domain Hybrid (`BGC_017`)**: `['Malonyl-CoA', 'nDodec', 'Pro', 'Cys', 'Orn', 'Ala', 'Lys']`

---

## 4. Native Engines & antiSMASH Harvester

Step 2 integrates both native deep-learning prediction and antiSMASH heuristic harvesting:

### 4.1 AntiSmashHarvester (NRPSPredictor & PKS AT Predictor)
1. Ingests Step 1 antiSMASH outputs (`*.genomic.json` and `*.genomic.gbk`) directly from `results/<sample>/antismash/`.
2. Extracts consensus A-domain specificities, Stachelhaus active-site signatures, and alternative substrate probability distributions from `nrpspksdomains`.
3. Extracts Minowa PKS AT-domain specificity predictions (e.g. `Malonyl-CoA`, `Methylmalonyl-CoA`) and 24-residue ATSignatures, filtering out non-extender starter domains (`SAT`, `cAT`) and inactive motifs.

### 4.2 Native MASPR Deep-Learning Engine (`MasprDeepLearningEngine`)
1. Embedded benchmark library: Curated from MASPR's 894 reference A-domains (`src/funsuite_bgc_np/data/maspr/adomain_reference_data.tsv`) covering 40 distinct amino acid substrate classes.
2. Local ESM-2 Model Execution: Uses the locally installed `esm2_t30_150M_UR50D` transformer checkpoint (`~/.cache/torch/hub/checkpoints/esm2_t30_150M_UR50D.pt`), fully pre-downloaded during installation with zero runtime network requests.
3. Specificity Classification: Computes signature similarity and ESM-2 sequence embeddings to assign high-confidence substrate calls when antiSMASH predictions are unassigned or discordant.

### 4.3 Tabular TSV Deliverable (`maspr_predictions.tsv`)
On every execution of `funsuite structure`, the pipeline automatically exports `maspr_predictions.tsv` directly into `<sample_dir>/structures/`:
- Contains one row per detected A or AT domain across all Tier A eligible clusters.
- Columns: `bgc_id`, `locus_tag`, `domain_id`, `gene_name`, `start`, `end`, `strand`, `predicted_substrate`, `confidence`, `stachelhaus_code`, `alternative_substrates`, `tool`.

---

## 5. Command-Line Execution Reference

FunSuite-BGC-NP standardizes all pipeline operations through the unified `funsuite` CLI entry point.

### 5.1 Standard Execution (Recommended: Ensemble Mode)
To evaluate the Tractability Gate, harvest antiSMASH catalytic predictions (A and AT domains), and execute native MASPR deep learning:
```bash
# Pass the sample directory directly (automatically resolves consolidated JSON and antiSMASH directory)
funsuite structure results/GCA_014839625.1
```

Or target the consolidated JSON explicitly with custom output:
```bash
funsuite structure results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json \
    --output results/GCA_014839625.1/structures/step2_predictions.json \
    --engine ensemble
```

### 5.2 Specificity Engine Selection
FunSuite-BGC-NP supports three engine modes via `--engine`:
- `--engine ensemble` (Default): Combines antiSMASH NRPSPredictor / PKSPredictor with native MASPR deep learning and Stachelhaus signature matching. High-confidence calls from both tools form an ensemble consensus.
- `--engine maspr`: Runs pure native MASPR deep-learning classification using local ESM-2 transformer embeddings and the 894-reference benchmark library.
- `--engine antismash`: Extracts catalytic domain specificities strictly from Step 1 antiSMASH annotation files (`*.genomic.json` and `*.genomic.gbk`).

```bash
# Force pure MASPR deep-learning mode
funsuite structure results/GCA_014839625.1 --engine maspr

# Force antiSMASH-only harvester mode
funsuite structure results/GCA_014839625.1 --engine antismash
```

### 5.3 Execution with External MASPR Specificity Output
To map pre-computed MASPR specificity predictions (TSV, CSV, or JSON) onto the assembly lines:
```bash
funsuite structure results/GCA_014839625.1 \
    --maspr-output path/to/maspr_predictions.tsv
```

*Note: Command aliases `funsuite predict-structure` and `funsuite step2` are also supported.*

### 5.4 Programmatic Python API
```python
from pathlib import Path
from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor

predictor = Step2StructurePredictor()
report = predictor.process_sample(
    input_path=Path("results/GCA_014839625.1/consolidated/fungi_bgc_consolidated.json"),
    output_path=Path("results/GCA_014839625.1/structures/step2_predictions.json"),
    antismash_dir=Path("results/GCA_014839625.1/antismash"),
    engine="ensemble",
)

print(f"Total BGCs: {report.total_bgcs}")
print(f"Tier A Eligible: {report.tier_a_eligible_count}")
print(f"Bypassed: {report.tier_a_bypassed_count}")
```

