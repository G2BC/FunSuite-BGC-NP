"""Curated join runner (T602, board decision 68 D-C1/D-C2).

Runs ``funsuite curated-join`` on one sample: Chemical Structure's report and BGC Annotate's, joined into ``chemical_structure/structure_of_record.json``
(the structure of record of each BGC) and the benchmark ``curated_vs_predicted.tsv``. The rule declares both reports as inputs, so it runs after both
steps; Chemical Structure's report is only read. Supports both Snakemake rule execution and standalone CLI invocation. Like every rule script it reaches
the package only through the ``funsuite`` command, and it runs no tool, so it takes no timeout and no CPU count.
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
logger = logging.getLogger("run_curated_join")


def run_curated_join_job(structures_json: Path, output_json: Path, log_file: Path | None = None) -> Path:
    """Run ``funsuite curated-join`` on the sample ``structures_json`` (``<sample>/chemical_structure/chemical_structure.json``) belongs to; return the joined report's path."""
    sample_dir = structures_json.parent.parent
    cmd = ["funsuite", "curated-join", str(sample_dir), *log_dir_options(log_file)]
    logger.info(f"Executing: {' '.join(cmd)}")
    returncode = run_logged_command(cmd, name="curated-join", log_file=log_file)
    if returncode != 0:
        raise subprocess.CalledProcessError(returncode, cmd)
    if not output_json.is_file():
        raise FileNotFoundError(f"funsuite curated-join reported success but wrote no {output_json}")
    return output_json


def main_snakemake(smk: object) -> None:
    run_curated_join_job(
        structures_json=Path(smk.input["structures"]),
        output_json=Path(smk.output["join_json"]),
        log_file=Path(smk.log[0]) if hasattr(smk, "log") and smk.log else None,
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Join Chemical Structure and BGC Annotate: the structure of record of each BGC.")
    parser.add_argument("structures_json", type=Path, help="The sample's chemical_structure/chemical_structure.json")
    parser.add_argument("--output", type=Path, required=True, help="Output path (chemical_structure/structure_of_record.json)")
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    args = parser.parse_args()
    run_curated_join_job(structures_json=args.structures_json, output_json=args.output, log_file=args.log)


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
