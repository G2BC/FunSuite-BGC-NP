"""Bioactivity & Properties prediction entry point for library users.

Thin wrapper around :class:`BioactivityPropertiesPredictor`. Bioactivity & Properties only reads
the JSON reports of BGC Mining, Chemical Structure and Chemical Classification (or a sample results directory containing them); there
is no "feature file" mode, so any other input raises instead of writing a placeholder
table (T11). ADMET-AI (T40) runs unless ``skip_admet_ai=True``; a missing
``admet_predict`` raises :class:`~funsuite_bgc_np.admet_ai.AdmetAiUnavailableError`. The
Deep-PK web service (T91) is called only with ``deeppk=True`` (opt-in, T95): the SMILES are then
sent to the University of Queensland server, which keeps them 7 days, and an unreachable service
is recorded (``metadata.deeppk.error`` and each record's ``metadata.deeppk_error``, T433) while the
report is still written with the other values. Without it nothing is sent and every
``deeppk`` block is ``null``.
"""

from __future__ import annotations

from pathlib import Path

from .bioactivity_properties import BioactivityPropertiesPredictor


def predict_bioactivity(
    input_file: str | Path,
    output_path: str | Path = "results/predictions/predictions.tsv",
    *,
    skip_admet_ai: bool = False,
    deeppk: bool = False,
) -> Path:
    """Run Bioactivity & Properties on a sample directory or step JSON report and return the TSV path.

    Raises ``FileNotFoundError`` when ``input_file`` does not exist and ``ValueError``
    when it is neither a directory nor a ``.json`` report.
    """
    source = Path(input_file)
    if not source.exists():
        raise FileNotFoundError(f"Input file not found: {source}")
    if not (source.is_dir() or source.suffix == ".json"):
        raise ValueError(
            "Bioactivity & Properties expects a sample results directory or a BGC Mining, Chemical Structure or Chemical Classification JSON report "
            f"(no feature-file mode exists), got: {source}"
        )

    target = Path(output_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    BioactivityPropertiesPredictor(skip_admet_ai=skip_admet_ai, deeppk=deeppk).process_sample(
        input_path=source, output_tsv=target
    )
    return target
