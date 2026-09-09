"""Command-line interface for FunSuite-BGC-NP."""

from __future__ import annotations

import argparse
from pathlib import Path

from .annotation import annotate_bgc
from .mining import discover_bgcs
from .prediction import predict_bioactivity


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funsuite",
        description="Fungal BGC mining and chemical bioactivity prediction pipeline.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    mine_parser = subparsers.add_parser("mine", help="Mine biosynthetic gene clusters from fungal genomes.")
    mine_parser.add_argument(
        "genome_folder",
        help="Folder containing either a GenBank/GBFF/GBK file, or one FASTA/FNA file and one GFF/GFF3 file.",
    )
    mine_parser.add_argument("--output-dir", default="results/antismash", help="Directory for antiSMASH output.")
    mine_parser.add_argument("--cpus", type=int, default=8, help="CPU count passed to antiSMASH.")

    annotate_parser = subparsers.add_parser("annotate", help="Annotate BGC outputs.")
    annotate_parser.add_argument("input_dir", help="Directory containing antiSMASH outputs.")
    annotate_parser.add_argument("--output-dir", default="results/annotations", help="Directory for annotation outputs.")

    predict_parser = subparsers.add_parser("predict", help="Predict chemical bioactivity from BGC features.")
    predict_parser.add_argument("input_file", help="BGC annotation or feature file.")
    predict_parser.add_argument("--output", default="results/predictions/predictions.tsv", help="Prediction output path.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "mine":
        discover_bgcs([args.genome_folder], output_dir=Path(args.output_dir), cpus=args.cpus)
    elif args.command == "annotate":
        annotate_bgc(Path(args.input_dir), output_dir=Path(args.output_dir))
    elif args.command == "predict":
        predict_bioactivity(Path(args.input_file), output_path=Path(args.output))
    else:
        parser.error(f"Unsupported command: {args.command}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
