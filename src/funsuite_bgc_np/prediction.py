"""Chemical bioactivity prediction utilities."""

from __future__ import annotations

from pathlib import Path


def predict_bioactivity(
    input_file: str | Path,
    output_path: str | Path = "results/predictions/predictions.tsv",
) -> Path:
    """Generate a placeholder prediction output from BGC features.

    This scaffold intentionally produces a simple TSV that can be extended with ML scoring.
    """
    source = Path(input_file)
    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if not source.exists():
        raise FileNotFoundError(f"Input file not found: {source}")

    target.write_text(
        f"cluster_id\tactivity_score\tpriority\n{source.stem}\t0.00\tlow\n",
        encoding="utf-8",
    )
    return target
