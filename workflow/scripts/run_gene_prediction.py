"""Gene Prediction runner using StrategyFactory (T552).

Runs the strategy named by ``gene_prediction.strategy`` (``funsuite gene-prediction --strategy <name>``) on the one sequence of a
sample and checks that the files BGC Mining reads are there: the annotated GenBank ``<sample>.gbk`` and the report
``gene_prediction.json`` in the rule's output directory ``results/<sample>/gene_prediction/`` (the rule ``gene_prediction``,
``workflow/rules/gene_prediction.smk``; BGC Mining reads that directory when ``gene_prediction.enabled`` is true). The rule's ``threads`` become ``--cpus`` and
``timeouts.gene_prediction`` the command's ``--timeout-min`` (it bounds each predictor run, T549). The sample id of the sheet names the
outputs (``--sample-id``), so a sheet whose ``sample_id`` differs from the input file's name still finds its GenBank.

``max_sequence_bp`` (``gene_prediction.max_sequence_bp``) is passed only when the config sets it: ``funsuite gene-prediction`` then applies
the default of ``funsuite_bgc_np.defaults.TOOL_DEFAULTS["gene_prediction"]``, the table its own flag reads, and the report records the
limit that was used. The script never imports the package: the input guard, the predictors (each in its own helper environment, reached
through ``FUNSUITE_<TOOL>_ENV``), the gate and the files are the command's.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

script_dir = Path(__file__).resolve().parent
if str(script_dir) not in sys.path:
    sys.path.insert(0, str(script_dir))

from adapters.base import rule_threads, rule_timeout_min
from factory import StrategyFactory

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("run_gene_prediction")

#: The report of the step, beside the GenBank (``step_reports.GENE_PREDICTION_REPORT``; a test keeps the two equal).
REPORT_NAME = "gene_prediction.json"


def _param(params: object, name: str, default: object) -> object:
    """Read a rule param from Snakemake's ``params`` (mapping or attribute access)."""
    if isinstance(params, dict):
        return params.get(name, default)
    return getattr(params, name, default)


def run_gene_prediction_job(
    input_path: Path,
    output_dir: Path,
    sample_id: str,
    strategy: str,
    max_sequence_bp: int | None = None,
    timeout_min: float | None = None,
    log_file: Path | None = None,
    threads: int | None = None,
    starfish: bool = True,
) -> tuple[Path, Path]:
    """Run the configured Gene Prediction strategy on one sample and return ``(GenBank, report)``.

    ``strategy`` is the ``gene_prediction.strategy`` name resolved by ``StrategyFactory``; an unknown one raises ``ValueError`` naming the key and the strategies that exist. A command that exits 0 without the declared files
    is an error, never a silent success.
    """
    chosen = StrategyFactory.get_gene_prediction_strategy(strategy)
    logger.info(f"Executing Gene Prediction with strategy: {chosen.name}; sample: {sample_id}")
    config: dict[str, object] = {"timeout_min": timeout_min, "sample_id": sample_id}
    if max_sequence_bp is not None:
        config["max_sequence_bp"] = int(max_sequence_bp)
    if starfish:
        config["starfish"] = True  # `funsuite gene-prediction --starfish`: accepted and a no-op since T628 (Gene Prediction always runs starfish)
    chosen.predict(
        input_path=input_path,
        output_dir=output_dir,
        config=config,
        log_file=log_file,
        threads=threads,
    )
    genbank, report = output_dir / f"{sample_id}.gbk", output_dir / REPORT_NAME
    missing = [path for path in (genbank, report) if not path.is_file()]
    if missing:
        raise FileNotFoundError(
            f"'funsuite gene-prediction' finished but wrote no {', '.join(str(path) for path in missing)}: Gene Prediction writes the annotated "
            "GenBank only when a predictor answered (docs/gene_prediction.md §6)."
        )
    if starfish:
        # BGC Mining skips starfish on the strength of this record (T569; Gene Prediction always runs it since T628): a Gene Prediction that did not make it must stop the sample here, not leave BGC Mining without captains
        record = json.loads(report.read_text(encoding="utf-8")).get("starfish")
        if not record:
            raise RuntimeError(
                f"Gene Prediction always runs starfish (T628) but {report} holds no starfish record (starfish failed in Gene Prediction, or no predictor answered): see the log of the "
                "gene_prediction rule. BGC Mining does not run starfish when Gene Prediction ran."
            )
    logger.info(f"✓ Gene Prediction finished for {sample_id}: {genbank}")
    return genbank, report


def main_snakemake(smk: object) -> None:
    params = getattr(smk, "params", {})
    sample = getattr(getattr(smk, "wildcards", None), "sample", None)
    output_dir = Path(smk.output[0])
    run_gene_prediction_job(
        input_path=Path(smk.input["sequence"]),
        output_dir=output_dir,
        sample_id=str(sample if sample else output_dir.parent.name),
        strategy=str(_param(params, "strategy", "combined")),
        max_sequence_bp=_param(params, "max_sequence_bp", None),
        timeout_min=rule_timeout_min(smk, "gene_prediction"),
        log_file=Path(smk.log[0]) if getattr(smk, "log", None) else None,
        threads=rule_threads(smk),
        starfish=bool(_param(params, "starfish", True)),
    )


def main_cli() -> None:
    parser = argparse.ArgumentParser(description="Run Gene Prediction on one sample.")
    parser.add_argument("input", type=Path, help="The sample's input: a folder holding one GenBank or FASTA file, or that file")
    parser.add_argument("--output-dir", type=Path, required=True, help="Output directory (results/<sample>/gene_prediction)")
    parser.add_argument("--sample-id", required=True, help="The sample the outputs are named after (<sample>.gbk)")
    parser.add_argument(
        "--strategy",
        default="combined",
        help="Gene Prediction strategy (gene_prediction.strategy); the ones that can run now: " + ", ".join(StrategyFactory.list_gene_prediction_strategies()),
    )
    parser.add_argument(
        "--max-sequence-bp", type=int, default=None, help="Longest sequence accepted (gene_prediction.max_sequence_bp; default: the command's own)"
    )
    parser.add_argument(
        "--starfish",
        action="store_true",
        help="Accepted and does nothing: Gene Prediction always runs starfish's six gene families and the captain calls on its genes (T628; funsuite gene-prediction --starfish)",
    )
    parser.add_argument("--log", type=Path, default=None, help="Log file")
    parser.add_argument("--threads", type=int, default=None, help="CPUs (funsuite gene-prediction --cpus; default: every available CPU)")
    parser.add_argument(
        "--timeout-min",
        type=float,
        default=None,
        help="Stop each predictor run past this many minutes (timeouts.gene_prediction; default: funsuite gene-prediction's own)",
    )
    args = parser.parse_args()
    run_gene_prediction_job(
        input_path=args.input,
        output_dir=args.output_dir,
        sample_id=args.sample_id,
        strategy=args.strategy,
        max_sequence_bp=args.max_sequence_bp,
        timeout_min=args.timeout_min,
        log_file=args.log,
        threads=args.threads,
        starfish=True,  # always (T628): --starfish is accepted and does nothing
    )


if "snakemake" in globals():
    main_snakemake(globals()["snakemake"])
elif __name__ == "__main__":
    main_cli()
