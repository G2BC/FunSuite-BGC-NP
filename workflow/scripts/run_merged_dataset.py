"""Merged dataset runner (T368, board decision 51).

Runs ``funsuite merge-reports`` on one sample: BGC Mining's consolidated report with the reports of the later steps merged in,
written to ``results/<sample>/merged/fungi_bgc_merged.json`` (the dataset the web app serves, on disk; a web job writes the same
file). The rule declares the consolidated report and the reports of the steps it waits for; the command merges every report it finds
in the sample's directory and never rewrites ``consolidated/``. Supports both Snakemake rule execution and standalone CLI
invocation. Like every rule script it reaches the package only through the ``funsuite`` command, and it runs no tool, so it takes
no timeout and no CPU count.
"""

import argparse
import logging
import subprocess
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import log_dir_options, run_logged_command

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_merged_dataset")


def run_merged_dataset_job(consolidated_json: Path, output_json: Path, log_file: Path | None = None) -> Path:
    """Run ``funsuite merge-reports`` on the sample ``consolidated_json`` belongs to and return the merged dataset path."""
    output_json.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "funsuite",
        "merge-reports",
        str(consolidated_json),
        "--output",
        str(output_json),
        *log_dir_options(log_file),
    ]
    logger.info(f"Executing: {' '.join(cmd)}")
    returncode = run_logged_command(cmd, name="merge-reports", log_file=log_file)
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, cmd)
    if not output_json.is_file():
        raise FileNotFoundError(f"funsuite merge-reports reported success but wrote no {output_json}")
    return output_json


def main_snakemake(smk: object) -> None:
    run_merged_dataset_job(
        consolidated_json=Path(smk.input["consolidated_json"]),
        output_json=Path(smk.output["merged_json"]),
        log_file=Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Merge the step reports of one sample into the merged dataset.")
    parser.add_argument("consolidated_json", type=Path, help="The sample's consolidated/fungi_bgc_consolidated.json")
    parser.add_argument("--output", type=Path, required=True, help="Output path (merged/fungi_bgc_merged.json)")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()
    run_merged_dataset_job(consolidated_json=args.consolidated_json, output_json=args.output, log_file=args.log)


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
