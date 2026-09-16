#!/usr/bin/env python3
"""FunSuite-BGC-NP: Step 2 Structure Prediction Entry Point.

Executes Step 2 Structure Prediction on consolidated BGC outputs from Step 1,
applying the Tractability Gate and running Tier A tools (such as MASPR) for
collinear assembly-line structure prediction.

Usage:
    python step2_structure_predictor.py --input results/sample/consolidated/fungi_bgc_consolidated.json \
                                        --output results/sample/structures/step2_predictions.json \
                                        --maspr-output path/to/maspr_predictions.tsv
"""

import argparse
import sys
from pathlib import Path

# Add src to path if executed standalone
_src_dir = Path(__file__).resolve().parent / "src"
if str(_src_dir) not in sys.path and _src_dir.is_dir():
    sys.path.insert(0, str(_src_dir))

from funsuite_bgc_np.step2_structure_predictor import Step2StructurePredictor


def main() -> None:
    """CLI entry point for Step 2 Structure Prediction."""
    parser = argparse.ArgumentParser(
        description="FunSuite-BGC-NP Step 2: Structure Prediction (Tier A Tractability Gate & MASPR)"
    )
    parser.add_argument(
        "-i",
        "--input",
        required=True,
        help="Path to input fungi_bgc_consolidated.json from Step 1",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Path to output step2_predictions.json report",
    )
    parser.add_argument(
        "--maspr-output",
        default=None,
        help="Optional path to pre-generated MASPR A-domain specificity prediction file (TSV/CSV/JSON)",
    )

    args = parser.parse_args()

    predictor = Step2StructurePredictor()
    report = predictor.process_sample(
        input_path=args.input,
        output_path=args.output,
        maspr_file=args.maspr_output,
    )

    print(
        f"[Step 2] Processed {report.total_bgcs} BGCs: "
        f"{report.tier_a_eligible_count} routed to Tier A, "
        f"{report.tier_a_bypassed_count} bypassed."
    )


if __name__ == "__main__":
    main()
