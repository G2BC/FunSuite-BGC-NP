"""Command-line interface for FunSuite-BGC-NP."""

from __future__ import annotations

import argparse
from pathlib import Path

from .annotation import annotate_bgc
from .corefinder import (
    annotate_with_corefinder,
    bootstrap_corefinder,
    prepare_corefinder,
)
from .mining import discover_bgcs, identify_bgcs, prepare_antismash
from .prediction import predict_bioactivity
from .reporting import PipelineReporter


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funsuite",
        description="Fungal BGC mining and chemical bioactivity prediction pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    mine_parser = subparsers.add_parser(
        "mine", help="Step 1: identify BGCs with antiSMASH followed by CoreFinder."
    )
    mine_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank/GBFF/GBK file, or one FASTA/FNA file and one GFF/GFF3 file.",
    )
    mine_parser.add_argument("--output-dir", default="results/antismash", help="Directory for antiSMASH output.")
    mine_parser.add_argument("--cpus", type=int, default=8, help="CPU count passed to antiSMASH.")
    mine_parser.add_argument("--corefinder-output-dir", help="Directory for CoreFinder output.")
    mine_parser.add_argument("--corefinder-script", help="Path to BGC-Finder's main.py entry point.")
    mine_parser.add_argument("--corefinder-model-dir", help="Path to the downloaded CoreFinder model directory.")
    mine_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")
    mine_parser.add_argument(
        "--skip-corefinder",
        action="store_true",
        help="Run only Tool 1 (antiSMASH); used by the split Snakemake rules.",
    )

    corefinder_parser = subparsers.add_parser(
        "corefinder", help="Annotate antiSMASH BGC regions with the CoreFinder/BGC-Finder model."
    )
    corefinder_parser.add_argument("input_path", help="antiSMASH result directory or a GenBank region file.")
    corefinder_parser.add_argument("--output-dir", default="results/corefinder", help="Directory for CoreFinder output.")
    corefinder_parser.add_argument("--corefinder-script", help="Path to BGC-Finder's main.py entry point.")
    corefinder_parser.add_argument("--model-dir", help="Path to the downloaded CoreFinder model directory.")
    corefinder_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    bootstrap_parser = subparsers.add_parser(
        "bootstrap-corefinder", help="Pre-download CoreFinder source code and model into third_party/corefinder."
    )
    bootstrap_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    annotate_parser = subparsers.add_parser("annotate", help="Annotate BGC outputs.")
    annotate_parser.add_argument("input_dir", help="Directory containing antiSMASH outputs.")
    annotate_parser.add_argument("--output-dir", default="results/annotations", help="Directory for annotation outputs.")
    annotate_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    predict_parser = subparsers.add_parser("predict", help="Predict chemical bioactivity from BGC features.")
    predict_parser.add_argument("input_file", help="BGC annotation or feature file.")
    predict_parser.add_argument("--output", default="results/predictions/predictions.tsv", help="Prediction output path.")
    predict_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mine":
        reporter = PipelineReporter(args.log_dir)
        prepare_antismash(reporter=reporter)
        if args.skip_corefinder:
            discover_bgcs([args.genome_folder], output_dir=Path(args.output_dir), cpus=args.cpus, reporter=reporter)
            reporter.complete_step(1)
        else:
            prepare_corefinder(reporter=reporter)
            identify_bgcs(
                args.genome_folder,
                antismash_output_dir=Path(args.output_dir),
                corefinder_output_dir=args.corefinder_output_dir,
                corefinder_script=args.corefinder_script,
                corefinder_model_dir=args.corefinder_model_dir,
                cpus=args.cpus,
                reporter=reporter,
            )
        reporter.close()
    elif args.command == "corefinder":
        reporter = PipelineReporter(args.log_dir)
        prepare_corefinder(reporter=reporter)
        annotate_with_corefinder(
            args.input_path,
            output_dir=Path(args.output_dir),
            corefinder_script=args.corefinder_script,
            model_dir=args.model_dir,
            reporter=reporter,
        )
        reporter.complete_step(1)
        reporter.close()
    elif args.command == "bootstrap-corefinder":
        reporter = PipelineReporter(args.log_dir)
        bootstrap_corefinder(reporter=reporter)
        reporter.close()
    elif args.command == "annotate":
        reporter = PipelineReporter(args.log_dir)
        log = reporter.start_tool(2, 1, 1, "FunSuite annotation")
        reporter.record(log, f"Input: {args.input_dir}\nOutput: {args.output_dir}")
        annotate_bgc(Path(args.input_dir), output_dir=Path(args.output_dir))
        reporter.complete_tool(2, 1, 1, "FunSuite annotation")
        reporter.complete_step(2)
        reporter.close()
    elif args.command == "predict":
        reporter = PipelineReporter(args.log_dir)
        log = reporter.start_tool(4, 1, 1, "Bioactivity prediction")
        reporter.record(log, f"Input: {args.input_file}\nOutput: {args.output}")
        predict_bioactivity(Path(args.input_file), output_path=Path(args.output))
        reporter.complete_tool(4, 1, 1, "Bioactivity prediction")
        reporter.complete_step(4)
        reporter.close()
    else:
        parser.error(f"Unsupported command: {args.command}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
