"""Final output runner (T620, T612 part c).

Runs ``funsuite export`` on one sample: ``results/<sample>/h_final_output/`` (the final JSON, GenBank, GFF3 and TSVs) built from the
merged dataset. Supports both Snakemake rule execution and standalone CLI invocation. Like every rule script it reaches the package only
through the ``funsuite`` command, and it runs no tool, so it takes no timeout and no CPU count.
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import run_logged_command

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_final_output")


def run_final_output_job(merged_json: Path, output_json: Path, log_file: Path | None = None) -> Path:
    """Run ``funsuite export`` on the sample ``merged_json`` belongs to and return the final JSON path."""
    sample_dir = merged_json.parent.parent
    cmd = ["funsuite", "export", str(sample_dir)]
    logger.info(f"Executing: {' '.join(cmd)}")
    returncode = run_logged_command(cmd, name="export", log_file=log_file)
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, cmd)
    if not output_json.is_file():
        raise FileNotFoundError(f"funsuite export reported success but wrote no {output_json}")
    return output_json


def main_snakemake(smk: object) -> None:
    run_final_output_job(
        merged_json=Path(smk.input["merged_json"]),
        output_json=Path(smk.output["final_json"]),
        log_file=Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Build the final output of one sample.")
    parser.add_argument("merged_json", type=Path, help="The sample's merged/fungi_bgc_merged.json")
    parser.add_argument("--output", type=Path, required=True, help="Final JSON path (h_final_output/<sample>.json)")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()
    run_final_output_job(merged_json=args.merged_json, output_json=args.output, log_file=args.log)


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
