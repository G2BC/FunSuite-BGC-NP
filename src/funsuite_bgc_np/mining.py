"""Genome mining utilities and antiSMASH orchestration."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .corefinder import annotate_with_corefinder
from .reporting import PipelineReporter

# Ordered from the preferred format to the fallback format when several files exist.
GENBANK_EXTENSIONS = (".gbff", ".gbk", ".genbank")
FASTA_EXTENSIONS = (".fna", ".fasta", ".fa")
GFF_EXTENSIONS = (".gff3", ".gff")


def prepare_antismash(reporter: PipelineReporter | None = None) -> None:
    """Verify antiSMASH and refresh its managed databases before analysis."""
    antismash_path = shutil.which("antismash")
    downloader_path = shutil.which("download-antismash-databases")
    if not antismash_path or not downloader_path:
        raise RuntimeError(
            "antiSMASH is not fully installed. Create the project environment from envs/mamba_env.yaml."
        )
    command = [downloader_path]
    if reporter:
        reporter.initialization(f"antiSMASH: {antismash_path}")
        reporter.version("antiSMASH", [antismash_path, "--version"])
        reporter.run_command(command, log_file=reporter.initialization_log)
    else:
        subprocess.run(command, check=True)


@dataclass(frozen=True)
class GenomeInputs:
    """Files selected from one genome folder for antiSMASH."""

    genome: Path
    annotation: Path | None = None


@dataclass(frozen=True)
class BGCIdentificationResult:
    """Outputs from Step 1: antiSMASH followed by CoreFinder."""

    antismash_dir: Path
    corefinder_manifest: Path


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


def run_antismash(
    input_path: str | Path,
    output_dir: str | Path = "results/antismash",
    cpus: int = 8,
    reporter: PipelineReporter | None = None,
) -> Path:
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

    # antiSMASH refuses to overwrite non-empty result directories, so completed
    # results are reused to make repeated pipeline commands idempotent.
    if (sample_output / "index.html").is_file() and any(sample_output.glob("*.region*.gbk")):
        if reporter:
            log = reporter.start_tool(1, 1, 2, "antiSMASH")
            reporter.record(log, f"Reused completed antiSMASH output: {sample_output}")
            reporter.complete_tool(1, 1, 2, "antiSMASH")
        return sample_output
    if sample_output.exists() and any(sample_output.iterdir()):
        raise RuntimeError(
            f"antiSMASH output directory is not empty but does not contain a complete result: {sample_output}. "
            "Remove the incomplete directory before retrying."
        )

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
    if reporter:
        log = reporter.start_tool(1, 1, 2, "antiSMASH")
        reporter.run_command(command, log_file=log)
        reporter.complete_tool(1, 1, 2, "antiSMASH")
    else:
        subprocess.run(command, check=True)
    return sample_output


def discover_bgcs(
    genomes: list[str] | list[Path],
    output_dir: str | Path = "results/antismash",
    cpus: int = 8,
    reporter: PipelineReporter | None = None,
) -> list[Path]:
    """Run Tool 1 (antiSMASH) for a collection of genome folders.

    Each input must be a folder in one of the supported input layouts.
    """
    output_path = Path(output_dir).expanduser().resolve()
    output_path.mkdir(parents=True, exist_ok=True)

    discovered: list[Path] = []
    for genome in genomes:
        result_dir = run_antismash(Path(genome).expanduser(), output_dir=output_path, cpus=cpus, reporter=reporter)
        discovered.append(result_dir)

    return discovered


def identify_bgcs(
    genome_folder: str | Path,
    *,
    antismash_output_dir: str | Path = "results/antismash",
    corefinder_output_dir: str | Path | None = None,
    corefinder_script: str | Path | None = None,
    corefinder_model_dir: str | Path | None = None,
    cpus: int = 8,
    reporter: PipelineReporter | None = None,
) -> BGCIdentificationResult:
    """Run Step 1 in order: Tool 1 antiSMASH, then Tool 2 CoreFinder."""
    antismash_dir = run_antismash(genome_folder, output_dir=antismash_output_dir, cpus=cpus, reporter=reporter)
    output_dir = (
        Path(corefinder_output_dir)
        if corefinder_output_dir is not None
        else antismash_dir.parent.parent / "corefinder" / antismash_dir.name
    )
    manifest = annotate_with_corefinder(
        antismash_dir,
        output_dir=output_dir,
        corefinder_script=corefinder_script,
        model_dir=corefinder_model_dir,
        reporter=reporter,
    )
    if reporter:
        reporter.complete_step(1)
    return BGCIdentificationResult(antismash_dir=antismash_dir, corefinder_manifest=manifest)
