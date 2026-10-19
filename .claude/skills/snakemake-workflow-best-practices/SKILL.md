---
name: snakemake-workflow-best-practices
description: Best-practice standards for Snakemake workflow organization, modular rules, conda environments, and idiomatic Python design patterns (Adapter, Strategy, Factory).
---

# Snakemake Workflow Best Practices & Architecture Standards

## Core Principles
All pipeline workflows in FunSuite-BGC-NP must strictly follow the canonical [Snakemake Workflow Template](https://github.com/snakemake-workflows/snakemake-workflow-template) structure and apply idiomatic Python design patterns (Adapter, Strategy, Factory) to ensure modularity, swappability, and testability.

---

## 1. Canonical Directory Layout

The repository must organize workflow assets according to the standard layout:

```
FunSuite-BGC-NP/
├── workflow/
│   ├── Snakefile                      # Canonical workflow entrypoint
│   ├── rules/                         # Modular rule files (*.smk)
│   │   ├── common.smk                 # Shared helpers, sample sheet parsing, wildcards
│   │   ├── bgc_mining.smk     # Identification, annotation & consolidation rules
│   │   ├── bgc_annotate.smk   # BGC Annotate rule (T265)
│   │   ├── chemical_structure.smk # Structure prediction rules
│   │   ├── chemical_classification.smk # Chemical classification rules
│   │   └── bioactivity_properties.smk # Bioactivity and property prediction rules
│   ├── envs/                          # Modular Conda environment specifications (*.yaml)
│   │   ├── antismash.yaml
│   │   ├── bigscape.yaml
│   │   ├── cassis.yaml
│   │   ├── corefinder.yaml
│   │   ├── fbgm.yaml
│   │   ├── funbgcex.yaml
│   │   ├── icsbgc.yaml
│   │   ├── starfish.yaml
│   │   └── bgc_mac_map.yaml
│   └── scripts/                       # Python rule scripts and design pattern wrappers
│       ├── adapters/                  # Adapter Pattern: uniform CLI tool wrappers
│       │   ├── base.py                # Abstract ToolAdapter base class
│       │   ├── antismash.py
│       │   ├── bigscape.py
│       │   ├── cassis.py
│       │   ├── corefinder.py
│       │   ├── fbgm.py
│       │   ├── funbgcex.py
│       │   ├── icsbgc.py
│       │   ├── mibig_blast.py
│       │   ├── raichu.py
│       │   └── starfish.py
│       ├── strategies/                # Strategy Pattern: swappable stage algorithms
│       │   ├── base.py                # Abstract Strategy base classes
│       │   ├── mining_strategies.py
│       │   ├── annotation_strategies.py
│       │   ├── structure_strategies.py
│       │   ├── classification_strategies.py
│       │   └── bioactivity_strategies.py
│       ├── factory.py                 # Factory Pattern: ToolAdapterFactory & StrategyFactory
│       ├── run_mining_tool.py         # Universal mining tool rule script
│       ├── run_bigscape.py            # BiG-SCAPE rule script
│       ├── run_mibig_blast.py         # MIBiG BLAST rule script
│       ├── run_consolidation.py       # Consensus consolidation rule script
│       ├── run_bgc_annotate.py        # BGC Annotate rule script
│       ├── run_structure_prediction.py # Chemical Structure rule script
│       ├── run_chemical_classification.py # Chemical Classification rule script
│       └── run_bioactivity_prediction.py  # Bioactivity & Properties rule script
├── config/
│   ├── config.yaml                    # Centralized parameters, resources, and tool toggles
│   ├── samples.example.tsv            # Tracked sample-sheet example (sample_id, path, format, ...); copy to the git-ignored samples.tsv
│   └── README.md                      # Configuration guide and reference
├── .tests/integration/                # Minimal synthetic integration test suite
│   ├── config/                        # Test config.yaml and samples.tsv
│   └── data/genomes/                  # Synthetic minimal GenBank locus
├── Snakefile                          # Root delegate wrapper (includes workflow/Snakefile)
└── pyproject.toml                     # Python package configuration (includes workflow/ and config/)
```

---

## 2. Idiomatic Python Design Patterns

### A. Adapter Pattern (`workflow/scripts/adapters/`)
All external command-line tools (antiSMASH, BiG-SCAPE, CASSIS, f-BGM, FunBgcEx, icsBGC, Starfish, CoreFinder, MIBiG BLAST, RAIChU) must implement the `ToolAdapter` interface:
```python
class ToolAdapter(ABC):
    name: str

    @abstractmethod
    def run(
        self,
        input_path: Path,
        output_path: Path,
        config: dict[str, Any] | None = None,
        threads: int = 1,
        log_file: Path | None = None,
    ) -> Path:
        """Execute the tool with standardized arguments."""
        pass
```
- Standardized error handling, argument construction, working directory isolation, and log redirection.
- Subprocess execution routed through protected helper `_execute_command()`.

### B. Strategy Pattern (`workflow/scripts/strategies/`)
Pipelines for Steps 1 through 5 must allow swappable algorithms selected directly via `config/config.yaml`:
- **BGC Mining (consolidation)**: `ConsensusMiningStrategy` (`consolidation.strategy`; the `bgc_consolidation` rule runs the configured one through `StrategyFactory`, and an unknown name stops the workflow when it is parsed).
- **BGC Annotate**: `EnsembleAnnotationStrategy` (`bgc_annotate.strategy`, T265; it runs `funsuite bgc-annotate` with the annotators of `tools.bgc_annotate`).
- **Chemical Structure**: `EnsembleStructureStrategy`, `RaichuStructureStrategy`, `MasprStructureStrategy` (`chemical_structure.engine`).
- **Chemical Classification**: `BgcMacClassificationStrategy` (`chemical_classification.method`).
- **Bioactivity & Properties**: `EnsembleBioactivityStrategy` (`bioactivity_properties.model`).

Every registered strategy name maps to distinct code. Never register an alias that silently substitutes another strategy; an unknown name must raise `ValueError` naming the valid choices.

### C. Factory Pattern (`workflow/scripts/factory.py`)
Decouples rule definitions from specific tool or strategy implementations:
- `ToolAdapterFactory.get_adapter(tool_name: str) -> ToolAdapter`
- `StrategyFactory.get_mining_strategy(strategy_name: str) -> MiningStrategy` (called by `run_consolidation.py` with `consolidation.strategy`; a strategy shells out to its `funsuite` command, the workflow scripts never import the package)
- `StrategyFactory.get_annotate_strategy(name: str) -> BgcAnnotateStrategy`
- `StrategyFactory.get_structure_strategy(engine_name: str) -> StructurePredictionStrategy`
- `StrategyFactory.get_classification_strategy(method_name: str) -> ChemicalClassificationStrategy`
- `StrategyFactory.get_bioactivity_strategy(model_name: str) -> BioactivityPredictionStrategy`

---

## 3. Snakemake Rule Design Standards

1. **Declarative Rule Structure**:
   Rules must cleanly declare `input:`, `output:`, `log:`, `conda:`, `threads:`, `resources:`, `params:`, and `script:`.
2. **Dual-Mode Script Invocation**:
   Rule scripts in `workflow/scripts/` must support both direct Snakemake execution (`script: "../scripts/..."`) and standalone CLI/pytest execution:
   ```python
   if "snakemake" in globals():
       main_snakemake(globals()["snakemake"])
   elif __name__ == "__main__":
       main_cli()
   ```
3. **Explicit Sample Ingestion (T145)**:
   `workflow/rules/common.smk` parses `config/samples.tsv` (the user's own copy of the tracked `config/samples.example.tsv`) using pandas when the file exists. A sheet that exists but is unreadable, empty, lacks `sample_id` or `path`, or holds a row that cannot run (no id, a repeated id, no path, a path that does not exist) stops the workflow with a `WorkflowError` when it is parsed, never falling back to discovery. Only when there is no file at all does it discover `glob_wildcards("data/genomes/{sample}/{genome_file}")`. Either way it logs the samples it will run, so a dry run shows them.
4. **Strict Preflight Verification (No Runtime Downloads)**:
   Per mandatory project rules, `workflow/Snakefile` must verify all required binaries, weights, and databases upfront on start (`preflight_check_tools()`) and immediately fail if anything is missing.

---

## 4. Verification Commands

Dry-run canonical workflow:
```bash
snakemake -n --snakefile workflow/Snakefile --configfile config/config.yaml
```

Dry-run integration test suite:
```bash
snakemake -n --snakefile workflow/Snakefile --configfile .tests/integration/config/config.yaml
```

Verify Python scripts syntax:
```bash
python3 -m py_compile workflow/scripts/*.py workflow/scripts/adapters/*.py workflow/scripts/strategies/*.py
```

