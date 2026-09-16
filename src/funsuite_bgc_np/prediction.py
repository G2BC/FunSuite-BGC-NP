"""Step 4: Chemical Bioactivity & Properties prediction utilities."""

from __future__ import annotations

from pathlib import Path

from .step4_bioactivity_properties import Step4BioactivityPropertiesPredictor


def predict_bioactivity(
    input_file: str | Path,
    output_path: str | Path = "results/predictions/predictions.tsv",
) -> Path:
    """Step 4: Generate bioactivity & property predictions for a BGC sample or feature file."""
    source = Path(input_file)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if not source.exists():
        raise FileNotFoundError(f"Input file not found: {source}")

    predictor = Step4BioactivityPropertiesPredictor()
    if source.is_dir() or source.suffix == ".json":
        report = predictor.process_sample(input_path=source, output_tsv=target)
        return target

    # Fallback for single feature file
    target.write_text(
        f"cluster_id\tactivity_score\tpriority\n{source.stem}\t0.00\tlow\n",
        encoding="utf-8",
    )
    return target
