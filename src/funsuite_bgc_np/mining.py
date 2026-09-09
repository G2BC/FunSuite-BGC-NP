"""Genome mining utilities and antiSMASH orchestration."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Ordered from the preferred format to the fallback format when several files exist.
GENBANK_EXTENSIONS = (".gbff", ".gbk", ".genbank")
FASTA_EXTENSIONS = (".fna", ".fasta", ".fa")
GFF_EXTENSIONS = (".gff3", ".gff")


@dataclass(frozen=True)
class GenomeInputs:
    """Files selected from one genome folder for antiSMASH."""

    genome: Path
    annotation: Path | None = None


def _choose_best_file(paths: list[Path], preferred: tuple[str, ...]) -> Path:
    if not paths:
        raise FileNotFoundError("No matching input files were found.")

    for ext in preferred:
        matches = [path for path in paths if path.suffix.lower() == ext]
        if matches:
            return min(matches, key=lambda path: path.name.lower())

    return min(paths, key=lambda path: path.name.lower())


def resolve_genome_inputs(input_path: str | Path) -> GenomeInputs:
    """Resolve one genome folder into an antiSMASH-compatible input pair.

    A GenBank-family file is authoritative because it contains both sequence and
    annotations. FASTA and GFF files are selected only when no GenBank file exists.
    """
    path = Path(input_path).expanduser().resolve()

    if not path.exists():
        raise FileNotFoundError(f"Input genome folder does not exist: {path}")
    if not path.is_dir():
        raise ValueError(f"The antiSMASH input must be a folder: {path}")

    files = [item for item in path.iterdir() if item.is_file()]
    genbank_files = [item for item in files if item.suffix.lower() in GENBANK_EXTENSIONS]
    if genbank_files:
        # Never mix a lower-priority FASTA/GFF pair with an annotated GenBank input.
        return GenomeInputs(genome=_choose_best_file(genbank_files, GENBANK_EXTENSIONS))

    fasta_files = [item for item in files if item.suffix.lower() in FASTA_EXTENSIONS]
    gff_files = [item for item in files if item.suffix.lower() in GFF_EXTENSIONS]
    if not fasta_files or not gff_files:
        raise FileNotFoundError(
            f"{path} must contain either a GenBank/GBFF/GBK file or one FASTA/FNA file and one GFF/GFF3 file."
        )
    return GenomeInputs(
        genome=_choose_best_file(fasta_files, FASTA_EXTENSIONS),
        annotation=_choose_best_file(gff_files, GFF_EXTENSIONS),
    )


def run_antismash(input_path: str | Path, output_dir: str | Path = "results/antismash", cpus: int = 8) -> Path:
    """Run antiSMASH from the active Bioconda environment.

    The input folder contains either a GenBank-family file or a FASTA/FNA plus GFF/GFF3 pair.
    """
    resolved_input = Path(input_path).expanduser().resolve()
    genome_info = resolve_genome_inputs(resolved_input)
    genome_file = genome_info.genome
    annotation_file = genome_info.annotation

    output_path = Path(output_dir).expanduser().resolve()
    sample_name = resolved_input.name
    sample_output = output_path / sample_name

    antismash_path = shutil.which("antismash")
    if not antismash_path:
        raise RuntimeError(
            "antiSMASH is required. Install it with Bioconda and activate the environment before running FunSuite."
        )

    output_path.mkdir(parents=True, exist_ok=True)
    command = [
        antismash_path,
        str(genome_file),
        "--taxon",
        "fungi",
        "--output-dir",
        str(sample_output),
        "--cpus",
        str(cpus),
    ]
    if annotation_file is None:
        # GenBank already contains the annotations, so antiSMASH must not rerun gene finding.
        command.extend(["--genefinding-tool", "none"])
    else:
        # Keep FASTA and GFF3 separate; antiSMASH reads the native GFF3 annotations directly.
        command.extend(["--genefinding-gff3", str(annotation_file)])
    subprocess.run(command, check=True)
    return sample_output


def discover_bgcs(genomes: list[str] | list[Path], output_dir: str | Path = "results/antismash", cpus: int = 8) -> list[Path]:
    """Discover biosynthetic gene clusters for a collection of genome folders.

    Each input must be a folder in one of the supported input layouts.
    """
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)

    discovered: list[Path] = []
    for genome in genomes:
        result_dir = run_antismash(Path(genome).expanduser(), output_dir=output_path, cpus=cpus)
        discovered.append(result_dir)

    return discovered
