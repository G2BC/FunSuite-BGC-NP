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
from .fbgm import bootstrap_fbgm, prepare_fbgm, run_fbgm
from .mining import discover_bgcs, prepare_antismash
from .prediction import predict_bioactivity
from .reporting import PipelineReporter
from .setup_tools import ensure_tool_ready, setup_all_tools


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funsuite",
        description="Fungal BGC mining and chemical bioactivity prediction pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Step 1: mining entry point (supports one or multiple tools: antismash, fbgm)
    mine_parser = subparsers.add_parser("mine", help="Step 1: identify BGCs with antiSMASH and/or f-BGM.")
    mine_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank/GBFF/GBK file, or one FASTA/FNA file and one GFF/GFF3 file.",
    )
    mine_parser.add_argument(
        "--tools",
        default="antismash",
        help="Comma-separated tools to run in Step 1 ('antismash', 'fbgm', or 'antismash,fbgm'). Default: antismash.",
    )
    mine_parser.add_argument("--output-dir", default="results", help="Root directory for Step 1 outputs.")
    mine_parser.add_argument("--cpus", type=int, default=8, help="CPU count passed to antiSMASH / mining tools.")
    mine_parser.add_argument("--pred-score-top-ratio", type=float, default=0.01, help="f-BGM top ratio threshold.")
    mine_parser.add_argument("--pred-score-threshold", type=float, default=None, help="f-BGM prediction threshold.")
    mine_parser.add_argument("--n-submodel", type=int, default=16, help="f-BGM submodel count (default: 16).")
    mine_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    # Dedicated tool commands for maximum isolation & replaceability
    antismash_parser = subparsers.add_parser("antismash", help="Step 1, Tool: identify BGCs with antiSMASH.")
    antismash_parser.add_argument("genome_folder", help="Folder containing genome sequences.")
    antismash_parser.add_argument("--output-dir", default="results/antismash", help="Directory for antiSMASH output.")
    antismash_parser.add_argument("--cpus", type=int, default=8, help="CPU count passed to antiSMASH.")
    antismash_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    fbgm_parser = subparsers.add_parser("fbgm", help="Step 1, Tool: identify BGCs with f-BGM (deep learning).")
    fbgm_parser.add_argument("genome_folder", help="Folder containing genome sequences.")
    fbgm_parser.add_argument("--output-dir", default="results/fbgm", help="Directory for f-BGM output.")
    fbgm_parser.add_argument("--fbgm-script", help="Path to f-bgm.py script.")
    fbgm_parser.add_argument("--pred-score-top-ratio", type=float, default=0.01, help="Top ratio threshold for putative BGCs.")
    fbgm_parser.add_argument("--pred-score-threshold", type=float, default=None, help="Score threshold for putative BGCs.")
    fbgm_parser.add_argument("--n-submodel", type=int, default=16, help="Submodel number for prediction.")
    fbgm_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    bootstrap_fbgm_parser = subparsers.add_parser(
        "bootstrap-fbgm", help="Download f-BGM source and Figshare model files into third_party/fbgm."
    )
    bootstrap_fbgm_parser.add_argument("--assets-dir", help="Directory for f-BGM managed assets.")
    bootstrap_fbgm_parser.add_argument("--no-models", action="store_true", help="Skip downloading Figshare models.")
    bootstrap_fbgm_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    corefinder_parser = subparsers.add_parser("corefinder", help="Step 2, Tool 1: annotate BGC regions with CoreFinder.")
    corefinder_parser.add_argument("input_path", help="antiSMASH result directory or a GenBank region file.")
    corefinder_parser.add_argument("--output-dir", default="results/corefinder", help="Directory for CoreFinder output.")
    corefinder_parser.add_argument("--corefinder-script", help="Path to BGC-Finder's main.py entry point.")
    corefinder_parser.add_argument("--model-dir", help="Path to the downloaded CoreFinder model directory.")
    corefinder_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    bootstrap_cf_parser = subparsers.add_parser(
        "bootstrap-corefinder", help="Pre-download CoreFinder source code and model into third_party/corefinder."
    )
    bootstrap_cf_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    annotate_parser = subparsers.add_parser("annotate", help="Annotate BGC outputs.")
    annotate_parser.add_argument("input_dir", help="Directory containing BGC mining outputs.")
    annotate_parser.add_argument("--output-dir", default="results/annotations", help="Directory for annotation outputs.")
    annotate_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    predict_parser = subparsers.add_parser("predict", help="Predict chemical bioactivity from BGC features.")
    predict_parser.add_argument("input_file", help="BGC annotation or feature file.")
    predict_parser.add_argument("--output", default="results/predictions/predictions.tsv", help="Prediction output path.")
    predict_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    setup_parser = subparsers.add_parser(
        "setup",
        help="Installation: download and configure all dependencies, models, and databases.",
    )
    setup_parser.add_argument(
        "--check-only",
        action="store_true",
        help="Audit dependencies and assets without downloading or installing.",
    )
    setup_parser.add_argument(
        "--no-auto-install",
        action="store_true",
        help="Skip auto-installing missing Python packages via pip.",
    )
    setup_parser.add_argument("--log-dir", default="logs", help="Directory for structured run logs.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mine":
        reporter = PipelineReporter(args.log_dir)
        tool_names = [t.strip().lower() for t in args.tools.split(",") if t.strip()]

        # Pre-flight check: ensure all requested tools are verified (no downloads during initialization)
        for t in tool_names:
            ensure_tool_ready(t, reporter=reporter, auto_download=False)

        if "antismash" in tool_names:
            prepare_antismash(reporter=reporter)
        if "fbgm" in tool_names:
            prepare_fbgm(reporter=reporter)

        output_dir = Path(args.output_dir)
        # If running just antiSMASH and user didn't specify a subfolder, keep results/antismash compatibility
        if tool_names == ["antismash"] and output_dir.name != "antismash":
            output_dir = output_dir / "antismash" if output_dir.name == "results" else output_dir

        discover_bgcs(
            [args.genome_folder],
            output_dir=output_dir,
            cpus=args.cpus,
            tools=args.tools,
            reporter=reporter,
            pred_score_top_ratio=args.pred_score_top_ratio,
            pred_score_threshold=args.pred_score_threshold,
            n_submodel=args.n_submodel,
        )
        reporter.complete_step(1)
        reporter.close()

    elif args.command == "antismash":
        reporter = PipelineReporter(args.log_dir)
        ensure_tool_ready("antismash", reporter=reporter, auto_download=False)
        prepare_antismash(reporter=reporter)
        discover_bgcs([args.genome_folder], output_dir=Path(args.output_dir), cpus=args.cpus, tools=["antismash"], reporter=reporter)
        reporter.complete_step(1)
        reporter.close()

    elif args.command == "fbgm":
        reporter = PipelineReporter(args.log_dir)
        ensure_tool_ready("fbgm", reporter=reporter, auto_download=False)
        prepare_fbgm(reporter=reporter)
        run_fbgm(
            args.genome_folder,
            output_dir=Path(args.output_dir),
            fbgm_script=args.fbgm_script,
            pred_score_top_ratio=args.pred_score_top_ratio,
            pred_score_threshold=args.pred_score_threshold,
            n_submodel=args.n_submodel,
            reporter=reporter,
        )
        reporter.complete_step(1)
        reporter.close()

    elif args.command == "bootstrap-fbgm":
        reporter = PipelineReporter(args.log_dir)
        bootstrap_fbgm(assets_dir=args.assets_dir, reporter=reporter, download_models=not args.no_models)
        reporter.close()

    elif args.command == "corefinder":
        reporter = PipelineReporter(args.log_dir)
        ensure_tool_ready("corefinder", reporter=reporter, auto_download=False)
        prepare_corefinder(reporter=reporter)
        annotate_with_corefinder(
            args.input_path,
            output_dir=Path(args.output_dir),
            corefinder_script=args.corefinder_script,
            model_dir=args.model_dir,
            reporter=reporter,
        )
        reporter.complete_step(2)
        reporter.close()

    elif args.command == "setup":
        reporter = PipelineReporter(args.log_dir)
        setup_all_tools(
            reporter=reporter,
            auto_install_deps=not args.no_auto_install,
            check_only=args.check_only,
        )
        reporter.close()

    elif args.command == "bootstrap-corefinder":
        reporter = PipelineReporter(args.log_dir)
        bootstrap_corefinder(reporter=reporter)
        reporter.close()

    elif args.command == "annotate":
        reporter = PipelineReporter(args.log_dir)
        log = reporter.start_tool(2, 2, 2, "FunSuite annotation")
        reporter.record(log, f"Input: {args.input_dir}\nOutput: {args.output_dir}")
        annotate_bgc(Path(args.input_dir), output_dir=Path(args.output_dir))
        reporter.complete_tool(2, 2, 2, "FunSuite annotation")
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
